"""Turn "someone standing here and talking" into a region in the config file.

`collect` takes samples from a source, `summarize` finds their center and spread, `region_from` sizes a box (or,
for an array that reports only angles, a sector) around them, and `write_region` adds or replaces that region in
the YAML file after saving a backup copy.
"""

import math
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError

from ec20_voice_steer.config import BridgeConfig, ConfigError
from ec20_voice_steer.events import PositionEvent
from ec20_voice_steer.regions import Box, Region, Sector
from ec20_voice_steer.sources import PositionSource


class CalibrateError(Exception):
    """Calibration can't produce a region. The message says what was missing."""


@dataclass(frozen=True)
class Summary:
    count: int
    angular: bool
    """True when the samples carry only angles, so the region is a sector and the numbers are degrees."""
    center: tuple[float, float]
    """x and y in room meters, or azimuth and elevation in degrees."""
    spread: tuple[float, float]
    """The standard deviation on each axis, in the same units as `center`."""
    has_second_axis: bool = True
    """False for angle samples with no elevation."""


async def collect(
    source: PositionSource, count: int, accepts: Callable[[PositionEvent], bool] = lambda ev: ev.active
) -> list[PositionEvent]:
    """Read events until `count` have passed `accepts`. The caller sets the time limit."""
    samples: list[PositionEvent] = []
    await source.connect()
    stream = source.events()
    try:
        async for ev in stream:
            if accepts(ev):
                samples.append(ev)
                if len(samples) >= count:
                    break
    finally:
        aclose = getattr(stream, "aclose", None)
        if aclose is not None:
            await aclose()
        await source.close()
    return samples


def _deviation(values: list[float], mean: float) -> float:
    return math.sqrt(sum((v - mean) ** 2 for v in values) / len(values))


def _circular(degrees: list[float]) -> tuple[float, float]:
    """The mean direction of some angles and their spread around it, so that 350 and 10 average to 0."""
    sin = sum(math.sin(math.radians(d)) for d in degrees)
    cos = sum(math.cos(math.radians(d)) for d in degrees)
    mean = math.degrees(math.atan2(sin, cos)) % 360
    offsets = [(d - mean + 180) % 360 - 180 for d in degrees]
    return mean, _deviation(offsets, 0.0)


def summarize(samples: list[PositionEvent]) -> Summary:
    if not samples:
        raise CalibrateError("no samples: nobody was heard. Check that the array is reporting and someone is talking")
    points = [(ev.x, ev.y) for ev in samples if ev.x is not None and ev.y is not None]
    if len(points) == len(samples):
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
        return Summary(len(samples), False, (cx, cy), (_deviation(xs, cx), _deviation(ys, cy)))
    azimuths = [ev.azimuth_deg for ev in samples if ev.azimuth_deg is not None]
    if len(azimuths) != len(samples):
        raise CalibrateError("the samples mix positions and angles, or carry neither")
    azimuth, azimuth_spread = _circular(azimuths)
    elevations = [ev.elevation_deg for ev in samples if ev.elevation_deg is not None]
    if len(elevations) != len(samples):
        return Summary(len(samples), True, (azimuth, 0.0), (azimuth_spread, 0.0), has_second_axis=False)
    elevation = sum(elevations) / len(elevations)
    return Summary(len(samples), True, (azimuth, elevation), (azimuth_spread, _deviation(elevations, elevation)))


def region_from(
    summary: Summary, name: str, preset: int, min_half_m: float = 0.5, min_half_deg: float = 10.0
) -> Region:
    """A region centered on the samples. Each side is two standard deviations out, and never closer than the
    minimum, so a talker who stood very still still gets a usable region."""
    floor = min_half_deg if summary.angular else min_half_m
    half_a, half_b = (max(2 * s, floor) for s in summary.spread)
    a, b = summary.center
    if not summary.angular:
        box = Box(x=(round(a - half_a, 2), round(a + half_a, 2)), y=(round(b - half_b, 2), round(b + half_b, 2)))
        return Region(name=name, preset=preset, shape=box)
    azimuth = (round((a - half_a) % 360, 1), round((a + half_a) % 360, 1))
    elevation = (round(b - half_b, 1), round(b + half_b, 1)) if summary.has_second_axis else None
    return Region(name=name, preset=preset, shape=Sector(azimuth=azimuth, elevation=elevation))


def updated_config(text: str, region: Region) -> str:
    """The config text with `region` added, or replacing the region of the same name. Comments are not kept."""
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ConfigError("the config file must be a YAML mapping")
    entry = region.model_dump(mode="json", exclude_none=True)
    regions = [r for r in data.get("regions") or [] if isinstance(r, dict)]
    names = [r.get("name") for r in regions]
    if region.name in names:
        regions[names.index(region.name)] = entry
    else:
        regions.append(entry)
    data["regions"] = regions
    try:
        BridgeConfig.model_validate(data)
    except ValidationError:
        raise ConfigError("the config file would not load with this region added; nothing was written") from None
    return yaml.safe_dump(data, sort_keys=False)


def write_region(path: Path, region: Region) -> Path:
    """Save a backup copy beside the config file, then write the file with the region in it."""
    text = updated_config(path.read_text(), region)
    backup = path.with_name(path.name + ".bak")
    shutil.copyfile(path, backup)
    path.write_text(text)
    return backup
