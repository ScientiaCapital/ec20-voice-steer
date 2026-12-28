"""Recall a preset on a camera whose own tracking is on: tracking off, recall, tracking on.

With Presenter tracking on, the bench EC20 refuses a VISCA recall, and a REST recall answers HTTP 200 while tracking
keeps the camera (docs/test-plan.md T6 step 14 and T8 step 13). Switching tracking off for the recall worked with one
person in the room (T8 step 14). Zone mode and a second person haven't been tried.

A `TrackingSwitch` has the same `recall` as the camera it wraps, so the steerer and the router can use either.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Protocol

from ec20_voice_steer.listener import say
from ec20_voice_steer.rest import RestError
from ec20_voice_steer.visca import Reply, ReplyKind

RETRY_FOR_S = 3.0
RETRY_EVERY_S = 0.2
"""The first recall right after tracking goes off was refused on every bench run, and a later one was accepted."""
ON_TRIES = 3


class RecallCamera(Protocol):
    async def recall(self, preset: int) -> Reply: ...
    async def completion(self, timeout_s: float | None = None) -> Reply: ...


class TrackingApi(Protocol):
    async def get_ai_param(self) -> dict[str, object]: ...
    async def set_tracking(self, enable: bool | None = None, mode: str | None = None) -> None: ...


class TrackingSwitch:
    """Tracking that was off before a recall stays off. The tracking mode is never sent, so it can't change."""

    def __init__(
        self,
        cam: RecallCamera,
        api: TrackingApi,
        completion_s: float,
        echo: Callable[[str], None] = say,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.cam, self.api, self.completion_s = cam, api, completion_s
        self.echo, self.clock, self.sleep = echo, clock, sleep
        self.owed = False
        """True from just before tracking is turned off until the camera has accepted turning it on again."""
        self._completed: Reply | None = None

    async def recall(self, preset: int) -> Reply:
        self._completed = None
        if not self.owed:
            try:
                tracking = (await self.api.get_ai_param()).get("enable")
            except RestError as exc:
                self.echo(f"tracking could not be read, so it was left alone: {exc}")
                return await self.cam.recall(preset)
            if tracking != "on":
                return await self.cam.recall(preset)
        self.owed = True
        try:
            try:
                await self.api.set_tracking(enable=False)
            except RestError as exc:
                self.echo(f"tracking could not be turned off: {exc}")
                return await self.cam.recall(preset)
            return await self._recall_and_wait(preset)
        finally:
            await self._turn_on()

    async def completion(self, timeout_s: float | None = None) -> Reply:
        """The completion `recall` already waited for, when it switched tracking. Otherwise the camera's next reply."""
        if self._completed is not None:
            return self._completed
        return await self.cam.completion(timeout_s)

    async def close(self) -> None:
        """Call this before the program ends. It turns tracking on again if an earlier try didn't get through."""
        if self.owed:
            await self._turn_on()

    async def _recall_and_wait(self, preset: int) -> Reply:
        """Try again while the camera refuses, then wait for the completion, so the camera reaches the shot before
        tracking starts looking for someone."""
        deadline = self.clock() + RETRY_FOR_S
        while True:
            reply = await self.cam.recall(preset)
            if reply.kind is not ReplyKind.ERROR or self.clock() >= deadline:
                break
            await self.sleep(RETRY_EVERY_S)
        if reply.kind is ReplyKind.ACK:
            self._completed = await self.cam.completion(self.completion_s)
            if self._completed.kind is not ReplyKind.COMPLETION:
                self.echo(
                    f"no completion within {self.completion_s:g} s, so the camera may not have reached preset {preset}"
                )
        return reply

    async def _turn_on(self) -> None:
        for attempt in range(ON_TRIES):
            if attempt:
                await self.sleep(RETRY_EVERY_S)
            try:
                await self.api.set_tracking(enable=True)
            except RestError as exc:
                problem = exc
            else:
                self.owed = False
                return
        self.echo(
            f"TRACKING IS STILL OFF, turning it on failed: {problem}. "
            "Turn it on in the web interface or with ec20-steer tracking on"
        )
