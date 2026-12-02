"""A mock Shure MXA array. It answers the talker position rate command and then plays a scenario.

It says only what Shure's command strings document: the ``REP`` with a five digit rate, and
``SAMPLE TALKER_POSITIONS`` frames while a scripted talker is talking. It is not a model of a real array's
timing or accuracy.
"""

import asyncio
from collections.abc import Awaitable, Callable

from ec20_voice_steer.config import RoomFrame
from ec20_voice_steer.scenarios import Step
from ec20_voice_steer.sources.shure import Writer, split_frames, words

EXAMPLE_FRAME = RoomFrame(offset_y_m=3.0, height_m=3.0)
"""The array in the example room: on the ceiling, 3 meters up, 3 meters back from the front wall."""


def sample_frame(step: Step, frame: RoomFrame) -> str | None:
    """One report for everyone talking at this step, or None when the room is quiet (the array sends nothing)."""
    sets = []
    for t in step.talkers:
        x, y, z_down = frame.from_room(t.x, t.y, t.z)
        sets.append(f"{t.talker_id} 0 {round(x * 100)} {round(y * 100)} {round((z_down or 0) * 100)} 0")
    return f"< SAMPLE TALKER_POSITIONS {' '.join(sets)} >" if sets else None


class ShureMock:
    def __init__(
        self,
        steps: list[Step],
        frame: RoomFrame = EXAMPLE_FRAME,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        answer_first_command_with_error: bool = False,
    ) -> None:
        self.steps, self.frame, self.sleep = steps, frame, sleep
        self.error_first = answer_first_command_with_error
        """Shure notes that the first command from some clients may return an error. This plays that."""
        self.rate_ms = 0
        self.received: list[str] = []

    async def _play(self, writer: Writer) -> None:
        at = 0.0
        for step in self.steps:
            if step.t_s > at:
                await self.sleep(step.t_s - at)
                at = step.t_s
            frame = sample_frame(step, self.frame)
            if frame is not None:
                writer.write(frame.encode("ascii"))
                await writer.drain()

    async def handle(self, reader: asyncio.StreamReader, writer: Writer) -> None:
        """Serve one connection. The scenario plays once. It starts at once if reporting is already on, and
        otherwise when the client turns it on."""
        buffer = ""
        player = asyncio.create_task(self._play(writer)) if self.rate_ms else None
        try:
            while data := await reader.read(4096):
                frames, buffer = split_frames(buffer + data.decode("ascii", errors="replace"))
                for frame in frames:
                    self.received.append(frame)
                    parts = words(frame)
                    if self.error_first:
                        self.error_first = False
                        writer.write(b"< REP ERR >")
                    elif parts[:2] == ["SET", "TALKER_POSITION_RATE"] and len(parts) == 3 and parts[2].isdigit():
                        rate = int(parts[2])
                        if rate == 0 or 100 <= rate <= 99999:
                            self.rate_ms = rate
                        writer.write(f"< REP TALKER_POSITION_RATE {self.rate_ms:05d} >".encode("ascii"))
                        if self.rate_ms and player is None:
                            player = asyncio.create_task(self._play(writer))
                    elif parts == ["GET", "TALKER_POSITION_RATE"]:
                        writer.write(f"< REP TALKER_POSITION_RATE {self.rate_ms:05d} >".encode("ascii"))
                    else:
                        writer.write(b"< REP ERR >")
                    await writer.drain()
        finally:
            if player is not None:
                player.cancel()
            writer.close()
