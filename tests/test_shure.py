import asyncio
from pathlib import Path

import pytest
from conftest import PipeWriter, memory_pipe
from test_bridge import EXAMPLE, Clock

from ec20_voice_steer.config import RoomFrame, SourceConfig, load_config
from ec20_voice_steer.engine import DecisionEngine, Reason
from ec20_voice_steer.events import PositionEvent, Units
from ec20_voice_steer.mocks.shure import EXAMPLE_FRAME, ShureMock, sample_frame
from ec20_voice_steer.scenarios import SCENARIOS, Step, Talker
from ec20_voice_steer.settings import Settings, TargetError
from ec20_voice_steer.sources import Health, ReaderLock, SourceError
from ec20_voice_steer.sources.registry import make_source
from ec20_voice_steer.sources.shure import (
    PORT,
    ShureParseError,
    ShureSource,
    TalkerPosition,
    parse_talker_positions,
    rate_command,
    split_frames,
)

GET = "< GET TALKER_POSITION_RATE >"
SHURE_EXAMPLE = "< SAMPLE TALKER_POSITIONS 1 2 -1524 321 914 0 2 3 123 -321 914 0 >"
"""The two talker example printed in Shure's MXA920 command strings, version 0.5."""


# parsing


def test_shures_printed_example_parses_as_two_talkers() -> None:
    assert parse_talker_positions(SHURE_EXAMPLE) == [
        TalkerPosition(lobe=1, coverage_area=2, x_cm=-1524, y_cm=321, z_cm=914),
        TalkerPosition(lobe=2, coverage_area=3, x_cm=123, y_cm=-321, z_cm=914),
    ]


def test_one_talker_with_automatic_coverage_off_has_coverage_area_zero() -> None:
    assert parse_talker_positions("< SAMPLE TALKER_POSITIONS 4 0 10 -20 250 0 >") == [
        TalkerPosition(4, 0, 10, -20, 250)
    ]


@pytest.mark.parametrize("frame", ["< REP TALKER_POSITION_RATE 00200 >", "< REP ERR >", "< SAMPLE 010 020 030 >", "<>"])
def test_other_frames_are_not_talker_positions(frame: str) -> None:
    assert parse_talker_positions(frame) is None


@pytest.mark.parametrize(
    "frame",
    [
        "< SAMPLE TALKER_POSITIONS >",
        "< SAMPLE TALKER_POSITIONS 1 2 -1524 321 914 >",
        "< SAMPLE TALKER_POSITIONS 1 2 -1524 321 914 0 2 >",
        "< SAMPLE TALKER_POSITIONS 1 2 x 321 914 0 >",
    ],
)
def test_a_talker_positions_frame_with_the_wrong_shape_is_refused(frame: str) -> None:
    with pytest.raises(ShureParseError):
        parse_talker_positions(frame)


def test_frames_are_cut_from_a_stream_and_a_partial_frame_is_kept() -> None:
    frames, rest = split_frames("junk< REP ERR >\r\n< SAMPLE TALKER_POSITIONS 1 0 1 2 3 0 >< SAMPLE TALK")
    assert frames == ["< REP ERR >", "< SAMPLE TALKER_POSITIONS 1 0 1 2 3 0 >"]
    assert rest == "< SAMPLE TALK"
    assert split_frames(rest + "ER_POSITIONS 2 0 4 5 6 0 >")[0] == ["< SAMPLE TALKER_POSITIONS 2 0 4 5 6 0 >"]


def test_the_rate_command_is_the_documented_string() -> None:
    assert rate_command(200) == "< SET TALKER_POSITION_RATE 200 >"


# the room frame


def test_the_default_frame_only_changes_units() -> None:
    assert RoomFrame().to_room(1.0, 2.0, 0.5) == (1.0, 2.0, None)


def test_a_frame_places_the_array_and_turns_distance_down_into_height() -> None:
    frame = RoomFrame(offset_x_m=1.0, offset_y_m=3.0, height_m=3.0)
    assert frame.to_room(0.5, -1.0, 1.4) == pytest.approx((1.5, 2.0, 1.6))


def test_a_quarter_turn_swaps_the_axes() -> None:
    assert RoomFrame(rotation_deg=90).to_room(1.0, 0.0)[:2] == pytest.approx((0.0, 1.0))


def test_a_flip_mirrors_one_axis() -> None:
    assert RoomFrame(flip_x=True).to_room(1.0, 2.0)[:2] == (-1.0, 2.0)


@pytest.mark.parametrize("frame", [RoomFrame(offset_x_m=2, offset_y_m=-1, rotation_deg=37, flip_y=True, height_m=2.7)])
def test_from_room_undoes_to_room(frame: RoomFrame) -> None:
    assert frame.from_room(*frame.to_room(0.4, -1.3, 1.1)) == pytest.approx((0.4, -1.3, 1.1))


# the mock array's frames


def test_the_mock_writes_one_report_for_everyone_talking() -> None:
    step = Step(0.0, (Talker(1, 0.0, 0.8, 1.6), Talker(2, 0.0, 5.0, 1.2)))
    frame = sample_frame(step, EXAMPLE_FRAME)
    assert frame == "< SAMPLE TALKER_POSITIONS 1 0 0 -220 140 0 2 0 0 200 180 0 >"
    assert len(parse_talker_positions(frame) or []) == 2


def test_the_mock_sends_nothing_when_the_room_is_quiet() -> None:
    assert sample_frame(Step(1.0), EXAMPLE_FRAME) is None


# the adapter against the mock, over an in-memory connection


class Bench:
    """A Shure source wired to mock arrays in memory. Each connection the source opens gets the next mock."""

    def __init__(self, *mocks: ShureMock, rate_ms: int = 200) -> None:
        self.clock = Clock()
        self.mocks = list(mocks)
        self.used: list[ShureMock] = []
        self.client_writers: list[PipeWriter] = []
        self.tasks: list[asyncio.Task[None]] = []
        self.said: list[str] = []
        self.source = ShureSource(
            "192.0.2.20",
            rate_ms=rate_ms,
            frame=EXAMPLE_FRAME,
            opener=self.open,
            clock=self.clock,
            wall=self.clock,
            sleep=self.clock.sleep,
            echo=self.said.append,
        )

    async def open(self, host: str, port: int) -> tuple[asyncio.StreamReader, PipeWriter]:
        assert (host, port) == ("192.0.2.20", PORT)
        if not self.mocks:
            raise ConnectionRefusedError
        mock = self.mocks.pop(0)
        self.used.append(mock)
        (client_reader, client_writer), (server_reader, server_writer) = memory_pipe()
        self.client_writers.append(client_writer)
        self.tasks.append(asyncio.create_task(mock.handle(server_reader, server_writer)))
        return client_reader, client_writer

    def mock(self, name: str, **kwargs: object) -> ShureMock:
        return ShureMock(SCENARIOS[name](), sleep=self.clock.sleep, **kwargs)  # type: ignore[arg-type]

    async def take(self, count: int) -> list[PositionEvent]:
        got: list[PositionEvent] = []
        stream = self.source.events()
        async for ev in stream:
            got.append(ev)
            if len(got) == count:
                break
        await stream.aclose()  # type: ignore[attr-defined]
        for task in self.tasks:
            task.cancel()
        return got


async def test_the_source_sets_the_rate_and_reads_positions_in_room_meters() -> None:
    bench = Bench(rate_ms=250)
    bench.mocks.append(bench.mock("walk"))
    events = await bench.take(3)
    assert bench.used[0].received[:2] == ["< GET TALKER_POSITION_RATE >", "< SET TALKER_POSITION_RATE 250 >"]
    assert bench.source.found_rate_ms == 0
    first = events[0]
    assert (first.source, first.talker_id, first.units) == ("shure", 1, Units.CM)
    assert (first.x, first.y, first.z) == pytest.approx((0.0, 0.8, 1.6))
    assert first.raw == "< SAMPLE TALKER_POSITIONS 1 0 0 -220 140 0 >"
    assert bench.source.health is Health.CONNECTED


async def test_talkers_in_one_report_share_one_timestamp() -> None:
    bench = Bench()
    bench.mocks.append(bench.mock("two-talkers"))
    events = await bench.take(14)
    both = [ev for ev in events if ev.raw.count(" 0 ") >= 2 and len(ev.raw.split()) > 10]
    assert len(both) == 4
    assert both[0].monotonic == both[1].monotonic
    assert {both[0].talker_id, both[1].talker_id} == {1, 2}


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("walk", [(1, Reason.TALKER), (2, Reason.TALKER)]),
        ("question", [(1, Reason.TALKER), (3, Reason.TALKER), (1, Reason.TALKER)]),
        ("two-talkers", [(1, Reason.TALKER), (0, Reason.CROSSTALK)]),
        ("silence", [(1, Reason.TALKER), (0, Reason.SILENCE)]),
    ],
)
async def test_each_scenario_through_the_mock_gives_the_same_decisions_as_the_script(
    name: str, expected: list[tuple[int, Reason]]
) -> None:
    bench = Bench()
    bench.mocks.append(bench.mock(name))
    count = sum(len(step.talkers) for step in SCENARIOS[name]())
    cfg = load_config(EXAMPLE)
    engine = DecisionEngine(cfg.engine, cfg.regions)
    decisions = []
    for ev in await bench.take(count):
        decisions += [d for d in (engine.tick(ev.monotonic), engine.feed(ev)) if d is not None]
    if name == "silence":
        decisions += [d for d in [engine.tick(bench.clock() + 10)] if d is not None]
    assert [(d.preset, d.reason) for d in decisions] == expected


async def test_an_error_to_the_first_command_is_answered_by_sending_it_again() -> None:
    bench = Bench()
    bench.mocks.append(bench.mock("walk", answer_first_command_with_error=True))
    assert len(await bench.take(1)) == 1
    assert bench.used[0].received[:3] == [GET] * 2 + ["< SET TALKER_POSITION_RATE 200 >"]


async def test_a_second_error_stops_the_source() -> None:
    bench = Bench()
    (client_reader, client_writer), (_, server_writer) = memory_pipe()

    async def opener(host: str, port: int) -> tuple[asyncio.StreamReader, PipeWriter]:
        server_writer.write(b"< REP ERR >< REP ERR >")
        return client_reader, client_writer

    bench.source.opener = opener
    with pytest.raises(SourceError, match="error"):
        await bench.take(1)
    assert client_writer.closed


async def test_a_different_rate_in_the_reply_stops_the_source() -> None:
    bench = Bench()
    (client_reader, client_writer), (_, server_writer) = memory_pipe()

    async def opener(host: str, port: int) -> tuple[asyncio.StreamReader, PipeWriter]:
        server_writer.write(b"< REP TALKER_POSITION_RATE 00000 >< REP TALKER_POSITION_RATE 01000 >")
        return client_reader, client_writer

    bench.source.opener = opener
    with pytest.raises(SourceError, match="rate"):
        await bench.take(1)


async def test_a_malformed_report_is_counted_and_skipped() -> None:
    bench = Bench()
    (client_reader, client_writer), (_, server_writer) = memory_pipe()

    async def opener(host: str, port: int) -> tuple[asyncio.StreamReader, PipeWriter]:
        server_writer.write(b"< SAMPLE TALKER_POSITIONS 1 0 5 >< SAMPLE TALKER_POSITIONS 1 0 100 -220 140 0 >")
        return client_reader, client_writer

    bench.source.opener = opener
    events = await bench.take(1)
    assert events[0].x == pytest.approx(1.0)
    assert bench.source.unparsed == 1


async def test_a_dropped_connection_is_reopened_and_the_rate_is_set_again() -> None:
    bench = Bench()
    first = ShureMock([Step(0.0, (Talker(1, 0.0, 0.8, 1.6),))], sleep=bench.clock.sleep)
    bench.mocks += [first, bench.mock("walk")]
    stream = bench.source.events()
    got = [await anext(stream)]
    bench.tasks[0].cancel()
    await asyncio.sleep(0)
    got.append(await anext(stream))
    await stream.aclose()  # type: ignore[attr-defined]
    assert len(bench.used) == 2
    assert bench.used[1].received[:2] == [GET, "< SET TALKER_POSITION_RATE 200 >"]
    assert 0.5 in bench.clock.slept
    assert bench.client_writers[0].closed


async def test_a_refused_connection_is_retried_with_backoff() -> None:
    bench = Bench()
    stream = bench.source.events()
    task = asyncio.create_task(anext(stream))
    for _ in range(20):
        await asyncio.sleep(0)
    task.cancel()
    assert bench.clock.slept[:4] == [0.5, 1.0, 2.0, 4.0]
    assert bench.source.health is Health.RECONNECTING


async def test_closing_the_source_is_final() -> None:
    bench = Bench()
    await bench.source.close()
    bench.source._set_health(Health.CONNECTED)
    assert bench.source.health is Health.CLOSED


# building from config and settings


def test_the_shure_source_needs_an_array_address() -> None:
    with pytest.raises(SourceError, match="EC20_STEER_SOURCE_HOST"):
        make_source(SourceConfig(type="shure"), Settings())


def test_the_shure_source_takes_its_address_from_settings_and_its_port_from_the_docs() -> None:
    source = make_source(SourceConfig(type="shure", rate_ms=500), Settings(source_host="192.0.2.20"))
    assert isinstance(source, ShureSource)
    assert (source.host, source.port, source.rate_ms) == ("192.0.2.20", 2202, 500)


def test_a_public_array_address_is_refused_without_echoing_it() -> None:
    with pytest.raises(TargetError) as caught:
        make_source(SourceConfig(type="shure"), Settings(source_host="192.0.3.20"))
    assert "EC20_STEER_SOURCE_HOST" in str(caught.value)
    assert "192.0.3.20" not in str(caught.value)


@pytest.mark.parametrize("rate", [0, 50, 99, 100000])
def test_a_rate_outside_the_documented_range_is_refused(rate: int) -> None:
    with pytest.raises(ValueError):
        SourceConfig(type="shure", rate_ms=rate)


# leaving the array as it was found


async def test_an_array_that_is_already_reporting_keeps_its_rate_and_is_sent_no_set() -> None:
    bench = Bench(rate_ms=250)
    mock = bench.mock("walk")
    mock.rate_ms = 1000
    bench.mocks.append(mock)
    events = await bench.take(2)
    await asyncio.sleep(0)
    assert len(events) == 2
    assert mock.received == [GET]
    assert mock.rate_ms == 1000
    assert (bench.source.found_rate_ms, bench.source.rate_in_use_ms) == (1000, 1000)
    assert bench.said == ["shure: the array's report rate was 1000 ms; used 1000 ms; left the array's rate as it is"]


async def test_reporting_that_was_off_is_turned_on_and_turned_off_again() -> None:
    bench = Bench(rate_ms=250)
    mock = bench.mock("walk")
    bench.mocks.append(mock)
    stream = bench.source.events()
    await anext(stream)
    assert mock.rate_ms == 250
    await stream.aclose()  # type: ignore[attr-defined]
    for _ in range(5):
        await asyncio.sleep(0)
    assert mock.received == [GET, "< SET TALKER_POSITION_RATE 250 >", "< SET TALKER_POSITION_RATE 0 >"]
    assert mock.rate_ms == 0
    assert bench.said == ["shure: the array's report rate was 0 ms; used 250 ms; wrote the old rate back"]
    assert bench.client_writers[0].closed


async def test_force_rate_overrides_the_arrays_rate_and_writes_it_back_afterward() -> None:
    bench = Bench(rate_ms=250)
    bench.source.force_rate = True
    mock = bench.mock("walk")
    mock.rate_ms = 1000
    bench.mocks.append(mock)
    stream = bench.source.events()
    await anext(stream)
    assert mock.rate_ms == 250
    await stream.aclose()  # type: ignore[attr-defined]
    for _ in range(5):
        await asyncio.sleep(0)
    assert mock.received[-1] == "< SET TALKER_POSITION_RATE 1000 >"
    assert mock.rate_ms == 1000


async def test_restoring_can_be_turned_off() -> None:
    bench = Bench(rate_ms=250)
    bench.source.restore_rate = False
    mock = bench.mock("walk")
    bench.mocks.append(mock)
    await bench.take(1)
    await asyncio.sleep(0)
    assert mock.received == [GET, "< SET TALKER_POSITION_RATE 250 >"]
    assert bench.said[-1].endswith("left the array's rate as it is")


async def test_a_rate_set_before_a_dropped_connection_is_still_written_back_at_the_end() -> None:
    """The first connection turns reporting on and then drops. The second finds our own rate on the array and
    keeps it. When the source stops, reporting is turned off again, as it was at the very start."""
    bench = Bench(rate_ms=250)
    first = ShureMock([Step(0.0, (Talker(1, 0.0, 0.8, 1.6),))], sleep=bench.clock.sleep)
    second = bench.mock("walk")
    second.rate_ms = 250
    bench.mocks += [first, second]
    stream = bench.source.events()
    await anext(stream)
    bench.tasks[0].cancel()
    await asyncio.sleep(0)
    bench.client_writers[0].sent.clear()
    await anext(stream)
    assert second.received == [GET]
    await stream.aclose()  # type: ignore[attr-defined]
    for _ in range(5):
        await asyncio.sleep(0)
    assert bench.source.found_rate_ms == 0
    assert second.received[-1] == "< SET TALKER_POSITION_RATE 0 >"


# one reader at a time


def lock(tmp_path: Path, pid: int, running: set[int]) -> ReaderLock:
    return ReaderLock("shure:192.0.2.20:2202", tmp_path, pid=pid, alive=lambda p: p in running)


def test_a_second_reader_is_refused_while_the_first_is_running(tmp_path: Path) -> None:
    running = {100, 200}
    lock(tmp_path, 100, running).acquire()
    with pytest.raises(SourceError, match="already reading this array"):
        lock(tmp_path, 200, running).acquire()


def test_a_lock_left_by_a_reader_that_is_gone_is_taken_over(tmp_path: Path) -> None:
    running = {200}
    lock(tmp_path, 100, running).acquire()
    second = lock(tmp_path, 200, running)
    second.acquire()
    assert second.path.read_text() == "200"


def test_a_reader_releases_only_its_own_lock_and_the_file_name_shows_no_address(tmp_path: Path) -> None:
    running = {100, 200}
    first, second = lock(tmp_path, 100, running), lock(tmp_path, 200, running)
    first.acquire()
    second.release()
    assert first.path.exists()
    first.release()
    assert not first.path.exists()
    assert "192" not in first.path.name
    first.acquire()
    first.acquire()


def test_different_arrays_have_different_locks(tmp_path: Path) -> None:
    other = ReaderLock("shure:192.0.2.21:2202", tmp_path, pid=200, alive=lambda p: True)
    lock(tmp_path, 100, {100, 200}).acquire()
    other.acquire()


async def test_the_source_holds_the_lock_while_connected_and_gives_it_back(tmp_path: Path) -> None:
    bench = Bench()
    bench.source.lock = lock(tmp_path, 100, {100, 200})
    bench.mocks.append(bench.mock("walk"))
    stream = bench.source.events()
    await anext(stream)
    assert bench.source.lock.path.exists()
    with pytest.raises(SourceError, match="already reading"):
        lock(tmp_path, 200, {100, 200}).acquire()
    await stream.aclose()  # type: ignore[attr-defined]
    assert not bench.source.lock.path.exists()


async def test_a_refused_lock_stops_the_source_before_it_connects(tmp_path: Path) -> None:
    lock(tmp_path, 100, {100, 200}).acquire()
    bench = Bench()
    bench.source.lock = lock(tmp_path, 200, {100, 200})
    bench.mocks.append(bench.mock("walk"))
    with pytest.raises(SourceError, match="already reading"):
        await bench.take(1)
    assert bench.used == []


def test_the_built_source_carries_a_lock_and_the_force_setting() -> None:
    cfg = SourceConfig(type="shure", force_rate=True)
    source = make_source(cfg, Settings(source_host="192.0.2.20"))
    assert isinstance(source, ShureSource)
    assert source.force_rate and source.lock is not None
    assert "192" not in source.lock.path.name
