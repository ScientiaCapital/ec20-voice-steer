"""A small async VISCA client for the Epiphan EC20, over UDP.

It has two framings:

- Headerless (`Framing.RAW`, the default): the bare VISCA message, on UDP 1259. On December 27, 2026 one bench EC20
  (firmware 3.6.44) answered this form.
- VISCA over IP (`Framing.HEADER`): an 8-byte header and then the message, on UDP 52381. The Epiphan docs list Sony
  VISCA on port 52381, which can't be changed (kb: ec20/ec20-network-settings). The page names
  no transport, and this client uses UDP. The same bench EC20 gave no reply there, and why is an open question for
  Epiphan engineering.

The header is:

    bytes 0-1  payload type: 0x0100 command, 0x0110 inquiry, 0x0200 control
    bytes 2-3  payload length, big-endian
    bytes 4-7  sequence number, big-endian

Preset messages for camera address 1: recall ``81 01 04 3F 02 pp FF``, save ``81 01 04 3F 01 pp FF``.

A headerless message has no sequence number, so a reply can't be matched to its command for certain. The client drops
what it can recognize as late: anything that arrived before the send, and completions of an earlier command. An ACK
or an error that arrives after its own command timed out can still be read as the reply to the next one.

The Epiphan pages don't list the messages. Every message here is the standard Sony form. What the bench has seen the
EC20 do with each one is in ``docs/ec20-visca-findings.md``, and what is still open is in ``docs/test-plan.md``.
"""

import asyncio
import struct
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

PORT = 52381
"""VISCA over IP, with the header. `listen` uses it too, because it plays the camera for arrays that send there."""
RAW_PORT = 1259
"""Headerless VISCA, as the bench EC20 answered it."""
CMD = 0x0100
INQUIRY = 0x0110
CONTROL = 0x0200
HEADER = struct.Struct(">HHI")
MAX_PRESET = 0xFE
"""0xFF ends a VISCA message, so the highest preset number one byte can carry is 254."""


def build_packet(payload_type: int, payload: bytes, seq: int) -> bytes:
    """Wrap a VISCA message in the VISCA over IP header."""
    return HEADER.pack(payload_type, len(payload), seq & 0xFFFFFFFF) + payload


def _preset_byte(preset: int) -> int:
    if not 0 <= preset <= MAX_PRESET:
        raise ValueError(f"preset must be 0-{MAX_PRESET}, got {preset}")
    return preset


def recall_message(preset: int) -> bytes:
    return bytes([0x81, 0x01, 0x04, 0x3F, 0x02, _preset_byte(preset), 0xFF])


def save_message(preset: int) -> bytes:
    return bytes([0x81, 0x01, 0x04, 0x3F, 0x01, _preset_byte(preset), 0xFF])


HOME_MESSAGE = bytes([0x81, 0x01, 0x06, 0x04, 0xFF])
VERSION_INQUIRY = bytes([0x81, 0x09, 0x00, 0x02, 0xFF])
PAN_TILT_INQUIRY = bytes([0x81, 0x09, 0x06, 0x12, 0xFF])
RESET_SEQUENCE = b"\x01"
MAX_PAN_SPEED = 0x18
MAX_TILT_SPEED = 0x14


def _nibbles(value: int) -> list[int]:
    """A signed 16-bit position as four bytes that each carry one hex digit, high digit first."""
    if not -0x8000 <= value <= 0x7FFF:
        raise ValueError(f"position must be -32768 to 32767, got {value}")
    return [(value & 0xFFFF) >> shift & 0x0F for shift in (12, 8, 4, 0)]


def pan_tilt_message(pan: int, tilt: int, pan_speed: int = 0x0C, tilt_speed: int = 0x0A) -> bytes:
    """Absolute pan and tilt: ``81 01 06 02 VV WW 0p 0p 0p 0p 0t 0t 0t 0t FF``. The position units are the
    camera's own steps, which the bench has to find out."""
    if not 1 <= pan_speed <= MAX_PAN_SPEED or not 1 <= tilt_speed <= MAX_TILT_SPEED:
        raise ValueError(f"pan speed must be 1-{MAX_PAN_SPEED} and tilt speed 1-{MAX_TILT_SPEED}")
    return bytes([0x81, 0x01, 0x06, 0x02, pan_speed, tilt_speed, *_nibbles(pan), *_nibbles(tilt), 0xFF])


def parse_pan_tilt(body: bytes) -> tuple[int, int] | None:
    """Pan and tilt from the reply to `PAN_TILT_INQUIRY`, ``y0 50 0p 0p 0p 0p 0t 0t 0t 0t FF``, or None."""
    if len(body) != 11 or body[1] != 0x50 or body[-1] != 0xFF or any(b > 0x0F for b in body[2:10]):
        return None

    def signed(digits: bytes) -> int:
        value = digits[0] << 12 | digits[1] << 8 | digits[2] << 4 | digits[3]
        return value - 0x10000 if value & 0x8000 else value

    return signed(body[2:6]), signed(body[6:10])


class Framing(StrEnum):
    HEADER = "visca-over-ip"
    RAW = "raw visca"
    """The VISCA message alone, with no header and no sequence number."""

    @property
    def default_port(self) -> int:
        return PORT if self is Framing.HEADER else RAW_PORT


class ReplyKind(StrEnum):
    ACK = "ACK"
    COMPLETION = "COMPLETION"
    ERROR = "ERROR"
    OTHER = "reply"
    TIMEOUT = "no reply (timeout)"


@dataclass(frozen=True)
class Reply:
    kind: ReplyKind
    raw: bytes | None
    framed: bool = True
    """False when the reply was read as a bare VISCA message with no header."""

    @property
    def body(self) -> bytes:
        """The VISCA message in the reply, without the header."""
        if self.raw is None:
            return b""
        return self.raw[HEADER.size :] if self.framed else self.raw

    @property
    def status(self) -> str:
        """One word or two for a log line. An error reply is a refusal, never "ok"."""
        if self.kind is ReplyKind.TIMEOUT:
            return "timeout"
        return f"refused ({self.body.hex()})" if self.kind is ReplyKind.ERROR else "ok"

    def __str__(self) -> str:
        if self.raw is None:
            return str(self.kind)
        return f"{self.kind} {(self.body if self.kind is not ReplyKind.OTHER else self.raw).hex()}"


def parse_reply(data: bytes | None, framed: bool = True) -> Reply:
    """Classify a reply by the high nibble of its second VISCA byte: 4 ACK, 5 completion, 6 error."""
    if data is None:
        return Reply(ReplyKind.TIMEOUT, None, framed)
    body = data[HEADER.size :] if framed else data
    if len(body) >= 3:
        nibble = body[1] & 0xF0
        if nibble == 0x40:
            return Reply(ReplyKind.ACK, data, framed)
        if nibble == 0x50:
            return Reply(ReplyKind.COMPLETION, data, framed)
        if nibble == 0x60:
            return Reply(ReplyKind.ERROR, data, framed)
    return Reply(ReplyKind.OTHER, data, framed)


class DatagramTransport(Protocol):
    def sendto(self, data: bytes, addr: tuple[str, int] | None = None) -> None: ...
    def close(self) -> None: ...


class _Inbox(asyncio.DatagramProtocol):
    def __init__(self) -> None:
        self.queue: asyncio.Queue[bytes] = asyncio.Queue()

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self.queue.put_nowait(data)


class ViscaIP:
    """One camera. Use ``await ViscaIP.open(ip)``; the constructor takes a transport so tests need no network."""

    def __init__(
        self,
        transport: DatagramTransport,
        inbox: asyncio.Queue[bytes],
        timeout_s: float = 1.0,
        framing: Framing = Framing.RAW,
    ) -> None:
        self._transport = transport
        self._inbox = inbox
        self.timeout_s = timeout_s
        self.framing = framing
        self.seq = 0
        self.mismatched = 0
        """Replies dropped because they belong to an earlier message."""

    @classmethod
    async def open(
        cls, ip: str, port: int | None = None, timeout_s: float = 1.0, framing: Framing = Framing.RAW
    ) -> "ViscaIP":
        """With no `port`, the framing's own default port is used."""
        port = framing.default_port if port is None else port
        loop = asyncio.get_running_loop()
        transport, inbox = await loop.create_datagram_endpoint(_Inbox, remote_addr=(ip, port))
        cam = cls(transport, inbox.queue, timeout_s, framing)
        await cam.reset_sequence()
        return cam

    def close(self) -> None:
        self._transport.close()

    async def receive(self, timeout_s: float | None = None, seq: int | None = None) -> bytes | None:
        """The next reply, or None on timeout. With `seq`, replies carrying another sequence number (or too short
        to carry one) are dropped and counted in `mismatched`, and the wait continues until the same deadline."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + (timeout_s if timeout_s is not None else self.timeout_s)
        while True:
            try:
                data = await asyncio.wait_for(self._inbox.get(), max(deadline - loop.time(), 0))
            except TimeoutError:
                return None
            if seq is None or (len(data) >= HEADER.size and HEADER.unpack_from(data)[2] == seq):
                return data
            self.mismatched += 1

    async def _send(self, payload_type: int, payload: bytes) -> Reply:
        if self.framing is Framing.RAW:
            return await self._send_raw(payload_type, payload)
        self.seq = (self.seq + 1) & 0xFFFFFFFF
        self._transport.sendto(build_packet(payload_type, payload, self.seq))
        return parse_reply(await self.receive(seq=self.seq))

    async def _send_raw(self, payload_type: int, payload: bytes) -> Reply:
        """Send with no header, and skip what an earlier message left behind: replies already waiting, and
        completions that arrive before this message's own reply. A command is answered with an ACK first, as the bench
        saw for save, recall and moveto, so a command that got only a completion is reported as a timeout. An inquiry
        is answered with a completion on socket 0, and a completion on another socket belongs to a command."""
        while not self._inbox.empty():
            self._inbox.get_nowait()
            self.mismatched += 1
        self._transport.sendto(payload)
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.timeout_s
        while True:
            reply = parse_reply(await self.receive(max(deadline - loop.time(), 0)), framed=False)
            late = reply.kind is ReplyKind.COMPLETION and (payload_type == CMD or reply.body[1] & 0x0F != 0)
            if not late:
                return reply
            self.mismatched += 1

    async def completion(self, timeout_s: float | None = None) -> Reply:
        """Wait for one more reply to the last command. After an ACK, this is where a completion would arrive."""
        if self.framing is Framing.RAW:
            return parse_reply(await self.receive(timeout_s), framed=False)
        return parse_reply(await self.receive(timeout_s, seq=self.seq))

    async def reset_sequence(self) -> None:
        """Ask the camera to reset its sequence counter. A missing reply is not an error here. Raw framing has
        no sequence numbers, so there is nothing to reset."""
        if self.framing is Framing.RAW:
            return
        self.seq = 0
        self._transport.sendto(build_packet(CONTROL, RESET_SEQUENCE, 0))
        await self.receive()

    async def recall(self, preset: int) -> Reply:
        return await self._send(CMD, recall_message(preset))

    async def save(self, preset: int) -> Reply:
        return await self._send(CMD, save_message(preset))

    async def home(self) -> Reply:
        return await self._send(CMD, HOME_MESSAGE)

    async def inquiry_version(self) -> Reply:
        return await self._send(INQUIRY, VERSION_INQUIRY)

    async def move_to(self, pan: int, tilt: int) -> Reply:
        return await self._send(CMD, pan_tilt_message(pan, tilt))

    async def inquiry_pan_tilt(self) -> Reply:
        return await self._send(INQUIRY, PAN_TILT_INQUIRY)


class TcpWriter(Protocol):
    def write(self, data: bytes) -> None: ...
    async def drain(self) -> None: ...
    def close(self) -> None: ...


TcpOpener = Callable[[str, int], Awaitable[tuple[asyncio.StreamReader, TcpWriter]]]


async def probe_tcp(ip: str, port: int, timeout_s: float = 1.0, opener: TcpOpener = asyncio.open_connection) -> str:
    """Send the bare version inquiry over TCP and say what came back. One question, one answer, no retries."""
    try:
        reader, writer = await asyncio.wait_for(opener(ip, port), timeout_s)
    except TimeoutError:
        return "no connection (timeout)"
    except OSError:
        return "connection refused or unreachable"
    try:
        writer.write(VERSION_INQUIRY)
        await writer.drain()
        try:
            data = await asyncio.wait_for(reader.read(64), timeout_s)
        except TimeoutError:
            return f"connected, sent {VERSION_INQUIRY.hex()}, no reply (timeout)"
        if not data:
            return f"connected, sent {VERSION_INQUIRY.hex()}, the camera closed the connection"
        return f"connected, sent {VERSION_INQUIRY.hex()}, {parse_reply(data, framed=False)}"
    finally:
        writer.close()
