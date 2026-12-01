"""Position sources: where talker positions come from.

Every source, whatever the array, gives the same `PositionEvent` stream. `reconnecting` wraps one connection
attempt in a retry loop with backoff, so each array's module only has to describe a single session.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from enum import StrEnum
from typing import Protocol

from ec20_voice_steer.events import PositionEvent


class Health(StrEnum):
    IDLE = "not connected"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    CLOSED = "closed"


class SourceError(Exception):
    """A source can't be built or used. The message never carries an address or a credential."""


class PositionSource(Protocol):
    name: str
    health: Health

    async def connect(self) -> None: ...

    async def close(self) -> None: ...

    def events(self) -> AsyncIterator[PositionEvent]: ...


def backoff_delays(first_s: float = 0.5, max_s: float = 30.0) -> Iterator[float]:
    """Doubling delays, capped: 0.5, 1, 2, ... 30, 30."""
    delay = first_s
    while True:
        yield delay
        delay = min(delay * 2, max_s)


async def reconnecting(
    session: Callable[[], AsyncIterator[PositionEvent]],
    on_health: Callable[[Health], None],
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    first_s: float = 0.5,
    max_s: float = 30.0,
) -> AsyncIterator[PositionEvent]:
    """Yield events from `session()`, opening a new session after a network error or a dropped connection.

    The wait doubles after each failure and starts over once a session delivers an event. A session that ends
    without an error is a dropped connection, so it is retried too. Closing the generator stops the loop.
    """
    delays = backoff_delays(first_s, max_s)
    while True:
        try:
            async for ev in session():
                on_health(Health.CONNECTED)
                delays = backoff_delays(first_s, max_s)
                yield ev
        except (OSError, EOFError, TimeoutError):
            pass
        on_health(Health.RECONNECTING)
        await sleep(next(delays))
