"""The bridge config file: which source to read, the decision thresholds, and the regions.

This file holds no addresses and no credentials. Those stay in `.env`, read through `Settings`, so a config file
can be shared or committed as an example without naming a device.
"""

import math
from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from ec20_voice_steer.engine import EngineConfig
from ec20_voice_steer.regions import Region


class RoomFrame(BaseModel):
    """Where an array sits in the room, so its own coordinates can be turned into room meters.

    The array reports x and y from its own center and z as the distance down from itself. Flips are applied
    first, then the rotation, then the offset.
    """

    model_config = ConfigDict(extra="forbid")

    offset_x_m: float = 0.0
    offset_y_m: float = 0.0
    """Where the array's center is on the room's floor plan."""
    rotation_deg: float = 0.0
    """How far the array's x axis is turned from the room's x axis, counterclockwise seen from above."""
    flip_x: bool = False
    flip_y: bool = False
    height_m: float | None = Field(default=None, gt=0)
    """The array's height above the floor. Without it, events carry no height."""

    def to_room(self, x: float, y: float, z_down: float | None = None) -> tuple[float, float, float | None]:
        x, y = (-x if self.flip_x else x), (-y if self.flip_y else y)
        cos, sin = math.cos(math.radians(self.rotation_deg)), math.sin(math.radians(self.rotation_deg))
        z = None if self.height_m is None or z_down is None else self.height_m - z_down
        return x * cos - y * sin + self.offset_x_m, x * sin + y * cos + self.offset_y_m, z

    def from_room(self, x: float, y: float, z: float | None = None) -> tuple[float, float, float | None]:
        """The reverse of `to_room`. The mock arrays use it to say where a scripted talker is."""
        x, y = x - self.offset_x_m, y - self.offset_y_m
        cos, sin = math.cos(math.radians(self.rotation_deg)), math.sin(math.radians(self.rotation_deg))
        x, y = x * cos + y * sin, -x * sin + y * cos
        z_down = None if self.height_m is None or z is None else self.height_m - z
        return (-x if self.flip_x else x), (-y if self.flip_y else y), z_down


class SourceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str
    scenario: str | None = None
    """Which scripted scenario to play. Only the `scenario` source reads this."""
    capture: Path | None = None
    """Which capture file to play. Only the `replay` source reads this."""
    rate_ms: int = Field(default=200, ge=100, le=99999)
    """How often the array should report positions, for arrays that let the reader choose."""
    force_rate: bool = False
    """Set `rate_ms` even when the array is already reporting at a rate of its own. Off by default, so a rate
    that a site's control system depends on is left alone."""
    restore_rate: bool = True
    """Put the array's own report rate back when disconnecting, for arrays whose rate setting persists."""
    frame: RoomFrame = Field(default_factory=RoomFrame)


class CameraConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    switch_tracking: bool = False
    """Turn the camera's own tracking off for each recall and on again after it, over REST. Needs the REST login."""


class BridgeConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: SourceConfig
    camera: CameraConfig = Field(default_factory=CameraConfig)
    engine: EngineConfig = Field(default_factory=EngineConfig)
    regions: list[Region] = Field(default_factory=list)
    """May be empty, so `watch` and `calibrate` work in a room that has no regions yet. `run` needs at least one."""

    @model_validator(mode="after")
    def _unique_names(self) -> Self:
        names = [r.name for r in self.regions]
        if len(names) != len(set(names)):
            raise ValueError("region names must be unique")
        return self


class ConfigError(Exception):
    """The config file can't be read or is invalid. Names the fields, never their values."""


def load_config(path: Path) -> BridgeConfig:
    try:
        data = yaml.safe_load(path.read_text())
    except OSError:
        raise ConfigError(f"can't read the config file {path}") from None
    except yaml.YAMLError:
        raise ConfigError(f"{path} is not valid YAML") from None
    try:
        return BridgeConfig.model_validate(data)
    except ValidationError as exc:
        lines = [
            f"  {'.'.join(str(part) for part in error['loc']) or 'file'}: {error['msg']}"
            for error in exc.errors(include_input=False, include_url=False)
        ]
        raise ConfigError(f"{path} is invalid:\n" + "\n".join(lines)) from None
