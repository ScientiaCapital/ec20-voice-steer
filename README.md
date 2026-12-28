<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
    <img alt="Epiphan ec20-voice-steer: the ceiling mic array points the EC20, with no tracking processor in between" src="docs/assets/banner-light.svg" width="720">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/ScientiaCapital/ec20-voice-steer/actions/workflows/ci.yml"><img alt="ci" src="https://github.com/ScientiaCapital/ec20-voice-steer/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-blue">
  <a href="LICENSE"><img alt="License: Apache 2.0" src="https://img.shields.io/badge/license-Apache%202.0-blue"></a>
  <img alt="Status: proof of concept" src="https://img.shields.io/badge/status-proof%20of%20concept-lightgrey">
</p>

<p align="center">
  <a href="#what-it-tests">What it tests</a> ·
  <a href="#how-it-fits-together">How it fits together</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="docs/review-brief.md">Review brief</a> ·
  <a href="docs/site-tester-guide.md">Site tester guide</a> ·
  <a href="docs/troubleshooting.md">Troubleshooting</a> ·
  <a href="docs/test-plan.md">Test plan</a> ·
  <a href="SECURITY.md">Security</a>
</p>

# ec20-voice-steer

Put an Epiphan EC20 back on the presenter from a ceiling microphone array's talker positions, with no tracking processor in the rack.

A lecture room asked for a correction, not a replacement. When a camera's own tracking ends up on the wrong person, something has to put it back on the presenter without a human. A ceiling microphone array already knows where the person talking is. `ec20-steer run` reads those talker positions, decides which saved preset fits, and recalls that preset on the EC20. The bridge is this program on a small computer, so the room needs no tracking processor.

That correction is the goal, and it isn't finished. Today the bridge recalls a preset when the talker moves to a new region. It can't yet notice a camera that has drifted while the talker stays put. The [drift check note](docs/drift-check.md) has the options.

The recall is a VISCA message. The EC20 docs list Sony VISCA on port 52381, a port that can't be changed ([EC20 network settings](https://kb.epiphan.com/ec20/ec20-network-settings)). That page doesn't name the transport. On December 27, 2026, one bench EC20 on firmware 3.6.44 gave no reply on UDP 52381, with or without the VISCA over IP header. It did answer VISCA with no header on UDP 1259, and preset save and recall worked there, so `ec20-steer` uses that form by default. The evidence is in the [findings](docs/ec20-visca-findings.md).

Some arrays, such as the Audio-Technica ATND1061, can send a recall themselves and need no bridge ([recipe](docs/atnd1061-recipe.md)). The ATND1061 sends VISCA over IP to port 52381, so that path depends on why the port gave no reply. That's an open question for Epiphan engineering.

This is a proof of concept. Preset save and recall ran on one bench EC20, and so did switching its tracking and reading its position over the REST API. Everything else is tested without hardware, against a fake camera and mock arrays, and nothing has run against a real array yet. That camera refused every recall while its Presenter tracking was on, and took them once tracking was off. So correcting a tracking camera means switching tracking off, recalling the preset, and switching tracking on again. That worked with one person, with the commands run one after another. `--switch-tracking` now does it in one step, tested against a fake camera and not yet on the bench. The rest of that question is T7 in the [test plan](docs/test-plan.md). The [review brief](docs/review-brief.md) says what is shown, what isn't, and how to check it in about 15 minutes.

## What it tests

| Test | Question | State |
|---|---|---|
| T1 | Does the EC20 accept a VISCA preset recall from a third-party sender on the network? | Run on one bench EC20. It did with no header on UDP 1259, and gave no reply on UDP 52381. With Presenter tracking on, it refused the recall |
| T2 | Does zone to preset routing work, including two talkers going back and forth? | Built with a laptop standing in for the array |
| T3 | Does Pearl Mini record the shot changes, and can Epiphan Edge share the clip? | Bench test, no code needed |
| T4 | Does a real ceiling array do the same thing? | Waiting on an array |
| T5 | Can the EC20 bring the array's Dante audio to a Pearl Nano, which has no Dante input? | Bench test |
| T6 | What does the EC20 do with each VISCA message: with and without the header, across the preset range, and while tracking is on? | Steps 1 to 14, 16 and 19 run on one bench EC20 |
| T7 | Can the EC20's own Zone tracking hold the shot on the front of a room, alone or together with voice steering? | Bench test |
| T8 | Does the EC20's REST API switch tracking, read the camera's position, and recall presets like VISCA does? | It switched tracking and read the position on one bench EC20. A REST recall answers HTTP 200 while Presenter tracking is on, but tracking keeps the camera |

Each row is written out in the [test plan](docs/test-plan.md), with a place for the results.

## How it fits together

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.svg">
    <img alt="A ceiling microphone array, or a laptop standing in for it, sends a VISCA preset recall to the EC20 over UDP. The plan is that Pearl Mini records the EC20 over NDI|HX or RTSP and the clip is shared from Epiphan Edge. A bench test also sends Dante audio from the array into the EC20 and on to Pearl Nano over RTSP or SRT." src="docs/assets/architecture-light.svg" width="880">
  </picture>
</p>

The diagram shows the camera side. An array that reports positions reaches the camera through the bridge in [Steering from talker position](#steering-from-talker-position). The laptop stand-in (`ec20-steer route`) sends the standard Sony preset recall with no header, to UDP 1259. An array such as the ATND1061 sends its recall as VISCA over IP to port 52381 instead ([recipe](docs/atnd1061-recipe.md), from Audio-Technica's manual), so a pass with the laptop doesn't carry over to that array by itself. T4 in the [test plan](docs/test-plan.md) tests a real one. The plan for T3, not yet run, is that Pearl Mini takes the EC20 in over NDI|HX or RTSP ([pearl-family/network-ip-video-inputs-and-ndi-support](https://kb.epiphan.com/pearl-family/network-ip-video-inputs-and-ndi-support)), records, and uploads the recording to Epiphan Edge. That upload needs the file management subscription ([pearl-family/configure-afu-to-epiphan-edge](https://kb.epiphan.com/pearl-family/configure-afu-to-epiphan-edge)). Neither step needs code.

The EC20 also takes Dante audio in, two channels (one stereo pair), and has no Dante output ([EC20 feature list](https://kb.epiphan.com/ec20/ec20-feature-list)). Pearl Nano takes one RTSP or SRT source at a time, with audio embedded ([pearl-nano/pearl-nano-av-inputs](https://kb.epiphan.com/pearl-nano/pearl-nano-av-inputs)), and doesn't support Dante audio ([pearl-family/network-ip-video-inputs-and-ndi-support](https://kb.epiphan.com/pearl-family/network-ip-video-inputs-and-ndi-support)). T5 tests whether one array can both steer the camera and feed the room audio through it to a Pearl Nano, with no Dante adapter in the rack.

What's verified, what's a bench test, and what's still unknown is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quick start

Requirements: Python 3.12 or newer and [uv](https://docs.astral.sh/uv/). CI runs on Linux for every pull request, and on macOS nightly. Windows isn't tested, and `route` reads keys with `termios`, which Windows doesn't have.

Start with nothing on the bench. These commands contact no camera and no array:

```bash
git clone https://github.com/ScientiaCapital/ec20-voice-steer.git && cd ec20-voice-steer
uv sync --group dev
uv run pytest -q                   # unit tests, no network
uv run ec20-steer --dry-run run --config config.example.yaml   # a scripted room, decisions printed, nothing sent
```

[Try it with nothing on the bench](#try-it-with-nothing-on-the-bench) puts a mock array in the path.

The rest of this section needs a bench EC20 on the same network as your laptop. Don't point this at a camera in a room someone is using.

```bash
cp .env.example .env               # set EC20_STEER_IP to the bench EC20
uv run ec20-steer doctor           # read-only preflight: camera, REST login, array port
uv run ec20-steer version          # a safe first check: a completion or a timeout
uv run ec20-steer save 1           # save the current position as preset 1
# move the camera in the EC20 web interface, then
uv run ec20-steer save 2
uv run ec20-steer recall 1         # the camera should move back
uv run ec20-steer route            # keys 1 to 9 are zones, 0 is wide, q quits
```

`ec20-steer` sends VISCA with no header to UDP 1259. `--header` sends it with the VISCA over IP header to UDP 52381, and `--port N` picks another port. After an ACK, a single command waits up to 10 seconds for the completion (`EC20_STEER_COMPLETION_S`, or `--timeout` if that is longer) and says so when none comes. On the bench, a recall of a preset that wasn't saved got an ACK and no completion. If your `.env` comes from an older copy of `.env.example`, delete its `EC20_STEER_PORT=52381` line, because it overrides the new default.

`save` overwrites a preset on the camera. `route --mic` uses a crude laptop mic level trigger instead of keys, and needs `uv sync --extra mic`. Zones and the debounce are in `src/ec20_voice_steer/zones.default.json`, and `route --config` takes your own file.

The EC20 also has an HTTP REST API ([EC20 technical specifications](https://kb.epiphan.com/ec20/ec20-technical-specifications)). Epiphan publishes its [EC20 REST API spec](https://epiphan-video.github.io/pearl_api_swagger_ui/?product=EC20), and the client here is written from it. Switching tracking, reading the position and recalling a preset have run on one bench EC20. `rest-save`, Zone mode and HTTPS haven't ([T8](docs/test-plan.md)). Put the camera's administrator login in `.env` as `EC20_STEER_USER` and `EC20_STEER_PASSWORD`, then:

```bash
uv run ec20-steer tracking status            # read the tracking settings. Read this before writing
uv run ec20-steer tracking on --mode zone    # switch tracking, then print what the camera reports
uv run ec20-steer rest-position              # read pan, tilt and zoom
uv run ec20-steer rest-recall 1              # recall a preset over REST
uv run ec20-steer rest-save 2                # overwrites preset 2, with no undo
```

### A camera whose own tracking is on

The bench EC20 refuses a preset recall while its Presenter tracking is on. With `--switch-tracking`, `recall` and `route` read the tracking setting first. If tracking is on, they turn it off, recall the preset, wait for the camera to arrive, and turn tracking on again. If it is off, they leave it off. For `run`, set `camera.switch_tracking: true` in the config file. All three need the REST login in `.env`.

```bash
uv run ec20-steer recall 1 --switch-tracking
```

If tracking can't be turned on again, the program says `TRACKING IS STILL OFF` and tries again on the next recall and when it exits. The steps worked one at a time on one bench EC20 with one person in the room. As one command, they are tested against a fake camera only, and nothing is known yet about a room with several people ([T7](docs/test-plan.md)).

To see what a ceiling array sends before it ever reaches the camera, run the laptop as a fake EC20:

```bash
uv run ec20-steer listen           # decode each VISCA packet on UDP 52381, answer like a camera
```

Point the array's camera control target at the laptop. Each packet is printed and decoded, flagged when it has no VISCA over IP header, an unrecognized message, or a sequence jump, and compared byte for byte with what `ec20-steer --header` sends. The listener plays the documented port, so it answers VISCA over IP only. It decodes a packet with no header and doesn't answer it. The listener answers only requests it recognizes, and each line says what it sent back. `listen --no-reply` decodes without answering, and `listen --port N` picks another port. `listen` reads nothing from `.env` and sends nothing to a camera. By default it binds 127.0.0.1, so only this machine can reach it. To hear an array, pass `listen --bind` with the laptop's bench network address (or `0.0.0.0` for every interface). It then answers any sender that can reach that address, so run it on the bench network, from the repo root so `docs/run.log` stays gitignored.

The camera address must be one IP address, not a host name. Multicast, broadcast and unspecified addresses are refused. A public (non-private) address is refused unless you pass `--allow-public`. With `--header`, each reply is matched to its request by sequence number, and a reply with another number is dropped. Without the header there is no sequence number. The program then drops replies that were already waiting and any completion that comes before the ACK, but an ACK or an error that arrives after its command timed out can be taken for the reply to the next one.

To work on the code without a camera:

```bash
uv run pytest -q                   # unit tests, no network
bash tests/hook-test.sh            # Edge write guard, redaction and secrets hook
uv run ruff check . && uv run ruff format --check .
uv run mypy
```

| Path | What it is |
|---|---|
| `src/ec20_voice_steer/` | The package: the VISCA and REST clients, the position bridge with its array sources and mock arrays, the zone router, settings, and the `ec20-steer` command. [AGENTS.md](AGENTS.md) maps each file |
| `config.example.yaml` | An example bridge config that runs with nothing on the bench |
| `docs/test-plan.md` | The bench tests and the open questions |
| `docs/ARCHITECTURE.md` | What is verified, what is a bench test, and what is unknown |
| `docs/drift-check.md` | A design note on noticing a camera that has drifted. Nothing in it is built |
| `docs/review-brief.md` | What is shown and what isn't, how to check it, and the gates before any outside site |
| `docs/troubleshooting.md` | What each error means and what to check |
| `docs/site-tester-guide.md` | What a site's AV person needs to know before testing it in a room |
| `docs/assets/`, `scripts/build_readme_art.py` | The README banner and diagram, built from Epiphan Brand colors and the official logos |
| `.claude/settings.json`, `.claude/hooks/` | Edge write guard, redaction and secrets hooks for Claude Code |
| `tests/` | Unit tests and the hook and permission tests, with redaction cases shared with Fleetwatch |
| `.env.example` | The settings `ec20-steer` reads. Copy it to `.env`, which is gitignored |
| `AGENTS.md`, `CONTRIBUTING.md` | The rules for AI assistants and for people. They're the same rules |

## Trying it in a real room

If a site has agreed to test this, give their AV person the [site tester guide](docs/site-tester-guide.md). It says what the program changes on the array and the camera, what we need to know in advance, and how to put everything back. The order of work for the visit is in the [site run sheet](docs/site-run-sheet.md).

## Steering from talker position

Some arrays can't send a camera command themselves, but they do report where the talker is. `ec20-steer run` reads those positions, decides which preset fits, and recalls it on the EC20. There is still no tracking processor in the rack: the bridge is this program on a small computer.

```text
ceiling array   ->   position source   ->   decision engine   ->   steerer   ->   EC20
or a mock array      one event shape        regions, dwell,        or a dry       VISCA
                     for every array        hysteresis, silence    run            preset recall
```

The decision engine doesn't know which array it is listening to. It matches each position to a region, waits for the talker to stay there (dwell), keeps them in their region until they are clearly outside it (hysteresis), and goes to the wide shot on silence or when more than one person is talking. It also limits how often it recalls a preset.

### Arrays

| Array | How it is read | State |
|---|---|---|
| Shure MXA925 | Command strings on TCP 2202, positions in centimeters | Built against a mock array. Not run on an array. Written from Shure's MXA920 command strings, and checked against the MXA925 page for the talker position commands |
| Nureva HDL310 and HDL410 | Local REST API with Server-Sent Events, positions in millimeters | Decoding built against a mock stream. Can't sign in yet |
| Yamaha RM-CG | Remote control protocol on TCP 49280, beam angles | Connects and keeps the meter running. No parser yet, so no positions |
| Sennheiser TeamConnect Ceiling 2 | Sennheiser Sound Control on UDP 45, beam angles | Built against a mock array. Not run on an array |
| Audio-Technica ATND1061 | Not read. It sends VISCA over IP itself | No adapter. See the [recipe](docs/atnd1061-recipe.md) |

Each array has a note in [docs/protocol-notes](docs/protocol-notes) that says what is documented and where, what is unverified, and what is missing.

### Try it with nothing on the bench

`config.example.yaml` reads a scripted scenario, so this needs no array and no camera. With `--dry-run` no camera is contacted, and each decision is printed.

```bash
uv run ec20-steer --dry-run run --config config.example.yaml
```

To put a mock array in the path, run one in a second terminal and point the bridge at this machine:

```bash
uv run ec20-steer mock --source shure --scenario question
EC20_STEER_SOURCE_HOST=127.0.0.1 uv run ec20-steer --dry-run run --config config.mock-shure.yaml
```

Here `config.mock-shure.yaml` is the example with `source.type: shure` and the frame the mock uses. The scenarios are `walk`, `question`, `two-talkers`, and `silence`. Without `--dry-run`, `run` sends each recall to the camera in `.env`. Use a bench EC20 only.

### Config reference

The config file holds the source type, the thresholds, and the regions. It holds no addresses and no credentials. Those stay in `.env`.

| Key | Default | What it does |
|---|---|---|
| `source.type` | none | `scenario`, `replay`, `shure`, `nureva`, `yamaha`, or `sennheiser` |
| `source.scenario` | none | Which script the `scenario` source plays |
| `source.capture` | none | Which capture file the `replay` source plays |
| `source.rate_ms` | 200 | How often the array should report, for arrays that let the reader choose |
| `source.force_rate` | false | Use `source.rate_ms` even when the array is already reporting at a rate of its own |
| `source.restore_rate` | true | Put the array's own report rate back when disconnecting, for arrays whose rate setting persists |
| `source.frame` | at the origin | Where the array is in the room: `offset_x_m`, `offset_y_m`, `rotation_deg`, `flip_x`, `flip_y`, `height_m` |
| `camera.switch_tracking` | false | Turn the camera's tracking off for each recall and on again after it. Needs the REST login in `.env` |
| `engine.home_preset` | 0 | The wide shot |
| `engine.go_home` | true | Go to the wide shot on silence and when more than one person talks. Set it to false for a camera that is tracking, so a pause leaves the camera on the person it follows |
| `engine.dwell_ms` | 800 | A talker must stay in a new region this long before the shot changes |
| `engine.hysteresis_m` | 0.3 | A talker stays in their region until this far outside it, for boxes and polygons |
| `engine.hysteresis_deg` | 5.0 | The same margin for sectors |
| `engine.silence_ms` | 5000 | With no talker in any region for this long, go home |
| `engine.crosstalk_ms` | 1500 | Talkers trading between regions inside this window count as more than one talker. 0 turns it off |
| `engine.cooldown_ms` | 0 | After leaving a preset, wait this long before returning to it. Home is exempt |
| `engine.min_interval_ms` | 1000 | At least this long between any two recalls |
| `engine.min_level_db` | none | Ignore events quieter than this, when the array reports a level |
| `engine.require_voice` | false | Ignore events the array marks as not speech |

A region has a `name`, a `preset` from 0 to 254, and a `shape`. It can also have its own `dwell_ms`, which replaces the engine's for that region, and a `priority`. When people in different regions talk at once, the region with the highest priority keeps the shot. With equal priorities, which is the default, the engine goes home.

The shapes:

| Shape | Keys | For |
|---|---|---|
| `box` | `x: [low, high]`, `y: [low, high]`, and `z` if height matters | Arrays that report positions |
| `polygon` | `points: [[x, y], ...]` | Arrays that report positions |
| `sector` | `azimuth: [from, to]`, which may pass through 0, and `elevation` if needed | Arrays that report angles |

The defaults are starting values. None has been tuned on a bench.

### Calibration

`ec20-steer calibrate` makes a region from where someone stands: one person stands in a spot and talks, and the command writes a region around the positions the array reports. The walkthrough is in [docs/calibration.md](docs/calibration.md). `ec20-steer watch` is the live view that goes with it: it prints each position, the region it falls in, and each decision the bridge would make, and it contacts no camera.

### Capture and replay

`ec20-steer capture` records what an array reports to a file, and the `replay` source plays that file back with the same gaps between events. One recording from a real room can then be run again as often as needed, to tune the thresholds or to check a change, with no array and no camera.

```bash
uv run ec20-steer capture --config config.yaml --out captures/room.capture.jsonl
```

`run` and `watch` take `--capture FILE` as well, which records over the same connection that steers. Use that in a real room. A second reader on the same array from the same machine is refused. A capture file that already holds events isn't added to unless `--append` is given.

To play it back, set `source.type: replay` and `source.capture` to the file, then run the bridge with `--dry-run`. A capture from a Shure array is read again from the array's own text, through the `frame` in the config file at the time of the replay. So if the frame turns out to be wrong, correct it and replay. There is no need to record again.

A capture holds positions and angles, and no audio. It can still say where people stood in a real room, so `captures/` and `*.capture.jsonl` are gitignored. Commit one as a test fixture only after checking it by hand.

### What a site needs to provide

For every array:

- The array's address and, where it has one, a sign-in. Both go in `.env`, never in a tracked file
- The array's firmware version
- A floor plan with the array's position and the spots that should each get a camera preset
- The EC20 presets stored for those spots, and which preset is the wide shot

Each array adds a few things of its own:

| Array | Also needed | Full list |
|---|---|---|
| Shure MXA925 | Whether Optimize tracking is used and which array is the reporter, the ceiling height set in Designer, whether the array is square or round, and which way its LED bar points | [shure.md](docs/protocol-notes/shure.md) |
| Nureva HDL310 and HDL410 | The HDL model, a room layout checked in the Nureva app, and which way the primary bar faces | [nureva.md](docs/protocol-notes/nureva.md) |
| Yamaha RM-CG | Firmware 2.0.0 or later, and how the array is mounted | [yamaha.md](docs/protocol-notes/yamaha.md) |
| Sennheiser TeamConnect Ceiling 2 | The mounting height, how the orientation is set, and any SSC password | [sennheiser.md](docs/protocol-notes/sennheiser.md) |

## Working with Claude Code and Epiphan Edge

The project folder includes the same safety hooks as the [Epiphan Edge Claude Kit](https://github.com/ScientiaCapital/epiphan-edge-claude-kit). Reads run without asking. Every Edge write asks first. Stream keys and passwords are replaced with a placeholder before Claude sees them, and bypass mode is off. `EPIPHAN_READ_ONLY=1 claude` blocks every Edge write outright.

VISCA commands go straight to the camera and don't pass through Epiphan Edge, so the Edge write guard doesn't cover them. The trust model and known limits are in [SECURITY.md](SECURITY.md).

## Data handling

Bench runs can name rooms, people, and camera addresses. None of that belongs in this repository. `docs/run.log`, where `route` appends each recall, is gitignored, and so is `.env`. Tests use the documentation address range `192.0.2.0/24` and run without a network.

## Development

Python 3.12, uv, ruff, and pytest. Work on a branch and open a pull request with the commands you ran and their output. Commit messages follow Conventional Commits. CI runs lint, tests on Linux (and on macOS nightly), the hook and permission tests, the [review brief](docs/review-brief.md)'s checklist, and a gitleaks scan of the full history. Main needs a second reviewer.

To rebuild the README art after a change, run `python3 scripts/build_readme_art.py`.

## Status

Proof of concept. Built: the VISCA client, the REST client, the `doctor` preflight, the zone router with its debounce, the key and mic stand-ins, the fake EC20 listener, the position bridge with its decision engine, and the array adapters listed above with their mock arrays, all tested without a network. On December 27, 2026, the VISCA client ran against one bench EC20 (T1 steps 1 to 5, T6 steps 1 to 12 and 19). The defaults come from that run, and presets 1 to 8 were recalled with them on December 28, 2026, with tracking off. With Presenter tracking on, the camera refused the recalls (T6 step 14). The REST client switched tracking and read the position on the same camera (T8). Switching tracking around a recall is built in (`--switch-tracking`) and tested without hardware. Not yet done: that switch on a real EC20, the zone router or the bridge on a real EC20, and any run against a real array. The Nureva adapter can't sign in yet, and the Yamaha adapter has no parser yet. The bridge recalls a preset when the talker changes region. It doesn't yet notice a camera that has drifted while the talker stays put. Next steps: T2 with the back and forth rows, T7 with a second person, and the rest of T8 on a bench EC20, then an array.

## License

Copyright 2026 Epiphan Systems Inc. Licensed under the [Apache License 2.0](LICENSE); see [NOTICE](NOTICE) for third-party components.

ec20-voice-steer is not an officially supported Epiphan product. Epiphan, Epiphan Edge, Pearl, Pearl Mini, Pearl Nano, and EC20 are trademarks of Epiphan Systems Inc. Dante is a trademark of Audinate. Audio-Technica, Shure, Nureva, Yamaha, Sennheiser, and Q-SYS are trademarks of their owners.
