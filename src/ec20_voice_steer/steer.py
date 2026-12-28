"""Carry the engine's decisions to the camera, or only print them in a dry run.

A `Steerer` built without a camera is the dry run. It has nothing to send with, so it can't send.
"""

import asyncio
import math
import time
from collections.abc import Awaitable, Callable
from dataclasses import replace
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
            line += f" reply={reply.status}"
        self.echo(line)
        if self.log_path is not None:
            await asyncio.to_thread(append_line, self.log_path, line)
        return reply


def describe(ev: PositionEvent, engine: DecisionEngine) -> str:
    """One line for one event: who, where, and which region that is. The live view prints these."""
    who = f"talker {ev.talker_id}" if ev.talker_id is not None else "talker"
    if ev.x is not None and ev.y is not None:
        where = f"x {ev.x:6.2f}  y {ev.y:6.2f}" + (f"  z {ev.z:5.2f}" if ev.z is not None else "")
    elif ev.azimuth_deg is not None:
        where = f"azimuth {ev.azimuth_deg:5.1f}"
        where += f"  elevation {ev.elevation_deg:5.1f}" if ev.elevation_deg is not None else ""
    else:
        where = "no position"
    if ev.level_db is not None:
        where += f"  {ev.level_db:.0f} dB"
    if not engine.accepts(ev):
        return f"{who}  {where}  ignored: inactive, too quiet, or not speech"
    region = engine.region_at(ev)
    what = f"in {region.name} (preset {region.preset})" if region else "outside every region"
    return f"{who}  {where}  {what}"


async def run_bridge(
    source: PositionSource,
    engine: DecisionEngine,
    steerer: Steerer,
    clock: Callable[[], float] = time.monotonic,
    tick_s: float = 0.1,
    on_event: Callable[[PositionEvent], Awaitable[None] | None] | None = None,
) -> None:
    """Feed the source's events to the engine until the source ends, and act on each decision.

    The engine is ticked with each event's own time, and with the clock whenever the source is quiet for
    `tick_s`, which is how silence is noticed.

    A recall that switches tracking can take seconds, and events queue up behind it. The engine still sees every one of
    them, but only the last decision they lead to is acted on, so the camera doesn't replay moves that are over.
    """
    queue: asyncio.Queue[PositionEvent | None] = asyncio.Queue()

    async def pump() -> None:
        try:
            async for ev in source.events():
                queue.put_nowait(ev)
        finally:
            queue.put_nowait(None)

    busy_until = -math.inf
    waiting: Decision | None = None
    sent: int | None = None

    async def act(decision: Decision | None) -> None:
        nonlocal busy_until, waiting, sent
        if decision is None:
            return
        if decision.at < busy_until:
            waiting = decision
            return
        started = clock()
        reply = await steerer.apply(decision)
        failed = reply is not None and reply.kind in (ReplyKind.ERROR, ReplyKind.TIMEOUT)
        sent = None if failed else decision.preset
        if clock() - started > tick_s:
            busy_until = clock()

    async def catch_up() -> None:
        """Act on the decision left over from the events that queued up, unless the camera is already there."""
        nonlocal waiting
        decision, waiting = waiting, None
        if decision is not None and decision.preset != sent:
            await act(replace(decision, at=clock()))

    await source.connect()
    task = asyncio.create_task(pump())
    try:
        while True:
            try:
                ev = await asyncio.wait_for(queue.get(), tick_s)
            except TimeoutError:
                await catch_up()
                await act(engine.tick(clock()))
                continue
            if ev is None:
                break
            if ev.monotonic >= busy_until:
                await catch_up()
            await act(engine.tick(ev.monotonic))
            if on_event is not None:
                seen = on_event(ev)
                if seen is not None:
                    await seen
            await act(engine.feed(ev))
        await task
        await catch_up()
        await act(engine.tick(clock()))
    finally:
        task.cancel()
        await source.close()
