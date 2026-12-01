"""A mock Nureva sound location stream: the lines of a Server-Sent Events response that plays a scenario.

It writes the documented fields only. A Nureva bar reports one talker, the loudest sound, so when a scenario has
two people talking this mock alternates between them. It sends an event with ``powerLevel`` 0 when the room is
quiet. Whether a real bar does either of those is not documented and is a bench question.
"""

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable

from ec20_voice_steer.config import RoomFrame
from ec20_voice_steer.scenarios import Step

EXAMPLE_FRAME = RoomFrame()
"""The bar in the example room: centered on the front wall, facing the seats, so its x and y are the room's."""
VOICE_DB = 55


def event_data(step: Step, frame: RoomFrame, turn: int) -> str:
    """The JSON for one event. `turn` picks which talker is the loudest when more than one is talking."""
    if not step.talkers:
        return json.dumps({"coordinates": {"x": 0, "y": 1}, "powerLevel": 0, "flags": {"voiceDetected": False}})
    t = step.talkers[turn % len(step.talkers)]
    x, y, _ = frame.from_room(t.x, t.y)
    coordinates = {"x": round(x * 1000), "y": round(y * 1000)}
    return json.dumps({"coordinates": coordinates, "powerLevel": VOICE_DB, "flags": {"voiceDetected": True}})


async def stream_lines(
    steps: list[Step],
    frame: RoomFrame = EXAMPLE_FRAME,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> AsyncIterator[str]:
    at = 0.0
    for turn, step in enumerate(steps):
        if step.t_s > at:
            await sleep(step.t_s - at)
            at = step.t_s
        yield f"data: {event_data(step, frame, turn)}\n"
        yield "\n"
