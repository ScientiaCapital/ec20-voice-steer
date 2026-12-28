import asyncio
import json
from pathlib import Path

import pytest
from conftest import FAKE_IP, FakeTransport, fake_camera
from test_rest import FakeCamera, set_login, use_camera

from ec20_voice_steer import cli
from ec20_voice_steer.rest import RestError
from ec20_voice_steer.scenarios import SCENARIOS, Step, Talker
from ec20_voice_steer.tracking import ON_TRIES, RETRY_EVERY_S, RETRY_FOR_S, TrackingSwitch
from ec20_voice_steer.visca import Framing, Reply, ReplyKind, ViscaIP

ACK = Reply(ReplyKind.ACK, bytes.fromhex("9041ff"), framed=False)
DONE = Reply(ReplyKind.COMPLETION, bytes.fromhex("9051ff"), framed=False)
REFUSED = Reply(ReplyKind.ERROR, bytes.fromhex("906041ff"), framed=False)
SILENT = Reply(ReplyKind.TIMEOUT, None, framed=False)


class Bench:
    """One camera's VISCA and REST sides with a shared log, so the order of the calls can be checked."""

    def __init__(
        self,
        tracking: str = "on",
        replies: tuple[Reply | BaseException, ...] = (ACK,),
        completion: Reply = DONE,
        fail: tuple[str, ...] = (),
    ) -> None:
        self.tracking, self.replies, self.completion_reply = tracking, list(replies), completion
        self.fail = list(fail)
        self.log: list[str] = []
        self.said: list[str] = []
        self.t = 100.0
        self.waited: float | None = None

    def clock(self) -> float:
        return self.t

    async def sleep(self, seconds: float) -> None:
        self.t += seconds

    def _maybe_fail(self, what: str) -> None:
        if what in self.fail:
            self.fail.remove(what)
            self.log.append(f"{what} failed")
            raise RestError("POST /ai/param: HTTP 500")

    async def get_ai_param(self) -> dict[str, object]:
        self._maybe_fail("read")
        self.log.append("read")
        return {"enable": self.tracking, "mode": "tracking"}

    async def set_tracking(self, enable: bool | None = None, mode: str | None = None) -> None:
        assert mode is None, "the tracking mode must never be sent"
        what = "on" if enable else "off"
        self._maybe_fail(what)
        self.tracking = what
        self.log.append(what)

    async def recall(self, preset: int) -> Reply:
        self.log.append(f"recall {preset}")
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, BaseException):
            raise reply
        return reply

    async def completion(self, timeout_s: float | None = None) -> Reply:
        self.log.append("completion")
        self.waited = timeout_s
        return self.completion_reply

    def switch(self) -> TrackingSwitch:
        return TrackingSwitch(self, self, 10.0, echo=self.said.append, clock=self.clock, sleep=self.sleep)


async def test_tracking_goes_off_for_the_recall_and_on_again_after_the_completion() -> None:
    bench = Bench()
    switch = bench.switch()
    assert await switch.recall(1) is ACK
    assert bench.log == ["read", "off", "recall 1", "completion", "on"]
    assert bench.waited == 10.0
    assert await switch.completion() is DONE
    assert bench.log.count("completion") == 1
    assert not switch.owed and bench.said == []


async def test_tracking_that_was_off_stays_off() -> None:
    bench = Bench(tracking="off")
    switch = bench.switch()
    assert await switch.recall(1) is ACK
    assert bench.log == ["read", "recall 1"]
    assert await switch.completion(5.0) is DONE
    assert bench.waited == 5.0
    assert bench.tracking == "off"


async def test_a_recall_refused_right_after_tracking_goes_off_is_tried_again() -> None:
    bench = Bench(replies=(REFUSED, ACK))
    assert await bench.switch().recall(4) is ACK
    assert bench.log == ["read", "off", "recall 4", "recall 4", "completion", "on"]
    assert bench.t == pytest.approx(100.0 + RETRY_EVERY_S)


async def test_a_recall_that_stays_refused_gives_up_and_tracking_still_comes_back() -> None:
    bench = Bench(replies=(REFUSED,))
    assert await bench.switch().recall(4) is REFUSED
    assert bench.log[-1] == "on" and "completion" not in bench.log
    assert bench.log.count("recall 4") >= RETRY_FOR_S / RETRY_EVERY_S
    assert bench.t - 100.0 == pytest.approx(RETRY_FOR_S, abs=2 * RETRY_EVERY_S)


async def test_a_recall_with_no_reply_is_not_repeated_and_tracking_comes_back() -> None:
    bench = Bench(replies=(SILENT,))
    assert await bench.switch().recall(2) is SILENT
    assert bench.log == ["read", "off", "recall 2", "on"]


async def test_a_missing_completion_does_not_keep_tracking_off() -> None:
    bench = Bench(completion=SILENT)
    switch = bench.switch()
    assert await switch.recall(2) is ACK
    assert bench.log == ["read", "off", "recall 2", "completion", "on"]
    assert await switch.completion() is SILENT
    assert "no completion within 10 s" in bench.said[0]


async def test_when_turning_tracking_on_fails_it_says_so_and_the_next_recall_tries_again() -> None:
    bench = Bench(fail=("on",) * ON_TRIES)
    switch = bench.switch()
    assert await switch.recall(1) is ACK
    assert bench.log[-ON_TRIES:] == ["on failed"] * ON_TRIES
    assert switch.owed and bench.tracking == "off"
    assert len(bench.said) == 1 and "TRACKING IS STILL OFF" in bench.said[0]
    bench.log.clear()
    await switch.recall(2)
    assert bench.log == ["off", "recall 2", "completion", "on"]
    assert not switch.owed and bench.tracking == "on"


async def test_closing_turns_tracking_on_if_it_is_still_owed() -> None:
    bench = Bench(fail=("on",) * ON_TRIES)
    switch = bench.switch()
    await switch.recall(1)
    await switch.close()
    assert bench.tracking == "on" and not switch.owed
    bench.log.clear()
    await switch.close()
    assert bench.log == []


async def test_one_failed_try_at_turning_tracking_on_is_repeated_quietly() -> None:
    bench = Bench(fail=("on",))
    switch = bench.switch()
    await switch.recall(1)
    assert bench.log[-2:] == ["on failed", "on"]
    assert not switch.owed and bench.said == []


async def test_when_tracking_cant_be_turned_off_the_recall_is_still_sent_and_tracking_is_turned_on() -> None:
    bench = Bench(replies=(REFUSED,), fail=("off",))
    assert await bench.switch().recall(1) is REFUSED
    assert bench.log == ["read", "off failed", "recall 1", "on"]
    assert "could not be turned off" in bench.said[0]


async def test_when_tracking_cant_be_read_it_is_left_alone() -> None:
    bench = Bench(fail=("read",))
    assert await bench.switch().recall(1) is ACK
    assert bench.log == ["read failed", "recall 1"]
    assert "left alone" in bench.said[0]


async def test_a_recall_cancelled_in_the_middle_still_turns_tracking_on() -> None:
    bench = Bench(replies=(asyncio.CancelledError(),))
    with pytest.raises(asyncio.CancelledError):
        await bench.switch().recall(1)
    assert bench.log == ["read", "off", "recall 1", "on"]
    assert bench.tracking == "on"


# the commands


TRACKING_ON = {("GET", "/api/v1/ai/param"): (200, {"enable": "on", "mode": "tracking"})}
TRACKING_OFF = {("GET", "/api/v1/ai/param"): (200, {"enable": "off", "mode": "tracking"})}
SWITCHING = """\
source: {type: scenario, scenario: blip}
camera: {switch_tracking: true}
engine: {dwell_ms: 0}
regions:
  - {name: lectern, preset: 1, shape: {kind: box, x: [-1.0, 1.0], y: [0.0, 1.5]}}
"""


def use_visca(monkeypatch: pytest.MonkeyPatch, replies: list[bytes | None]) -> list[FakeTransport]:
    wires: list[FakeTransport] = []
    monkeypatch.setenv("EC20_STEER_COMPLETION_S", "0.01")
    monkeypatch.setenv("EC20_STEER_TIMEOUT_S", "0.01")

    async def fake_open(ip: str, port: int, timeout_s: float, framing: Framing) -> ViscaIP:
        cam, wire = fake_camera(replies, framing=framing)
        wires.append(wire)
        return cam

    monkeypatch.setattr(ViscaIP, "open", staticmethod(fake_open))
    return wires


def rest_calls(camera: FakeCamera) -> list[object]:
    return [json.loads(r.content) if r.content else r.method for r in camera.requests]


@pytest.fixture
def switching(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setitem(SCENARIOS, "blip", lambda: [Step(0.0, (Talker(1, 0.0, 0.8, 1.6),))])
    path = tmp_path / "config.yaml"
    path.write_text(SWITCHING)
    return path


def test_recall_with_switch_tracking_switches_around_the_recall(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    set_login(monkeypatch)
    camera = FakeCamera(TRACKING_ON)
    use_camera(monkeypatch, camera)
    wires = use_visca(monkeypatch, [REFUSED.raw, ACK.raw])
    assert cli.main(["--ip", FAKE_IP, "recall", "2", "--switch-tracking"]) == 0
    assert rest_calls(camera) == ["GET", {"enable": "off"}, {"enable": "on"}]
    assert len(wires[0].sent) == 2 and wires[0].closed
    out = capsys.readouterr().out
    assert "ACK 9041ff" in out and "no completion within" in out


def test_recall_exits_1_when_tracking_could_not_be_turned_on_again(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    set_login(monkeypatch)
    camera = FakeCamera(TRACKING_ON)
    use_camera(monkeypatch, camera)
    use_visca(monkeypatch, [ACK.raw])

    async def set_tracking(self: object, enable: bool | None = None, mode: str | None = None) -> None:
        if enable:
            raise RestError("POST /ai/param: HTTP 500")

    monkeypatch.setattr(cli.Ec20Rest, "set_tracking", set_tracking)
    assert cli.main(["--ip", FAKE_IP, "recall", "2", "--switch-tracking"]) == 1
    assert "TRACKING IS STILL OFF" in capsys.readouterr().out


def test_recall_with_switch_tracking_leaves_tracking_that_is_off(monkeypatch: pytest.MonkeyPatch) -> None:
    set_login(monkeypatch)
    camera = FakeCamera(TRACKING_OFF)
    use_camera(monkeypatch, camera)
    wires = use_visca(monkeypatch, [ACK.raw])
    assert cli.main(["--ip", FAKE_IP, "recall", "2", "--switch-tracking"]) == 0
    assert rest_calls(camera) == ["GET"]
    assert len(wires[0].sent) == 1


def test_a_plain_recall_never_touches_the_rest_api(monkeypatch: pytest.MonkeyPatch) -> None:
    set_login(monkeypatch)
    monkeypatch.setattr(cli.Ec20Rest, "open", staticmethod(lambda *a, **k: pytest.fail("opened the REST API")))
    use_visca(monkeypatch, [ACK.raw])
    assert cli.main(["--ip", FAKE_IP, "recall", "2"]) == 0


@pytest.mark.parametrize("command", [["recall", "2", "--switch-tracking"], ["run", "--config", "CONFIG"]])
def test_switching_without_a_login_stops_before_anything_is_sent(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], switching: Path, command: list[str]
) -> None:
    wires = use_visca(monkeypatch, [ACK.raw])
    assert cli.main(["--ip", FAKE_IP, *[str(switching) if c == "CONFIG" else c for c in command]]) == 2
    assert wires == []
    assert "no REST login" in capsys.readouterr().err


def test_run_switches_tracking_when_the_config_asks_for_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], switching: Path
) -> None:
    set_login(monkeypatch)
    camera = FakeCamera(TRACKING_ON)
    use_camera(monkeypatch, camera)
    use_visca(monkeypatch, [ACK.raw])
    assert (
        cli.main(["--ip", FAKE_IP, "run", "--config", str(switching), "--log", str(switching.parent / "run.log")]) == 0
    )
    assert rest_calls(camera) == ["GET", {"enable": "off"}, {"enable": "on"}]
    assert "preset=1 reason=talker in region region=lectern reply=ok" in capsys.readouterr().out


def test_a_dry_run_says_tracking_would_be_switched_and_contacts_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], switching: Path
) -> None:
    monkeypatch.setattr(cli.Ec20Rest, "open", staticmethod(lambda *a, **k: pytest.fail("opened the REST API")))
    wires = use_visca(monkeypatch, [ACK.raw])
    assert cli.main(["--dry-run", "run", "--config", str(switching), "--log", str(switching.parent / "run.log")]) == 0
    assert wires == []
    assert "tracking would be turned off" in capsys.readouterr().out
