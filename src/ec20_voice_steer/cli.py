"""Command line: `ec20-steer version | save N | recall N | home | position | moveto | probe-tcp | tracking |
rest-position | rest-recall N | rest-save N | doctor | route | run | watch | calibrate | capture | mock | listen`.

`version`, `save`, `recall`, `home`, `position`, `moveto`, `probe-tcp`, `tracking`, `rest-position`, `rest-recall`,
`rest-save`, `route` and `run` send to one camera address (the four `tracking` and `rest-*` commands over its HTTP
REST API, the rest over VISCA). VISCA goes out with no header to UDP 1259, or with `--header` in the VISCA over IP
header to UDP 52381.
Use a bench EC20 only. `listen` plays the camera: it binds a local UDP port, decodes what a sender such
as a ceiling array sends, and never contacts a camera. `mock` plays an array on a local TCP port and contacts
nothing. `doctor` only reads: it checks the camera and the array can be reached, and changes nothing on either.
`calibrate`, `capture` and `watch` read an array and contact no camera. With
`--dry-run` no command contacts a camera: `run` prints its decisions and the others print what they would have
done.
"""

import argparse
import asyncio
import errno
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from ec20_voice_steer import __version__
from ec20_voice_steer.calibrate import CalibrateError, collect, region_from, summarize, write_region
from ec20_voice_steer.capture import CaptureError, Recorder, capture, check_new_capture
from ec20_voice_steer.config import ConfigError, load_config
from ec20_voice_steer.engine import DecisionEngine
from ec20_voice_steer.events import PositionEvent
from ec20_voice_steer.listener import ListenError, serve
from ec20_voice_steer.mocks import MOCKS, UDP_MOCKS, serve_mock
from ec20_voice_steer.rest import TRACKING_MODES, Ec20Rest, RestError
from ec20_voice_steer.router import WIDE, Camera, Router, load_zone_config
from ec20_voice_steer.scenarios import SCENARIOS
from ec20_voice_steer.settings import SOURCE, Settings, SettingsError, TargetError, check_target, load_settings
from ec20_voice_steer.sources import SourceError
from ec20_voice_steer.sources.registry import make_source
from ec20_voice_steer.sources.shure import PORT as SHURE_PORT
from ec20_voice_steer.steer import Steerer, describe, run_bridge
from ec20_voice_steer.tracking import TrackingSwitch
from ec20_voice_steer.visca import MAX_PRESET, PORT, Framing, ReplyKind, ViscaIP, parse_pan_tilt, probe_tcp


def _why(exc: OSError) -> str:
    """Why a connection failed, in words that never carry an address. `str(exc)` can't be printed: asyncio puts
    the peer's address and port in it."""
    if isinstance(exc, TimeoutError):
        return "no answer before the timeout"
    if isinstance(exc, ConnectionRefusedError):
        return "connection refused"
    code = errno.errorcode.get(exc.errno, "") if exc.errno is not None else ""
    return f"{type(exc).__name__} {code}".strip()


def _preset(value: str) -> int:
    n = int(value)
    if not 0 <= n <= MAX_PRESET:
        raise argparse.ArgumentTypeError(f"preset must be 0-{MAX_PRESET}")
    return n


SWITCH_HELP = (
    "if the camera's tracking is on, turn it off for the recall and on again after it, over the REST API "
    "(needs EC20_STEER_USER and EC20_STEER_PASSWORD)"
)
NO_LOGIN = "no REST login: set EC20_STEER_USER and EC20_STEER_PASSWORD in .env"


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="ec20-steer",
        description="Steer an Epiphan EC20 from a ceiling microphone array, and test each piece on a bench. "
        "Proof of concept: point it at a bench EC20 only.",
    )
    ap.add_argument("--ip", help="EC20 address (default: EC20_STEER_IP from .env)")
    ap.add_argument("--port", type=int, help="VISCA port (default: 1259, or 52381 with --header)")
    ap.add_argument("--timeout", type=float, help="seconds to wait for a reply (default 1)")
    ap.add_argument(
        "--allow-public",
        action="store_true",
        help="allow a public (non-private) camera address; multicast and broadcast are always refused",
    )
    framing = ap.add_mutually_exclusive_group()
    framing.add_argument(
        "--raw", action="store_true", help="send VISCA with no VISCA over IP header, to UDP 1259 (the default)"
    )
    framing.add_argument("--header", action="store_true", help="send VISCA with the VISCA over IP header, to UDP 52381")
    ap.add_argument("--dry-run", action="store_true", help="contact no camera: print what would be sent instead")
    ap.add_argument("-V", "--package-version", action="version", version=f"ec20-voice-steer {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("version", help="send the VISCA version inquiry (a safe first check)")
    sub.add_parser("home", help="move the camera to home")
    for name, text in (("save", "save the current position as preset N"), ("recall", "move to preset N")):
        p = sub.add_parser(name, help=text)
        p.add_argument("preset", type=_preset, metavar="N")
        if name == "recall":
            p.add_argument("--switch-tracking", action="store_true", help=SWITCH_HELP)
    sub.add_parser("position", help="ask the camera for its pan and tilt position")
    moveto = sub.add_parser("moveto", help="move to an absolute pan and tilt position, in the camera's own steps")
    moveto.add_argument("pan", type=int)
    moveto.add_argument("tilt", type=int)
    tracking = sub.add_parser(
        "tracking", help="read or set auto tracking over the REST API (needs EC20_STEER_USER and EC20_STEER_PASSWORD)"
    )
    tracking.add_argument("action", choices=("status", "on", "off"))
    tracking.add_argument(
        "--mode",
        choices=TRACKING_MODES,
        help="also set the tracking mode, using the spec's value names. Read `tracking status` first",
    )
    sub.add_parser("rest-position", help="read pan, tilt and zoom over the REST API")
    for name, text in (
        ("rest-save", "save the current position as preset N over the REST API. Overwrites it, with no undo"),
        ("rest-recall", "move to preset N over the REST API"),
    ):
        p = sub.add_parser(name, help=text)
        p.add_argument("preset", type=_preset, metavar="N")
    sub.add_parser("doctor", help="check the settings, the camera and the array can be reached. Changes nothing")
    probe = sub.add_parser("probe-tcp", help="send the version inquiry over TCP and print what comes back")
    probe.add_argument("--tcp-port", type=int, default=5678, help="TCP port to try (default 5678)")
    route = sub.add_parser("route", help="play the mic array: keys 1-9 are zones, 0 is wide, q quits")
    route.add_argument("--config", type=Path, help="zone file (default: the packaged zones.default.json)")
    route.add_argument("--log", type=Path, default=Path("docs/run.log"), help="append each recall here")
    route.add_argument("--mic", action="store_true", help="laptop mic level trigger instead of keys (needs [mic])")
    route.add_argument("--threshold", type=float, default=0.05, help="mic RMS above this is zone 1, else zone 2")
    route.add_argument("--switch-tracking", action="store_true", help=SWITCH_HELP)
    run = sub.add_parser("run", help="read talker positions from the source in a config file and steer the camera")
    run.add_argument("--config", type=Path, required=True, help="bridge config file (see config.example.yaml)")
    run.add_argument("--log", type=Path, default=Path("docs/run.log"), help="append each decision here")
    run.add_argument("--capture", type=Path, help="also record every event to this capture file")
    run.add_argument("--append", action="store_true", help="add to a capture file that already holds events")
    cal = sub.add_parser("calibrate", help="stand in a spot and talk: record samples and write a region for it")
    cal.add_argument("--config", type=Path, required=True, help="bridge config file to read and update")
    cal.add_argument("--source", help="source type to read (default: source.type in the config file)")
    cal.add_argument("--region", required=True, help="name of the region to add or replace")
    cal.add_argument("--preset", type=_preset, required=True, metavar="N", help="the EC20 preset for this region")
    cal.add_argument("--samples", type=int, default=25, help="how many position samples to record (default 25)")
    cal.add_argument("--wait", type=float, default=30.0, help="give up after this many seconds (default 30)")
    watch = sub.add_parser("watch", help="show each position, the region it is in, and each decision. No camera")
    watch.add_argument("--config", type=Path, required=True, help="bridge config file")
    watch.add_argument("--capture", type=Path, help="also record every event to this capture file")
    watch.add_argument("--append", action="store_true", help="add to a capture file that already holds events")
    cap = sub.add_parser("capture", help="record what the array reports to a file, to play back later")
    cap.add_argument("--config", type=Path, required=True, help="bridge config file that names the source")
    cap.add_argument("--out", type=Path, required=True, help="capture file to append to (keep it out of git)")
    cap.add_argument("--seconds", type=float, help="stop after this long (default: until ctrl-c)")
    cap.add_argument("--append", action="store_true", help="add to a capture file that already holds events")
    mock = sub.add_parser("mock", help="play an array: speak its protocol on a local port and run a scenario")
    mock.add_argument("--source", required=True, choices=sorted({**MOCKS, **UDP_MOCKS}), help="which array to play")
    mock.add_argument("--scenario", default="walk", choices=sorted(SCENARIOS), help="what the talkers do")
    mock.add_argument("--bind", default="127.0.0.1", help="local address to listen on (default: this machine only)")
    mock.add_argument("--port", dest="mock_port", type=int, help="TCP port (default: the array's documented port)")
    listen = sub.add_parser("listen", help="play the camera: decode VISCA a sender (such as an array) sends here")
    listen.add_argument(
        "--bind",
        default="127.0.0.1",
        help="local address to listen on (default: 127.0.0.1, this machine only). To hear an array on the "
        "network, pass this machine's bench network address, or 0.0.0.0 for every interface",
    )
    listen.add_argument(
        "--port", dest="listen_port", type=int, help="UDP port to listen on (default 52381; .env isn't read)"
    )
    listen.add_argument("--no-reply", action="store_true", help="decode only, don't answer with ACK and completion")
    listen.add_argument("--log", type=Path, default=Path("docs/run.log"), help="append each packet here")
    return ap


async def _listen(args: argparse.Namespace) -> int:
    """`listen` reads no settings: it plays the camera, so there is no camera address or port to look up."""
    if args.ip or args.timeout:
        print("listen ignores --ip and --timeout: it contacts no camera", file=sys.stderr)
    port = next((p for p in (args.listen_port, args.port) if p is not None), PORT)
    try:
        await serve(args.bind, port, reply=not args.no_reply, log_path=args.log)
    except ListenError as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


def _visca_target(args: argparse.Namespace, settings: Settings) -> tuple[Framing, int]:
    """How to frame VISCA and which port to send it to. EC20_STEER_PORT is the headerless port, so `--header`
    skips it."""
    if args.header:
        return Framing.HEADER, args.port or Framing.HEADER.default_port
    return Framing.RAW, args.port or settings.port or Framing.RAW.default_port


async def _one_shot(
    cam: ViscaIP, args: argparse.Namespace, completion_s: float, switch: TrackingSwitch | None = None
) -> int:
    command, preset = args.command, getattr(args, "preset", None)
    started = time.monotonic()
    if command == "recall" and preset is not None:
        reply = await (switch or cam).recall(preset)
    elif command == "save" and preset is not None:
        reply = await cam.save(preset)
    elif command == "home":
        reply = await cam.home()
    elif command == "moveto":
        reply = await cam.move_to(args.pan, args.tilt)
    elif command == "position":
        reply = await cam.inquiry_pan_tilt()
    else:
        reply = await cam.inquiry_version()
    print(f"{reply}  ({(time.monotonic() - started) * 1000:.0f} ms)")
    position = parse_pan_tilt(reply.body) if command == "position" else None
    if position is not None:
        print(f"pan {position[0]} tilt {position[1]}")
    if reply.kind is ReplyKind.ACK:
        extra = await (switch or cam).completion(completion_s)
        print(extra if extra.kind is not ReplyKind.TIMEOUT else f"no completion within {completion_s:g} s")
    if command == "recall" and reply.kind is ReplyKind.ERROR:
        print(
            "the camera refused the recall. If its auto tracking is on, turn tracking off and try again, "
            "or use --switch-tracking"
        )
    return 1 if reply.kind in (ReplyKind.TIMEOUT, ReplyKind.ERROR) else 0


async def _run_keys(router: Router) -> None:
    import termios
    import tty

    print("press 1-9 for a zone, 0 for wide, q to quit")
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    tty.setcbreak(fd)
    try:
        while True:
            ch = await asyncio.to_thread(sys.stdin.read, 1)
            if ch in ("q", ""):
                break
            if ch == "0":
                await router.event(WIDE)
            elif ch.isdigit():
                await router.event(int(ch))
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


async def _run_mic(router: Router, threshold: float) -> None:
    try:
        import numpy as np
        import sounddevice as sd
    except ImportError:
        print("mic mode needs the extra: uv sync --extra mic", file=sys.stderr)
        return
    loop = asyncio.get_running_loop()
    zones: asyncio.Queue[int] = asyncio.Queue()

    def on_block(indata: "np.ndarray", frames: int, t: object, status: object) -> None:
        rms = float(np.sqrt(np.mean(indata**2)))
        loop.call_soon_threadsafe(zones.put_nowait, 1 if rms > threshold else 2)

    print(f"mic mode: RMS > {threshold} is zone 1, else zone 2 (ctrl-c to quit)")
    with sd.InputStream(channels=1, samplerate=16000, blocksize=8000, callback=on_block):
        while True:
            zone = await zones.get()
            while not zones.empty():  # a slow recall lets blocks pile up, and only the newest says who is talking
                zone = zones.get_nowait()
            await router.event(zone)


async def _run(args: argparse.Namespace, cam: Camera | None) -> int:
    """`run` with no camera is the dry run. The source is built before anything is sent, so a bad config
    file moves nothing."""
    cfg = await asyncio.to_thread(load_config, args.config)
    if not cfg.regions:
        raise ConfigError(f"{args.config} has no regions yet: make some with ec20-steer calibrate")
    source = make_source(cfg.source, load_settings())
    if cam is None and cfg.camera.switch_tracking:
        print("dry run: tracking would be turned off for each recall and on again after it, if it is on")
    if args.capture:
        await asyncio.to_thread(check_new_capture, args.capture, args.append)
    recorder = Recorder(args.capture) if args.capture else None
    try:
        await run_bridge(
            source, DecisionEngine(cfg.engine, cfg.regions), Steerer(cam, log_path=args.log), on_event=recorder
        )
    finally:
        if recorder is not None:
            recorder.close()
    return 0


async def _calibrate(args: argparse.Namespace) -> int:
    """Reads the array only. With `--dry-run` the region is printed and the config file is left alone."""
    cfg = await asyncio.to_thread(load_config, args.config)
    source_cfg = cfg.source.model_copy(update={"type": args.source}) if args.source else cfg.source
    source = make_source(source_cfg, load_settings())
    print(f"recording {args.samples} samples for region {args.region}: stand in the spot and talk")
    accepts = DecisionEngine(cfg.engine, cfg.regions).accepts
    try:
        samples = await asyncio.wait_for(collect(source, args.samples, accepts), args.wait)
    except TimeoutError:
        raise CalibrateError(f"fewer than {args.samples} samples in {args.wait:.0f} s: nothing was written") from None
    summary = summarize(samples)
    region = region_from(summary, args.region, args.preset)
    units = "deg" if summary.angular else "m"
    print(f"{summary.count} samples, center {summary.center[0]:.2f}, {summary.center[1]:.2f} {units}")
    print(f"spread {summary.spread[0]:.2f}, {summary.spread[1]:.2f} {units}")
    print(f"region {region.name}: preset {region.preset}, {region.shape.model_dump(mode='json', exclude_none=True)}")
    if args.dry_run:
        print("dry run: the config file was not changed")
        return 0
    backup = await asyncio.to_thread(write_region, args.config, region)
    print(f"wrote {args.config} (comments are not kept; the previous file is {backup.name})")
    return 0


async def _watch(args: argparse.Namespace) -> int:
    """The live view for calibrating and tuning. It is always a dry run: there is no camera to send to."""
    cfg = await asyncio.to_thread(load_config, args.config)
    source = make_source(cfg.source, load_settings())
    engine = DecisionEngine(cfg.engine, cfg.regions)
    steerer = Steerer(None, echo=lambda line: print(f">>> {line}", flush=True))
    if args.capture:
        await asyncio.to_thread(check_new_capture, args.capture, args.append)
    recorder = Recorder(args.capture) if args.capture else None

    async def show(ev: PositionEvent) -> None:
        print(describe(ev, engine), flush=True)
        if recorder is not None:
            await recorder(ev)

    try:
        await run_bridge(source, engine, steerer, on_event=show)
    finally:
        if recorder is not None:
            recorder.close()
    return 0


async def _capture(args: argparse.Namespace) -> int:
    """Reads the array only and contacts no camera. The file holds positions, never audio."""
    cfg = await asyncio.to_thread(load_config, args.config)
    await asyncio.to_thread(check_new_capture, args.out, args.append)
    source = make_source(cfg.source, load_settings())
    print(f"capturing to {args.out} (ctrl-c to stop)")
    try:
        count = await asyncio.wait_for(capture(source, args.out), args.seconds)
    except TimeoutError:
        print(f"stopped after {args.seconds:.0f} s")
        return 0
    print(f"the source ended after {count} events")
    return 0


def _open_rest(ip: str, settings: Settings, timeout_s: float) -> Ec20Rest | None:
    """The camera's REST API, signed in with the login from `.env`, or None when there is no login."""
    password = settings.password.get_secret_value() if settings.password else ""
    if not settings.user or not password:
        return None
    return Ec20Rest.open(
        ip, settings.user, password, timeout_s, https=settings.rest_https, verify_tls=settings.rest_verify_tls
    )


async def _rest(ip: str, args: argparse.Namespace, timeout_s: float) -> int:
    """`tracking` and the `rest-*` commands: the camera's HTTP REST API, signed in with the login from `.env`."""
    api = _open_rest(ip, load_settings(), timeout_s)
    if api is None:
        print(NO_LOGIN, file=sys.stderr)
        return 2
    try:
        if args.command == "rest-position":
            print(await api.get_position())
            return 0
        if args.command in ("rest-recall", "rest-save"):
            started = time.monotonic()
            await (api.recall_preset if args.command == "rest-recall" else api.save_preset)(args.preset)
            print(f"{args.command} {args.preset}: HTTP 200  ({(time.monotonic() - started) * 1000:.0f} ms)")
            return 0
        if args.action != "status":
            await api.set_tracking(args.action == "on", args.mode)
        elif args.mode:
            print("status only reads: --mode is ignored", file=sys.stderr)
        for key, value in (await api.get_ai_param()).items():
            print(f"{key}: {value}")
        return 0
    except RestError as exc:
        print(exc, file=sys.stderr)
        return 1
    finally:
        await api.close()


def _rest_scheme(settings: Settings) -> str:
    if not settings.rest_https:
        return "REST over http (sign-in not encrypted)"
    return "REST over https" if settings.rest_verify_tls else "REST over https (certificate not checked)"


async def _doctor(ip: str, args: argparse.Namespace, settings: Settings, timeout_s: float) -> int:
    """A preflight for a site: every line says what was checked and what came back. It sends no command that changes
    anything a person would see: the camera gets the VISCA version inquiry (after a sequence reset with
    --header) and, with a login set, a REST read of the tracking settings.
    The array gets a TCP connection that is closed at once with nothing sent."""
    failed = 0

    def line(ok: bool | None, what: str, detail: str = "") -> None:
        nonlocal failed
        failed += ok is False
        print(f"{'ok  ' if ok else 'FAIL' if ok is False else 'skip'}  {what}" + (f": {detail}" if detail else ""))

    line(
        True,
        "settings",
        f"camera address set, REST login {'set' if settings.user and settings.password else 'not set'}, "
        + _rest_scheme(settings),
    )
    framing, port = _visca_target(args, settings)
    how = "VISCA over IP" if framing is Framing.HEADER else "headerless VISCA"
    check = f"camera answers {how} on UDP {port}"
    try:
        cam = await ViscaIP.open(ip, port, timeout_s, framing)
        try:
            reply = await cam.inquiry_version()
        finally:
            cam.close()
        answered = reply.kind is not ReplyKind.TIMEOUT
        hint = ""
        if not answered and args.port is None and framing is Framing.RAW and port == Framing.HEADER.default_port:
            hint = f". Port {port} is the VISCA over IP port: is EC20_STEER_PORT in .env left from an older version?"
        line(answered, check, f"{reply}{hint}")
    except OSError as exc:
        line(False, check, f"can't send from this machine ({_why(exc)})")
    api = _open_rest(ip, settings, timeout_s)
    if api is not None:
        try:
            param = await api.get_ai_param()
            line(True, "camera REST sign-in", f"tracking enable={param.get('enable')} mode={param.get('mode')}")
        except RestError as exc:
            line(False, "camera REST sign-in", str(exc))
        finally:
            await api.close()
    else:
        line(None, "camera REST sign-in", "no EC20_STEER_USER and EC20_STEER_PASSWORD")
    if settings.source_host:
        # doctor reads no bridge config, so with no port set it tries the Shure MXA command port.
        source_port = settings.source_port or SHURE_PORT
        try:
            check_target(settings.source_host, args.allow_public, SOURCE, "this connects to")
            _, writer = await asyncio.wait_for(asyncio.open_connection(settings.source_host, source_port), timeout_s)
            writer.close()
            line(True, f"array accepts a TCP connection on {source_port}", "closed again, nothing sent")
        except TargetError as exc:
            line(False, f"array on TCP {source_port}", str(exc))
        except OSError as exc:
            line(False, f"array on TCP {source_port}", _why(exc))
    else:
        line(None, "array", "EC20_STEER_SOURCE_HOST not set")
    print("all checks passed" if not failed else f"{failed} check(s) failed")
    return 1 if failed else 0


async def _main(args: argparse.Namespace) -> int:
    if args.command == "listen":
        return await _listen(args)
    if args.command == "calibrate":
        return await _calibrate(args)
    if args.command == "capture":
        return await _capture(args)
    if args.command == "watch":
        return await _watch(args)
    if args.command == "mock":
        try:
            await serve_mock(args.source, args.scenario, args.bind, args.mock_port)
        except ListenError as exc:
            print(exc, file=sys.stderr)
            return 2
        return 0
    if args.dry_run:
        if args.command == "run":
            return await _run(args, None)
        print(f"dry run: {args.command} not sent")
        return 0
    settings = load_settings()
    ip = args.ip or settings.ip
    if not ip:
        print("no camera address: pass --ip or set EC20_STEER_IP in .env", file=sys.stderr)
        return 2
    try:
        check_target(ip, args.allow_public)
    except TargetError as exc:
        print(exc, file=sys.stderr)
        return 2
    switching = getattr(args, "switch_tracking", False)
    if args.command == "run":
        switching = (await asyncio.to_thread(load_config, args.config)).camera.switch_tracking
    timeout_s = args.timeout or settings.timeout_s
    if args.command == "probe-tcp":
        print(f"tcp port {args.tcp_port}: {await probe_tcp(ip, args.tcp_port, timeout_s)}")
        return 0
    if args.command == "doctor":
        return await _doctor(ip, args, settings, timeout_s)
    if args.command in ("tracking", "rest-position", "rest-recall", "rest-save"):
        return await _rest(ip, args, timeout_s)
    framing, port = _visca_target(args, settings)
    completion_s = max(settings.completion_s, timeout_s)
    api = _open_rest(ip, settings, timeout_s) if switching else None
    if switching and api is None:
        print(NO_LOGIN, file=sys.stderr)
        return 2
    try:
        cam = await ViscaIP.open(ip, port, timeout_s, framing)
        switch = TrackingSwitch(cam, api, completion_s) if api is not None else None
        try:
            code = await _steer(cam, switch, args, completion_s)
        finally:
            try:
                if switch is not None:
                    await switch.close()
            finally:
                cam.close()
        return 1 if switch is not None and switch.owed else code
    finally:
        if api is not None:
            await api.close()


async def _steer(cam: ViscaIP, switch: TrackingSwitch | None, args: argparse.Namespace, completion_s: float) -> int:
    """The VISCA commands. `switch` stands in for the camera on every recall when tracking has to be switched."""
    if args.command == "run":
        return await _run(args, switch or cam)
    if args.command == "route":
        router = Router(switch or cam, load_zone_config(args.config), log_path=args.log)
        await (_run_mic(router, args.threshold) if args.mic else _run_keys(router))
        return 0
    return await _one_shot(cam, args, completion_s, switch)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return asyncio.run(_main(args))
    except (SettingsError, ConfigError, SourceError, TargetError, CalibrateError, CaptureError) as exc:
        print(exc, file=sys.stderr)
        return 2
    except OSError as exc:
        # A socket that can't be opened or a log that can't be written. Never `str(exc)`: it can carry an address.
        print(f"{args.command}: the network or a file failed ({_why(exc)})", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
