"""Beam direction from a Sennheiser TeamConnect Ceiling 2, over Sennheiser Sound Control (SSC).

SSC is JSON on port 45, over UDP or TCP. This module uses UDP, one JSON object per datagram. It subscribes to the
beam's azimuth and elevation, and the array then sends ``{"m":{"beam":{"azimuth":231}}}`` and
``{"m":{"beam":{"elevation":42}}}`` as they change. The two arrive separately, so the latest of each is paired.

The array has one beam and reports no level, so every event is active and there is no silence signal from the
array itself. Subscriptions can end, so the subscription is sent again on a timer and after any error message.
Nothing here has run against an array. See ``docs/protocol-notes/sennheiser.md``.
"""

import asyncio
import contextlib
import json
import time
from collections.abc import AsyncIterator, Awaitable, Callable

from ec20_voice_steer.config import SourceConfig
from ec20_voice_steer.events import PositionEvent, Units
from ec20_voice_steer.settings import SOURCE, Settings, check_target
from ec20_voice_steer.sources import Health, SourceError
from ec20_voice_steer.visca import DatagramTransport

PORT = 45
RENEW_S = 5.0
"""How often the subscription is sent again. Some Sennheiser devices end a subscription after 10 seconds."""
SUBSCRIBE = json.dumps(
    {"osc": {"state": {"subscribe": [{"m": {"beam": {"azimuth": None}}}, {"m": {"beam": {"elevation": None}}}]}}},
    separators=(",", ":"),
).encode("ascii")

Opener = Callable[[str, int], Awaitable[tuple[DatagramTransport, asyncio.Queue[bytes]]]]


class _Inbox(asyncio.DatagramProtocol):
    def __init__(self) -> None:
        self.queue: asyncio.Queue[bytes] = asyncio.Queue()

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self.queue.put_nowait(data)


async def open_udp(host: str, port: int) -> tuple[DatagramTransport, asyncio.Queue[bytes]]:
    loop = asyncio.get_running_loop()
    transport, inbox = await loop.create_datagram_endpoint(_Inbox, remote_addr=(host, port))
    return transport, inbox.queue


def _load(data: bytes) -> object:
    try:
        return json.loads(data)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def parse_beam(data: bytes) -> tuple[str, float] | None:
    """``("azimuth", degrees)`` or ``("elevation", degrees)`` from a beam notification, or None."""
    payload = _load(data)
    beam = payload.get("m", {}) if isinstance(payload, dict) else None
    beam = beam.get("beam") if isinstance(beam, dict) else None
    if not isinstance(beam, dict):
        return None
    for name in ("azimuth", "elevation"):
        value = beam.get(name)
        if isinstance(value, int | float) and not isinstance(value, bool):
            return name, float(value)
    return None


def is_error(data: bytes) -> bool:
    """True for a message that carries an ``error`` under ``osc``. The exact shape of an SSC error, including
    how error 310 (subscription terminated) is written, hasn't been read from the developer's guide, so any
    such message is treated the same way: subscribe again."""
    payload = _load(data)
    osc = payload.get("osc") if isinstance(payload, dict) else None
    return isinstance(osc, dict) and "error" in osc


class SennheiserSource:
    name = "sennheiser"

    def __init__(
        self,
        host: str,
        port: int = PORT,
        opener: Opener = open_udp,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.host, self.port, self.opener = host, port, opener
        self.clock, self.wall, self.sleep = clock, wall, sleep
        self.health = Health.IDLE
        self.errors = 0
        """Error messages from the array. Each one is answered by subscribing again."""
        self.unparsed = 0
        """Datagrams that were neither a beam notification nor an error."""

    async def connect(self) -> None:
        """Nothing to do yet: the socket opens when `events` is first read."""

    async def close(self) -> None:
        self.health = Health.CLOSED

    async def _renew(self, transport: DatagramTransport) -> None:
        while True:
            await self.sleep(RENEW_S)
            transport.sendto(SUBSCRIBE)

    async def events(self) -> AsyncIterator[PositionEvent]:
        transport, inbox = await self.opener(self.host, self.port)
        transport.sendto(SUBSCRIBE)
        renew = asyncio.create_task(self._renew(transport))
        latest: dict[str, float] = {}
        try:
            while True:
                data = await inbox.get()
                beam = parse_beam(data)
                if beam is None:
                    if is_error(data):
                        self.errors += 1
                        transport.sendto(SUBSCRIBE)
                    else:
                        self.unparsed += 1
                    continue
                if self.health is not Health.CLOSED:
                    self.health = Health.CONNECTED
                latest[beam[0]] = beam[1]
                if len(latest) == 2:
                    yield PositionEvent(
                        self.name,
                        self.clock(),
                        self.wall(),
                        azimuth_deg=latest["azimuth"],
                        elevation_deg=latest["elevation"],
                        units=Units.DEG,
                        raw=data.decode("ascii", errors="replace"),
                    )
        finally:
            renew.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await renew
            transport.close()


def build(cfg: SourceConfig, settings: Settings) -> SennheiserSource:
    if not settings.source_host:
        raise SourceError("no array address: set EC20_STEER_SOURCE_HOST in .env")
    check_target(settings.source_host, what=SOURCE, sends="the array is")
    return SennheiserSource(settings.source_host, settings.source_port or PORT)
