"""Talker positions from a Nureva HDL310 or HDL410, from its local sound location stream.

Nureva documents a local REST API with Server-Sent Events: ``GET https://{ip}/api/v1/data?events=soundLocation``,
with an ``Authorization: Nureva <authParameters>`` header. Each event carries ``coordinates`` (x and y in
millimeters from the center back of the primary bar) and ``powerLevel`` in dB.

This module decodes the stream and turns events into positions. It can't sign in: the login call that produces
``authParameters`` hasn't been read from Nureva's reference yet, and nothing about it is guessed here. Until it
is, `build` refuses, and the decoding is exercised by the mock. See ``docs/protocol-notes/nureva.md``.
"""

import json
import time
from collections.abc import AsyncIterator, Callable

from ec20_voice_steer.config import RoomFrame, SourceConfig
from ec20_voice_steer.events import PositionEvent, Units
from ec20_voice_steer.settings import Settings
from ec20_voice_steer.sources import Health, SourceError

Lines = Callable[[], AsyncIterator[str]]
"""Opens the event stream and yields its text lines. The real one needs the sign-in, so it doesn't exist yet."""


async def sse_data(lines: AsyncIterator[str]) -> AsyncIterator[str]:
    """The data of each Server-Sent Event: ``data:`` lines joined, delivered at the blank line that ends it."""
    data: list[str] = []
    async for line in lines:
        line = line.rstrip("\r\n")
        if line.startswith("data:"):
            data.append(line[5:].removeprefix(" "))
        elif line == "" and data:
            yield "\n".join(data)
            data = []


def _sound_location(payload: object) -> dict[str, object] | None:
    """The object that carries ``coordinates`` and ``powerLevel``: the payload itself, or one level inside it.
    Nureva's field names are documented. Whether they are wrapped in an outer object is not, so both are read."""
    if not isinstance(payload, dict):
        return None
    if "coordinates" in payload and "powerLevel" in payload:
        return payload
    for value in payload.values():
        if isinstance(value, dict) and "coordinates" in value and "powerLevel" in value:
            return value
    return None


def parse_sound_location(
    text: str, frame: RoomFrame, now: float, wall: float, source: str = "nureva"
) -> PositionEvent | None:
    """One position from one event's data, or None when it isn't a sound location with usable coordinates.

    Nureva says to ignore the location when ``powerLevel`` is 0, so that event is marked inactive. ``azimuth``
    is not read, because Nureva says not to use it. ``flags`` are for debugging and may change, so a missing or
    odd ``voiceDetected`` just leaves `voice` unknown.
    """
    try:
        found = _sound_location(json.loads(text))
    except json.JSONDecodeError:
        return None
    if found is None:
        return None
    coordinates, level = found["coordinates"], found["powerLevel"]
    if not isinstance(coordinates, dict) or isinstance(level, bool) or not isinstance(level, int | float):
        return None
    x, y = coordinates.get("x"), coordinates.get("y")
    if isinstance(x, bool) or isinstance(y, bool) or not isinstance(x, int | float) or not isinstance(y, int | float):
        return None
    flags = found.get("flags")
    voice = flags.get("voiceDetected") if isinstance(flags, dict) else None
    room_x, room_y, _ = frame.to_room(x / 1000, y / 1000)
    return PositionEvent(
        source,
        now,
        wall,
        x=room_x,
        y=room_y,
        units=Units.MM,
        level_db=float(level),
        voice=voice if isinstance(voice, bool) else None,
        active=level != 0,
        raw=text,
    )


class NurevaSource:
    name = "nureva"

    def __init__(
        self,
        lines: Lines,
        frame: RoomFrame | None = None,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
    ) -> None:
        self.lines, self.frame, self.clock, self.wall = lines, frame or RoomFrame(), clock, wall
        self.health = Health.IDLE
        self.unparsed = 0
        """Events whose data wasn't a sound location with usable coordinates."""

    async def connect(self) -> None:
        """Nothing to do: the stream opens when `events` is first read."""

    async def close(self) -> None:
        self.health = Health.CLOSED

    async def events(self) -> AsyncIterator[PositionEvent]:
        async for data in sse_data(self.lines()):
            if self.health is not Health.CLOSED:
                self.health = Health.CONNECTED
            ev = parse_sound_location(data, self.frame, self.clock(), self.wall())
            if ev is None:
                self.unparsed += 1
            else:
                yield ev


def build(cfg: SourceConfig, settings: Settings) -> NurevaSource:
    raise SourceError(
        "the nureva source can't sign in yet: it is waiting on the login details from Nureva's API reference. "
        "Its decoding works against the mock (see docs/protocol-notes/nureva.md)"
    )
