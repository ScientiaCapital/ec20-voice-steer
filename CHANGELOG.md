# Changelog

All notable changes to ec20-voice-steer. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This is a proof of concept. The VISCA client has run on one bench EC20. Nothing has run against a real array yet. Each release
says what was tested and how.

## Unreleased

### Added
- EC20 REST client and the `tracking`, `rest-position`, `rest-recall` and `rest-save` commands, with the camera
  login in `.env`. Written from Epiphan's EC20 REST API spec, and partly run on one bench EC20 (T8).
- T9 in the test plan: a lecture acted out, with a layout, eight scripts, what to record, and the four setups to compare.
  Nothing in it has run.
- `--switch-tracking` for `recall` and `route`, and `camera.switch_tracking` for `run`: if the camera's tracking is on, turn
  it off for the recall and on again after it. Off by default, needs the REST login, and is tested against a fake camera.
  The command exits with 1 if tracking couldn't be turned on again.
- `engine.go_home`. Set it to false to leave the camera where it is on silence and when more than one person talks.
- `ec20-steer doctor`, a read-only preflight for the camera, the REST login and the array's port.
- Site tester guide for the AV person at a test site, and a troubleshooting page.
- Issue templates for bug reports and bench results.
- A review brief for the Epiphan reviewers, with the gates before any outside site.
- This changelog.
- `config.mock-shure.yaml` and `scripts/review-checklist.sh`, so the review brief's checklist runs as written, and a
  CI job that runs it.

### Fixed
- A recall the camera refuses is logged as `reply=refused` with the error, not as `reply=ok`. `ec20-steer recall` says so
  and exits 1, and the router lets the same zone ask again.
- `ec20-steer --help` opens with a whole sentence.
- With no header, a completion left over from one recall was read as the reply to the next, which could hide a timeout in
  `run` and `route`. Leftover replies are now dropped.
- A copy of `.env.example` with only the camera address filled in now loads. The empty array port used to stop it.
- The mock arrays no longer print a traceback when a client quits without closing the connection.

### Tested
- On one bench EC20 on December 28, 2026: presets 1 to 8 have the same numbers over VISCA and in the web interface, and the
  camera refuses a recall while its Presenter tracking is on. The REST API switches tracking, and tracking off, recall,
  tracking on worked with one person.
- Unit tests with no network. The REST client runs against a fake camera that issues a real Digest challenge.

### Changed
- The macOS tests run nightly in their own workflow, not on every push. A macOS job that waited too long for a runner was
  cancelled, which marked main as failing when no test had failed.
- `ec20-steer` sends VISCA with no header to UDP 1259 by default, the form one bench EC20 (firmware 3.6.44) answered on
  December 27, 2026. `--header` sends the VISCA over IP header to UDP 52381, the old default. Delete
  `EC20_STEER_PORT=52381` from an existing `.env`, because it overrides the new default.
- A single command waits up to 10 seconds for the completion after an ACK (`EC20_STEER_COMPLETION_S`), and says when none
  came. It no longer waits after an inquiry that was answered.
- `run` no longer replays decisions that queued up behind a slow recall. Only the last one is sent.
- `doctor` checks the framing in use and prints it with the port.
- `listen` labels a match `same bytes as ec20-steer --header`.
- SECURITY.md names an Epiphan address as the contact.
- `ec20-steer doctor` no longer prints the array's address when its connection fails, and a socket that can't be
  opened ends with one line and exit code 1, not a traceback.
- CI runs mypy in strict mode on the package and prints a coverage report with the tests.
- The REST client can use HTTPS (`EC20_STEER_REST_HTTPS`, off by default, certificate checked unless
  `EC20_STEER_REST_VERIFY_TLS` is false). Not yet run against a camera (T8 step 4a). SECURITY.md now covers the
  REST login and the plain HTTP default.

## Position bridge (December 2026)

### Added
- Decision engine with dwell, hysteresis, silence, crosstalk, cooldown and a recall rate limit, with per-region
  dwell and priority.
- Position sources for Shure MXA, Sennheiser TeamConnect Ceiling 2, Nureva (decoding only) and Yamaha RM-CG
  (connection only), each with a mock array behind `ec20-steer mock`.
- `ec20-steer run`, `watch`, `calibrate`, `capture` and a `replay` source.
- Bench probes for T6 (`--raw`, `position`, `moveto`, `probe-tcp`) and the T7 plan for tracking with voice.

### Tested
- Unit tests with a fake datagram transport and mock arrays. No network.

## Foundation

### Added
- VISCA over IP client, zone router with debounce, `ec20-steer version | save | recall | home | route | listen`.
- Edge write guard and redaction hooks, secrets hook, and the bench team of roles for Claude Code.
