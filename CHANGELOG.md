# Changelog

All notable changes to ec20-voice-steer. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This is a proof of concept. Nothing listed here has run against a real EC20 or a real array yet, and each release
says what was tested and how.

## Unreleased

### Added
- EC20 REST client and the `tracking`, `rest-position`, `rest-recall` and `rest-save` commands, with the camera
  login in `.env`. Written from Epiphan's EC20 REST API spec, so each call is a bench test (T8, #30).
- `ec20-steer doctor`, a read-only preflight for the camera, the REST login and the array's port.
- Site tester guide for the AV person at a test site, and a troubleshooting page.
- Issue templates for bug reports and bench results.
- A review brief for the Epiphan reviewers, with the gates before any outside site.
- This changelog.

### Fixed
- The mock arrays no longer print a traceback when a client quits without closing the connection.

### Tested
- 532 unit tests, no network. The REST client runs against a fake camera that issues a real Digest challenge.

### Changed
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
