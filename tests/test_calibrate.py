import random
from pathlib import Path

import pytest
from test_bridge import EXAMPLE, Clock

from ec20_voice_steer import cli
from ec20_voice_steer.calibrate import CalibrateError, collect, region_from, summarize, updated_config, write_region
from ec20_voice_steer.config import ConfigError, load_config
from ec20_voice_steer.events import PositionEvent, Units
from ec20_voice_steer.regions import Box, Region, Sector
from ec20_voice_steer.scenarios import SCENARIOS, Step, Talker
from ec20_voice_steer.sources import Health
from ec20_voice_steer.sources.scenario import ScenarioSource


def at(x: float, y: float, **fields: object) -> PositionEvent:
    return PositionEvent("test", 0.0, 0.0, x=x, y=y, **fields)


def angle(azimuth: float, elevation: float | None = None) -> PositionEvent:
    return PositionEvent("test", 0.0, 0.0, azimuth_deg=azimuth, elevation_deg=elevation, units=Units.DEG)


# collecting


async def test_collect_stops_at_the_sample_count_and_closes_the_source() -> None:
    clock = Clock()
    source = ScenarioSource(SCENARIOS["walk"](), clock=clock, sleep=clock.sleep, wall=clock)
    samples = await collect(source, 5)
    assert len(samples) == 5
    assert source.health is Health.CLOSED
    assert clock.t - 100.0 == pytest.approx(0.8)


async def test_collect_skips_events_the_gate_refuses() -> None:
    steps = [Step(0.0, (Talker(1, 0, 0, 0),)), Step(0.2, (Talker(2, 5, 5, 0),)), Step(0.4, (Talker(1, 0, 0, 0),))]
    clock = Clock()
    source = ScenarioSource(steps, clock=clock, sleep=clock.sleep, wall=clock)
    samples = await collect(source, 2, accepts=lambda ev: ev.talker_id == 1)
    assert [ev.talker_id for ev in samples] == [1, 1]


async def test_collect_returns_what_it_got_when_the_source_ends_early() -> None:
    clock = Clock()
    source = ScenarioSource(SCENARIOS["silence"](), clock=clock, sleep=clock.sleep, wall=clock)
    assert len(await collect(source, 1000)) == 10


# center and spread


def test_the_center_is_the_mean_and_the_spread_is_the_standard_deviation() -> None:
    summary = summarize([at(1.0, 2.0), at(3.0, 2.0)])
    assert (summary.count, summary.angular) == (2, False)
    assert summary.center == pytest.approx((2.0, 2.0))
    assert summary.spread == pytest.approx((1.0, 0.0))


def test_angles_on_both_sides_of_zero_average_to_zero() -> None:
    summary = summarize([angle(350, 40), angle(10, 50)])
    assert summary.angular
    assert summary.center[0] % 360 == pytest.approx(0.0, abs=1e-9)
    assert summary.center[1] == pytest.approx(45.0)
    assert summary.spread == pytest.approx((10.0, 5.0))


def test_azimuth_alone_is_enough_for_an_angular_summary() -> None:
    summary = summarize([angle(90), angle(100)])
    assert summary.center[0] == pytest.approx(95.0)
    assert not summary.has_second_axis


def test_no_samples_is_an_error_that_says_what_to_check() -> None:
    with pytest.raises(CalibrateError, match="nobody was heard"):
        summarize([])


def test_samples_that_mix_positions_and_angles_are_refused() -> None:
    with pytest.raises(CalibrateError, match="mix"):
        summarize([at(1.0, 2.0), angle(90)])


# sizing the region


def test_a_still_talker_gets_a_box_of_the_minimum_size() -> None:
    region = region_from(summarize([at(1.0, 2.0)] * 10), "lectern", 1)
    assert region == Region(name="lectern", preset=1, shape=Box(x=(0.5, 1.5), y=(1.5, 2.5)))


def test_a_restless_talker_gets_a_box_two_deviations_wide() -> None:
    region = region_from(summarize([at(0.0, 0.0), at(2.0, 0.0)]), "aisle", 2)
    assert region.shape == Box(x=(-1.0, 3.0), y=(-0.5, 0.5))


def test_angles_give_a_sector_that_can_pass_through_zero() -> None:
    region = region_from(summarize([angle(355, 40), angle(5, 40)]), "door", 4)
    assert region.shape == Sector(azimuth=(350.0, 10.0), elevation=(30.0, 50.0))
    assert region.contains(angle(0, 40))
    assert not region.contains(angle(180, 40))


def test_a_sector_without_elevation_samples_has_no_elevation_range() -> None:
    region = region_from(summarize([angle(90), angle(90)]), "door", 4)
    assert region.shape == Sector(azimuth=(80.0, 100.0))


@pytest.mark.parametrize("seed", range(10))
def test_the_region_contains_nearly_every_sample_it_was_made_from(seed: int) -> None:
    rng = random.Random(seed)
    cx, cy = rng.uniform(-3, 3), rng.uniform(0, 8)
    samples = [at(cx + rng.gauss(0, 0.4), cy + rng.gauss(0, 0.4)) for _ in range(200)]
    region = region_from(summarize(samples), "seat", 3)
    assert sum(region.contains(ev) for ev in samples) >= 170


# writing the config file


def test_a_new_region_is_added_and_the_rest_of_the_file_still_loads(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(EXAMPLE.read_text())
    region = Region(name="door", preset=4, shape=Box(x=(3.0, 4.0), y=(6.0, 7.0)))
    backup = write_region(path, region)
    cfg = load_config(path)
    assert [r.name for r in cfg.regions] == ["lectern", "board", "seats", "door"]
    assert cfg.regions[3] == region
    assert cfg.engine == load_config(EXAMPLE).engine
    assert backup.name == "config.yaml.bak"
    assert backup.read_text() == EXAMPLE.read_text()


def test_a_region_with_the_same_name_is_replaced_in_place() -> None:
    region = Region(name="board", preset=7, shape=Sector(azimuth=(350, 10)))
    text = updated_config(EXAMPLE.read_text(), region)
    assert text.count("name: board") == 1
    assert "preset: 7" in text
    assert text.index("name: lectern") < text.index("name: board") < text.index("name: seats")


def test_a_file_that_would_not_load_afterwards_is_not_written(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("engine: {dwell_ms: -5}\n")
    with pytest.raises(ConfigError, match="nothing was written"):
        write_region(path, Region(name="door", preset=4, shape=Box(x=(3, 4), y=(6, 7))))
    assert path.read_text() == "engine: {dwell_ms: -5}\n"
    assert not (tmp_path / "config.yaml.bak").exists()


def test_a_config_that_is_not_a_mapping_is_refused() -> None:
    with pytest.raises(ConfigError, match="mapping"):
        updated_config("- just\n- a list\n", Region(name="door", preset=4, shape=Box(x=(3, 4), y=(6, 7))))


# the command


@pytest.fixture
def standing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A config whose scenario is someone standing at one spot, with no waits between samples."""
    monkeypatch.setitem(SCENARIOS, "standing", lambda: [Step(0.0, (Talker(1, 3.0, 6.0, 1.6),))] * 30)
    path = tmp_path / "config.yaml"
    path.write_text(EXAMPLE.read_text().replace("scenario: walk ", "scenario: standing "))
    return path


def test_calibrate_writes_the_region_and_opens_no_camera(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], standing: Path
) -> None:
    from test_cli import record_open

    opened = record_open(monkeypatch)
    assert cli.main(["calibrate", "--config", str(standing), "--region", "door", "--preset", "4"]) == 0
    assert opened == []
    assert load_config(standing).regions[-1] == Region(name="door", preset=4, shape=Box(x=(2.5, 3.5), y=(5.5, 6.5)))
    out = capsys.readouterr().out
    assert "25 samples, center 3.00, 6.00 m" in out
    assert "config.yaml.bak" in out


def test_calibrate_dry_run_prints_the_region_and_leaves_the_file_alone(
    capsys: pytest.CaptureFixture[str], standing: Path
) -> None:
    before = standing.read_text()
    assert cli.main(["--dry-run", "calibrate", "--config", str(standing), "--region", "door", "--preset", "4"]) == 0
    assert standing.read_text() == before
    assert not standing.with_name("config.yaml.bak").exists()
    out = capsys.readouterr().out
    assert "region door: preset 4" in out
    assert "the config file was not changed" in out


def test_calibrate_gives_up_when_nobody_is_heard(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], standing: Path
) -> None:
    monkeypatch.setitem(SCENARIOS, "standing", lambda: [Step(60.0)])
    before = standing.read_text()
    args = ["calibrate", "--config", str(standing), "--region", "door", "--preset", "4", "--wait", "0.05"]
    assert cli.main(args) == 2
    assert "nothing was written" in capsys.readouterr().err
    assert standing.read_text() == before


def test_calibrate_can_name_another_source_type(capsys: pytest.CaptureFixture[str], standing: Path) -> None:
    args = ["calibrate", "--config", str(standing), "--source", "shure", "--region", "door", "--preset", "4"]
    assert cli.main(args) == 2
    assert "EC20_STEER_SOURCE_HOST" in capsys.readouterr().err


def test_the_first_region_of_a_new_room_can_be_calibrated_into_a_config_with_none(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.setitem(SCENARIOS, "standing", lambda: [Step(0.0, (Talker(1, 3.0, 6.0, 1.6),))] * 30)
    path = tmp_path / "config.yaml"
    path.write_text("source: {type: scenario, scenario: standing}\n")
    assert cli.main(["--dry-run", "run", "--config", str(path)]) == 2
    assert "has no regions yet" in capsys.readouterr().err
    assert cli.main(["watch", "--config", str(path)]) == 0
    assert "outside every region" in capsys.readouterr().out
    assert cli.main(["calibrate", "--config", str(path), "--region", "door", "--preset", "4"]) == 0
    assert [r.name for r in load_config(path).regions] == ["door"]
    assert cli.main(["--dry-run", "run", "--config", str(path)]) == 0
