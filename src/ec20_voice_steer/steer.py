"""Carry the engine's decisions to the camera, or only print them in a dry run.

A `Steerer` built without a camera is the dry run. It has nothing to send with, so it can't send.
"""

import asyncio
import time
from collections.abc import Callable
from pathlib import Path

from ec20_voice_steer.engine import Decision, DecisionEngine
from ec20_voice_steer.events import PositionEvent
from ec20_voice_steer.listener import say
from ec20_voice_steer.router import Camera, append_line
from ec20_voice_steer.sources import PositionSource
from ec20_voice_steer.visca import Reply, ReplyKind

DRY_RUN = "dry run, nothing sent"


class Steerer:
    def __init__(
        self,
        cam: Camera | None,
        log_path: Path | None = None,
        echo: Callable[[str], None] = say,
    ) -> None:
        self.cam, self.log_path, self.echo = cam, log_path, echo
        self.decisions: list[Decision] = []

    async def apply(self, decision: Decision) -> Reply | None:
        self.decisions.append(decision)
        where = f" region={decision.region}" if decision.region else ""
        line = f"{time.strftime('%H:%M:%S')} preset={decision.preset} reason={decision.reason}{where}"
        reply = None
        if self.cam is None:
            line += f" ({DRY_RUN})"
        else:
            reply = await self.cam.recall(decision.preset)
            line += " reply=" + ("timeout" if reply.kind is ReplyKind.TIMEOUT else "ok")
        self.echo(line)
        if self.log_path is not None:
            await asyncio.to_thread(append_line, self.log_path, line)
        return reply


async def run_bridge(
    source: PositionSource,
    engine: DecisionEngine,
    steerer: Steerer,
    clock: Callable[[], float] = time.monotonic,
    tick_s: float = 0.1,
) -> None:
    """Feed the source's events to the engine until the source ends, and act on each decision.

    The engine is ticked with each event's own time, and with the clock whenever the source is quiet for
    `tick_s`, which is how silence is noticed.
    """
    queue: asyncio.Queue[PositionEvent | None] = asyncio.Queue()

    async def pump() -> None:
        try:
            async for ev in source.events():
                queue.put_nowait(ev)
        finally:
            queue.put_nowait(None)

    async def act(decision: Decision | None) -> None:
        if decision is not None:
            await steerer.apply(decision)

    await source.connect()
    task = asyncio.create_task(pump())
    try:
        while True:
            try:
                ev = await asyncio.wait_for(queue.get(), tick_s)
            except TimeoutError:
                await act(engine.tick(clock()))
                continue
            if ev is None:
                break
            await act(engine.tick(ev.monotonic))
            await act(engine.feed(ev))
        await task
        await act(engine.tick(clock()))
    finally:
        task.cancel()
        await source.close()
