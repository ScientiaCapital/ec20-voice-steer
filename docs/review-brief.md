# Review brief

For the Epiphan engineering and product reviewers of ec20-voice-steer. It says what this repository is, what has and
hasn't been shown to work, how to check it yourself in about fifteen minutes, what we ask you to decide, and when you
hear about testing, especially testing with an outside site.

The repository is a proof of concept, copyrighted to Epiphan Systems Inc. and not an officially supported Epiphan
product ([NOTICE](../NOTICE)). Anything an outside site sees represents Epiphan, so nothing goes to a site before the
reviewers have signed off at gate 0 below.

The repository has been public since December 28, 2026, so anyone can already read it. That isn't the gate 0 sign-off:
nobody points an outside site at it before then. The pull requests up to that day merged without a second reviewer, on
the maintainer's decision, so this review is the first by a second person.

## What it is

A small program that reads talker positions from a ceiling microphone array and recalls a saved preset on an EC20
when the talker moves to a new region. The aim is to put a camera whose own tracking lost the presenter back on them,
without a human and without a tracking processor. It doesn't do that yet. It can't notice that the camera has drifted
while the talker stays put ([drift check](drift-check.md)), and
on the bench the camera refused every recall sent while its Presenter tracking was on. The recall worked once tracking was
off, and tracking picked the person up again when it was turned back on. That works from software, one command at
a time, with tracking switched over the REST API and the preset recalled over VISCA. `--switch-tracking` does it in one step. That
is tested against a fake camera and not yet run on the bench.
It also has bench commands for the EC20's VISCA and REST interfaces. [README](../README.md) and [ARCHITECTURE](ARCHITECTURE.md) have the detail.

## What is shown, and what isn't

| Area | State | Evidence |
|---|---|---|
| VISCA client | Preset save and recall worked on one bench EC20, firmware 3.6.44, on December 27, 2026, with no header on UDP 1259. UDP 52381 gave no reply | [findings](ec20-visca-findings.md), [test plan T1](test-plan.md) |
| Tracking switch (`--switch-tracking`) | Works against a fake camera | Unit tests. Not run on an EC20 as one step |
| Zone router | Works against a fake camera | Unit tests. Not run on an EC20 |
| Position bridge: engine, regions, calibrate, capture, replay | Works against mock arrays | Unit tests and `ec20-steer run --dry-run` on a scripted scenario |
| Shure MXA source | Built from Shure's published command strings. Not run on an array | [protocol note](protocol-notes/shure.md) |
| Sennheiser, Nureva, Yamaha sources | Partly built. Not run on an array | [protocol notes](protocol-notes/) |
| EC20 REST client | Built from Epiphan's published [EC20 REST API spec](https://epiphan-video.github.io/pearl_api_swagger_ui/?product=EC20). Switching tracking, reading the position and recalling ran on one bench EC20. Saving a preset, Zone mode and HTTPS didn't | [test plan T8](test-plan.md), [findings](ec20-visca-findings.md) |
| What the EC20 does with each VISCA message | Partly known: T6 steps 1 to 14, 16 and 19 ran on one bench EC20 | [test plan T6](test-plan.md), [findings](ec20-visca-findings.md) |
| Whether a recall holds while the camera's tracking is on | It doesn't in Presenter mode: the camera answers `ERROR 906041ff` and tracking carries on. Turning tracking off, recalling, and turning it on again worked with one person, by hand and with tracking switched over the REST API. Zone mode and a second person in the room haven't been tried | [test plan T6 and T7](test-plan.md), [findings](ec20-visca-findings.md) |

One bench EC20 has been tested. The position bridge and the zone router haven't run
against a real EC20, and nothing has run against a real array. The defaults (no header, UDP 1259) come from the
December 27 bench run. On December 28, 2026, `version`, `doctor` and two preset recalls worked with those defaults on
the same camera, and then the tracking rows above ran. The product claims in the docs cite kb.epiphan.com page ids, or are marked as bench tests.

## Check it yourself

About fifteen minutes, on a laptop with Python 3.12 and [uv](https://docs.astral.sh/uv/). None of it needs a camera.

```bash
uv sync --group dev
uv run pytest -q                       # unit tests, no network
bash tests/hook-test.sh                # Edge write guard, redaction, secrets hook, permission rules
uv run ruff check . && uv run ruff format --check .
uv run ec20-steer --help
uv run ec20-steer --dry-run run --config config.example.yaml     # a scripted room, decisions printed, nothing sent
uv run ec20-steer mock --source shure --scenario question        # in one terminal: a mock Shure array
EC20_STEER_SOURCE_HOST=127.0.0.1 uv run ec20-steer watch --config config.mock-shure.yaml   # in another: positions and decisions
```

For the last pair, `config.mock-shure.yaml` is `config.example.yaml` with `source.type: shure` and the frame the mock
uses. `watch` contacts no camera. It prints each position the mock reports, and a line that starts with `>>>` for each
decision: the lectern, then the seats, then the lectern again. Stop both with Ctrl-C.

To run all of it in one go, use `bash scripts/review-checklist.sh`. CI runs the same script on every pull request.

## What we ask you to review

1. Cleanliness. No customer, school, person or room names, no camera addresses, no unannounced product details, in
   any file. [CONTRIBUTING](../CONTRIBUTING.md) and [AGENTS.md](../AGENTS.md) list the rules.
2. Claims. Every Epiphan product statement against kb.epiphan.com, and the REST material against what engineering
   considers the spec of record.
3. Safety. What the program can do to a camera and to an array: [SECURITY.md](../SECURITY.md) has the trust model,
   and [the site tester guide](site-tester-guide.md) says what a site is told.
4. Positioning. The words "proof of concept" and "not an officially supported Epiphan product" wherever the project
   is described, and whether the Apache 2.0 license and the repository's home fit how Epiphan wants it shared.
5. Whether it works: run the commands above, and read the diffs of anything you care about. Main takes changes only
   through pull requests, and CI runs lint, unit tests on Linux (and on macOS nightly), the hook tests, this checklist, and a
   secrets scan.

## Decisions we need from you

- Where the repository lives. It should be in an Epiphan organization, with the maintainers named as owners.
- Who reviews pull requests for main, and who may approve sharing with an outside site.
- Which VISCA interface a third party should use. The docs list Sony VISCA on port 52381 (kb: ec20/ec20-network-settings),
  and the bench EC20 gave no reply there on UDP, with or without the header. It answered VISCA with no header on UDP
  1259, and the version inquiry on TCP 5678. Is that the intended interface, and is 52381 expected to answer? An array
  that can only send VISCA over IP to 52381 depends on this.
- Whether the published REST spec is final, and whether this repository may cite it and build on it as it is. Its
  examples disagree on the tracking start position and the start area, so engineering's answer goes into T8.
- What an outside site may be promised: a test, no support, and no firmware change.
- Whether the EC20 is meant to refuse a preset recall while its own tracking is on, as the bench camera did with
  `906041ff`, and whether `POST /ai/param` is the right way for a third party to switch tracking off and on around a
  recall. It worked on the bench. The camera refused the first recall right after tracking went off and took the next one.
- Whether a REST recall is meant to answer HTTP 200 when tracking then keeps the camera, as it did on the bench, and what
  units `GET /movement/current-position` uses.
- Why the preset previews in the web interface are missing or wrong. The docs say each saved preset shows a snapshot
  from when it was created (kb: ec20/ec20-web-interface-overview). On the bench EC20, presets 1, 2 and 4 show
  "No preview", and preset 3 shows a picture of a different place from before the camera came to the bench. Presets 1
  and 2 were saved over VISCA, and 3 and 4 in the web interface. Presets 5
  to 8, saved in the web interface later that day, each show a picture.
- Where the reviewers hear about testing: an email list or a chat channel, agreed up front.

## Gates and who is told

| Gate | What has to be true | Who signs off | Who is told |
|---|---|---|---|
| 0. Before any outside share | Repository reviewed as above. CI green on main. Site tester guide read. The [gate 0 checklist](gate-0-checklist.md) is the list to tick | Both reviewers | Both, with this brief |
| 1. Bench on Epiphan's own devices | T1, T2, T6 steps 1 to 13, T8 steps 1 to 5 and T7 run, with results and firmware versions in the docs | Maintainer. Reviewers read the summary | Both, a short note after each test group. Immediately if a camera misbehaves |
| 2. Before a site visit | `ec20-steer doctor` passes on the bench. The mock-array scenarios and a replayed capture behave. The site's answers to the tester guide's questions are in. A written plan to put the camera and the array back as found | Both reviewers | Both, before any date is confirmed with the site |
| 3. At the site | The camera and sandbox are named out loud first. [Site run sheet](site-run-sheet.md) followed. Every session recorded with `--capture` | Maintainer on site | Both, a debrief within one working day of each session |
| 4. After the site | Findings go into the docs with no site name. A decision to continue, change or stop | Both reviewers | Both, and the site is told what was learned |

The bench showed on December 28, 2026 that the camera refuses a recall while Presenter tracking is on. That changes the
design, not just the numbers, so it is the first thing for the reviewers to read. Any later result like it reaches them
the same day.

## What stays out of this repository

Names of sites, people and rooms, camera and array addresses, serial numbers, recordings and captures from a real
room, and anything unannounced. Notes from a site visit live in an untracked file, and captures are gitignored.
