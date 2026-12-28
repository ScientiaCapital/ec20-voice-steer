import asyncio
import os
from pathlib import Path

import pytest

from ec20_voice_steer.visca import Framing, ViscaIP

FAKE_IP = "192.0.2.10"  # TEST-NET-1, never a real camera


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """No test reads the developer's real environment or a real .env file."""
    for name in list(os.environ):
        if name.startswith("EC20_STEER_"):
            monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)


class FakeTransport:
    """Records what would go on the wire. Optionally answers each send from a script."""

    def __init__(self, inbox: asyncio.Queue[bytes], replies: list[bytes | None] | None = None) -> None:
        self.sent: list[bytes] = []
        self.closed = False
        self._inbox = inbox
        self._replies = list(replies or [])

    def sendto(self, data: bytes, addr: tuple[str, int] | None = None) -> None:
        self.sent.append(data)
        if self._replies:
            reply = self._replies.pop(0)
            if reply is not None:
                self._inbox.put_nowait(reply)

    def close(self) -> None:
        self.closed = True


class PipeWriter:
    """The writing end of an in-memory connection. What is written here arrives at the other side's reader."""

    def __init__(self, peer: asyncio.StreamReader) -> None:
        self.sent = bytearray()
        self.closed = False
        self._peer = peer

    def write(self, data: bytes) -> None:
        self.sent += data
        if not self.closed:
            self._peer.feed_data(data)

    async def drain(self) -> None:
        await asyncio.sleep(0)

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self._peer.feed_eof()


Stream = tuple[asyncio.StreamReader, PipeWriter]


def memory_pipe() -> tuple[Stream, Stream]:
    """A connection with no socket: two ends, each a reader and a writer, joined in memory."""
    a, b = asyncio.StreamReader(), asyncio.StreamReader()
    return (a, PipeWriter(b)), (b, PipeWriter(a))


def fake_camera(
    replies: list[bytes | None] | None = None, timeout_s: float = 0.01, framing: Framing = Framing.HEADER
) -> tuple[ViscaIP, FakeTransport]:
    inbox: asyncio.Queue[bytes] = asyncio.Queue()
    transport = FakeTransport(inbox, replies)
    return ViscaIP(transport, inbox, timeout_s, framing), transport
