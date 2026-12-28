# ec20-voice-steer: project context

Safe to commit. No names of customers, consultants, people, rooms or devices belong here.

## Why this exists
A lecture room asked for a correction, not a replacement: when a camera's own tracking ends up on the wrong person,
something has to put it back on the presenter without a human. A ceiling microphone array already knows where the
person talking is. This repo tests whether those talker positions can pick a saved preset and recall it on an EC20,
through the camera's existing VISCA and REST interfaces, with no tracking processor and no firmware work.

It started from a narrower question, from a consulting AV designer: can an array that sends VISCA itself steer an
EC20 directly? That path is still here (`route`, `listen`, T4 and `docs/atnd1061-recipe.md`).

## Decisions
- Working name: ec20-voice-steer. Apache 2.0. Copyright Epiphan Systems Inc. Not an officially supported Epiphan
  product.
- Public repository since December 28, 2026. It started on December 27, 2026 as a clean copy from a squashed snapshot.
  Anyone can read every file, commit, issue and pull request, so nothing private goes in any of them. Being public
  isn't the gate 0 sign-off: nobody points an outside site at it before the Epiphan reviewers have signed off.
- A laptop plays the array (keys, or a crude mic level trigger) until a real array is on the bench. It sends the
  standard preset recall with no header to UDP 1259. An array that sends VISCA over IP to 52381 needs its own test (T4).
- Debounce drops a zone change that arrives too soon after the last recall. It doesn't defer it. The test plan's
  back and forth rows decide whether that's good enough.
- `hold_s` is read from the zone file and not used yet.
- Preset numbers are limited to 0 to 254, because 0xFF ends a VISCA message.

## Verified facts (kb.epiphan.com, checked 2026-11-05 and again 2026-12-27)
- The EC20 docs list Sony VISCA on port 52381, a port that can't be changed (ec20/ec20-network-settings). The page
  names no transport. The bench EC20 gave no reply there over UDP.
- No kb page lists the REST endpoints. Crestron module help pages mention REST: HTTP REST requests on port 80 by
  default (ec20/cannot-connect-to-the-device) and the camera's digest authentication (ec20/12-debug).
- Network control: REST API, VISCA over IP, NDI, ONVIF, and the browser interface (ec20/ec20-technical-specifications).
- Presets max is 255 (ec20/ec20-technical-specifications). The web interface shows saved presets out of a maximum,
  for example "Total 3 / 50" (ec20/ec20-web-interface-overview). The Q-SYS plugin exposes presets 0 to 11
  (ec20/control-panel); that is the plugin's range, not the camera's.
- Auto tracking has Presenter and Zone modes. Zone mode calls a preset when the target enters one of up to four
  zones. Presenter can start from, and return to, any saved preset. Zone can start from, and return to, one of its
  zone positions (ec20/ec20-auto-tracking-in-the-web-interface).
- The EC20 accepts Dante audio input, two channels (one stereo pair). It doesn't support Dante output or Dante
  video (ec20/ec20-feature-list). Input Type can be Line In, the built-in microphones, or Dante, after the free
  Dante license is activated in Audinate Activator. Audio is AAC at 48 kHz (ec20/ec20-audio-configuration).
- Pearl Mini network video inputs: SRT, RTSP, NDI|HX (pearl-family/network-ip-video-inputs-and-ndi-support).
- Pearl Nano network video inputs: SRT and RTSP, one at a time, with audio embedded over Ethernet
  (pearl-nano/pearl-nano-av-inputs, pearl-nano/pearl-nano-tech-specs).

## Open questions
- Why did UDP 52381 give no reply from the bench EC20? A question for Epiphan engineering. An array that can only
  send VISCA over IP to that port depends on the answer. (T1 step 1, T6 steps 1 and 2)
- Is headerless VISCA on UDP 1259 and TCP 5678 the intended third-party interface? (T6 steps 2, 3, and 19)
- Is an ACK with no completion the designed reply for a preset that isn't saved? (T6 steps 6 and 10 to 12)
- Why are preset previews missing or wrong in the web interface? Presets 1, 2 and 4 have none, and 3 shows a picture from
  before the camera came to the bench. Presets 5 to 8, saved later in the web interface, do show one. (T1 step 3, findings)
- Is the camera meant to refuse a recall while Presenter tracking is on (`906041ff`), and is `POST /ai/param` the right way for
  a third party to switch tracking around a recall? (T6 step 14, T8 step 14)
- Is HTTP 200 meant to be the reply to a REST recall that tracking overrides, and what units is the REST position in?
  (T8 steps 3 and 13)
- Is the debounce-drop behavior acceptable for two talkers trading short lines? (T2 back and forth rows)
- After tracking off, recall, tracking on, does tracking pick the right person when someone else is in the room, and can
  the camera's position be read well enough to tell that it has drifted? (T7, T8 steps 3 and 13 to 15)
- Is Dante audio embedded in the EC20's HDMI and SDI outputs, or only in its network streams? (T5 step 4)
- What does the array send exactly, and does its own hold or dwell setting replace the router's debounce? (T4)

## Where to pick up (December 28, 2026)
State: on December 27, 2026, T1 steps 1 to 5 and T6 steps 1 to 12 and 19 ran on one bench EC20, firmware 3.6.44 as
shown on its Device Info page. `ec20-steer` now defaults to what that camera answered: no header, UDP 1259, and up to
10 seconds for a completion. `--header` is the old form. On December 28, 2026, `version`, `doctor`, `recall 2` and
`recall 1` worked with the new defaults on the same camera, with tracking off. Later that day T1 step 6 and T6 steps 13,
14 and 16 ran: preset numbers match the web interface, the camera refused every recall while Presenter tracking was on,
and turning tracking off, recalling, and turning it on again worked by hand with one person. Then T8 steps 1, 3, 12 and 13 ran, and 2, 11 and 14 in part: REST switches tracking and
reads the position, a REST recall answers HTTP 200 but tracking keeps the camera, and tracking off, `recall`, tracking on
works from software on presets 1 to 8. The first recall right after tracking goes off is refused, and the next is taken. Results are in `docs/test-plan.md` and
`docs/ec20-visca-findings.md`. Everything else is tested without a network, against a fake camera and mock arrays. Not
run yet: T2, T3, T7 with a second person or in Zone mode, the rest of T8, the bridge on a real EC20, and any real array. The bench team in
`.claude/agents/` runs each test (see `CLAUDE.md`).

The review polish pull requests merged on December 28, 2026. The maintainer waived the second review for them and for
the bench and new-defaults pull requests, because the Epiphan reviewers read the whole repository at gate 0. The rule
applies again to every later pull request.

`recall` and `route` take `--switch-tracking`, and `run` takes `camera.switch_tracking: true`: tracking off, recall,
tracking on, only when tracking was on (`tracking.py`). `engine.go_home: false` leaves a tracking camera alone on silence
and crosstalk. Both are off by default and tested against fakes. T8 steps 16 and 17 are their bench rows.

The bridge today recalls a preset when the talker changes region. It doesn't yet notice a camera that has drifted
while the talker stays put. `docs/drift-check.md` has the design and the bench rows that decide it. Don't build it
before those rows have results.

Epiphan publishes the EC20 REST API spec, v1, at
https://epiphan-video.github.io/pearl_api_swagger_ui/?product=EC20 (the API tab of the EC20 support page). It
lists, with HTTP Digest sign-in and string values in the JSON bodies: tracking on and off and the tracking mode
(`POST /ai/param`), a pan, tilt and zoom read (`GET /movement/current-position`), and preset recall and save
(`POST /presets/recall` and `/presets/save`). All but the save have run on the bench camera. Its `mode` values are `tracking` and `zone`. Its examples disagree on the tracking start
position and the start area letter (the bench camera reports `current` and `a`), so read `GET /ai/param` on the bench camera before writing to it. It doesn't
say what a recall does while tracking is on. It also lists a call that selects which person Presenter tracking
follows and a lost-target timeout, which nothing here uses yet.

Start here, in order:
1. Gate 0. The Epiphan reviewers read `docs/review-brief.md` and tick `docs/gate-0-checklist.md`. Nothing goes to
   an outside site before both have signed off. Bench work on Epiphan's own devices doesn't wait for it.
2. Bench setup. Put the EC20, the Pearl Mini and a laptop on one network you control. Note the EC20 firmware
   version. Copy `.env.example` to `.env` and set `EC20_STEER_IP`. Never commit the address. Name the bench camera
   and the sandbox Edge team out loud in the session. Run `uv run ec20-steer doctor` first.
3. T2, in `docs/test-plan.md`. Results go there and in
   `docs/ec20-visca-findings.md`, with the date and the firmware version and no addresses or room names.
4. T6 step 15, then T7. A plain recall is refused in Presenter mode, so step 12, with a second person, decides whether
   switching tracking around the recall corrects it, and step 13 decides whether the bridge can tell that the camera has drifted.
5. The rest of T8: steps 2 and 4 to 10, step 11 in Zone mode, step 14 with `rest-recall`, and
   step 15. Steps 1 to 5 are part of gate 1.
6. T3 with the Pearl Mini as the source check.
7. With those results, pick an option in `docs/drift-check.md`, or file the note if the failure can't be
   reproduced.
8. T4 needs a real ceiling array and T5 needs a Dante source and a Pearl Nano. Both wait on hardware. Shure: the
   MXA925 command strings page was read on December 19, 2026 and `docs/protocol-notes/shure.md` matches it for the
   talker position commands. Still needed: time on a real MXA array, or a capture from one, before the first site
   visit. An ATND1061 needs no bridge. If one arrives, run the checklist in `docs/atnd1061-recipe.md`.
9. Still blocked on outside input: the Nureva sign-in details and real NOTIFY lines for the Yamaha parser. Ask
   Epiphan engineering whether the REST spec is final, whether the EC20 is meant to refuse a recall while tracking
   is on, how to switch tracking around a recall, and why the preset previews are missing or wrong.

Before starting, read `AGENTS.md`. The short version: only the bench EC20 moves, every EC20 fact is cited from
kb.epiphan.com, and no customer names or camera addresses go in the repo.

Maintainer decisions (November 5, 2026):
- Protect main: changes only through a PR, the Linux tests, lint and the secrets scan must pass, and no force-push. In
  place since December 28, 2026, with the Linux hook tests required too. No approval is required by GitHub yet, because
  the maintainer is the only account with access. Turn that on when a reviewer joins.
