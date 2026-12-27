"""A source that plays a scripted scenario. It opens no connection, so it works with nothing on the bench."""

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable

from ec20_voice_steer.config import SourceConfig
from ec20_voice_steer.events import PositionEvent, Units
from ec20_voice_steer.scenarios import SCENARIOS, Step
from ec20_voice_steer.settings import Settings
from ec20_voice_steer.sources import Health, SourceError


class ScenarioSource:
    name = "scenario"

    def __init__(
        self,
        steps: list[Step],
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        wall: Callable[[], float] = time.time,
    ) -> None:
        self.steps, self.clock, self.sleep, self.wall = steps, clock, sleep, wall
        self.health = Health.IDLE

    async def connect(self) -> None:
        self.health = Health.CONNECTED

    async def close(self) -> None:
        self.health = Health.CLOSED

    async def events(self) -> AsyncIterator[PositionEvent]:
        started = self.clock()
        for step in self.steps:
            wait = step.t_s - (self.clock() - started)
            if wait > 0:
                await self.sleep(wait)
            now, wall = self.clock(), self.wall()
            for t in step.talkers:
                raw = f"{t.talker_id} {t.x:.2f} {t.y:.2f} {t.z:.2f}"
                yield PositionEvent(
                    self.name, now, wall, talker_id=t.talker_id, x=t.x, y=t.y, z=t.z, units=Units.M, raw=raw
                )


def build(cfg: SourceConfig, settings: Settings) -> ScenarioSource:
    if cfg.scenario not in SCENARIOS:
        raise SourceError(f"source.scenario must be one of: {', '.join(SCENARIOS)}")
    return ScenarioSource(SCENARIOS[cfg.scenario]())
