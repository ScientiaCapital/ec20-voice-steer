"""The one place ec20-voice-steer reads configuration. Values come from EC20_STEER_* variables or `.env`."""

import ipaddress

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PREFIX = "EC20_STEER_"


class Settings(BaseSettings):
    """Where the bench EC20 is. The address has no default on purpose: never guess which camera to move."""

    model_config = SettingsConfigDict(env_prefix=ENV_PREFIX, env_file=".env", extra="ignore", frozen=True)

    ip: str | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    """The camera's headerless VISCA port. Unset means UDP 1259. `--header` doesn't use it."""
    timeout_s: float = Field(default=1.0, gt=0, le=10)
    """How long to wait for the first reply to a message."""
    completion_s: float = Field(default=10.0, gt=0, le=60)
    """How long a single command waits for the completion after its ACK. `run` and `route` wait for it only
    when they switch tracking around a recall."""
    user: str | None = None
    """The camera's administrator login for the REST API. No default."""
    password: SecretStr | None = None
    """The camera's administrator password for the REST API. No default, and never printed."""
    rest_https: bool = False
    """Reach the REST API over HTTPS on port 443 (kb: ec20/12-debug). Off by default. Untested until T8 step 4a runs."""
    rest_verify_tls: bool = True
    """Check the camera's certificate when `rest_https` is on. Turning it off gives up knowing it is the camera."""
    source_host: str | None = None
    """The array's control address. No default, for the same reason as the camera address."""
    source_port: int | None = Field(default=None, ge=1, le=65535)
    """Leave unset to use the array's documented port."""

    @field_validator("port", "source_port", mode="before")
    @classmethod
    def _empty_port_is_unset(cls, value: object) -> object:
        """Ports only. An empty address must stay empty, so it can blank the one in `.env` and nothing is sent."""
        return None if value == "" else value


class SettingsError(Exception):
    """Settings are invalid. Carries variable names only, never the values."""

    def __init__(self, variables: list[str], reasons: list[str]) -> None:
        self.variables = variables
        lines = [f"  {name}: {reason}" for name, reason in zip(variables, reasons, strict=True)]
        super().__init__("ec20-voice-steer settings are invalid (set them in .env):\n" + "\n".join(lines))


def load_settings() -> Settings:
    """Load Settings, turning a validation error into a SettingsError that names the EC20_STEER_ variables."""
    try:
        return Settings()
    except ValidationError as exc:
        variables: list[str] = []
        reasons: list[str] = []
        for error in exc.errors(include_input=False, include_url=False):
            field = str(error["loc"][0]) if error["loc"] else "?"
            variables.append(ENV_PREFIX + field.upper())
            reasons.append(error["msg"])
        raise SettingsError(variables, reasons) from None


class TargetError(Exception):
    """The camera address can't be used. The message names the setting, never the address."""


LIMITED_BROADCAST = ipaddress.IPv4Address("255.255.255.255")
TARGET = "the camera address (--ip or EC20_STEER_IP)"
SOURCE = "the array address (EC20_STEER_SOURCE_HOST)"


def check_target(address: str, allow_public: bool = False, what: str = TARGET, sends: str = "VISCA goes to") -> str:
    """Refuse an address that isn't one unicast camera, and a public one unless `allow_public` is set.

    Multicast, broadcast and unspecified addresses are refused outright. Directed subnet broadcasts can't be told
    apart from a host address without the netmask, so they aren't caught here.
    """
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        raise TargetError(f"{what} is not an IP address") from None
    one = f"{sends} one device" if what != TARGET else f"{sends} one camera"
    if ip.is_multicast:
        raise TargetError(f"{what} is a multicast address; {one}")
    if ip == LIMITED_BROADCAST:
        raise TargetError(f"{what} is the broadcast address; {one}")
    if ip.is_unspecified:
        raise TargetError(f"{what} is the unspecified address; {one}")
    if not ip.is_private and not allow_public:
        if what != TARGET:
            raise TargetError(f"{what} is a public address; an array is read on the bench or room network only")
        raise TargetError(f"{TARGET} is a public address; pass --allow-public if the bench EC20 really is there")
    return address
