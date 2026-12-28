"""A small async client for the EC20's HTTP REST API: tracking, position and presets.

The endpoints come from Epiphan's published EC20 REST API spec, v1:
https://epiphan-video.github.io/pearl_api_swagger_ui/?product=EC20
Nothing in it has run on a camera yet, so each call here is a bench test until a run confirms it
(docs/test-plan.md T8). The API
signs in with HTTP Digest (MD5) using the camera's administrator login, and every value in a request body is a JSON
string, not a number or a boolean.

Like VISCA, these calls move or reconfigure a camera. Use them only against the bench EC20 named in the session.
"""

from dataclasses import dataclass
from typing import Any

import httpx

from ec20_voice_steer.visca import MAX_PRESET

BASE_PATH = "/api/v1"
TRACKING_MODES = ("tracking", "zone")
"""The `mode` values the spec lists. Which is Presenter and which is Zone on the camera is a bench question."""


class RestError(Exception):
    """A REST call failed. The message never carries the camera address, the login, or the password."""


@dataclass(frozen=True)
class Position:
    """What `GET /movement/current-position` returned. The units aren't documented, so don't convert them."""

    pan: int
    tilt: int
    zoom: int

    def __str__(self) -> str:
        return f"pan {self.pan} tilt {self.tilt} zoom {self.zoom}"


class Ec20Rest:
    """One camera's REST API. Open it with `Ec20Rest.open(...)` and close it when done."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    @classmethod
    def open(
        cls,
        ip: str,
        user: str,
        password: str,
        timeout_s: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> "Ec20Rest":
        host = f"[{ip}]" if ":" in ip else ip  # an IPv6 address needs brackets in a URL
        client = httpx.AsyncClient(
            base_url=f"http://{host}{BASE_PATH}",
            auth=httpx.DigestAuth(user, password),
            timeout=timeout_s,
            transport=transport,
        )
        return cls(client)

    async def close(self) -> None:
        await self._client.aclose()

    async def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        try:
            response = await self._client.request(method, path, json=body)
        except httpx.TimeoutException:
            raise RestError(f"{method} {path}: no reply before the timeout") from None
        except httpx.HTTPError as exc:
            raise RestError(f"{method} {path}: {type(exc).__name__}") from None
        if response.status_code == 401:
            raise RestError(f"{method} {path}: sign-in refused (check EC20_STEER_USER and EC20_STEER_PASSWORD)")
        if response.status_code != 200:
            raise RestError(f"{method} {path}: HTTP {response.status_code}")
        if not response.content:
            return None
        try:
            return response.json()
        except ValueError:
            raise RestError(f"{method} {path}: the reply was not JSON") from None

    async def get_ai_param(self) -> dict[str, Any]:
        """The tracking settings, as the camera reports them. Read this before writing to it."""
        data = await self._call("GET", "/ai/param")
        if not isinstance(data, dict):
            raise RestError("GET /ai/param: unexpected reply")
        return data

    async def set_tracking(self, enable: bool | None = None, mode: str | None = None) -> None:
        """Turn tracking on or off and/or set its mode. Fields left as None are not sent."""
        body: dict[str, Any] = {}
        if enable is not None:
            body["enable"] = "on" if enable else "off"
        if mode is not None:
            if mode not in TRACKING_MODES:
                raise RestError(f"tracking mode must be one of {', '.join(TRACKING_MODES)}")
            body["mode"] = mode
        if not body:
            raise RestError("set_tracking needs enable, mode, or both")
        await self._call("POST", "/ai/param", body)

    async def get_position(self) -> Position:
        data = await self._call("GET", "/movement/current-position")
        try:
            return Position(
                int(data["currentPanPosition"]), int(data["currentTiltPosition"]), int(data["currentZoomPosition"])
            )
        except (KeyError, TypeError, ValueError):
            raise RestError("GET /movement/current-position: unexpected reply") from None

    async def recall_preset(self, number: int) -> None:
        await self._call("POST", "/presets/recall", {"presetNumber": _preset(number)})

    async def save_preset(self, number: int) -> None:
        """Overwrites the preset with no undo."""
        await self._call("POST", "/presets/save", {"presetNumber": _preset(number)})


def _preset(number: int) -> str:
    if not 0 <= number <= MAX_PRESET:
        raise RestError(f"preset must be 0-{MAX_PRESET}")
    return str(number)
