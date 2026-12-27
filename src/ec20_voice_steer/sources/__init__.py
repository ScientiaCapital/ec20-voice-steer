"""Position sources: where talker positions come from.

Every source, whatever the array, gives the same `PositionEvent` stream. `reconnecting` wraps one connection
attempt in a retry loop with backoff, so each array's module only has to describe a single session.
"""

import asyncio
import contextlib
import hashlib
import os
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable, Iterator
from enum import StrEnum
from pathlib import Path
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


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class ReaderLock:
    """One reader per array from this machine. A second reader would change, and later undo, a setting the
    first one depends on. The lock is a small file that holds the reader's process id. A lock left behind by a
    reader that is no longer running is taken over. The file name is a hash, so it never shows an address."""

    def __init__(
        self, key: str, directory: Path, pid: int | None = None, alive: Callable[[int], bool] = _alive
    ) -> None:
        digest = hashlib.sha256(key.encode()).hexdigest()[:16]
        self.path = directory / f"ec20-steer-reader-{digest}.lock"
        self.pid, self.alive = pid or os.getpid(), alive

    def _holder(self) -> int | None:
        try:
            return int(self.path.read_text().strip())
        except (OSError, ValueError):
            return None

    def acquire(self) -> None:
        holder = self._holder()
        if holder is not None and holder != self.pid and self.alive(holder):
            raise SourceError(
                f"another ec20-steer (process {holder}) is already reading this array. Stop it first, or use "
                "its --capture option to record while it runs"
            )
        self.path.write_text(str(self.pid))

    def release(self) -> None:
        if self._holder() == self.pid:
            self.path.unlink(missing_ok=True)


def backoff_delays(first_s: float = 0.5, max_s: float = 30.0) -> Iterator[float]:
    """Doubling delays, capped: 0.5, 1, 2, ... 30, 30."""
    delay = first_s
    while True:
        yield delay
        delay = min(delay * 2, max_s)


async def reconnecting(
    session: Callable[[], AsyncGenerator[PositionEvent]],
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
            # Closed explicitly, so a session's own cleanup runs the moment this loop is stopped, and not
            # whenever the session happens to be garbage collected.
            async with contextlib.aclosing(session()) as stream:
                async for ev in stream:
                    on_health(Health.CONNECTED)
                    delays = backoff_delays(first_s, max_s)
                    yield ev
        except (OSError, EOFError, TimeoutError):
            pass
        on_health(Health.RECONNECTING)
        await sleep(next(delays))
