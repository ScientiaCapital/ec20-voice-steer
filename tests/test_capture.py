import json
from dataclasses import replace
from pathlib import Path

import pytest
from test_bridge import EXAMPLE, Clock

from ec20_voice_steer import cli
from ec20_voice_steer.capture import (
    CaptureError,
    Recorder,
    capture,
    check_new_capture,
    end_line,
    from_line,
    read_capture,
    to_line,
)
from ec20_voice_steer.config import RoomFrame, SourceConfig, load_config
from ec20_voice_steer.engine import DecisionEngine
from ec20_voice_steer.events import PositionEvent, Units
from ec20_voice_steer.mocks.shure import EXAMPLE_FRAME, sample_frame
from ec20_voice_steer.scenarios import SCENARIOS, Step, Talker
from ec20_voice_steer.settings import Settings
from ec20_voice_steer.sources import Health, SourceError
from ec20_voice_steer.sources.registry import make_source
from ec20_voice_steer.sources.replay import ReplaySource
from ec20_voice_steer.sources.scenario import ScenarioSource
from ec20_voice_steer.steer import Steerer, run_bridge


def scenario(name: str) -> tuple[ScenarioSource, Clock]:
    clock = Clock()
    return ScenarioSource(SCENARIOS[name](), clock=clock, sleep=clock.sleep, wall=clock), clock


def replay(path: Path, frame: RoomFrame | None = None) -> tuple[ReplaySource, Clock]:
    clock = Clock()
    return ReplaySource(path, frame, clock=clock, sleep=clock.sleep, wall=clock), clock


async def decisions(source: ScenarioSource | ReplaySource, clock: Clock) -> list[int]:
    cfg = load_config(EXAMPLE)
    steerer = Steerer(None, echo=lambda _: None)
    await run_bridge(source, DecisionEngine(cfg.engine, cfg.regions), steerer, clock=clock)
    return [d.preset for d in steerer.decisions]


# one line


def test_an_event_survives_a_round_trip_through_a_line() -> None:
    ev = PositionEvent(
        "nureva", 12.5, 99.0, talker_id=3, x=1.0, y=2.0, units=Units.MM, level_db=52.0, voice=True, raw='{"a":1}'
    )
    t, back = from_line(to_line(ev, started=10.0), 1)
    assert t == 2.5
    assert back == replace(ev, monotonic=0.0, wall=0.0)


def test_a_line_holds_no_wall_clock_time() -> None:
    record = json.loads(to_line(PositionEvent("shure", 5.0, 1764600000.0, x=1.0, y=2.0), started=5.0))
    assert "wall" not in record and "monotonic" not in record
    assert record["t"] == 0.0


@pytest.mark.parametrize(
    "line", ["not json", "{}", '{"t": "soon", "source": "x"}', '{"t": 1, "source": "x", "units": "furlongs"}']
)
def test_a_bad_line_is_named_by_number_and_not_echoed(line: str) -> None:
    with pytest.raises(CaptureError) as caught:
        from_line(line, 7)
    assert "line 7" in str(caught.value)
    assert line not in str(caught.value)


def test_a_missing_capture_file_is_a_capture_error(tmp_path: Path) -> None:
    with pytest.raises(CaptureError, match="can't read"):
        read_capture(tmp_path / "nope.jsonl")


# capture, then replay


async def test_capture_writes_one_line_per_event_and_closes_the_source(tmp_path: Path) -> None:
    source, clock = scenario("walk")
    out, said = tmp_path / "captures" / "walk.jsonl", []
    count = await capture(source, out, echo=said.append, every=20, clock=clock)
    assert count == 45
    assert len(out.read_text().splitlines()) == 46
    assert said == ["20 events captured", "40 events captured"]
    assert source.health is Health.CLOSED
    records, end = read_capture(out)
    assert [t for t, _ in records][:3] == [0.0, 0.2, 0.4]
    assert end == pytest.approx(8.8)


@pytest.mark.parametrize("name", ["walk", "question", "two-talkers", "silence"])
async def test_a_replayed_capture_gives_the_same_decisions_as_the_live_run(name: str, tmp_path: Path) -> None:
    live, live_clock = scenario(name)
    expected = await decisions(live, live_clock)
    recorder, recorder_clock = scenario(name)
    out = tmp_path / "c.jsonl"
    await capture(recorder, out, echo=lambda _: None, clock=recorder_clock)
    again, clock = replay(out)
    assert await decisions(again, clock) == expected
    assert len(expected) >= 2


async def test_a_replay_keeps_the_recorded_gaps(tmp_path: Path) -> None:
    out = tmp_path / "c.jsonl"
    recorder, _ = scenario("question")
    await capture(recorder, out, echo=lambda _: None)
    source, clock = replay(out)
    times = [ev.monotonic - 100.0 async for ev in source.events()]
    assert times[0] == 0.0
    assert times[14:16] == pytest.approx([2.8, 3.6])


# shure reports are read again from their text


def shure_capture(tmp_path: Path, steps: list[Step]) -> Path:
    """A capture as the live Shure source would leave it: one line per talker, each carrying the whole report."""
    out = tmp_path / "shure.jsonl"
    lines = []
    for step in steps:
        raw = sample_frame(step, EXAMPLE_FRAME)
        for t in step.talkers:
            ev = PositionEvent(
                "shure", step.t_s, 0.0, talker_id=t.talker_id, x=t.x, y=t.y, z=t.z, units=Units.CM, raw=raw or ""
            )
            lines.append(to_line(ev, started=0.0))
    out.write_text("\n".join(lines) + "\n")
    return out


async def test_a_shure_report_with_two_talkers_is_replayed_once_with_one_timestamp(tmp_path: Path) -> None:
    out = shure_capture(tmp_path, [Step(0.0, (Talker(1, 0.0, 0.8, 1.6), Talker(2, 0.0, 5.0, 1.2)))])
    source, _ = replay(out, EXAMPLE_FRAME)
    events = [ev async for ev in source.events()]
    assert [ev.talker_id for ev in events] == [1, 2]
    assert events[0].monotonic == events[1].monotonic
    assert (events[1].x, events[1].y) == pytest.approx((0.0, 5.0))


async def test_a_shure_capture_is_replayed_through_todays_frame(tmp_path: Path) -> None:
    out = shure_capture(tmp_path, [Step(0.0, (Talker(1, 1.0, 0.8, 1.6),))])
    same, _ = replay(out, EXAMPLE_FRAME)
    flipped, _ = replay(out, EXAMPLE_FRAME.model_copy(update={"flip_x": True}))
    assert [ev.x async for ev in same.events()] == pytest.approx([1.0])
    assert [ev.x async for ev in flipped.events()] == pytest.approx([-1.0])


async def test_shure_text_that_no_longer_parses_is_replayed_as_recorded(tmp_path: Path) -> None:
    out = tmp_path / "c.jsonl"
    out.write_text(
        to_line(PositionEvent("shure", 0.0, 0.0, x=1.5, y=2.5, raw="< SAMPLE TALKER_POSITIONS 1 >"), 0.0) + "\n"
    )
    source, _ = replay(out)
    assert [(ev.x, ev.y) async for ev in source.events()] == [(1.5, 2.5)]


# building and the command


def test_the_replay_source_needs_a_capture_file() -> None:
    with pytest.raises(SourceError, match="source.capture"):
        make_source(SourceConfig(type="replay"), Settings())


def test_the_replay_source_is_built_from_its_config(tmp_path: Path) -> None:
    source = make_source(SourceConfig(type="replay", capture=tmp_path / "c.jsonl"), Settings())
    assert isinstance(source, ReplaySource)


def test_the_capture_command_records_and_a_dry_run_replays_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    from test_cli import record_open

    opened = record_open(monkeypatch)
    monkeypatch.setitem(SCENARIOS, "blip", lambda: [Step(0.0, (Talker(1, 0.0, 0.8, 1.6),))] * 3)
    live = tmp_path / "live.yaml"
    live.write_text(
        EXAMPLE.read_text().replace("scenario: walk ", "scenario: blip ").replace("dwell_ms: 800", "dwell_ms: 0")
    )
    out = tmp_path / "blip.capture.jsonl"
    assert cli.main(["capture", "--config", str(live), "--out", str(out)]) == 0
    assert "the source ended after 3 events" in capsys.readouterr().out
    again = tmp_path / "again.yaml"
    again.write_text(live.read_text().replace("type: scenario ", f"type: replay\n  capture: {out}\n  #"))
    assert cli.main(["--dry-run", "run", "--config", str(again)]) == 0
    assert "preset=1 reason=talker in region region=lectern" in capsys.readouterr().out
    assert opened == []


def test_a_bad_capture_file_exits_2(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    bad = tmp_path / "bad.jsonl"
    bad.write_text("not a capture\n")
    cfg = tmp_path / "c.yaml"
    region = "{name: a, preset: 1, shape: {kind: box, x: [0, 1], y: [0, 1]}}"
    cfg.write_text(f"source: {{type: replay, capture: {bad}}}\nregions:\n  - {region}\n")
    assert cli.main(["--dry-run", "run", "--config", str(cfg)]) == 2
    assert "line 1 of the capture file" in capsys.readouterr().err


def test_a_capture_appended_to_twice_keeps_the_last_stop(tmp_path: Path) -> None:
    out = tmp_path / "c.jsonl"
    ev = to_line(PositionEvent("scenario", 0.0, 0.0, x=0.0, y=0.8), 0.0)
    out.write_text("\n".join([ev, end_line(4.0), ev, end_line(9.5)]) + "\n")
    records, end = read_capture(out)
    assert (len(records), end) == (2, 9.5)


# recording while steering


async def test_a_recorder_on_the_bridge_captures_what_the_bridge_read(tmp_path: Path) -> None:
    source, clock = scenario("silence")
    out = tmp_path / "c.jsonl"
    recorder = Recorder(out, clock=clock)
    cfg = load_config(EXAMPLE)
    steerer = Steerer(None, echo=lambda _: None)
    await run_bridge(source, DecisionEngine(cfg.engine, cfg.regions), steerer, clock=clock, on_event=recorder)
    recorder.close()
    recorder.close()
    records, end = read_capture(out)
    assert (len(records), recorder.count) == (10, 10)
    assert end == pytest.approx(10.0)
    again, again_clock = replay(out)
    assert await decisions(again, again_clock) == [d.preset for d in steerer.decisions] == [1, 0]


def test_run_and_watch_can_record_while_they_read(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.setitem(SCENARIOS, "blip", lambda: [Step(0.0, (Talker(1, 0.0, 0.8, 1.6),))] * 3)
    live = tmp_path / "live.yaml"
    live.write_text(EXAMPLE.read_text().replace("scenario: walk ", "scenario: blip "))
    for command in ("run", "watch"):
        out = tmp_path / f"{command}.capture.jsonl"
        assert cli.main(["--dry-run", command, "--config", str(live), "--capture", str(out)]) == 0
        records, end = read_capture(out)
        assert len(records) == 3 and end is not None
    capsys.readouterr()


# guards


async def test_a_capture_with_no_end_mark_is_replayed_and_says_so(tmp_path: Path) -> None:
    out = tmp_path / "c.jsonl"
    out.write_text(to_line(PositionEvent("scenario", 0.0, 0.0, x=0.0, y=0.8), 0.0) + "\n")
    clock, said = Clock(), []
    source = ReplaySource(out, clock=clock, sleep=clock.sleep, wall=clock, echo=said.append)
    assert len([ev async for ev in source.events()]) == 1
    assert said == ["replay: this capture has no end mark, so quiet time after its last event is unknown"]


async def test_a_capture_with_an_end_mark_says_nothing(tmp_path: Path) -> None:
    out = tmp_path / "c.jsonl"
    out.write_text(to_line(PositionEvent("scenario", 0.0, 0.0, x=0.0, y=0.8), 0.0) + "\n" + end_line(1.0) + "\n")
    clock, said = Clock(), []
    source = ReplaySource(out, clock=clock, sleep=clock.sleep, wall=clock, echo=said.append)
    [ev async for ev in source.events()]
    assert said == []


def test_an_existing_capture_is_not_added_to_by_accident(tmp_path: Path) -> None:
    out = tmp_path / "c.jsonl"
    check_new_capture(out)
    out.write_text("")
    check_new_capture(out)
    out.write_text(end_line(1.0) + "\n")
    with pytest.raises(CaptureError, match="--append"):
        check_new_capture(out)
    check_new_capture(out, append=True)


def test_the_commands_refuse_an_existing_capture_unless_append_is_given(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.setitem(SCENARIOS, "blip", lambda: [Step(0.0, (Talker(1, 0.0, 0.8, 1.6),))] * 2)
    live = tmp_path / "live.yaml"
    live.write_text(EXAMPLE.read_text().replace("scenario: walk ", "scenario: blip "))
    out = tmp_path / "c.capture.jsonl"
    base = ["--dry-run", "watch", "--config", str(live), "--capture", str(out)]
    assert cli.main(base) == 0
    before = out.read_text()
    assert cli.main(base) == 2
    assert "already holds a capture" in capsys.readouterr().err
    assert out.read_text() == before
    assert cli.main([*base, "--append"]) == 0
    assert len(read_capture(out)[0]) == 4
    assert cli.main(["capture", "--config", str(live), "--out", str(out)]) == 2
