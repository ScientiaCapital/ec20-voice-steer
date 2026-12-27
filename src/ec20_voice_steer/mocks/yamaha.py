"""A mock Yamaha RM-CG, for the handshake only.

It answers ``mtrstart`` and ``mtrstop`` for the beam direction meter with ``OK`` and takes a bare line feed as a
heartbeat. It sends no NOTIFY lines, because the spec doesn't show what one looks like, so it plays no scenario.
"""

import asyncio

from ec20_voice_steer.scenarios import Step
from ec20_voice_steer.sources.shure import Writer
from ec20_voice_steer.sources.yamaha import METER


class YamahaMock:
    def __init__(self, steps: list[Step] | None = None) -> None:
        self.received: list[str] = []
        self.heartbeats = 0

    async def handle(self, reader: asyncio.StreamReader, writer: Writer) -> None:
        try:
            while data := await reader.readline():
                line = data.decode("ascii", errors="replace").strip()
                if not line:
                    self.heartbeats += 1
                    continue
                self.received.append(line)
                parts = line.split()
                if parts[:2] == ["mtrstart", METER] and len(parts) == 3 and parts[2].isdigit():
                    writer.write(f"OK mtrstart {METER}\n".encode("ascii"))
                elif parts == ["mtrstop", METER]:
                    writer.write(f"OK mtrstop {METER}\n".encode("ascii"))
                await writer.drain()
        finally:
            writer.close()
