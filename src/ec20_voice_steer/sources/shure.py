"""Talker positions from a Shure MXA ceiling array, over its command strings.

The array listens on TCP 2202 and speaks ASCII frames such as ``< SET TALKER_POSITION_RATE 200 >``. Once a rate
is set it sends ``< SAMPLE TALKER_POSITIONS ... >`` whenever someone is talking: sets of six integers, which
are the lobe, the coverage area, X, Y and Z in centimeters from the array's center (Z is the distance down), and
a reserved field. Read from Shure's MXA920 command strings, version 0.5. Not yet checked against the MXA925
document or against an array: see ``docs/protocol-notes/shure.md``.
"""

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol

from ec20_voice_steer.config import RoomFrame, SourceConfig
from ec20_voice_steer.events import PositionEvent, Units
from ec20_voice_steer.settings import SOURCE, Settings, check_target
from ec20_voice_steer.sources import Health, SourceError, reconnecting

PORT = 2202
FIELDS = 6
MAX_BUFFER = 65536


class Writer(Protocol):
    def write(self, data: bytes) -> None: ...

    async def drain(self) -> None: ...

    def close(self) -> None: ...


Opener = Callable[[str, int], Awaitable[tuple[asyncio.StreamReader, Writer]]]


class ShureParseError(ValueError):
    """A talker position frame that doesn't have the documented shape."""


@dataclass(frozen=True)
class TalkerPosition:
    lobe: int
    coverage_area: int
    """1 to 8 with automatic coverage on, 0 with it off."""
    x_cm: int
    y_cm: int
    z_cm: int


def split_frames(buffer: str) -> tuple[list[str], str]:
    """Cut complete ``< ... >`` frames out of the text received so far, and return what is left over."""
    frames: list[str] = []
    while True:
        start = buffer.find("<")
        if start < 0:
            return frames, ""
        end = buffer.find(">", start)
        if end < 0:
            return frames, buffer[start:]
        frames.append(buffer[start : end + 1])
        buffer = buffer[end + 1 :]


def words(frame: str) -> list[str]:
    return frame.strip("<>").split()


GET_RATE = "< GET TALKER_POSITION_RATE >"


def rate_command(rate_ms: int) -> str:
    return f"< SET TALKER_POSITION_RATE {rate_ms} >"


def parse_talker_positions(frame: str) -> list[TalkerPosition] | None:
    """The positions in a ``SAMPLE TALKER_POSITIONS`` frame, or None when the frame is something else."""
    parts = words(frame)
    if parts[:2] != ["SAMPLE", "TALKER_POSITIONS"]:
        return None
    values = parts[2:]
    if not values or len(values) % FIELDS:
        raise ShureParseError(f"talker positions come in sets of {FIELDS} values, got {len(values)}")
    try:
        numbers = [int(v) for v in values]
    except ValueError:
        raise ShureParseError("talker positions must be whole numbers") from None
    return [TalkerPosition(*numbers[i : i + 5]) for i in range(0, len(numbers), FIELDS)]


class ShureSource:
    name = "shure"

    def __init__(
        self,
        host: str,
        port: int = PORT,
        rate_ms: int = 200,
        frame: RoomFrame | None = None,
        opener: Opener = asyncio.open_connection,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        restore_rate: bool = True,
    ) -> None:
        self.host, self.port, self.rate_ms, self.restore_rate = host, port, rate_ms, restore_rate
        self.found_rate_ms: int | None = None
        """The rate the array had before this source first changed it. Written back when a connection ends."""
        self.frame = frame or RoomFrame()
        self.opener, self.clock, self.wall, self.sleep = opener, clock, wall, sleep
        self.health = Health.IDLE
        self.unparsed = 0
        """Talker position frames that didn't have the documented shape and were skipped."""

    async def connect(self) -> None:
        """Nothing to do yet: the connection opens when `events` is first read, and reopens after a drop."""

    async def close(self) -> None:
        self.health = Health.CLOSED

    def _set_health(self, health: Health) -> None:
        if self.health is not Health.CLOSED:
            self.health = health

    def events(self) -> AsyncIterator[PositionEvent]:
        return reconnecting(self._session, self._set_health, sleep=self.sleep)

    def _event(self, p: TalkerPosition, raw: str, now: float, wall: float) -> PositionEvent:
        x, y, z = self.frame.to_room(p.x_cm / 100, p.y_cm / 100, p.z_cm / 100)
        return PositionEvent(self.name, now, wall, talker_id=p.lobe, x=x, y=y, z=z, units=Units.CM, raw=raw)

    async def _session(self) -> AsyncIterator[PositionEvent]:
        """One connection. It asks for the array's current rate, sets ours, and reads reports. On the way out
        it writes the array's own rate back, so the array is left as it was found."""
        reader, writer = await self.opener(self.host, self.port)
        self._set_health(Health.CONNECTED)
        pending = [GET_RATE.encode("ascii"), rate_command(self.rate_ms).encode("ascii")]
        asked_for_ours = False
        try:
            writer.write(pending[0])
            await writer.drain()
            buffer, retried = "", False
            while True:
                data = await reader.read(4096)
                if not data:
                    raise EOFError
                frames, buffer = split_frames(buffer + data.decode("ascii", errors="replace"))
                buffer = buffer[-MAX_BUFFER:]
                now, wall = self.clock(), self.wall()
                for frame in frames:
                    parts = words(frame)
                    if parts[:2] == ["REP", "ERR"]:
                        if retried:
                            raise SourceError("the array answered the talker position rate command with an error")
                        retried = True
                        writer.write(pending[0])
                        await writer.drain()
                    elif parts[:2] == ["REP", "TALKER_POSITION_RATE"] and len(parts) == 3 and pending:
                        if not parts[2].isdigit():
                            raise SourceError("the array reported a talker position rate that is not a number")
                        if len(pending) == 2:
                            if self.found_rate_ms is None:
                                self.found_rate_ms = int(parts[2])
                            pending.pop(0)
                            asked_for_ours = True
                            writer.write(pending[0])
                            await writer.drain()
                        else:
                            if int(parts[2]) != self.rate_ms:
                                raise SourceError(
                                    "the array reported a talker position rate other than the one asked for"
                                )
                            pending.pop(0)
                    else:
                        try:
                            positions = parse_talker_positions(frame) or []
                        except ShureParseError:
                            self.unparsed += 1
                            continue
                        for p in positions:
                            yield self._event(p, frame, now, wall)
        finally:
            if self.restore_rate and asked_for_ours and self.found_rate_ms not in (None, self.rate_ms):
                # Written without waiting: this also runs while the task is being cancelled. Closing the
                # connection sends what is buffered first.
                writer.write(rate_command(self.found_rate_ms).encode("ascii"))
            writer.close()


def build(cfg: SourceConfig, settings: Settings) -> ShureSource:
    if not settings.source_host:
        raise SourceError("no array address: set EC20_STEER_SOURCE_HOST in .env")
    check_target(settings.source_host, what=SOURCE, sends="the array is")
    return ShureSource(
        settings.source_host, settings.source_port or PORT, cfg.rate_ms, cfg.frame, restore_rate=cfg.restore_rate
    )
