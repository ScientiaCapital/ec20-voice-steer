import asyncio

import pytest
from conftest import PipeWriter, memory_pipe
from test_bridge import Clock

from ec20_voice_steer.config import SourceConfig
from ec20_voice_steer.mocks.yamaha import YamahaMock
from ec20_voice_steer.settings import Settings
from ec20_voice_steer.sources import Health, SourceError
from ec20_voice_steer.sources.registry import make_source
from ec20_voice_steer.sources.yamaha import PORT, RENEW_S, YamahaSource, phi_deg, start_command, theta_deg

# the angle tables in the spec


@pytest.mark.parametrize(("raw", "degrees"), [(0x00, -180.0), (0x01, -178.0), (0x5A, 0.0), (0x5B, 2.0), (0xB4, 180.0)])
def test_phi_runs_from_minus_180_to_180_in_2_degree_steps(raw: int, degrees: float) -> None:
    assert phi_deg(raw) == degrees


@pytest.mark.parametrize(("raw", "degrees"), [(0x00, 0.0), (0x01, 0.5), (0x5A, 45.0), (0xB4, 90.0)])
def test_theta_runs_from_0_to_90_in_half_degree_steps(raw: int, degrees: float) -> None:
    assert theta_deg(raw) == degrees


@pytest.mark.parametrize("raw", [0xB5, 0xFF, -1])
def test_reserved_values_are_refused(raw: int) -> None:
    with pytest.raises(ValueError):
        phi_deg(raw)
    with pytest.raises(ValueError):
        theta_deg(raw)


def test_the_start_command_ends_in_a_line_feed() -> None:
    assert start_command(40) == b"mtrstart RM:BeamDirection 40\n"


@pytest.mark.parametrize("interval", [0, 10001])
def test_an_interval_outside_the_documented_range_is_refused(interval: int) -> None:
    with pytest.raises(ValueError):
        start_command(interval)


# the session against the mock


class Bench:
    def __init__(self, extra: bytes = b"") -> None:
        self.clock, self.mock, self.lines = Clock(), YamahaMock(), []
        self.extra = extra
        self.tasks: list[asyncio.Task[None]] = []
        self.client: list[PipeWriter] = []
        self.source = YamahaSource("192.0.2.40", opener=self.open, sleep=self.clock.sleep, echo=self.lines.append)

    async def open(self, host: str, port: int) -> tuple[asyncio.StreamReader, PipeWriter]:
        assert (host, port) == ("192.0.2.40", PORT)
        (client_reader, client_writer), (server_reader, server_writer) = memory_pipe()
        self.client.append(client_writer)
        server_writer.write(self.extra)
        self.tasks.append(asyncio.create_task(self.mock.handle(server_reader, server_writer)))
        return client_reader, client_writer

    async def run(self, turns: int = 30) -> None:
        """Let the session run for a while. It yields no events, so it is cancelled, not drained."""
        stream = self.source.events()
        task = asyncio.create_task(anext(stream))
        for _ in range(turns):
            await asyncio.sleep(0)
        task.cancel()
        for t in self.tasks:
            t.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


async def test_the_source_starts_the_meter_and_the_array_answers_ok() -> None:
    bench = Bench()
    await bench.run()
    assert bench.mock.received[0] == "mtrstart RM:BeamDirection 200"
    assert bench.source.started
    assert bench.source.health is Health.CONNECTED


async def test_the_meter_is_asked_for_again_before_it_would_stop() -> None:
    bench = Bench()
    await bench.run()
    assert len(bench.mock.received) >= 3
    assert set(bench.mock.received) == {"mtrstart RM:BeamDirection 200"}
    assert set(bench.clock.slept) == {RENEW_S}
    assert RENEW_S < 10


async def test_notify_lines_are_counted_and_printed_and_give_no_events() -> None:
    bench = Bench(extra=b"NOTIFY mtr RM:BeamDirection raw placeholder\n\nsomething else\n")
    await bench.run()
    assert bench.source.notifies == 1
    assert bench.source.other_lines == 1
    assert bench.lines == [
        "yamaha: NOTIFY mtr RM:BeamDirection raw placeholder",
        "yamaha, not understood: something else",
    ]


async def test_the_connection_is_closed_when_the_session_ends() -> None:
    bench = Bench()
    await bench.run()
    await asyncio.sleep(0)
    assert bench.client[0].closed


async def test_the_mock_answers_stop_and_counts_heartbeats() -> None:
    mock = YamahaMock()
    (client_reader, client_writer), (server_reader, server_writer) = memory_pipe()
    task = asyncio.create_task(mock.handle(server_reader, server_writer))
    client_writer.write(b"\nmtrstop RM:BeamDirection\n")
    assert await client_reader.readline() == b"OK mtrstop RM:BeamDirection\n"
    assert mock.heartbeats == 1
    client_writer.close()
    await task


# building


def test_the_yamaha_source_needs_an_array_address() -> None:
    with pytest.raises(SourceError, match="EC20_STEER_SOURCE_HOST"):
        make_source(SourceConfig(type="yamaha"), Settings())


def test_the_yamaha_source_uses_the_documented_port() -> None:
    source = make_source(SourceConfig(type="yamaha", rate_ms=100), Settings(source_host="192.0.2.40"))
    assert isinstance(source, YamahaSource)
    assert (source.port, source.interval_ms) == (49280, 100)
