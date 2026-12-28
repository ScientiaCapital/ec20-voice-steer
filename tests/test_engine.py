import random

import pytest

from ec20_voice_steer.engine import Decision, DecisionEngine, EngineConfig, Reason
from ec20_voice_steer.events import PositionEvent, Units
from ec20_voice_steer.regions import Box, Region, Sector

LECTERN = Region(name="lectern", preset=1, shape=Box(x=(-1, 1), y=(0, 1.5)))
BOARD = Region(name="board", preset=2, shape=Box(x=(1, 4), y=(0, 1.5)))
SEATS = Region(name="seats", preset=3, shape=Box(x=(-4, 4), y=(3, 8)))
ROOM = [LECTERN, BOARD, SEATS]
AT_LECTERN, AT_BOARD, AT_SEAT, NOWHERE = (0.0, 0.8), (2.5, 0.8), (0.0, 5.0), (0.0, 2.2)


def make(regions: list[Region] | None = None, **cfg: object) -> DecisionEngine:
    return DecisionEngine(EngineConfig(**cfg), ROOM if regions is None else regions)


def ev(t: float, spot: tuple[float, float], **fields: object) -> PositionEvent:
    return PositionEvent("test", t, 0.0, x=spot[0], y=spot[1], **fields)


def talk(engine: DecisionEngine, spot: tuple[float, float], start: float, seconds: float) -> list[Decision]:
    """One talker at one spot, an event every 100 ms, with the clock ticking between events."""
    out = []
    for i in range(round(seconds * 10)):
        t = start + i / 10
        out += [d for d in (engine.tick(t), engine.feed(ev(t, spot))) if d is not None]
    return out


# region match and dwell


def test_a_talker_who_stays_in_a_region_gets_its_preset_after_the_dwell() -> None:
    engine = make(dwell_ms=800)
    decisions = talk(engine, AT_LECTERN, 0.0, 2.0)
    assert [(d.preset, d.reason, d.region) for d in decisions] == [(1, Reason.TALKER, "lectern")]
    assert decisions[0].at == pytest.approx(0.8)


def test_a_talker_who_leaves_before_the_dwell_changes_nothing() -> None:
    engine = make(dwell_ms=800)
    talk(engine, AT_LECTERN, 0.0, 2.0)
    assert talk(engine, AT_SEAT, 2.0, 0.5) == []
    assert engine.current == 1


def test_the_dwell_starts_over_when_the_talker_comes_back() -> None:
    engine = make(dwell_ms=800, crosstalk_ms=0)
    talk(engine, AT_LECTERN, 0.0, 2.0)
    talk(engine, AT_SEAT, 2.0, 0.5)
    talk(engine, AT_LECTERN, 2.5, 0.2)
    assert talk(engine, AT_SEAT, 2.7, 0.5) == []


def test_a_talker_outside_every_region_changes_nothing() -> None:
    engine = make()
    assert talk(engine, NOWHERE, 0.0, 3.0) == []
    assert engine.current is None


def test_the_first_region_in_the_list_wins_where_two_overlap() -> None:
    wide = Region(name="front", preset=9, shape=Box(x=(-4, 4), y=(0, 2)))
    assert talk(make([LECTERN, wide]), AT_LECTERN, 0.0, 1.5)[0].preset == 1
    assert talk(make([wide, LECTERN]), AT_LECTERN, 0.0, 1.5)[0].preset == 9


def test_angle_only_events_match_sectors() -> None:
    engine = make([Region(name="door", preset=4, shape=Sector(azimuth=(330, 30)))], dwell_ms=0)
    decision = engine.feed(PositionEvent("test", 0.0, 0.0, azimuth_deg=350, units=Units.DEG))
    assert decision is not None and decision.preset == 4


# gates


def test_inactive_events_are_ignored() -> None:
    engine = make(dwell_ms=0)
    assert engine.feed(ev(0.0, AT_LECTERN, active=False)) is None
    assert engine.current is None


def test_events_below_the_level_gate_are_ignored_and_events_with_no_level_pass() -> None:
    engine = make(dwell_ms=0, min_level_db=40)
    assert engine.feed(ev(0.0, AT_LECTERN, level_db=30.0)) is None
    assert engine.feed(ev(0.1, AT_LECTERN)) is not None


def test_the_voice_gate_drops_only_events_marked_as_not_speech() -> None:
    engine = make(dwell_ms=0, require_voice=True)
    assert engine.feed(ev(0.0, AT_LECTERN, voice=False)) is None
    assert engine.feed(ev(0.1, AT_LECTERN, voice=None)) is not None


def test_an_ignored_event_does_not_hold_off_silence() -> None:
    engine = make(dwell_ms=0, silence_ms=2000)
    engine.feed(ev(0.0, AT_LECTERN))
    engine.feed(ev(1.9, AT_LECTERN, active=False))
    decision = engine.tick(2.0)
    assert decision is not None and decision.reason is Reason.SILENCE


# hysteresis


def test_a_talker_just_outside_their_region_stays_in_it() -> None:
    engine = make(hysteresis_m=0.3)
    talk(engine, AT_LECTERN, 0.0, 2.0)
    assert talk(engine, (1.2, 0.8), 2.0, 3.0) == []
    assert engine.current == 1


def test_a_talker_well_outside_their_region_moves_to_the_next_one() -> None:
    engine = make(hysteresis_m=0.3)
    talk(engine, AT_LECTERN, 0.0, 2.0)
    assert [d.preset for d in talk(engine, (1.5, 0.8), 2.0, 3.0)] == [2]


@pytest.mark.parametrize("seed", range(20))
def test_jitter_smaller_than_the_margin_never_flaps(seed: int) -> None:
    """A talker standing on the line between two regions, with position noise, settles on one preset."""
    rng = random.Random(seed)
    engine = make(hysteresis_m=0.3, dwell_ms=rng.choice([0, 300, 800]))
    decisions = []
    for i in range(600):
        spot = (1.0 + rng.uniform(-0.25, 0.25), 0.8 + rng.uniform(-0.25, 0.25))
        decisions += [d for d in (engine.tick(i / 10), engine.feed(ev(i / 10, spot))) if d is not None]
    assert len(decisions) == 1
    assert decisions[0].reason is Reason.TALKER


@pytest.mark.parametrize("seed", range(20))
def test_no_input_makes_recalls_faster_than_the_rate_limit(seed: int) -> None:
    """Random talkers anywhere, at any level, with gaps: recalls are never closer than `min_interval_ms`."""
    rng = random.Random(seed)
    engine = make(
        dwell_ms=rng.choice([0, 200]), min_interval_ms=1000, silence_ms=1500, crosstalk_ms=rng.choice([0, 1500])
    )
    t, decisions = 0.0, []
    for _ in range(2000):
        t += rng.choice([0.0, 0.05, 0.1, 0.2, 2.0])
        spot = (rng.uniform(-5, 5), rng.uniform(-1, 9))
        decisions += [d for d in (engine.tick(t), engine.feed(ev(t, spot, active=rng.random() > 0.1))) if d is not None]
    gaps = [b.at - a.at for a, b in zip(decisions, decisions[1:], strict=False)]
    assert len(decisions) > 10
    assert min(gaps) >= 1.0
    assert all(a.preset != b.preset for a, b in zip(decisions, decisions[1:], strict=False))


# silence


def test_silence_returns_home() -> None:
    engine = make(silence_ms=5000)
    talk(engine, AT_LECTERN, 0.0, 2.0)
    assert engine.tick(6.0) is None
    decision = engine.tick(7.0)
    assert decision == Decision(0, Reason.SILENCE, None, 7.0)
    assert engine.tick(8.0) is None


def test_silence_before_anyone_has_talked_does_nothing() -> None:
    assert make().tick(100.0) is None


def test_a_talker_outside_every_region_does_not_hold_the_shot() -> None:
    engine = make(silence_ms=3000)
    talk(engine, AT_LECTERN, 0.0, 2.0)
    decisions = talk(engine, NOWHERE, 2.0, 5.0)
    assert [d.reason for d in decisions] == [Reason.SILENCE]


@pytest.mark.parametrize("seed", range(10))
def test_silence_returns_home_after_any_conversation(seed: int) -> None:
    rng = random.Random(seed)
    engine = make(silence_ms=4000)
    t = 0.0
    for _ in range(rng.randint(1, 8)):
        seconds = rng.choice([0.5, 1.0, 3.0])
        talk(engine, rng.choice([AT_LECTERN, AT_BOARD, AT_SEAT]), t, seconds)
        t += seconds
    for i in range(1, 100):
        engine.tick(t + i / 10)
    assert engine.current == 0


# more than one talker


def test_two_talkers_in_one_report_return_home() -> None:
    engine = make(silence_ms=60000)
    talk(engine, AT_LECTERN, 0.0, 2.0)
    first, second = engine.feed(ev(2.0, AT_LECTERN)), engine.feed(ev(2.0, AT_SEAT))
    assert first is None
    assert second == Decision(0, Reason.CROSSTALK, None, 2.0)


def test_talkers_trading_lines_return_home() -> None:
    engine = make()
    talk(engine, AT_LECTERN, 0.0, 2.0)
    decisions = []
    for i in range(10):
        t = 2.0 + i * 0.3
        decisions += [d for d in [engine.feed(ev(t, AT_SEAT if i % 2 else AT_LECTERN))] if d is not None]
    assert [d.reason for d in decisions] == [Reason.CROSSTALK]


def test_a_walk_from_one_region_to_the_next_is_not_crosstalk() -> None:
    engine = make()
    decisions = talk(engine, AT_LECTERN, 0.0, 2.0) + talk(engine, AT_BOARD, 2.0, 2.0)
    assert [d.preset for d in decisions] == [1, 2]


def test_one_talker_gets_the_shot_back_after_the_crosstalk_window() -> None:
    engine = make(crosstalk_ms=1500, dwell_ms=800)
    talk(engine, AT_LECTERN, 0.0, 2.0)
    engine.feed(ev(2.0, AT_SEAT))
    engine.feed(ev(2.0, AT_LECTERN))
    assert engine.current == 0
    decisions = talk(engine, AT_LECTERN, 2.1, 4.0)
    assert [d.preset for d in decisions] == [1]
    assert decisions[0].at > 2.0 + 1.5


def test_two_talkers_in_the_same_region_are_not_crosstalk() -> None:
    engine = make()
    talk(engine, AT_LECTERN, 0.0, 2.0)
    assert engine.feed(ev(2.0, (0.5, 0.5))) is None
    assert engine.current == 1


def test_crosstalk_detection_can_be_turned_off() -> None:
    engine = make(crosstalk_ms=0)
    talk(engine, AT_LECTERN, 0.0, 2.0)
    engine.feed(ev(2.0, AT_SEAT))
    engine.feed(ev(2.0, AT_LECTERN))
    assert engine.current == 1


@pytest.mark.parametrize("seed", range(10))
def test_two_talkers_at_once_always_end_at_home(seed: int) -> None:
    rng = random.Random(seed)
    engine = make(silence_ms=60000)
    a, b = rng.sample([AT_LECTERN, AT_BOARD, AT_SEAT], 2)
    talk(engine, a, 0.0, 2.0)
    for i in range(50):
        t = 2.0 + i / 5
        for spot in rng.sample([a, b], 2):
            engine.feed(ev(t, spot))
    assert engine.current == 0


# cooldown and rate limit


def test_a_preset_is_not_returned_to_inside_its_cooldown() -> None:
    engine = make(cooldown_ms=5000, crosstalk_ms=0, min_interval_ms=0)
    talk(engine, AT_LECTERN, 0.0, 2.0)
    talk(engine, AT_SEAT, 2.0, 2.0)
    assert engine.current == 3
    assert talk(engine, AT_LECTERN, 4.0, 2.0) == []
    assert [d.preset for d in talk(engine, AT_LECTERN, 6.0, 2.0)] == [1]


def test_home_is_exempt_from_the_cooldown() -> None:
    engine = make(cooldown_ms=60000, silence_ms=1000, min_interval_ms=0)
    talk(engine, AT_LECTERN, 0.0, 2.0)
    engine.tick(4.0)
    talk(engine, AT_SEAT, 4.0, 2.0)
    assert engine.tick(10.0) == Decision(0, Reason.SILENCE, None, 10.0)


def test_a_change_held_by_the_rate_limit_happens_when_the_limit_passes() -> None:
    engine = make(dwell_ms=0, min_interval_ms=2000, crosstalk_ms=0)
    assert engine.feed(ev(0.0, AT_LECTERN)) is not None
    decisions = talk(engine, AT_SEAT, 0.1, 3.0)
    assert [d.preset for d in decisions] == [3]
    assert decisions[0].at == pytest.approx(2.0)


# per-region dwell and priority


def front_first(**cfg: object) -> DecisionEngine:
    """A lecture room: the lectern and board outrank the seats, and a student must talk for three seconds."""
    regions = [
        LECTERN.model_copy(update={"priority": 1}),
        BOARD.model_copy(update={"priority": 1}),
        SEATS.model_copy(update={"dwell_ms": 3000}),
    ]
    return make(regions, silence_ms=60000, **cfg)


def test_a_region_can_ask_for_a_longer_dwell_than_the_engine() -> None:
    engine = front_first()
    talk(engine, AT_LECTERN, 0.0, 2.0)
    assert talk(engine, AT_SEAT, 2.0, 2.5) == []
    decisions = talk(engine, AT_SEAT, 4.5, 1.0)
    assert [(d.preset, d.at) for d in decisions] == [(3, pytest.approx(5.0))]


def test_a_short_remark_from_the_seats_does_not_take_the_shot() -> None:
    engine = front_first(crosstalk_ms=0)
    talk(engine, AT_LECTERN, 0.0, 2.0)
    talk(engine, AT_SEAT, 2.0, 1.5)
    talk(engine, AT_LECTERN, 3.5, 2.0)
    assert engine.current == 1


def test_the_priority_region_keeps_the_shot_when_two_people_talk_at_once() -> None:
    engine = front_first()
    talk(engine, AT_LECTERN, 0.0, 2.0)
    decisions = []
    for i in range(20):
        for spot in (AT_LECTERN, AT_SEAT):
            decisions += [d for d in [engine.feed(ev(2.0 + i / 5, spot))] if d is not None]
    assert decisions == []
    assert engine.current == 1


def test_the_priority_region_takes_the_shot_back_from_the_seats_at_once() -> None:
    engine = front_first()
    talk(engine, AT_LECTERN, 0.0, 2.0)
    talk(engine, AT_SEAT, 2.0, 4.0)
    assert engine.current == 3
    first, second = engine.feed(ev(6.0, AT_SEAT)), engine.feed(ev(6.0, AT_LECTERN))
    assert first is None
    assert second == Decision(1, Reason.PRIORITY, "lectern", 6.0)


def test_two_priority_regions_talking_at_once_still_go_home() -> None:
    engine = front_first()
    talk(engine, AT_LECTERN, 0.0, 2.0)
    engine.feed(ev(2.0, AT_LECTERN))
    decision = engine.feed(ev(2.0, AT_BOARD))
    assert decision is not None and decision.reason is Reason.CROSSTALK


def test_equal_priorities_behave_as_before() -> None:
    engine = make(silence_ms=60000)
    talk(engine, AT_LECTERN, 0.0, 2.0)
    engine.feed(ev(2.0, AT_LECTERN))
    assert engine.feed(ev(2.0, AT_SEAT)) == Decision(0, Reason.CROSSTALK, None, 2.0)


@pytest.mark.parametrize("seed", range(10))
def test_priority_never_breaks_the_rate_limit(seed: int) -> None:
    rng = random.Random(seed)
    engine = front_first(dwell_ms=0, min_interval_ms=1000)
    t, decisions = 0.0, []
    for _ in range(1500):
        t += rng.choice([0.0, 0.1, 0.2])
        spot = rng.choice([AT_LECTERN, AT_BOARD, AT_SEAT])
        decisions += [d for d in [engine.feed(ev(t, spot))] if d is not None]
    gaps = [b.at - a.at for a, b in zip(decisions, decisions[1:], strict=False)]
    assert len(decisions) >= 2
    assert min(gaps) >= 1.0


# a camera that tracks: go_home off


def test_with_go_home_off_silence_leaves_the_shot_and_the_same_talker_changes_nothing() -> None:
    engine = make(silence_ms=2000, go_home=False)
    assert [d.preset for d in talk(engine, AT_LECTERN, 0.0, 1.5)] == [1]
    assert engine.tick(10.0) is None
    assert engine.current == 1
    assert talk(engine, AT_LECTERN, 10.0, 2.0) == []


def test_with_go_home_off_a_new_region_after_silence_still_takes_the_shot() -> None:
    engine = make(silence_ms=2000, go_home=False)
    talk(engine, AT_LECTERN, 0.0, 1.5)
    engine.tick(10.0)
    assert [d.preset for d in talk(engine, AT_SEAT, 10.0, 2.0)] == [3]


def test_with_go_home_off_two_talkers_at_once_leave_the_shot() -> None:
    engine = make(silence_ms=60000, go_home=False)
    talk(engine, AT_LECTERN, 0.0, 2.0)
    assert engine.feed(ev(2.0, AT_LECTERN)) is None
    assert engine.feed(ev(2.0, AT_SEAT)) is None
    assert engine.current == 1


def test_with_go_home_off_a_priority_region_still_takes_the_shot_back() -> None:
    engine = front_first(go_home=False)
    talk(engine, AT_LECTERN, 0.0, 2.0)
    talk(engine, AT_SEAT, 2.0, 4.0)
    assert engine.current == 3
    engine.feed(ev(6.0, AT_SEAT))
    assert engine.feed(ev(6.0, AT_LECTERN)) == Decision(1, Reason.PRIORITY, "lectern", 6.0)
