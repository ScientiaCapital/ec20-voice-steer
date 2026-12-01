"""The one event shape every position source produces, whatever the array sends on the wire.

A source that reports coordinates fills `x`, `y` and `z` in meters in the room frame. A source that reports only
angles fills `azimuth_deg` and `elevation_deg` and leaves the coordinates empty.
"""

from dataclasses import dataclass
from enum import StrEnum


class Units(StrEnum):
    """The units the array reported in, before any conversion. `raw` is in these units."""

    M = "m"
    CM = "cm"
    MM = "mm"
    DEG = "deg"


@dataclass(frozen=True)
class PositionEvent:
    source: str
    monotonic: float
    """Seconds on the monotonic clock when the event was read. The decision engine keeps time with this."""
    wall: float
    """Seconds since the epoch when the event was read. For logs only."""
    talker_id: str | int | None = None
    x: float | None = None
    y: float | None = None
    z: float | None = None
    azimuth_deg: float | None = None
    elevation_deg: float | None = None
    units: Units = Units.M
    level_db: float | None = None
    voice: bool | None = None
    """True or False when the array says whether this is speech, None when it doesn't say."""
    active: bool = True
    raw: str = ""
