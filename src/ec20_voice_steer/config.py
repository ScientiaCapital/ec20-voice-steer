"""The bridge config file: which source to read, the decision thresholds, and the regions.

This file holds no addresses and no credentials. Those stay in `.env`, read through `Settings`, so a config file
can be shared or committed as an example without naming a device.
"""

from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from ec20_voice_steer.engine import EngineConfig
from ec20_voice_steer.regions import Region


class SourceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str
    scenario: str | None = None
    """Which scripted scenario to play. Only the `scenario` source reads this."""


class BridgeConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: SourceConfig
    engine: EngineConfig = Field(default_factory=EngineConfig)
    regions: list[Region] = Field(min_length=1)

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
