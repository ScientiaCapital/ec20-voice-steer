from pathlib import Path

import pytest
from conftest import fake_camera

from ec20_voice_steer import cli
from ec20_voice_steer.scenarios import SCENARIOS, Step, Talker
from ec20_voice_steer.visca import Framing, Reply, ReplyKind, ViscaIP

ACK = bytes.fromhex("9041ff")


def test_help_lists_commands(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    out = capsys.readouterr().out
    for name in ("version", "save", "recall", "home", "route"):
        assert name in out


def test_preset_255_is_refused_before_anything_is_sent(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        cli.main(["--ip", "192.0.2.10", "recall", "255"])
    assert info.value.code == 2
    assert "preset must be 0-254" in capsys.readouterr().err


def test_no_address_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["version"]) == 2
    assert "EC20_STEER_IP" in capsys.readouterr().err


@pytest.mark.parametrize(("replies", "code"), [([ACK], 0), ([None], 1)])
def test_recall_exit_code_follows_reply(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], replies: list[bytes | None], code: int
) -> None:
    monkeypatch.setenv("EC20_STEER_COMPLETION_S", "0.01")
    monkeypatch.setenv("EC20_STEER_TIMEOUT_S", "0.01")
    holder: dict[str, object] = {}

    async def fake_open(ip: str, port: int, timeout_s: float, framing: Framing) -> ViscaIP:
        cam, wire = fake_camera(replies, framing=framing)
        holder["wire"] = wire
        await cam.reset_sequence()
        return cam

    monkeypatch.setattr(ViscaIP, "open", staticmethod(fake_open))
    assert cli.main(["--ip", "192.0.2.10", "recall", "2"]) == code
    assert holder["wire"].closed  # type: ignore[attr-defined]
    assert ("ACK" if code == 0 else "timeout") in capsys.readouterr().out


def test_a_refused_recall_exits_1_and_says_what_to_check(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def fake_open(ip: str, port: int, timeout_s: float, framing: Framing) -> ViscaIP:
        return fake_camera([bytes.fromhex("906041ff")], framing=framing)[0]

    monkeypatch.setattr(ViscaIP, "open", staticmethod(fake_open))
    assert cli.main(["--ip", "192.0.2.10", "recall", "2"]) == 1
    out = capsys.readouterr().out
    assert "ERROR 906041ff" in out
    assert "refused the recall" in out


opened_framing: list[tuple[Framing, int]] = []


def record_open(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    opened: list[str] = []
    opened_framing.clear()
    monkeypatch.setenv("EC20_STEER_COMPLETION_S", "0.01")
    monkeypatch.setenv("EC20_STEER_TIMEOUT_S", "0.01")

    async def fake_open(ip: str, port: int, timeout_s: float, framing: Framing) -> ViscaIP:
        opened.append(ip)
        cam, _ = fake_camera([ACK], framing=framing)
        opened_framing.append((framing, port))
        await cam.reset_sequence()
        return cam

    monkeypatch.setattr(ViscaIP, "open", staticmethod(fake_open))
    return opened


@pytest.mark.parametrize(
    ("address", "reason"),
    [
        ("224.0.0.1", "multicast"),
        ("ff02::1", "multicast"),
        ("255.255.255.255", "broadcast"),
        ("0.0.0.0", "unspecified"),
        ("::", "unspecified"),
        ("not-an-address", "not an IP address"),
    ],
)
def test_non_unicast_target_is_refused_before_anything_is_sent(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], address: str, reason: str
) -> None:
    opened = record_open(monkeypatch)
    assert cli.main(["--ip", address, "--allow-public", "recall", "2"]) == 2
    assert opened == []
    assert reason in capsys.readouterr().err


def test_env_target_is_checked_too(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    opened = record_open(monkeypatch)
    monkeypatch.setenv("EC20_STEER_IP", "255.255.255.255")
    assert cli.main(["recall", "2"]) == 2
    assert opened == []
    assert "broadcast" in capsys.readouterr().err


PUBLIC_IP = "192.0.3.10"
"""Just past TEST-NET-1, so `ipaddress` calls it public. ViscaIP.open is faked: nothing is ever sent to it."""


def test_public_target_needs_allow_public(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    opened = record_open(monkeypatch)
    assert cli.main(["--ip", PUBLIC_IP, "recall", "2"]) == 2
    assert opened == []
    assert "--allow-public" in capsys.readouterr().err


def test_public_target_is_allowed_with_the_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    opened = record_open(monkeypatch)
    assert cli.main(["--ip", PUBLIC_IP, "--allow-public", "recall", "2"]) == 0
    assert opened == [PUBLIC_IP]


@pytest.mark.parametrize("address", ["192.0.2.10", "10.0.0.5", "fe80::1"])
def test_private_target_needs_no_flag(monkeypatch: pytest.MonkeyPatch, address: str) -> None:
    opened = record_open(monkeypatch)
    assert cli.main(["--ip", address, "recall", "2"]) == 0
    assert opened == [address]


# run and the dry run


BLIP = (
    "source: {type: scenario, scenario: blip}\n"
    "engine: {dwell_ms: 0}\n"
    "regions:\n  - {name: lectern, preset: 1, shape: {kind: box, x: [-1, 1], y: [0, 1.5]}}\n"
)


@pytest.fixture
def blip(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A config whose scenario is one talker at the lectern for a moment, so `run` ends at once."""
    monkeypatch.setitem(SCENARIOS, "blip", lambda: [Step(0.0, (Talker(1, 0.0, 0.8, 1.6),))])
    path = tmp_path / "config.yaml"
    path.write_text(BLIP)
    return path


def test_dry_run_prints_the_decision_and_opens_no_camera(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], blip: Path
) -> None:
    opened = record_open(monkeypatch)
    assert cli.main(["--ip", "192.0.2.10", "--dry-run", "run", "--config", str(blip)]) == 0
    assert opened == []
    out = capsys.readouterr().out
    assert "preset=1 reason=talker in region region=lectern" in out
    assert "dry run, nothing sent" in out


def test_dry_run_needs_no_camera_address(capsys: pytest.CaptureFixture[str], blip: Path) -> None:
    assert cli.main(["--dry-run", "run", "--config", str(blip)]) == 0
    assert "preset=1" in capsys.readouterr().out


@pytest.mark.parametrize("command", [["recall", "2"], ["save", "2"], ["home"], ["version"]])
def test_dry_run_sends_nothing_for_the_one_shot_commands(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], command: list[str]
) -> None:
    opened = record_open(monkeypatch)
    assert cli.main(["--ip", "192.0.2.10", "--dry-run", *command]) == 0
    assert opened == []
    assert f"dry run: {command[0]} not sent" in capsys.readouterr().out


def test_run_recalls_through_the_camera(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], blip: Path
) -> None:
    opened = record_open(monkeypatch)
    assert cli.main(["--ip", "192.0.2.10", "run", "--config", str(blip)]) == 0
    assert opened == ["192.0.2.10"]
    assert "preset=1 reason=talker in region region=lectern reply=ok" in capsys.readouterr().out


def test_run_without_a_camera_address_exits_2(capsys: pytest.CaptureFixture[str], blip: Path) -> None:
    assert cli.main(["run", "--config", str(blip)]) == 2
    assert "EC20_STEER_IP" in capsys.readouterr().err


def test_a_bad_config_exits_2_before_a_camera_is_opened(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    opened = record_open(monkeypatch)
    assert cli.main(["--ip", "192.0.2.10", "run", "--config", str(tmp_path / "missing.yaml")]) == 2
    assert opened == []
    assert "can't read the config file" in capsys.readouterr().err


def test_an_unknown_source_type_exits_2(capsys: pytest.CaptureFixture[str], blip: Path) -> None:
    blip.write_text(BLIP.replace("type: scenario", "type: theremin"))
    assert cli.main(["--dry-run", "run", "--config", str(blip)]) == 2
    assert "source.type must be one of" in capsys.readouterr().err


# bench probes


@pytest.mark.parametrize(
    ("flags", "env_port", "expected"),
    [
        ([], None, (Framing.RAW, 1259)),
        (["--raw"], None, (Framing.RAW, 1259)),
        (["--raw", "--port", "52381"], None, (Framing.RAW, 52381)),
        ([], "9000", (Framing.RAW, 9000)),
        (["--port", "9001"], "9000", (Framing.RAW, 9001)),
        (["--header"], None, (Framing.HEADER, 52381)),
        (["--header"], "9000", (Framing.HEADER, 52381)),
        (["--header", "--port", "9001"], None, (Framing.HEADER, 9001)),
    ],
)
def test_the_framing_and_port_follow_the_flags_and_the_setting(
    monkeypatch: pytest.MonkeyPatch, flags: list[str], env_port: str | None, expected: tuple[Framing, int]
) -> None:
    record_open(monkeypatch)
    if env_port:
        monkeypatch.setenv("EC20_STEER_PORT", env_port)
    cli.main(["--ip", "192.0.2.10", *flags, "version"])
    assert opened_framing == [expected]


def test_raw_and_header_together_are_refused(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--raw", "--header", "version"])
    assert "not allowed with" in capsys.readouterr().err


def record_completion_waits(monkeypatch: pytest.MonkeyPatch, reply: bytes) -> list[float | None]:
    waits: list[float | None] = []

    async def fake_open(ip: str, port: int, timeout_s: float, framing: Framing) -> ViscaIP:
        cam, _ = fake_camera([reply], framing=framing)

        async def completion(timeout_s: float | None = None) -> Reply:
            waits.append(timeout_s)
            return Reply(ReplyKind.TIMEOUT, None)

        monkeypatch.setattr(cam, "completion", completion)
        return cam

    monkeypatch.setattr(ViscaIP, "open", staticmethod(fake_open))
    return waits


@pytest.mark.parametrize(("flags", "wait"), [([], 10.0), (["--timeout", "3"], 10.0), (["--timeout", "12"], 12.0)])
def test_a_recall_waits_longer_for_its_completion_and_says_when_none_came(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], flags: list[str], wait: float
) -> None:
    waits = record_completion_waits(monkeypatch, ACK)
    assert cli.main(["--ip", "192.0.2.10", *flags, "recall", "2"]) == 0
    assert waits == [wait]
    assert f"no completion within {wait:g} s" in capsys.readouterr().out


def test_an_answered_inquiry_waits_for_nothing_more(monkeypatch: pytest.MonkeyPatch) -> None:
    waits = record_completion_waits(monkeypatch, bytes.fromhex("90500052ff"))
    assert cli.main(["--ip", "192.0.2.10", "version"]) == 0
    assert waits == []


def test_position_prints_pan_and_tilt_from_the_reply(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    reply = bytes.fromhex("9050" + "00000102" + "0f0f0f0e" + "ff")

    async def fake_open(ip: str, port: int, timeout_s: float, framing: Framing) -> ViscaIP:
        cam, _ = fake_camera([reply], framing=framing)
        await cam.reset_sequence()
        return cam

    monkeypatch.setattr(ViscaIP, "open", staticmethod(fake_open))
    assert cli.main(["--ip", "192.0.2.10", "position"]) == 0
    assert "pan 18 tilt -2" in capsys.readouterr().out


def test_moveto_takes_negative_positions(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    record_open(monkeypatch)
    assert cli.main(["--ip", "192.0.2.10", "moveto", "--", "-100", "50"]) == 0
    assert "ACK" in capsys.readouterr().out


def test_probe_tcp_prints_the_result_and_opens_no_udp_camera(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    opened = record_open(monkeypatch)
    seen: list[tuple[str, int]] = []

    async def fake_probe(ip: str, port: int, timeout_s: float) -> str:
        seen.append((ip, port))
        return "connection refused or unreachable"

    monkeypatch.setattr(cli, "probe_tcp", fake_probe)
    assert cli.main(["--ip", "192.0.2.10", "probe-tcp"]) == 0
    assert seen == [("192.0.2.10", 5678)]
    assert opened == []
    assert "tcp port 5678: connection refused or unreachable" in capsys.readouterr().out


def test_probe_tcp_refuses_a_public_address(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--ip", "192.0.3.10", "probe-tcp"]) == 2
    assert "public address" in capsys.readouterr().err


def test_watch_prints_each_position_and_each_decision_and_opens_no_camera(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], blip: Path
) -> None:
    opened = record_open(monkeypatch)
    assert cli.main(["--ip", "192.0.2.10", "watch", "--config", str(blip)]) == 0
    assert opened == []
    out = capsys.readouterr().out
    assert "in lectern (preset 1)" in out
    assert ">>> " in out and "dry run, nothing sent" in out
