import json
from collections.abc import AsyncIterator

import pytest
from test_bridge import EXAMPLE, Clock

from ec20_voice_steer.config import RoomFrame, SourceConfig, load_config
from ec20_voice_steer.engine import DecisionEngine, Reason
from ec20_voice_steer.events import Units
from ec20_voice_steer.mocks.nureva import event_data, stream_lines
from ec20_voice_steer.scenarios import SCENARIOS, Step, Talker
from ec20_voice_steer.settings import Settings
from ec20_voice_steer.sources import Health, SourceError
from ec20_voice_steer.sources.nureva import NurevaSource, parse_sound_location, sse_data
from ec20_voice_steer.sources.registry import make_source

FRAME = RoomFrame()
DOCUMENTED = {
    "azimuth": 12,
    "powerLevel": 52,
    "time": 1,
    "coordinates": {"x": -1200, "y": 3400},
    "triggeredZones": [],
    "version": 2,
    "flags": {"powerZeroedReason": 0, "speakerActive": False, "voiceAmpModeActive": False, "voiceDetected": True},
}
"""An event with the field names Nureva documents. The values are made up."""


def parse(payload: object) -> object:
    return parse_sound_location(json.dumps(payload), FRAME, 5.0, 6.0)


async def lines(*text: str) -> AsyncIterator[str]:
    for line in text:
        yield line


# server-sent events


async def test_an_event_is_delivered_at_the_blank_line() -> None:
    got = [d async for d in sse_data(lines("data: one\n", "\n", ": a comment\n", "event: x\n", "data:two\r\n", "\r\n"))]
    assert got == ["one", "two"]


async def test_data_lines_of_one_event_are_joined_and_an_unfinished_event_is_dropped() -> None:
    got = [d async for d in sse_data(lines("data: {\n", 'data: "a": 1}\n', "\n", "data: cut off\n"))]
    assert got == ['{\n"a": 1}']


# one event


def test_coordinates_in_millimeters_become_room_meters_and_the_level_is_kept() -> None:
    ev = parse(DOCUMENTED)
    assert ev is not None
    assert (ev.x, ev.y, ev.z) == (-1.2, 3.4, None)
    assert (ev.level_db, ev.voice, ev.active, ev.units) == (52.0, True, True, Units.MM)
    assert (ev.monotonic, ev.wall, ev.talker_id) == (5.0, 6.0, None)


def test_the_azimuth_field_is_not_used() -> None:
    assert parse(DOCUMENTED | {"azimuth": 999}).azimuth_deg is None  # type: ignore[union-attr]


def test_a_power_level_of_zero_marks_the_event_inactive() -> None:
    assert parse(DOCUMENTED | {"powerLevel": 0}).active is False  # type: ignore[union-attr]


def test_an_event_without_flags_has_an_unknown_voice() -> None:
    payload = {"coordinates": {"x": 0, "y": 1000}, "powerLevel": 45}
    assert parse(payload).voice is None  # type: ignore[union-attr]
    assert parse(payload | {"flags": {"voiceDetected": "yes"}}).voice is None  # type: ignore[union-attr]


def test_the_fields_are_found_one_level_inside_a_wrapper() -> None:
    ev = parse({"soundLocation": DOCUMENTED})
    assert ev is not None and ev.y == 3.4


def test_the_frame_places_the_bar_in_the_room() -> None:
    frame = RoomFrame(offset_x_m=2.0, offset_y_m=1.0, flip_x=True)
    ev = parse_sound_location(json.dumps(DOCUMENTED), frame, 0.0, 0.0)
    assert ev is not None and (ev.x, ev.y) == pytest.approx((3.2, 4.4))


@pytest.mark.parametrize(
    "payload",
    [
        {"powerLevel": 50},
        {"coordinates": {"x": 1, "y": 2}},
        {"coordinates": {"x": "1", "y": 2}, "powerLevel": 50},
        {"coordinates": {"x": 1}, "powerLevel": 50},
        {"coordinates": [1, 2], "powerLevel": 50},
        {"coordinates": {"x": 1, "y": 2}, "powerLevel": "loud"},
        {"coordinates": {"x": True, "y": 2}, "powerLevel": 50},
        [1, 2, 3],
        "text",
    ],
)
def test_anything_else_is_not_a_position(payload: object) -> None:
    assert parse(payload) is None


def test_text_that_is_not_json_is_not_a_position() -> None:
    assert parse_sound_location("not json", FRAME, 0.0, 0.0) is None


# the mock stream


def test_the_mock_writes_only_documented_fields() -> None:
    data = json.loads(event_data(Step(0.0, (Talker(1, 0.5, 2.0, 1.6),)), FRAME, 0))
    assert data == {"coordinates": {"x": 500, "y": 2000}, "powerLevel": 55, "flags": {"voiceDetected": True}}
    assert set(data) <= set(DOCUMENTED)


def test_the_mock_reports_one_talker_at_a_time_and_a_zero_level_in_a_quiet_room() -> None:
    both = Step(0.0, (Talker(1, 0.0, 1.0, 1.6), Talker(2, 0.0, 5.0, 1.2)))
    assert json.loads(event_data(both, FRAME, 0))["coordinates"]["y"] == 1000
    assert json.loads(event_data(both, FRAME, 1))["coordinates"]["y"] == 5000
    assert json.loads(event_data(Step(1.0), FRAME, 0))["powerLevel"] == 0


# the source against the mock


def source_for(name: str) -> tuple[NurevaSource, Clock]:
    clock = Clock()
    source = NurevaSource(lambda: stream_lines(SCENARIOS[name](), sleep=clock.sleep), clock=clock, wall=clock)
    return source, clock


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("walk", [(1, Reason.TALKER), (2, Reason.TALKER)]),
        ("question", [(1, Reason.TALKER), (3, Reason.TALKER), (1, Reason.TALKER)]),
        ("two-talkers", [(1, Reason.TALKER), (0, Reason.CROSSTALK)]),
        ("silence", [(1, Reason.TALKER), (0, Reason.SILENCE)]),
    ],
)
async def test_each_scenario_through_the_mock_stream_gives_the_expected_decisions(
    name: str, expected: list[tuple[int, Reason]]
) -> None:
    source, clock = source_for(name)
    cfg = load_config(EXAMPLE)
    engine = DecisionEngine(cfg.engine, cfg.regions)
    decisions = []
    async for ev in source.events():
        decisions += [d for d in (engine.tick(ev.monotonic), engine.feed(ev)) if d is not None]
    decisions += [d for d in [engine.tick(clock())] if d is not None]
    assert [(d.preset, d.reason) for d in decisions] == expected
    assert source.health is Health.CONNECTED


async def test_data_that_is_not_a_sound_location_is_counted_and_skipped() -> None:
    async def stream() -> AsyncIterator[str]:
        for line in ('data: {"hello": 1}\n', "\n", f"data: {json.dumps(DOCUMENTED)}\n", "\n"):
            yield line

    source = NurevaSource(stream)
    events = [ev async for ev in source.events()]
    assert len(events) == 1
    assert source.unparsed == 1


def test_the_nureva_source_refuses_to_build_until_the_login_details_are_known() -> None:
    with pytest.raises(SourceError, match="waiting on the login details"):
        make_source(SourceConfig(type="nureva"), Settings(source_host="192.0.2.30"))
