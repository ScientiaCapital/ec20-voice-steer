"""A source that plays a capture file back, with the gaps between events as they were recorded.

Events captured from a Shure array are read again from the array's own text, through the same parser as the live
source and with the `frame` in today's config file. So a capture made on site can be replayed after the frame
has been corrected. Events from other sources are played back as they were recorded.
"""

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import replace
from pathlib import Path

from ec20_voice_steer.capture import read_capture
from ec20_voice_steer.config import RoomFrame, SourceConfig
from ec20_voice_steer.events import PositionEvent
from ec20_voice_steer.listener import say
from ec20_voice_steer.settings import Settings
from ec20_voice_steer.sources import Health, SourceError
from ec20_voice_steer.sources.shure import ShureParseError, ShureSource, parse_talker_positions


class ReplaySource:
    name = "replay"

    def __init__(
        self,
        path: Path,
        frame: RoomFrame | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        wall: Callable[[], float] = time.time,
        echo: Callable[[str], None] = say,
    ) -> None:
        self.path, self.clock, self.sleep, self.wall, self.echo = path, clock, sleep, wall, echo
        self.health = Health.IDLE
        self._shure = ShureSource("replay", frame=frame)
        """Never connected. It is here for its parser and its frame."""

    async def connect(self) -> None:
        self.health = Health.CONNECTED

    async def close(self) -> None:
        self.health = Health.CLOSED

    def _again(self, ev: PositionEvent, now: float, wall: float) -> list[PositionEvent]:
        """A Shure report read again from its text. Other events, and text that no longer parses, as recorded."""
        if ev.source == ShureSource.name:
            try:
                positions = parse_talker_positions(ev.raw)
            except ShureParseError:
                positions = None
            if positions:
                return [self._shure._event(p, ev.raw, now, wall) for p in positions]
        return [replace(ev, monotonic=now, wall=wall)]

    async def events(self) -> AsyncIterator[PositionEvent]:
        records, end = await asyncio.to_thread(read_capture, self.path)
        started = self.clock()
        now, wall = started, self.wall()
        last: tuple[float, str] | None = None
        for t, ev in records:
            wait = t - (self.clock() - started)
            if wait > 0:
                await self.sleep(wait)
            if last is None or last[0] != t:
                now, wall = self.clock(), self.wall()
            if ev.source == ShureSource.name and last == (t, ev.raw):
                continue
            last = (t, ev.raw)
            for out in self._again(ev, now, wall):
                yield out
        if end is None:
            self.echo("replay: this capture has no end mark, so quiet time after its last event is unknown")
        elif end - (self.clock() - started) > 0:
            await self.sleep(end - (self.clock() - started))


def build(cfg: SourceConfig, settings: Settings) -> ReplaySource:
    if cfg.capture is None:
        raise SourceError("source.capture must name a capture file for the replay source")
    return ReplaySource(cfg.capture, cfg.frame)
