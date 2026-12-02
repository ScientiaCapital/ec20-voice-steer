import asyncio
import json

import pytest
from test_bridge import Clock

from ec20_voice_steer.config import SourceConfig
from ec20_voice_steer.engine import DecisionEngine, EngineConfig, Reason
from ec20_voice_steer.events import PositionEvent, Units
from ec20_voice_steer.mocks.sennheiser import EXAMPLE_FRAME, SennheiserMock, angles, notifications
from ec20_voice_steer.regions import Region, Sector
from ec20_voice_steer.scenarios import BOARD, LECTERN, SCENARIOS, SEAT, Step, Talker
from ec20_voice_steer.settings import Settings
from ec20_voice_steer.sources import Health, SourceError
from ec20_voice_steer.sources.registry import make_source
from ec20_voice_steer.sources.sennheiser import PORT, RENEW_S, SUBSCRIBE, SennheiserSource, is_error, parse_beam

SECTORS = [
    Region(name="lectern", preset=1, shape=Sector(azimuth=(250, 290))),
    Region(name="board", preset=2, shape=Sector(azimuth=(300, 340))),
    Region(name="seats", preset=3, shape=Sector(azimuth=(60, 120))),
]
"""The sectors in the comment at the end of config.example.yaml."""


# the messages


def test_the_subscription_is_the_documented_json() -> None:
    expected = '{"osc":{"state":{"subscribe":[{"m":{"beam":{"azimuth":null}}},{"m":{"beam":{"elevation":null}}}]}}}'
    assert SUBSCRIBE.decode() == expected


def test_the_documented_notifications_parse() -> None:
    assert parse_beam(b'{"m":{"beam":{"azimuth":231}}}') == ("azimuth", 231.0)
    assert parse_beam(b'{"m":{"beam":{"elevation":42}}}') == ("elevation", 42.0)


@pytest.mark.parametrize(
    "data",
    [
        b"not json",
        b"\xff\xfe",
        b"[1,2]",
        b'{"m":{"beam":{}}}',
        b'{"m":{"beam":{"azimuth":null}}}',
        b'{"m":{"beam":{"azimuth":true}}}',
        b'{"m":{"beam":"north"}}',
        b'{"m":[]}',
        SUBSCRIBE,
    ],
)
def test_anything_else_is_not_a_beam_notification(data: bytes) -> None:
    assert parse_beam(data) is None


def test_a_message_with_an_error_under_osc_is_an_error_whatever_its_shape() -> None:
    assert is_error(b'{"osc":{"error":[{"anything":310}]}}')
    assert is_error(b'{"osc":{"error":"x"}}')
    assert not is_error(b'{"m":{"beam":{"azimuth":1}}}')
    assert not is_error(b"not json")


# the mock's angles


def test_the_mock_points_the_beam_at_each_spot_in_the_example_room() -> None:
    assert angles(Talker(1, *LECTERN), EXAMPLE_FRAME)[0] == 270
    assert angles(Talker(1, *BOARD), EXAMPLE_FRAME)[0] == 319
    assert angles(Talker(1, *SEAT), EXAMPLE_FRAME)[0] == 90
    assert 0 < angles(Talker(1, *SEAT), EXAMPLE_FRAME)[1] < 90


def test_the_mock_sends_azimuth_then_elevation_and_nothing_in_a_quiet_room() -> None:
    sent = notifications(Step(0.0, (Talker(1, *LECTERN),)), EXAMPLE_FRAME, 0)
    assert [next(iter(json.loads(d)["m"]["beam"])) for d in sent] == ["azimuth", "elevation"]
    assert notifications(Step(1.0), EXAMPLE_FRAME, 0) == []


# the source against the mock, joined in memory


class Wire:
    """Both ends of a UDP exchange with no socket: what one side sends, the other receives."""

    def __init__(self, mock: SennheiserMock) -> None:
        self.mock = mock
        self.inbox: asyncio.Queue[bytes] = asyncio.Queue()
        self.sent: list[bytes] = []
        self.closed = False
        mock.connection_made(self)  # type: ignore[arg-type]

    def sendto(self, data: bytes, addr: tuple[str, int] | None = None) -> None:
        if addr == ("client", 0):
            self.inbox.put_nowait(data)
        else:
            self.sent.append(data)
            self.mock.datagram_received(data, ("client", 0))

    def close(self) -> None:
        self.closed = True


def bench(name: str) -> tuple[SennheiserSource, Wire, Clock]:
    """The renewal timer gets its own clock. On a shared one, each renewal would move the scenario's time."""
    clock, renewals = Clock(), Clock()
    wire = Wire(SennheiserMock(SCENARIOS[name](), sleep=clock.sleep))

    async def opener(host: str, port: int) -> tuple[Wire, asyncio.Queue[bytes]]:
        assert (host, port) == ("192.0.2.50", PORT)
        return wire, wire.inbox

    source = SennheiserSource("192.0.2.50", opener=opener, clock=clock, wall=clock, sleep=renewals.sleep)
    source.renewals = renewals  # type: ignore[attr-defined]
    return source, wire, clock


async def take(source: SennheiserSource, count: int) -> list[PositionEvent]:
    got: list[PositionEvent] = []
    stream = source.events()
    async for ev in stream:
        got.append(ev)
        if len(got) == count:
            break
    await stream.aclose()  # type: ignore[attr-defined]
    return got


async def test_the_source_subscribes_and_pairs_azimuth_with_elevation() -> None:
    source, wire, _ = bench("walk")
    events = await take(source, 3)
    assert wire.sent[0] == SUBSCRIBE
    first = events[0]
    assert (first.azimuth_deg, first.units, first.x, first.active) == (270.0, Units.DEG, None, True)
    assert first.elevation_deg is not None and 0 < first.elevation_deg < 90
    assert source.health is Health.CONNECTED
    assert wire.closed


async def test_no_event_is_sent_until_both_angles_are_known() -> None:
    source, wire, _ = bench("silence")
    wire.inbox.put_nowait(b'{"m":{"beam":{"azimuth":10}}}')
    wire.inbox.put_nowait(b'{"m":{"beam":{"azimuth":20}}}')
    wire.inbox.put_nowait(b'{"m":{"beam":{"elevation":30}}}')
    events = await take(source, 1)
    assert (events[0].azimuth_deg, events[0].elevation_deg) == (20.0, 30.0)


async def test_the_subscription_is_renewed_on_a_timer() -> None:
    source, wire, _ = bench("walk")
    await take(source, 40)
    assert wire.sent.count(SUBSCRIBE) >= 2
    assert set(source.renewals.slept) == {RENEW_S}  # type: ignore[attr-defined]
    assert wire.mock.subscriptions == wire.sent.count(SUBSCRIBE)


async def test_an_error_message_is_answered_by_subscribing_again() -> None:
    source, wire, _ = bench("silence")
    wire.inbox.put_nowait(b'{"osc":{"error":[{"code":310}]}}')
    wire.inbox.put_nowait(b"junk")
    await take(source, 1)
    assert source.errors == 1
    assert source.unparsed == 1
    assert wire.sent[:2] == [SUBSCRIBE, SUBSCRIBE]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("walk", [(1, Reason.TALKER), (2, Reason.TALKER)]),
        ("question", [(1, Reason.TALKER), (3, Reason.TALKER), (1, Reason.TALKER)]),
        ("two-talkers", [(1, Reason.TALKER), (0, Reason.CROSSTALK)]),
    ],
)
async def test_each_scenario_through_the_mock_gives_the_expected_decisions_with_sectors(
    name: str, expected: list[tuple[int, Reason]]
) -> None:
    source, _, _ = bench(name)
    engine = DecisionEngine(EngineConfig(), SECTORS)
    count = 2 * sum(1 for step in SCENARIOS[name]() if step.talkers) - 1
    decisions = []
    for ev in await take(source, count):
        decisions += [d for d in (engine.tick(ev.monotonic), engine.feed(ev)) if d is not None]
    assert [(d.preset, d.reason) for d in decisions] == expected


async def test_a_quiet_room_sends_nothing_so_silence_is_noticed_by_the_clock() -> None:
    source, _, clock = bench("silence")
    engine = DecisionEngine(EngineConfig(), SECTORS)
    for ev in await take(source, 19):
        engine.feed(ev)
    assert engine.current == 1
    decision = engine.tick(clock() + 10)
    assert decision is not None and decision.reason is Reason.SILENCE


# building


def test_the_sennheiser_source_needs_an_array_address() -> None:
    with pytest.raises(SourceError, match="EC20_STEER_SOURCE_HOST"):
        make_source(SourceConfig(type="sennheiser"), Settings())


def test_the_sennheiser_source_uses_the_documented_port() -> None:
    source = make_source(SourceConfig(type="sennheiser"), Settings(source_host="192.0.2.50"))
    assert isinstance(source, SennheiserSource)
    assert source.port == 45
