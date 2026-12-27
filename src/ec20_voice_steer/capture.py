"""Record what a source reports, so a session with a real array can be played back later.

A capture is a text file with one JSON object per line: when the event arrived, counted in seconds from the
first one, and the event itself, including the array's own text in `raw`. A last line marks when the capture
stopped, so quiet time at the end is kept. It holds positions and angles only. There is no audio in it. A
capture made in a real room can still say where people stood, so capture files are gitignored, and one is only
committed as a test fixture after it has been checked by hand.
"""

import asyncio
import json
import time
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from ec20_voice_steer.events import PositionEvent, Units
from ec20_voice_steer.listener import say
from ec20_voice_steer.router import append_line
from ec20_voice_steer.sources import PositionSource

FIELDS = ("talker_id", "x", "y", "z", "azimuth_deg", "elevation_deg", "units", "level_db", "voice", "active", "raw")
BAD_LINE = "line {} of the capture file is not a captured event"


class CaptureError(Exception):
    """A capture file can't be read. The message names the line, never its content."""


def to_line(ev: PositionEvent, started: float) -> str:
    record = {"t": round(ev.monotonic - started, 3), "source": ev.source}
    fields = asdict(ev)
    record.update({name: fields[name] for name in FIELDS})
    return json.dumps(record, separators=(",", ":"))


def end_line(elapsed: float) -> str:
    return json.dumps({"t": round(elapsed, 3), "end": True}, separators=(",", ":"))


def from_line(line: str, number: int) -> tuple[float, PositionEvent | None]:
    """The time and the event on one line of a capture, or the time and None for the line that marks the end.
    The event's own clock fields are left at zero."""
    try:
        record = json.loads(line)
        if record.get("end") is True:
            return float(record["t"]), None
        fields = {name: record[name] for name in FIELDS if name in record}
        fields["units"] = Units(fields.get("units", Units.M))
        return float(record["t"]), PositionEvent(str(record["source"]), 0.0, 0.0, **fields)
    except (ValueError, KeyError, TypeError, AttributeError):
        raise CaptureError(BAD_LINE.format(number)) from None


def read_capture(path: Path) -> tuple[list[tuple[float, PositionEvent]], float | None]:
    """The events in a capture, and when it stopped if it says. A file appended to twice keeps the last stop."""
    try:
        lines = path.read_text().splitlines()
    except OSError:
        raise CaptureError(f"can't read the capture file {path}") from None
    records: list[tuple[float, PositionEvent]] = []
    end: float | None = None
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        t, ev = from_line(line, number)
        if ev is None:
            end = t
        else:
            records.append((t, ev))
    return records, end


def check_new_capture(out: Path, append: bool = False) -> None:
    """Refuse to add to a file that already holds a capture, unless asked to. Two sessions in one file would
    be two timelines that both start at zero."""
    if not append and out.exists() and out.stat().st_size > 0:
        raise CaptureError(f"{out} already holds a capture: choose another file, or pass --append to add to it")


class Recorder:
    """Writes events to a capture file as something else reads them, so one connection can steer and record.
    Call it with each event, and `close` it when the session ends."""

    def __init__(self, out: Path, clock: Callable[[], float] = time.monotonic) -> None:
        self.out, self.clock = out, clock
        self.count = 0
        self._started: float | None = None

    async def __call__(self, ev: PositionEvent) -> None:
        if self._started is None:
            self._started = ev.monotonic
        await asyncio.to_thread(append_line, self.out, to_line(ev, self._started))
        self.count += 1

    def close(self) -> None:
        """Mark when the capture stopped. One short line, written directly, because this runs at shutdown."""
        if self._started is not None:
            append_line(self.out, end_line(self.clock() - self._started))
            self._started = None


async def capture(
    source: PositionSource,
    out: Path,
    echo: Callable[[str], None] = say,
    every: int = 25,
    clock: Callable[[], float] = time.monotonic,
) -> int:
    """Write every event from `source` to `out` until the source ends or the task is cancelled. Returns the count."""
    count, started = 0, None
    await source.connect()
    stream = source.events()
    try:
        async for ev in stream:
            if started is None:
                started = ev.monotonic
            await asyncio.to_thread(append_line, out, to_line(ev, started))
            count += 1
            if count % every == 0:
                echo(f"{count} events captured")
    finally:
        if started is not None:
            # One short line, written directly. This also runs while the task is being cancelled, and a direct
            # write can't be interrupted part way.
            append_line(out, end_line(clock() - started))
        aclose = getattr(stream, "aclose", None)
        if aclose is not None:
            await aclose()
        await source.close()
    return count
