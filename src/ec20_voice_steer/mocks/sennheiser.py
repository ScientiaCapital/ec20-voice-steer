"""A mock Sennheiser TeamConnect Ceiling 2: it takes the beam subscription over UDP and plays a scenario.

It sends the two documented notifications, azimuth then elevation, for whoever is talking. The array has one
beam, so with two talkers the mock alternates between them, and in a quiet room it sends nothing. Both are
assumptions. So are the angles: azimuth here is measured counterclockwise from the array's x axis, and elevation
is the angle below horizontal from the array to the talker. A real array's zero and sense are bench questions.
"""

import asyncio
import json
import math
from collections.abc import Awaitable, Callable

from ec20_voice_steer.config import RoomFrame
from ec20_voice_steer.scenarios import Step, Talker
from ec20_voice_steer.sources.sennheiser import SUBSCRIBE
from ec20_voice_steer.visca import DatagramTransport

EXAMPLE_FRAME = RoomFrame(offset_y_m=3.0, height_m=3.0)
"""The array in the example room: on the ceiling, 3 meters up, 3 meters back from the front wall."""


def angles(t: Talker, frame: RoomFrame) -> tuple[int, int]:
    x, y, z_down = frame.from_room(t.x, t.y, t.z)
    azimuth = round(math.degrees(math.atan2(y, x))) % 360
    elevation = round(math.degrees(math.atan2(z_down or 0.0, math.hypot(x, y))))
    return azimuth, elevation


def notifications(step: Step, frame: RoomFrame, turn: int) -> list[bytes]:
    if not step.talkers:
        return []
    azimuth, elevation = angles(step.talkers[turn % len(step.talkers)], frame)
    return [
        json.dumps({"m": {"beam": {"azimuth": azimuth}}}, separators=(",", ":")).encode("ascii"),
        json.dumps({"m": {"beam": {"elevation": elevation}}}, separators=(",", ":")).encode("ascii"),
    ]


class SennheiserMock(asyncio.DatagramProtocol):
    def __init__(
        self,
        steps: list[Step],
        frame: RoomFrame = EXAMPLE_FRAME,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.steps, self.frame, self.sleep = steps, frame, sleep
        self.transport: DatagramTransport | None = None
        self.subscriptions = 0
        self.player: asyncio.Task[None] | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: tuple[str, int] | None) -> None:
        """The scenario starts at the first subscription and plays once. Later subscriptions are renewals."""
        if data != SUBSCRIBE:
            return
        self.subscriptions += 1
        if self.player is None:
            self.player = asyncio.create_task(self._play(addr))

    async def _play(self, addr: tuple[str, int] | None) -> None:
        at = 0.0
        for turn, step in enumerate(self.steps):
            if step.t_s > at:
                await self.sleep(step.t_s - at)
                at = step.t_s
            for datagram in notifications(step, self.frame, turn):
                if self.transport is not None:
                    self.transport.sendto(datagram, addr)
