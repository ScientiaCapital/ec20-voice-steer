# Architecture

This page says how ec20-voice-steer is put together, and keeps three things apart: what Epiphan's documentation says, what is a bench test, and what is unknown. The kb.epiphan.com facts were read on November 5, 2026 and checked again on December 27, 2026, with the page id beside each one. The bench results are from one bench EC20 on December 27 and 28, 2026, and are in the [findings](ec20-visca-findings.md). Nothing here comes from memory, and nothing here has run against a real array.

## The idea

A lecture room asked for a correction: when a camera's own tracking ends up on the wrong person, something has to put it back on the presenter without a human. A ceiling microphone array already knows where the person talking is. If that position can pick a saved preset, and the EC20 takes the recall, the room needs no tracking processor:

```text
today, often:   ceiling array  ->  tracking processor  ->  EC20
tested here:    ceiling array  ->  ec20-steer run      ->  EC20
or, for an array that sends VISCA itself:
                ceiling array  ->  EC20
```

`ec20-steer run` is a program on a small computer, not a box in the rack. An array that can send a camera command itself, such as the Audio-Technica ATND1061, would need no bridge at all, if the EC20 accepts the recall it sends. That is T4, and the [recipe](atnd1061-recipe.md) has the checklist. That array sends VISCA over IP to port 52381, where the bench EC20 gave no reply over UDP. Why is an open question for Epiphan engineering.

## The parts

| Part | What it does | Where it lives | State |
|---|---|---|---|
| Position bridge | Reads talker positions and decides which preset fits | `sources/`, `events.py`, `regions.py`, `engine.py`, `steer.py`, `config.py` | Tested against mock arrays. Not run on an array |
| VISCA client | Sends the preset recall, and the bench commands | `visca.py` | Ran on one bench EC20. Recalls are refused while its Presenter tracking is on |
| REST client | Switches tracking, reads the position, recalls and saves presets | `rest.py` | Switched tracking, read the position and sent a recall on one bench EC20. Saving a preset not run |
| Tracking switch | Turns the camera's tracking off for a recall and on again after it, when asked to | `tracking.py` | Tested against a fake camera. The same steps ran one at a time on one bench EC20 |
| `doctor` | A read-only preflight for the camera and the array | `cli.py` | The VISCA check passed on the bench EC20. The REST and array checks are tested against fakes |
| Zone router | The laptop stand-in for an array that sends VISCA itself | `router.py`, `zones.default.json` | Tested against a fake camera |
| Fake EC20 | Decodes what an array sends, before it reaches a camera | `listener.py` | Tested |
| Mock arrays, scenarios, capture and replay | Play an array, or a recorded room, with nothing on the bench | `mocks/`, `scenarios.py`, `capture.py`, `sources/replay.py` | Tested |

## The position bridge

```text
ceiling array   ->   position source   ->   decision engine   ->   steerer   ->   EC20
or a mock array      one event shape        regions, dwell,        or a dry       VISCA
                     for every array        hysteresis, silence    run            preset recall
```

| Step | What happens | Where it lives |
|---|---|---|
| 1 | The array reports a talker's position or the beam's angle | The array, or a mock in `src/ec20_voice_steer/mocks/` |
| 2 | A source turns the report into one event shape, in room meters or in degrees | `src/ec20_voice_steer/sources/`, `events.py` |
| 3 | The engine matches the event to a region and decides whether the shot should change | `engine.py`, `regions.py`, the config file |
| 4 | The steerer recalls the preset, or only prints the decision in a dry run | `steer.py`, `visca.py`, `tracking.py` |

The engine knows nothing about arrays or cameras. It waits for a talker to stay in a new region (dwell), keeps them in their region until they are clearly outside it (hysteresis), goes to the wide shot on silence or when talkers trade between regions, and limits how often it recalls. With `go_home: false` it leaves the camera where it is in those two cases, which suits a camera that is tracking. A recall that switches tracking takes seconds, so decisions that queue up behind it aren't replayed: only the last one is sent. Every threshold is in the config file, and none has been tuned on a bench. The bridge hasn't run against a real array or a real EC20.

The bridge recalls a preset when the talker changes region. It doesn't read the camera, so it can't yet notice a camera that has drifted while the talker stays put. The steerer sends its recall over VISCA, not REST.

What each array's documentation says, and what is unverified, is in [protocol-notes](protocol-notes/). The config file holds no addresses and no sign-in. Those stay in `.env`.

## The camera side

`ec20-steer` talks to the EC20 over VISCA and over the REST API, both straight to the camera and both outside Epiphan Edge. One bench command also probes a TCP port.

| Interface | What `ec20-steer` uses it for | Source | State |
|---|---|---|---|
| VISCA with no header, UDP 1259, or VISCA over IP on UDP 52381 with `--header` | `version`, `save`, `recall`, `home`, `position`, `moveto`, `route`, `run`, and the version inquiry in `doctor` | The ports: kb ec20/ec20-network-settings, which doesn't say what UDP 1259 is for. The messages: the Sony VISCA forms, which no Epiphan page lists | UDP 1259 answered on one bench EC20. UDP 52381 gave no reply. T1 and T6 |
| TCP port 5678 | `probe-tcp` | The Port tab lists the port and doesn't say what it is for (kb: ec20/ec20-network-settings) | Answered the version inquiry on the bench EC20. Nothing else has been sent (T6 step 19) |
| HTTP REST API | `tracking`, `rest-position`, `rest-recall`, `rest-save`, and one read in `doctor` | Epiphan's published [EC20 REST API spec](https://epiphan-video.github.io/pearl_api_swagger_ui/?product=EC20), v1 | Partly run on one bench EC20, over plain HTTP (T8) |

### VISCA packet format

By default each datagram is the VISCA message alone, sent to UDP 1259. With `--header` it is an 8-byte header and the message, sent to UDP 52381. The header is the payload type (`0x0100` command, `0x0110` inquiry, `0x0200` control), the payload length, and a sequence number, all big-endian. Preset recall for camera address 1 is `81 01 04 3F 02 pp FF`, and preset save is `81 01 04 3F 01 pp FF`. This is the Sony VISCA over IP framing. The Epiphan pages confirm port 52381 (ec20/ec20-network-settings) and that VISCA over IP is supported (ec20/ec20-technical-specifications). They don't name the transport or list the messages. `ec20-steer` uses UDP. On December 27, 2026, one bench EC20 (firmware 3.6.44) answered the headerless form on UDP 1259 and gave no reply on UDP 52381 ([findings](ec20-visca-findings.md)).

A headerless message carries no sequence number. The client drops replies that were already waiting when it sends, and any completion that comes before the ACK. An ACK or an error that arrives after its command timed out can still be taken for the reply to the next one.

### REST API

The spec lists a base path of `/api/v1`, sign-in with HTTP Digest using the camera's administrator login, and every value in a request body as a JSON string. The client uses five of its calls:

| Call | Command | What the spec gives |
|---|---|---|
| `GET /ai/param` | `tracking status`, `doctor`, and the read-back after `tracking on` and `tracking off` | The tracking settings: `enable`, `mode` and the Presenter and Zone start settings |
| `POST /ai/param` | `tracking on`, `tracking off`, `--mode` | `enable` is `on` or `off`. `mode` is `tracking` or `zone`. The bench EC20 reports `tracking` for Presenter |
| `GET /movement/current-position` | `rest-position` | Pan, tilt and zoom as integers. No units |
| `POST /presets/recall`, `POST /presets/save` | `rest-recall N`, `rest-save N` | `presetNumber`, 0 to 254 |

The spec is published by Epiphan and is not a kb.epiphan.com page. The bench EC20 answered every call in the table except `POST /presets/save`, which hasn't been run ([findings](ec20-visca-findings.md)). Its examples disagree on a few values (the tracking start position is `current` in one and `currentLocation` in another, and the start area is `a` and `A`), so `tracking status` is read on the bench camera before anything is written. It doesn't say what a recall does while tracking is on. On the bench a REST recall answered HTTP 200 and tracking kept the camera, so HTTP 200 isn't proof that the camera moved. The login is in `.env` as `EC20_STEER_USER` and `EC20_STEER_PASSWORD`, and no error message prints it.

### The preflight

`ec20-steer doctor` checks that the pieces can be reached, and changes nothing. It sends the camera the VISCA version inquiry. With `--header` it first sends the sequence reset that starts every VISCA over IP connection from `ec20-steer`. Neither is a command to move the camera or to change a setting. With a login set, it reads the tracking settings over REST. With an array address set, it opens a TCP connection to the array and closes it with nothing sent. Each line says `ok`, `FAIL` or `skip`, and the exit code is 1 if any check failed. Gate 2 needs it to pass on the bench before a site visit.

## The recording side

Pearl Mini takes SRT, RTSP and NDI|HX network video inputs (pearl-family/network-ip-video-inputs-and-ndi-support). The plan is that it takes the EC20 in as a network source and records the shot changes, that the recording uploads to Epiphan Edge, which needs the file management subscription (pearl-family/configure-afu-to-epiphan-edge), and that the clip is shared from there. That is T3, and it hasn't been run. Neither step is code in this repository: Python can't call the Epiphan MCP tools, so the Edge part is a step in a Claude session, and every Edge write asks a person first ([SECURITY.md](../SECURITY.md)).

## Verified in Epiphan's documentation

- The EC20 docs list Sony VISCA on port 52381, a port that can't be changed (ec20/ec20-network-settings). The page names no transport.
- The EC20's network control interfaces are the REST API, VISCA over IP, NDI, ONVIF, and the browser interface (ec20/ec20-technical-specifications).
- Presets max is 255 (ec20/ec20-technical-specifications). `ec20-steer` accepts 0 to 254, because 0xFF ends a VISCA message and can't be a preset number in one byte.
- Auto tracking has Presenter and Zone modes. Zone mode calls a preset when the target enters one of up to four zones (ec20/ec20-auto-tracking-in-the-web-interface). The feature list calls it monocular humanoid tracking (ec20/ec20-feature-list). This repository tests the audio-based route.
- In Presenter mode the tracking start position can be the current location or a saved preset. With a preset, the camera returns to it when the target is lost for longer than the Target Retention Time (ec20/ec20-auto-tracking-in-the-web-interface).
- The EC20 takes Dante audio in, two channels (one stereo pair), and has no Dante output (ec20/ec20-feature-list).
- Pearl Mini takes SRT, RTSP and NDI|HX network video inputs (pearl-family/network-ip-video-inputs-and-ndi-support).
- Pearl Nano takes one network source at a time, RTSP or SRT, with audio embedded (pearl-nano/pearl-nano-av-inputs, pearl-nano/pearl-nano-tech-specs).
- The Crestron module's help pages say the module talks to the camera with HTTP REST requests, on port 80 by default (ec20/cannot-connect-to-the-device), and mention the digest authentication the camera uses (ec20/12-debug). No kb page lists the REST endpoints.

## Bench tests

These are in [the test plan](test-plan.md). T1 and T6 steps 1 to 14, 16 and 19 ran on one bench EC20, and T7 steps 8 and 12 in part. So did T8 steps 1, 3, 12 and 13, and steps 2, 11 and 14 in part. The rest haven't run.

- T1: The EC20 replies to the version inquiry and moves on a preset recall from the laptop.
- T2: Zone routing, including two talkers going back and forth faster and slower than the debounce.
- T3: Pearl Mini records the result and Epiphan Edge shares it.
- T4: A real ATND1061DAN in place of the laptop.
- T5: Dante audio from the array into the EC20, then to Pearl Nano over RTSP or SRT.
- T6: What the EC20 does with each VISCA message, with and without the header, across the preset range, and while tracking is on.
- T7: Zone tracking alone, Zone tracking together with voice steering, and whether a recall pulls a lost camera back.
- T8: Whether the REST API switches tracking, reads the position, and recalls presets the way the spec says.

Results go in the test plan, and what they show about the camera goes in [the VISCA findings](ec20-visca-findings.md) with the date and the firmware version.

## Unknown

- Why the bench EC20 gave no reply on UDP 52381, and whether headerless VISCA on UDP 1259 and TCP 5678 is the intended third-party interface.
- Whether tracking comes back on the right person after it is switched off and on around a recall. With one person it did, from software (T8 step 14). Zone mode and a second person in the room haven't been tried (T7).
- Which preset numbers VISCA can save and recall, and whether 0 is one of them. Presets 1 to 8 have the same numbers over VISCA and in the web interface. Nothing has been saved as 0. The specifications give a maximum of 255 (ec20/ec20-technical-specifications) and the web interface's example shows a total out of 50 (ec20/ec20-web-interface-overview).
- Whether the camera's position reading is good enough to tell that it has drifted while tracking is on. Over VISCA it differed between four presets with tracking off, and it answered and kept changing while tracking moved the camera. The REST reading differs between presets too and carries zoom, and the spec gives no units.
- Whether dropping a zone change during the router's debounce, instead of deferring it, is good enough in a real room.
- Whether Dante audio is embedded in the EC20's HDMI and SDI outputs, or only in its network streams.
- What a real array sends, and how its own hold or dwell setting interacts with the engine's dwell and the router's debounce. The Nureva source can't sign in yet, and the Yamaha source has no parser yet.

## Gates

Nothing goes to an outside site before the Epiphan reviewers sign off. The [review brief](review-brief.md) has the full table and who is told at each step.

| Gate | In short |
|---|---|
| 0. Before any outside share | The reviewers have reviewed the repository and read the site tester guide, and CI is green on main |
| 1. Bench on Epiphan's own devices | T1, T2, T6 steps 1 to 13, T8 steps 1 to 5, and T7 are run, with results and firmware versions in the docs |
| 2. Before a site visit | `ec20-steer doctor` passes on the bench, the mock scenarios and a replayed capture behave, the site's answers to the tester guide's questions are in, and there is a written plan to put the camera and the array back as found |
| 3. At the site | The camera and the sandbox are named out loud first, the site run sheet is followed, and every session is recorded with `--capture` |
| 4. After the site | Findings go into the docs with no site name, and the reviewers decide whether to continue |
