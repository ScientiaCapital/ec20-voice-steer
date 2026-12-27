"""Regions that map to an EC20 preset: a box or polygon in the room, or a sector of angle around an array.

Each shape answers one question, `contains(event, margin)`. A positive margin grows the shape, which is how the
decision engine keeps a talker in the region they are already in (hysteresis).
"""

import math
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

from ec20_voice_steer.events import PositionEvent
from ec20_voice_steer.visca import MAX_PRESET

Span = tuple[float, float]
Point = tuple[float, float]


def _within(value: float, span: Span, margin: float) -> bool:
    return span[0] - margin <= value <= span[1] + margin


def _ordered(span: Span | None, name: str) -> None:
    if span is not None and span[0] > span[1]:
        raise ValueError(f"{name} must be [low, high]")


class Box(BaseModel):
    """An axis-aligned box in room meters. Leave `z` out to accept any height."""

    kind: Literal["box"] = "box"
    x: Span
    y: Span
    z: Span | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        _ordered(self.x, "x")
        _ordered(self.y, "y")
        _ordered(self.z, "z")
        return self

    def contains(self, ev: PositionEvent, margin: float = 0.0) -> bool:
        if ev.x is None or ev.y is None:
            return False
        if not (_within(ev.x, self.x, margin) and _within(ev.y, self.y, margin)):
            return False
        if self.z is None:
            return True
        return ev.z is not None and _within(ev.z, self.z, margin)


def _segment_distance(p: Point, a: Point, b: Point) -> float:
    ax, ay, bx, by = a[0], a[1], b[0], b[1]
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / length2))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy))


class Polygon(BaseModel):
    """A polygon on the floor plan in room meters. Height is ignored."""

    kind: Literal["polygon"] = "polygon"
    points: list[Point] = Field(min_length=3)

    def _edges(self) -> list[tuple[Point, Point]]:
        return list(zip(self.points, self.points[1:] + self.points[:1], strict=True))

    def contains(self, ev: PositionEvent, margin: float = 0.0) -> bool:
        if ev.x is None or ev.y is None:
            return False
        p = (ev.x, ev.y)
        inside = False
        for a, b in self._edges():
            if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
                inside = not inside
        if inside:
            return True
        return margin > 0 and any(_segment_distance(p, a, b) <= margin for a, b in self._edges())


class Sector(BaseModel):
    """A sector of angle in degrees. Azimuth runs from the first value up to the second and may pass through 0."""

    kind: Literal["sector"] = "sector"
    azimuth: Span
    elevation: Span | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.azimuth[0] == self.azimuth[1]:
            raise ValueError("azimuth needs two different angles; use [0, 360] for the full circle")
        _ordered(self.elevation, "elevation")
        return self

    def contains(self, ev: PositionEvent, margin: float = 0.0) -> bool:
        if ev.azimuth_deg is None:
            return False
        start, end = self.azimuth
        width = (end - start) % 360 or 360.0
        if width + 2 * margin < 360 and (ev.azimuth_deg - (start - margin)) % 360 > width + 2 * margin:
            return False
        if self.elevation is None:
            return True
        return ev.elevation_deg is not None and _within(ev.elevation_deg, self.elevation, margin)


class Region(BaseModel):
    name: str = Field(min_length=1)
    preset: int = Field(ge=0, le=MAX_PRESET)
    shape: Annotated[Box | Polygon | Sector, Field(discriminator="kind")]
    dwell_ms: int | None = Field(default=None, ge=0)
    """How long a talker must stay here before the shot changes. Leave out to use the engine's `dwell_ms`."""
    priority: int = 0
    """When talkers in different regions talk at once, the region with the highest priority keeps the shot.
    With equal priorities the engine goes home."""

    def contains(self, ev: PositionEvent, margin_m: float = 0.0, margin_deg: float = 0.0) -> bool:
        return self.shape.contains(ev, margin_deg if isinstance(self.shape, Sector) else margin_m)
