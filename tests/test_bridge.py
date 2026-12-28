import asyncio
from pathlib import Path

import pytest

from ec20_voice_steer.config import BridgeConfig, ConfigError, SourceConfig, load_config
from ec20_voice_steer.engine import DecisionEngine, Reason
from ec20_voice_steer.events import PositionEvent
from ec20_voice_steer.scenarios import SCENARIOS
from ec20_voice_steer.settings import Settings
from ec20_voice_steer.sources import Health, SourceError, backoff_delays, reconnecting
from ec20_voice_steer.sources.registry import SOURCES, make_source, register
from ec20_voice_steer.sources.scenario import ScenarioSource
from ec20_voice_steer.steer import DRY_RUN, Steerer, describe, run_bridge
from ec20_voice_steer.visca import Reply, ReplyKind

EXAMPLE = Path(__file__).parent.parent / "config.example.yaml"
MOCK_SHURE = Path(__file__).parent.parent / "config.mock-shure.yaml"


class Clock:
    """A clock that only moves when something sleeps on it, so a ten second scenario runs in no time."""

    def __init__(self) -> None:
        self.t = 100.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.t

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.t += seconds
        await asyncio.sleep(0)


class FakeCam:
    def __init__(self, kind: ReplyKind = ReplyKind.ACK) -> None:
        self.kind = kind
        self.recalled: list[int] = []

    async def recall(self, preset: int) -> Reply:
        self.recalled.append(preset)
        raw = bytes.fromhex("906041ff") if self.kind is ReplyKind.ERROR else None
        return Reply(self.kind, raw, framed=False)


async def play(name: str, cam: FakeCam | None = None) -> tuple[Steerer, list[str]]:
    cfg = load_config(EXAMPLE)
    clock, lines = Clock(), []
    source = ScenarioSource(SCENARIOS[name](), clock=clock, sleep=clock.sleep, wall=clock)
    steerer = Steerer(cam, echo=lines.append)
    await run_bridge(source, DecisionEngine(cfg.engine, cfg.regions), steerer, clock=clock)
    assert source.health is Health.CLOSED
    return steerer, lines


# the scenarios, through the example config, as a dry run


async def test_the_walk_moves_from_the_lectern_preset_to_the_board_preset() -> None:
    steerer, _ = await play("walk")
    assert [(d.preset, d.region) for d in steerer.decisions] == [(1, "lectern"), (2, "board")]


async def test_a_student_question_gets_the_seats_preset_and_then_the_lectern_again() -> None:
    steerer, _ = await play("question")
    assert [d.preset for d in steerer.decisions] == [1, 3, 1]


async def test_two_talkers_at_once_go_home() -> None:
    steerer, _ = await play("two-talkers")
    assert [(d.preset, d.reason) for d in steerer.decisions] == [(1, Reason.TALKER), (0, Reason.CROSSTALK)]


async def test_silence_goes_home() -> None:
    steerer, _ = await play("silence")
    assert [(d.preset, d.reason) for d in steerer.decisions] == [(1, Reason.TALKER), (0, Reason.SILENCE)]


# the steerer


async def test_a_dry_run_prints_each_decision_and_says_nothing_was_sent() -> None:
    _, lines = await play("walk")
    assert len(lines) == 2
    assert all(DRY_RUN in line for line in lines)
    assert "preset=2 reason=talker in region region=board" in lines[1]


async def test_with_a_camera_each_decision_is_one_recall() -> None:
    cam = FakeCam()
    _, lines = await play("question", cam)
    assert cam.recalled == [1, 3, 1]
    assert all(line.endswith("reply=ok") for line in lines)


async def test_a_timeout_is_reported_and_the_run_goes_on() -> None:
    cam = FakeCam(ReplyKind.TIMEOUT)
    _, lines = await play("walk", cam)
    assert cam.recalled == [1, 2]
    assert all(line.endswith("reply=timeout") for line in lines)


async def test_a_refused_recall_is_not_reported_as_ok() -> None:
    _, lines = await play("walk", FakeCam(ReplyKind.ERROR))
    assert all(line.endswith("reply=refused (906041ff)") for line in lines)


async def test_decisions_are_appended_to_the_log(tmp_path: Path) -> None:
    cfg = load_config(EXAMPLE)
    clock = Clock()
    source = ScenarioSource(SCENARIOS["walk"](), clock=clock, sleep=clock.sleep, wall=clock)
    log = tmp_path / "bench" / "run.log"
    await run_bridge(source, DecisionEngine(cfg.engine, cfg.regions), Steerer(None, log, echo=lambda _: None), clock)
    assert len(log.read_text().splitlines()) == 2


async def test_a_source_that_fails_stops_the_bridge_and_is_still_closed() -> None:
    class Broken(ScenarioSource):
        async def events(self):  # type: ignore[no-untyped-def]
            raise SourceError("gone")
            yield

    source = Broken([])
    cfg = load_config(EXAMPLE)
    with pytest.raises(SourceError):
        await run_bridge(source, DecisionEngine(cfg.engine, cfg.regions), Steerer(None, echo=lambda _: None))
    assert source.health is Health.CLOSED


# the registry


def test_the_scenario_source_is_built_from_its_config() -> None:
    source = make_source(SourceConfig(type="scenario", scenario="walk"), Settings())
    assert isinstance(source, ScenarioSource)


def test_an_unknown_source_type_is_refused_with_the_known_types() -> None:
    with pytest.raises(SourceError, match="scenario"):
        make_source(SourceConfig(type="theremin"), Settings())


def test_an_unknown_scenario_is_refused() -> None:
    with pytest.raises(SourceError, match="walk"):
        make_source(SourceConfig(type="scenario", scenario="earthquake"), Settings())


def test_a_source_type_can_be_registered_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("ec20_voice_steer.sources.registry.SOURCES", dict(SOURCES))
    register("extra", SOURCES["scenario"])
    with pytest.raises(SourceError, match="already registered"):
        register("extra", SOURCES["scenario"])


# reconnect


def test_backoff_doubles_up_to_the_cap() -> None:
    delays = backoff_delays(0.5, 4.0)
    assert [next(delays) for _ in range(6)] == [0.5, 1.0, 2.0, 4.0, 4.0, 4.0]


async def test_a_dropped_session_is_reopened_with_growing_waits_that_reset_after_an_event() -> None:
    clock = Clock()
    script: list[list[PositionEvent] | type[Exception]] = [
        ConnectionRefusedError,
        ConnectionRefusedError,
        [PositionEvent("test", 1.0, 0.0)],
        ConnectionResetError,
        [PositionEvent("test", 2.0, 0.0)],
    ]
    health: list[Health] = []

    async def session():  # type: ignore[no-untyped-def]
        step = script.pop(0)
        if not isinstance(step, list):
            raise step
        for item in step:
            yield item

    got = []
    async for item in reconnecting(session, health.append, sleep=clock.sleep, first_s=0.5, max_s=30.0):
        got.append(item.monotonic)
        if len(got) == 2:
            break
    assert got == [1.0, 2.0]
    assert clock.slept == [0.5, 1.0, 0.5, 1.0]
    assert health == [
        Health.RECONNECTING,
        Health.RECONNECTING,
        Health.CONNECTED,
        Health.RECONNECTING,
        Health.RECONNECTING,
        Health.CONNECTED,
    ]


async def test_an_error_that_is_not_a_network_error_is_not_retried() -> None:
    async def session():  # type: ignore[no-untyped-def]
        raise ValueError("a bug, not a dropped connection")
        yield

    with pytest.raises(ValueError):
        async for _ in reconnecting(session, lambda _: None, sleep=Clock().sleep):
            pass


# the config file


def test_the_mock_shure_config_is_the_example_with_a_shure_source() -> None:
    example, mock = load_config(EXAMPLE), load_config(MOCK_SHURE)
    assert mock.source.type == "shure"
    assert mock.engine == example.engine
    assert mock.regions == example.regions


def test_the_example_config_loads_and_holds_no_address() -> None:
    cfg = load_config(EXAMPLE)
    assert isinstance(cfg, BridgeConfig)
    assert [r.name for r in cfg.regions] == ["lectern", "board", "seats"]
    assert "192." not in EXAMPLE.read_text()


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(text)
    return path


VALID = (
    "source: {type: scenario, scenario: walk}\n"
    "regions:\n  - {name: a, preset: 1, shape: {kind: box, x: [0, 1], y: [0, 1]}}\n"
)


def test_a_minimal_config_gets_the_default_thresholds(tmp_path: Path) -> None:
    cfg = load_config(write(tmp_path, VALID))
    assert cfg.engine.dwell_ms == 800
    assert cfg.engine.home_preset == 0


def test_a_missing_config_file_is_a_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="can't read"):
        load_config(tmp_path / "nope.yaml")


def test_broken_yaml_is_a_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not valid YAML"):
        load_config(write(tmp_path, "source: [unclosed"))


def test_an_invalid_value_is_named_by_field_and_its_value_is_not_echoed(tmp_path: Path) -> None:
    text = VALID.replace("preset: 1", "preset: 999") + "engine: {dwell_ms: -5}\n"
    with pytest.raises(ConfigError) as caught:
        load_config(write(tmp_path, text))
    message = str(caught.value)
    assert "regions.0.preset" in message
    assert "engine.dwell_ms" in message
    assert "999" not in message


def test_an_unknown_key_is_refused_so_a_typo_is_not_silently_ignored(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="hostname"):
        load_config(write(tmp_path, VALID.replace("scenario: walk", "scenario: walk, hostname: mic")))


def test_duplicate_region_names_are_refused(tmp_path: Path) -> None:
    text = VALID + "  - {name: a, preset: 2, shape: {kind: box, x: [2, 3], y: [0, 1]}}\n"
    with pytest.raises(ConfigError, match="unique"):
        load_config(write(tmp_path, text))


def test_a_config_with_no_regions_loads_so_a_new_room_can_be_calibrated(tmp_path: Path) -> None:
    assert load_config(write(tmp_path, "source: {type: scenario}\nregions: []\n")).regions == []
    assert load_config(write(tmp_path, "source: {type: scenario}\n")).regions == []


# the live view


def test_a_position_is_described_with_its_region() -> None:
    cfg = load_config(EXAMPLE)
    engine = DecisionEngine(cfg.engine, cfg.regions)
    ev = PositionEvent("test", 0.0, 0.0, talker_id=2, x=0.0, y=0.8, z=1.6, level_db=52.0)
    assert describe(ev, engine) == "talker 2  x   0.00  y   0.80  z  1.60  52 dB  in lectern (preset 1)"


def test_a_position_outside_every_region_and_an_angle_are_described() -> None:
    cfg = load_config(EXAMPLE)
    engine = DecisionEngine(cfg.engine, cfg.regions)
    assert describe(PositionEvent("test", 0.0, 0.0, x=0.0, y=2.2), engine).endswith("outside every region")
    angle = describe(PositionEvent("test", 0.0, 0.0, azimuth_deg=270.0, elevation_deg=40.0), engine)
    assert angle == "talker  azimuth 270.0  elevation  40.0  outside every region"


def test_an_ignored_event_says_why_it_might_be() -> None:
    cfg = load_config(EXAMPLE)
    engine = DecisionEngine(cfg.engine, cfg.regions)
    line = describe(PositionEvent("test", 0.0, 0.0, x=0.0, y=0.8, active=False), engine)
    assert line.endswith("ignored: inactive, too quiet, or not speech")


def test_showing_a_region_does_not_change_what_the_engine_decides() -> None:
    cfg = load_config(EXAMPLE)
    shown, plain = DecisionEngine(cfg.engine, cfg.regions), DecisionEngine(cfg.engine, cfg.regions)
    out = []
    for i in range(30):
        ev = PositionEvent("test", i / 10, 0.0, x=0.0 if i < 15 else 2.5, y=0.8)
        describe(ev, shown)
        out.append((shown.feed(ev), plain.feed(ev)))
    assert all(a == b for a, b in out)
    assert shown.current == 2


async def test_the_bridge_calls_on_event_for_every_event_before_deciding() -> None:
    cfg = load_config(EXAMPLE)
    clock, seen = Clock(), []
    source = ScenarioSource(SCENARIOS["walk"](), clock=clock, sleep=clock.sleep, wall=clock)
    steerer = Steerer(None, echo=lambda line: seen.append("decision"))
    engine = DecisionEngine(cfg.engine, cfg.regions)
    await run_bridge(source, engine, steerer, clock=clock, on_event=lambda ev: seen.append("event"))
    assert seen.count("event") == 45
    assert seen.count("decision") == 2
    assert seen[:5] == ["event"] * 5


async def test_stopping_the_reconnect_loop_runs_the_sessions_cleanup_at_once() -> None:
    cleaned: list[str] = []

    async def session():  # type: ignore[no-untyped-def]
        try:
            while True:
                yield PositionEvent("test", 1.0, 0.0)
        finally:
            cleaned.append("done")

    stream = reconnecting(session, lambda _: None, sleep=Clock().sleep)
    await anext(stream)
    await stream.aclose()  # type: ignore[attr-defined]
    assert cleaned == ["done"]


# a recall that takes seconds, as one that switches tracking does


class ListSource:
    """Hands over every event at once, as if they had queued up behind a slow recall."""

    def __init__(self, events: list[PositionEvent]) -> None:
        self._events = events

    async def connect(self) -> None:
        pass

    async def events(self):  # type: ignore[no-untyped-def]
        for ev in self._events:
            yield ev

    async def close(self) -> None:
        pass


class SlowCam(FakeCam):
    def __init__(self, clock: Clock, done_at: list[float]) -> None:
        super().__init__()
        self.clock, self.done_at = clock, done_at

    async def recall(self, preset: int) -> Reply:
        reply = await super().recall(preset)
        if self.done_at:
            self.clock.t = self.done_at.pop(0)
        return reply


LECTERN_SPOT, BOARD_SPOT, SEAT_SPOT = (0.0, 0.8), (2.5, 0.8), (0.0, 5.0)


def talking(*turns: tuple[float, tuple[float, float]]) -> list[PositionEvent]:
    """Each turn is two seconds at one spot, an event every 100 ms, on the test clock that starts at 100."""
    return [
        PositionEvent("test", 100.0 + start + i / 10, 0.0, x=spot[0], y=spot[1])
        for start, spot in turns
        for i in range(20)
    ]


async def steer_slowly(events: list[PositionEvent], done_at: list[float]) -> SlowCam:
    cfg, clock = load_config(EXAMPLE), Clock()
    cam = SlowCam(clock, done_at)
    engine = DecisionEngine(cfg.engine, cfg.regions)
    await run_bridge(ListSource(events), engine, Steerer(cam, echo=lambda _: None), clock=clock)  # type: ignore[arg-type]
    return cam


async def test_decisions_that_queued_up_behind_a_slow_recall_are_not_replayed() -> None:
    events = talking((0.0, LECTERN_SPOT), (2.0, SEAT_SPOT), (4.0, BOARD_SPOT), (6.0, BOARD_SPOT))
    cam = await steer_slowly(events, [105.75, 108.5])
    assert cam.recalled == [1, 2]


async def test_a_talker_who_left_and_came_back_during_a_slow_recall_moves_nothing() -> None:
    events = talking((0.0, LECTERN_SPOT), (2.0, SEAT_SPOT), (4.0, LECTERN_SPOT), (6.0, LECTERN_SPOT))
    cam = await steer_slowly(events, [105.75])
    assert cam.recalled == [1]


async def test_a_decision_left_over_when_the_source_ends_is_still_sent() -> None:
    cam = await steer_slowly(talking((0.0, LECTERN_SPOT), (2.0, SEAT_SPOT)), [105.0, 106.0])
    assert cam.recalled == [1, 3]


def test_switching_tracking_is_off_unless_the_config_asks_for_it(tmp_path: Path) -> None:
    assert load_config(EXAMPLE).camera.switch_tracking is False
    path = tmp_path / "config.yaml"
    path.write_text(EXAMPLE.read_text() + "\ncamera:\n  switch_tracking: true\n")
    assert load_config(path).camera.switch_tracking is True
    path.write_text(EXAMPLE.read_text() + "\ncamera:\n  swich_tracking: true\n")
    with pytest.raises(ConfigError, match="camera.swich_tracking"):
        load_config(path)
