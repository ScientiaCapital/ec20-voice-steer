"""Beam direction from a Yamaha RM-CG ceiling array, as far as the published protocol allows.

The RM-CG takes ASCII commands over TCP 49280, each ended by a line feed. ``mtrstart RM:BeamDirection <ms>``
starts a meter that stops after 10 seconds unless it is asked for again, and the array answers
``OK mtrstart RM:BeamDirection``. The data arrives as ``NOTIFY mtr RM:BeamDirection raw ...``.

The spec gives the meaning of the values (Phi, Theta and a flag) but no example line and no beam count, so this
module doesn't parse the NOTIFY line. It connects, keeps the meter running, and prints each NOTIFY line so real
ones can be captured into a fixture. It yields no position events until that parser exists. See
``docs/protocol-notes/yamaha.md``.
"""

import asyncio
import contextlib
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable

from ec20_voice_steer.config import SourceConfig
from ec20_voice_steer.events import PositionEvent
from ec20_voice_steer.listener import say
from ec20_voice_steer.settings import SOURCE, Settings, check_target
from ec20_voice_steer.sources import Health, SourceError, reconnecting
from ec20_voice_steer.sources.shure import Opener, Writer

PORT = 49280
METER = "RM:BeamDirection"
NOTIFY = f"NOTIFY mtr {METER}"
RENEW_S = 8.0
"""The meter stops 10 seconds after the last request, so it is asked for again well before that."""
MAX_RAW = 0xB4
"""Values above this are reserved in the spec's tables."""


def _raw(value: int, name: str) -> int:
    if not 0 <= value <= MAX_RAW:
        raise ValueError(f"{name} must be 0-{MAX_RAW}, got {value}")
    return value


def phi_deg(raw: int) -> float:
    """Phi from its raw value: 0 is -180 degrees and 0xB4 is 180 degrees, in 2 degree steps."""
    return (_raw(raw, "Phi") - 90) * 2.0


def theta_deg(raw: int) -> float:
    """Theta from its raw value: 0 is 0 degrees and 0xB4 is 90 degrees, in 0.5 degree steps."""
    return _raw(raw, "Theta") / 2.0


def start_command(interval_ms: int) -> bytes:
    if not 1 <= interval_ms <= 10000:
        raise ValueError(f"the meter interval must be 1-10000 ms, got {interval_ms}")
    return f"mtrstart {METER} {interval_ms}\n".encode("ascii")


class YamahaSource:
    name = "yamaha"

    def __init__(
        self,
        host: str,
        port: int = PORT,
        interval_ms: int = 200,
        opener: Opener = asyncio.open_connection,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        echo: Callable[[str], None] = say,
    ) -> None:
        self.host, self.port, self.interval_ms = host, port, interval_ms
        self.opener, self.sleep, self.echo = opener, sleep, echo
        self.health = Health.IDLE
        self.started = False
        """True once the array has answered the meter request with OK."""
        self.notifies = 0
        """NOTIFY lines received. None of them is parsed yet."""
        self.other_lines = 0
        """Lines that were neither the OK nor a NOTIFY. They are printed, not interpreted."""

    async def connect(self) -> None:
        """Nothing to do yet: the connection opens when `events` is first read, and reopens after a drop."""

    async def close(self) -> None:
        self.health = Health.CLOSED

    def _set_health(self, health: Health) -> None:
        if self.health is not Health.CLOSED:
            self.health = health

    def events(self) -> AsyncIterator[PositionEvent]:
        return reconnecting(self._session, self._set_health, sleep=self.sleep)

    async def _renew(self, writer: Writer) -> None:
        while True:
            await self.sleep(RENEW_S)
            writer.write(start_command(self.interval_ms))
            await writer.drain()

    async def _session(self) -> AsyncGenerator[PositionEvent]:
        reader, writer = await self.opener(self.host, self.port)
        self._set_health(Health.CONNECTED)
        writer.write(start_command(self.interval_ms))
        await writer.drain()
        renew = asyncio.create_task(self._renew(writer))
        try:
            while True:
                data = await reader.readline()
                if not data:
                    raise EOFError
                line = data.decode("ascii", errors="replace").strip()
                if not line:
                    continue
                if line == f"OK mtrstart {METER}":
                    self.started = True
                elif line.startswith(NOTIFY):
                    self.notifies += 1
                    self.echo(f"yamaha: {line}")
                else:
                    self.other_lines += 1
                    self.echo(f"yamaha, not understood: {line}")
        finally:
            renew.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await renew
            writer.close()
        yield  # pragma: no cover  (makes this an async generator; nothing is yielded until NOTIFY lines are parsed)


def build(cfg: SourceConfig, settings: Settings) -> YamahaSource:
    if not settings.source_host:
        raise SourceError("no array address: set EC20_STEER_SOURCE_HOST in .env")
    check_target(settings.source_host, what=SOURCE, sends="the array is")
    return YamahaSource(settings.source_host, settings.source_port or PORT, min(cfg.rate_ms, 10000))
