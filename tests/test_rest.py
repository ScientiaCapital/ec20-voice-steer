import asyncio
import json
import ssl

import httpx
import pytest
from conftest import FAKE_IP

from ec20_voice_steer import cli
from ec20_voice_steer.rest import Ec20Rest, Position, RestError
from ec20_voice_steer.visca import Framing

CHALLENGE = 'Digest realm="ec20", nonce="abc123", qop="auth", algorithm=MD5'
USER, PASSWORD = "bench-user", "bench-secret"


class FakeCamera:
    """Answers like the REST API: a Digest challenge first, then the endpoint. Records each signed-in request."""

    def __init__(self, replies: dict[tuple[str, str], tuple[int, object]] | None = None) -> None:
        self.requests: list[httpx.Request] = []
        self.replies = replies or {}
        self.opened_with: dict[str, bool] = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if not request.headers.get("authorization", "").startswith("Digest "):
            return httpx.Response(401, headers={"www-authenticate": CHALLENGE})
        self.requests.append(request)
        status, body = self.replies.get((request.method, request.url.path), (200, None))
        return httpx.Response(status, json=body) if body is not None else httpx.Response(status)


def api(camera: FakeCamera) -> Ec20Rest:
    return Ec20Rest.open(FAKE_IP, USER, PASSWORD, 1.0, transport=httpx.MockTransport(camera))


async def test_signs_in_with_digest_and_reads_tracking() -> None:
    camera = FakeCamera({("GET", "/api/v1/ai/param"): (200, {"enable": "off", "mode": "zone"})})
    client = api(camera)
    try:
        assert await client.get_ai_param() == {"enable": "off", "mode": "zone"}
    finally:
        await client.close()
    assert len(camera.requests) == 1
    assert PASSWORD not in camera.requests[0].headers["authorization"]


async def test_set_tracking_sends_strings_and_only_the_fields_given() -> None:
    camera = FakeCamera()
    client = api(camera)
    try:
        await client.set_tracking(enable=True)
        await client.set_tracking(enable=False, mode="zone")
        await client.set_tracking(mode="tracking")
    finally:
        await client.close()
    assert [json.loads(r.content) for r in camera.requests] == [
        {"enable": "on"},
        {"enable": "off", "mode": "zone"},
        {"mode": "tracking"},
    ]
    assert all(r.url.path == "/api/v1/ai/param" and r.method == "POST" for r in camera.requests)


async def test_set_tracking_refuses_an_unknown_mode_or_nothing_to_set() -> None:
    camera = FakeCamera()
    client = api(camera)
    try:
        with pytest.raises(RestError, match="mode must be one of"):
            await client.set_tracking(mode="presenter")
        with pytest.raises(RestError, match="needs enable"):
            await client.set_tracking()
    finally:
        await client.close()
    assert camera.requests == []


async def test_get_position() -> None:
    reply = {"currentPanPosition": -36, "currentTiltPosition": 25, "currentZoomPosition": 1200}
    camera = FakeCamera({("GET", "/api/v1/movement/current-position"): (200, reply)})
    client = api(camera)
    try:
        position = await client.get_position()
    finally:
        await client.close()
    assert position == Position(-36, 25, 1200)
    assert str(position) == "pan -36 tilt 25 zoom 1200"


async def test_position_with_missing_fields_is_an_error() -> None:
    camera = FakeCamera({("GET", "/api/v1/movement/current-position"): (200, {"currentPanPosition": 1})})
    client = api(camera)
    try:
        with pytest.raises(RestError, match="unexpected reply"):
            await client.get_position()
    finally:
        await client.close()


async def test_preset_numbers_go_as_strings_and_are_range_checked() -> None:
    camera = FakeCamera()
    client = api(camera)
    try:
        await client.recall_preset(3)
        await client.save_preset(254)
        for bad in (-1, 255):
            with pytest.raises(RestError, match="0-254"):
                await client.recall_preset(bad)
    finally:
        await client.close()
    assert [(r.url.path, json.loads(r.content)) for r in camera.requests] == [
        ("/api/v1/presets/recall", {"presetNumber": "3"}),
        ("/api/v1/presets/save", {"presetNumber": "254"}),
    ]


async def test_refused_sign_in_is_named_without_the_login() -> None:
    def always_401(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, headers={"www-authenticate": CHALLENGE})

    client = Ec20Rest.open(FAKE_IP, USER, PASSWORD, 1.0, transport=httpx.MockTransport(always_401))
    try:
        with pytest.raises(RestError) as info:
            await client.get_ai_param()
    finally:
        await client.close()
    text = str(info.value)
    assert "sign-in refused" in text
    assert PASSWORD not in text and FAKE_IP not in text


async def test_timeout_and_http_errors_become_rest_errors() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    client = Ec20Rest.open(FAKE_IP, USER, PASSWORD, 1.0, transport=httpx.MockTransport(slow))
    try:
        with pytest.raises(RestError, match="no reply before the timeout"):
            await client.get_position()
    finally:
        await client.close()
    camera = FakeCamera({("GET", "/api/v1/ai/param"): (500, None)})
    client = api(camera)
    try:
        with pytest.raises(RestError, match="HTTP 500"):
            await client.get_ai_param()
    finally:
        await client.close()


# The CLI. `Ec20Rest.open` is swapped for one that talks to a FakeCamera, so nothing touches a network.


REAL_OPEN = Ec20Rest.open


def use_camera(monkeypatch: pytest.MonkeyPatch, camera: FakeCamera) -> None:
    def fake_open(ip: str, user: str, password: str, timeout_s: float, **kwargs: bool) -> Ec20Rest:
        assert (ip, user, password) == (FAKE_IP, USER, PASSWORD)
        camera.opened_with = kwargs
        return REAL_OPEN(ip, user, password, timeout_s, transport=httpx.MockTransport(camera), **kwargs)

    monkeypatch.setattr(cli.Ec20Rest, "open", staticmethod(fake_open))


def set_login(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EC20_STEER_USER", USER)
    monkeypatch.setenv("EC20_STEER_PASSWORD", PASSWORD)


def test_tracking_status_prints_what_the_camera_reports(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    set_login(monkeypatch)
    camera = FakeCamera({("GET", "/api/v1/ai/param"): (200, {"enable": "off", "mode": "zone"})})
    use_camera(monkeypatch, camera)
    assert cli.main(["--ip", FAKE_IP, "tracking", "status"]) == 0
    out = capsys.readouterr().out
    assert "enable: off" in out and "mode: zone" in out
    assert [r.method for r in camera.requests] == ["GET"]


def test_tracking_on_with_mode_writes_then_reads_back(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    set_login(monkeypatch)
    camera = FakeCamera({("GET", "/api/v1/ai/param"): (200, {"enable": "on", "mode": "zone"})})
    use_camera(monkeypatch, camera)
    assert cli.main(["--ip", FAKE_IP, "tracking", "on", "--mode", "zone"]) == 0
    assert [r.method for r in camera.requests] == ["POST", "GET"]
    assert json.loads(camera.requests[0].content) == {"enable": "on", "mode": "zone"}
    assert "enable: on" in capsys.readouterr().out


def test_rest_position_prints_pan_tilt_zoom(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    set_login(monkeypatch)
    reply = {"currentPanPosition": 5, "currentTiltPosition": -6, "currentZoomPosition": 7}
    use_camera(monkeypatch, FakeCamera({("GET", "/api/v1/movement/current-position"): (200, reply)}))
    assert cli.main(["--ip", FAKE_IP, "rest-position"]) == 0
    assert capsys.readouterr().out.strip() == "pan 5 tilt -6 zoom 7"


@pytest.mark.parametrize("missing", ["EC20_STEER_USER", "EC20_STEER_PASSWORD"])
def test_no_login_exits_2_and_names_the_variables(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], missing: str
) -> None:
    set_login(monkeypatch)
    monkeypatch.setenv(missing, "")
    assert cli.main(["--ip", FAKE_IP, "rest-position"]) == 2
    assert "EC20_STEER_USER and EC20_STEER_PASSWORD" in capsys.readouterr().err


def test_rest_failure_exits_1_without_the_password(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    set_login(monkeypatch)
    use_camera(monkeypatch, FakeCamera({("GET", "/api/v1/ai/param"): (500, None)}))
    assert cli.main(["--ip", FAKE_IP, "tracking", "status"]) == 1
    assert PASSWORD not in capsys.readouterr().err


def test_dry_run_sends_nothing(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    set_login(monkeypatch)
    monkeypatch.setattr(cli.Ec20Rest, "open", staticmethod(lambda *a, **k: pytest.fail("contacted a camera")))
    assert cli.main(["--dry-run", "tracking", "off"]) == 0
    assert "dry run" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("command", "path"), [("rest-recall", "/api/v1/presets/recall"), ("rest-save", "/api/v1/presets/save")]
)
def test_rest_preset_commands_post_the_number_as_a_string(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], command: str, path: str
) -> None:
    set_login(monkeypatch)
    camera = FakeCamera()
    use_camera(monkeypatch, camera)
    assert cli.main(["--ip", FAKE_IP, command, "7"]) == 0
    assert [(r.method, r.url.path, json.loads(r.content)) for r in camera.requests] == [
        ("POST", path, {"presetNumber": "7"})
    ]
    assert f"{command} 7: HTTP 200" in capsys.readouterr().out


def test_rest_preset_255_is_refused_before_anything_is_sent(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        cli.main(["--ip", FAKE_IP, "rest-recall", "255"])
    assert info.value.code == 2
    assert "preset must be 0-254" in capsys.readouterr().err


def test_rest_recall_failure_exits_1(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    set_login(monkeypatch)
    use_camera(monkeypatch, FakeCamera({("POST", "/api/v1/presets/recall"): (500, None)}))
    assert cli.main(["--ip", FAKE_IP, "rest-recall", "1"]) == 1
    assert "HTTP 500" in capsys.readouterr().err


def test_rest_save_dry_run_sends_nothing(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    set_login(monkeypatch)
    monkeypatch.setattr(cli.Ec20Rest, "open", staticmethod(lambda *a, **k: pytest.fail("contacted a camera")))
    assert cli.main(["--dry-run", "rest-save", "2"]) == 0
    assert "dry run" in capsys.readouterr().out


# `doctor`: a read-only preflight.

VERSION_BODY = bytes.fromhex("9050000220010101ff")
HEADER = bytes.fromhex("0111000900000001")


def use_visca(monkeypatch: pytest.MonkeyPatch, answers: bool = True) -> list[tuple[Framing, int]]:
    """A camera that answers the version inquiry in whatever framing it is opened with, or stays silent."""
    from conftest import fake_camera

    opened: list[tuple[Framing, int]] = []

    async def fake_open(ip: str, port: int, timeout_s: float, framing: Framing) -> object:
        opened.append((framing, port))
        headered = framing is Framing.HEADER
        replies = [None, HEADER + VERSION_BODY] if headered else [VERSION_BODY]
        cam, _ = fake_camera(replies if answers else None, framing=framing)
        await cam.reset_sequence()
        return cam

    monkeypatch.setattr(cli.ViscaIP, "open", staticmethod(fake_open))
    return opened


async def listening_array() -> tuple[asyncio.Server, int, list[bytes]]:
    received: list[bytes] = []

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        received.append(await reader.read())
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1], received


async def test_doctor_checks_camera_rest_and_array_and_sends_nothing_to_the_array(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server, port, received = await listening_array()
    set_login(monkeypatch)
    monkeypatch.setenv("EC20_STEER_SOURCE_HOST", "127.0.0.1")
    monkeypatch.setenv("EC20_STEER_SOURCE_PORT", str(port))
    use_visca(monkeypatch)
    camera = FakeCamera({("GET", "/api/v1/ai/param"): (200, {"enable": "off", "mode": "zone"})})
    use_camera(monkeypatch, camera)
    code = await asyncio.to_thread(cli.main, ["--ip", FAKE_IP, "doctor"])
    await asyncio.sleep(0.05)
    server.close()
    out = capsys.readouterr().out
    assert code == 0
    assert "all checks passed" in out
    assert "tracking enable=off mode=zone" in out
    assert "nothing sent" in out
    assert received == [b""]
    assert [r.method for r in camera.requests] == ["GET"]
    assert PASSWORD not in out and USER not in out


def test_doctor_fails_when_the_camera_is_silent(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_visca(monkeypatch, answers=False)
    assert cli.main(["--ip", FAKE_IP, "doctor"]) == 1
    out = capsys.readouterr().out
    assert "FAIL  camera answers headerless VISCA on UDP 1259: no reply (timeout)\n" in out
    assert "1 check(s) failed" in out


def test_doctor_checks_the_framing_it_was_given(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    opened = use_visca(monkeypatch)
    assert cli.main(["--ip", FAKE_IP, "doctor"]) == 0
    assert "ok    camera answers headerless VISCA on UDP 1259" in capsys.readouterr().out
    assert cli.main(["--ip", FAKE_IP, "--header", "doctor"]) == 0
    assert "ok    camera answers VISCA over IP on UDP 52381" in capsys.readouterr().out
    assert opened == [(Framing.RAW, 1259), (Framing.HEADER, 52381)]


def test_doctor_points_at_an_old_port_setting(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_visca(monkeypatch, answers=False)
    monkeypatch.setenv("EC20_STEER_PORT", "52381")
    assert cli.main(["--ip", FAKE_IP, "doctor"]) == 1
    out = capsys.readouterr().out
    assert "EC20_STEER_PORT in .env" in out
    assert FAKE_IP not in out


def test_doctor_skips_what_is_not_configured(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_visca(monkeypatch)
    assert cli.main(["--ip", FAKE_IP, "doctor"]) == 0
    out = capsys.readouterr().out
    assert "skip  camera REST sign-in" in out
    assert "skip  array" in out


def test_doctor_reports_a_refused_rest_login_without_the_password(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    set_login(monkeypatch)
    use_visca(monkeypatch)
    use_camera(monkeypatch, FakeCamera({("GET", "/api/v1/ai/param"): (500, None)}))
    assert cli.main(["--ip", FAKE_IP, "doctor"]) == 1
    out = capsys.readouterr().out
    assert "FAIL  camera REST sign-in" in out and PASSWORD not in out


def test_doctor_dry_run_contacts_nothing(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(cli.ViscaIP, "open", staticmethod(lambda *a, **k: pytest.fail("contacted a camera")))
    assert cli.main(["--dry-run", "doctor"]) == 0


async def test_doctor_names_a_refused_array_connection_without_its_address(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server, port, _ = await listening_array()
    server.close()
    await server.wait_closed()
    monkeypatch.setenv("EC20_STEER_SOURCE_HOST", "127.0.0.1")
    monkeypatch.setenv("EC20_STEER_SOURCE_PORT", str(port))
    use_visca(monkeypatch, [None, VERSION_REPLY])
    code = await asyncio.to_thread(cli.main, ["--ip", FAKE_IP, "doctor"])
    out = capsys.readouterr().out
    assert code == 1
    assert f"FAIL  array on TCP {port}: connection refused" in out
    assert "127.0.0.1" not in out and FAKE_IP not in out


def test_doctor_reports_a_camera_socket_that_cannot_open_without_the_address(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def no_route(*args: object, **kwargs: object) -> object:
        raise OSError(65, f"No route to host ('{FAKE_IP}', 1259)")

    monkeypatch.setattr(cli.ViscaIP, "open", staticmethod(no_route))
    assert cli.main(["--ip", FAKE_IP, "doctor"]) == 1
    out = capsys.readouterr().out
    assert "FAIL  camera answers headerless VISCA on UDP 1259: can't send from this machine" in out
    assert FAKE_IP not in out


def test_a_socket_error_exits_1_with_no_traceback_and_no_address(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def no_route(*args: object, **kwargs: object) -> object:
        raise OSError(65, f"No route to host ('{FAKE_IP}', 1259)")

    monkeypatch.setattr(cli.ViscaIP, "open", staticmethod(no_route))
    assert cli.main(["--ip", FAKE_IP, "version"]) == 1
    captured = capsys.readouterr()
    assert "version: the network or a file failed" in captured.err
    assert FAKE_IP not in captured.err + captured.out


async def test_an_ipv6_camera_address_is_bracketed_in_the_url() -> None:
    camera = FakeCamera({("GET", "/api/v1/ai/param"): (200, {"enable": "off"})})
    rest = Ec20Rest.open("fd00::5", USER, PASSWORD, 1.0, transport=httpx.MockTransport(camera))
    try:
        assert await rest.get_ai_param() == {"enable": "off"}
    finally:
        await rest.close()
    assert camera.requests[-1].url.host == "fd00::5"


async def test_rest_uses_plain_http_unless_https_is_asked_for() -> None:
    for https, scheme in ((False, "http"), (True, "https")):
        camera = FakeCamera({("GET", "/api/v1/ai/param"): (200, {"enable": "off"})})
        client = Ec20Rest.open(FAKE_IP, USER, PASSWORD, 1.0, transport=httpx.MockTransport(camera), https=https)
        try:
            await client.get_ai_param()
        finally:
            await client.close()
        assert camera.requests[0].url.scheme == scheme
        assert camera.requests[0].url.port is None  # the scheme's own port: 80, or 443 for HTTPS


def test_the_certificate_check_is_on_unless_it_is_turned_off(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[object] = []

    class Recorder:
        def __init__(self, **kwargs: object) -> None:
            seen.append(kwargs["verify"])

    monkeypatch.setattr(httpx, "AsyncClient", Recorder)
    Ec20Rest.open(FAKE_IP, USER, PASSWORD, 1.0, https=True)
    Ec20Rest.open(FAKE_IP, USER, PASSWORD, 1.0, https=True, verify_tls=False)
    assert seen == [True, False]


async def test_an_untrusted_certificate_says_so_without_the_address() -> None:
    def untrusted(request: httpx.Request) -> httpx.Response:
        cause = ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] self-signed certificate")
        raise httpx.ConnectError(f"can't connect to {FAKE_IP}") from cause

    client = Ec20Rest.open(FAKE_IP, USER, PASSWORD, 1.0, transport=httpx.MockTransport(untrusted), https=True)
    try:
        with pytest.raises(RestError) as info:
            await client.get_ai_param()
    finally:
        await client.close()
    assert "certificate isn't trusted" in str(info.value)
    assert FAKE_IP not in str(info.value)


def test_the_cli_passes_the_https_settings_to_the_client(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    set_login(monkeypatch)
    monkeypatch.setenv("EC20_STEER_REST_HTTPS", "true")
    monkeypatch.setenv("EC20_STEER_REST_VERIFY_TLS", "false")
    camera = FakeCamera({("GET", "/api/v1/ai/param"): (200, {"enable": "off", "mode": "zone"})})
    use_camera(monkeypatch, camera)
    assert cli.main(["--ip", FAKE_IP, "tracking", "status"]) == 0
    assert camera.opened_with == {"https": True, "verify_tls": False}
    assert camera.requests[0].url.scheme == "https"


def test_doctor_says_how_rest_is_carried(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    use_visca(monkeypatch, [None, VERSION_REPLY])
    assert cli.main(["--ip", FAKE_IP, "doctor"]) == 0
    assert "REST over http (sign-in not encrypted)" in capsys.readouterr().out
    monkeypatch.setenv("EC20_STEER_REST_HTTPS", "true")
    use_visca(monkeypatch, [None, VERSION_REPLY])
    assert cli.main(["--ip", FAKE_IP, "doctor"]) == 0
    assert "REST over https\n" in capsys.readouterr().out
    monkeypatch.setenv("EC20_STEER_REST_VERIFY_TLS", "false")
    use_visca(monkeypatch, [None, VERSION_REPLY])
    assert cli.main(["--ip", FAKE_IP, "doctor"]) == 0
    assert "REST over https (certificate not checked)" in capsys.readouterr().out


def test_doctor_signs_in_the_way_its_settings_line_says(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    set_login(monkeypatch)
    monkeypatch.setenv("EC20_STEER_REST_HTTPS", "true")
    use_visca(monkeypatch, [None, VERSION_REPLY])
    camera = FakeCamera({("GET", "/api/v1/ai/param"): (200, {"enable": "off", "mode": "zone"})})
    use_camera(monkeypatch, camera)
    assert cli.main(["--ip", FAKE_IP, "doctor"]) == 0
    assert "REST over https\n" in capsys.readouterr().out
    assert camera.opened_with == {"https": True, "verify_tls": True}
    assert camera.requests[0].url.scheme == "https"
