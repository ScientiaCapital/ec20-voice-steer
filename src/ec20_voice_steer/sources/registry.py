"""Pick a position source by the `source.type` in the config file."""

from collections.abc import Callable

from ec20_voice_steer.config import SourceConfig
from ec20_voice_steer.settings import Settings
from ec20_voice_steer.sources import PositionSource, SourceError, nureva, replay, scenario, sennheiser, shure, yamaha

Builder = Callable[[SourceConfig, Settings], PositionSource]

SOURCES: dict[str, Builder] = {
    "nureva": nureva.build,
    "replay": replay.build,
    "scenario": scenario.build,
    "sennheiser": sennheiser.build,
    "shure": shure.build,
    "yamaha": yamaha.build,
}


def register(name: str, builder: Builder) -> None:
    """Add a source type. A second registration under the same name is refused, not silently replaced."""
    if name in SOURCES:
        raise SourceError(f"source type {name} is already registered")
    SOURCES[name] = builder


def make_source(cfg: SourceConfig, settings: Settings) -> PositionSource:
    builder = SOURCES.get(cfg.type)
    if builder is None:
        raise SourceError(f"source.type must be one of: {', '.join(sorted(SOURCES))}")
    return builder(cfg, settings)
