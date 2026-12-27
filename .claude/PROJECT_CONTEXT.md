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
- Private repository. This is the clean copy made on December 27, 2026 from a squashed snapshot, for sharing with
  a test site. Share it by inviting people to it, never by making it public.
- A laptop plays the array (keys, or a crude mic level trigger) until a real array is on the bench. It sends a
  VISCA over IP preset recall the way `ec20-steer` builds it. Whether a real array sends the same bytes is T4.
- Debounce drops a zone change that arrives too soon after the last recall. It doesn't defer it. The test plan's
  back and forth rows decide whether that's good enough.
- `hold_s` is read from the zone file and not used yet.
- Preset numbers are limited to 0 to 254, because 0xFF ends a VISCA message.

## Verified facts (kb.epiphan.com, checked 2026-11-05 and again 2026-12-27)
- The EC20 takes Sony VISCA on port 52381, and that port can't be changed (ec20/ec20-network-settings). The page
  names no transport. `ec20-steer` uses UDP, which is a bench test.
- No kb page lists the REST endpoints. Crestron module help pages mention REST: HTTP REST requests on port 80 by
  default (ec20/cannot-connect-to-the-device) and the camera's digest authentication (ec20/12-debug).
- Network control: REST API, VISCA over IP, NDI, ONVIF, and the browser interface (ec20/ec20-technical-specifications).
- Presets max is 255 (ec20/ec20-technical-specifications). The web interface shows saved presets out of a maximum,
  for example "Total 3 / 50" (ec20/ec20-web-interface-overview). The Q-SYS plugin exposes presets 0 to 11
  (ec20/control-panel); that is the plugin's range, not the camera's.
- Auto tracking has Presenter and Zone modes. Zone mode calls a preset when the target enters one of up to four
  zones, and either mode can start from, and return to, a saved preset (ec20/ec20-auto-tracking-in-the-web-interface).
- The EC20 accepts Dante audio input, two channels (one stereo pair). It doesn't support Dante output or Dante
  video (ec20/ec20-feature-list). Input Type can be Line In, the built-in microphones, or Dante, after the free
  Dante license is activated in Audinate Activator. Audio is AAC at 48 kHz (ec20/ec20-audio-configuration).
- Pearl Mini network video inputs: SRT, RTSP, NDI|HX (pearl-family/network-ip-video-inputs-and-ndi-support).
- Pearl Nano network video inputs: SRT and RTSP, one at a time, with audio embedded over Ethernet
  (pearl-nano/pearl-nano-av-inputs, pearl-nano/pearl-nano-tech-specs).

## Open questions
- Does the EC20 send a VISCA completion or only an ACK? (T1)
- When auto tracking is on, does a VISCA preset recall win or does tracking take over? (T1 step 6)
- Is the debounce-drop behavior acceptable for two talkers trading short lines? (T2 back and forth rows)
- Does a preset recall hold while the camera's tracking is on, and can the camera's position be read well enough to
  tell that it has drifted? (T6 steps 14 to 16, T7, T8 steps 3 and 13 to 15)
- Is Dante audio embedded in the EC20's HDMI and SDI outputs, or only in its network streams? (T5 step 4)
- What does the array send exactly, and does its own hold or dwell setting replace the router's debounce? (T4)

## Where to pick up (December 27, 2026)
State: everything is tested without a network, against a fake camera and mock arrays. Nothing has run against a
real EC20 or a real array. The REST client, `doctor`, the position bridge and the mocks are on main.

A review polish pass on December 27, 2026 opened one pull request per concern, all against main and all waiting
for a person's review: the review checklist script and its CI job, the README introduction, the architecture
page, mypy and coverage in CI with two address leaks in error messages fixed, the gate 0 checklist, a docs
consistency pass, the REST spec citation, and a drift-check design note. Merge those first. The gate 0 checklist
pull request lists three wording decisions for the maintainer (NOTICE, the site promise, the contact address).

The bridge today recalls a preset when the talker changes region. It doesn't yet notice a camera that has drifted
while the talker stays put. `docs/drift-check.md` has the design and the bench rows that decide it. Don't build it
before those rows have results.

Epiphan publishes the EC20 REST API spec, v1, at
https://epiphan-video.github.io/pearl_api_swagger_ui/?product=EC20 (the API tab of the EC20 support page). It
lists, with HTTP Digest sign-in and string values in the JSON bodies: tracking on and off and the tracking mode
(`POST /ai/param`), a pan, tilt and zoom read (`GET /movement/current-position`), and preset recall and save
(`POST /presets/recall` and `/presets/save`). Nothing in it has run on a camera here, so every row is a bench test
until a run confirms it. Its `mode` values are `tracking` and `zone`. Its examples disagree on the tracking start
position and the start area letter, so read `GET /ai/param` on the bench camera before writing to it. It doesn't
say what a recall does while tracking is on. It also lists a call that selects which person Presenter tracking
follows and a lost-target timeout, which nothing here uses yet.

Start here, in order:
1. Gate 0. The Epiphan reviewers read `docs/review-brief.md` and tick `docs/gate-0-checklist.md`. Nothing goes to
   an outside site before both have signed off. Bench work on Epiphan's own devices doesn't wait for it.
2. Bench setup. Put the EC20, the Pearl Mini and a laptop on one network you control. Note the EC20 firmware
   version. Copy `.env.example` to `.env` and set `EC20_STEER_IP`. Never commit the address. Name the bench camera
   and the sandbox Edge team out loud in the session. Run `uv run ec20-steer doctor` first.
3. T1 and T2, then T6 steps 1 to 13, in `docs/test-plan.md`. Results go there and in
   `docs/ec20-visca-findings.md`, with the date and the firmware version and no addresses or room names.
4. T6 steps 14 to 16, then T7, all 13 steps. Steps 10 and 11 decide whether a recall is enough to correct
   tracking, and step 13 decides whether the bridge can tell that the camera has drifted.
5. T8. Steps 1 to 5 are part of gate 1. Steps 11 and 12 show whether tracking can be switched from software, and
   steps 13 to 15 answer the same tracking questions over REST.
6. T3 with the Pearl Mini as the source check.
7. With those results, pick an option in `docs/drift-check.md`, or file the note if the failure can't be
   reproduced.
8. T4 needs a real ceiling array and T5 needs a Dante source and a Pearl Nano. Both wait on hardware. Shure: the
   MXA925 command strings page was read on December 19, 2026 and `docs/protocol-notes/shure.md` matches it for the
   talker position commands. Still needed: time on a real MXA array, or a capture from one, before the first site
   visit. An ATND1061 needs no bridge. If one arrives, run the checklist in `docs/atnd1061-recipe.md`.
9. Still blocked on outside input: the Nureva sign-in details and real NOTIFY lines for the Yamaha parser. Ask
   Epiphan engineering whether the REST spec is final, and what the EC20 does with a recall while tracking is on.

Before starting, read `AGENTS.md`. The short version: only the bench EC20 moves, every EC20 fact is cited from
kb.epiphan.com, and no customer names or camera addresses go in the repo.

Maintainer decisions (November 5, 2026):
- Main has no branch protection yet, because the free GitHub plan doesn't allow it on a private repo. The maintainer
  is moving to GitHub Pro. After that, protect main: changes only through a PR, the Linux tests, lint and the secrets scan
  must pass, and no force-push.
