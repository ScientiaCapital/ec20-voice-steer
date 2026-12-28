# ec20-voice-steer: project context

Safe to commit. No names of customers, consultants, people, rooms or devices belong here.

## Why this exists
A consulting AV designer asked whether a Dante ceiling microphone array can steer an EC20 directly. Rooms specified
today often add a tracking processor whose only job is to turn "the audio says zone 2" into "camera, go to preset
2". If the array can send that recall itself, that line item goes away and the EC20 is the simplest camera in the
drawing. This repo tests whether the EC20's existing VISCA preset path is enough, with no firmware work.

## Decisions
- Working name: ec20-voice-steer. Apache 2.0. Copyright Epiphan Systems Inc. Not an officially supported Epiphan
  product.
- Private repository. This is the clean copy made on December 27, 2026 from a squashed snapshot, for sharing with
  a test site. Share it by inviting people to it, never by making it public.
- A laptop plays the array (keys, or a crude mic level trigger) until a real array is on the bench. It sends the
  standard preset recall with no header to UDP 1259. An array that sends VISCA over IP to 52381 needs its own test (T4).
- Debounce drops a zone change that arrives too soon after the last recall. It doesn't defer it. The test plan's
  back and forth rows decide whether that's good enough.
- `hold_s` is read from the zone file and not used yet.
- Preset numbers are limited to 0 to 254, because 0xFF ends a VISCA message.

## Verified facts (kb.epiphan.com, checked 2026-11-05)
- The EC20 docs list Sony VISCA on port 52381, a port that can't be changed (ec20/ec20-network-settings). The bench
  EC20 gave no reply there over UDP.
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
- Why did UDP 52381 give no reply from the bench EC20? A question for Epiphan engineering. An array that can only
  send VISCA over IP to that port depends on the answer. (T1 step 1, T6 steps 1 and 2)
- Is headerless VISCA on UDP 1259 and TCP 5678 the intended third-party interface? (T6 steps 2, 3, and 19)
- Is an ACK with no completion the designed reply for a preset that isn't saved? (T6 steps 6 and 10 to 12)
- Why does a preset saved over VISCA have no preview in the web interface? (T1 steps 2 and 3)
- When auto tracking is on, does a VISCA preset recall win or does tracking take over? (T1 step 6)
- Is the debounce-drop behavior acceptable for two talkers trading short lines? (T2 back and forth rows)
- Is Dante audio embedded in the EC20's HDMI and SDI outputs, or only in its network streams? (T5 step 4)
- What does the array send exactly, and does its own hold or dwell setting replace the router's debounce? (T4)

## Where to pick up (December 27, 2026)
State: the position bridge and its follow-ups are all on main . Everything is tested without a
network, against mock arrays. On December 27, 2026, T1 steps 1 to 5 and T6 steps 1 to 12 and 19 ran on one bench
EC20, firmware 3.6.44 as shown on its Device Info page. Not run yet: tracking, T2, T3, T7, T8, and any real array.
`ec20-steer` now defaults to what that camera answered: no header, UDP 1259, and up to 5 seconds for a completion.
`--header` is the old form. On December 28, 2026, `version`, `doctor`, `recall 2` and `recall 1` worked with the new defaults on the same camera. Results are in `docs/test-plan.md` and `docs/ec20-visca-findings.md`. The bench needs a Pearl Mini and
an EC20 on one network you control, and the bench team in `.claude/agents/` runs each test (see `CLAUDE.md`).

What a lecture room asked for is a correction, not a replacement: when the camera's own tracking ends up on the
wrong person, something has to put it back on the presenter without a human. The bridge today recalls a preset
when the talker changes region. It doesn't yet notice a camera that has drifted while the talker stays put.

Epiphan's EC20 REST API spec (the Swagger page for the EC20) arrived on December 19, 2026. It lists, with HTTP
Digest sign-in and string values in the JSON bodies: tracking on and off and the tracking mode (`POST /ai/param`),
a pan, tilt and zoom read (`GET /movement/current-position`), and preset recall and save (`POST /presets/recall`
and `/presets/save`). It is not a kb.epiphan.com page, so every row is a bench test until a run confirms it. Its
examples disagree on some values (the mode name, the tracking start position, the start area letter), so read
`GET /ai/param` on the bench camera before writing to it. It doesn't say what a recall does while tracking is on.

Start here, in order:
1. Bench setup. Put the EC20, the Pearl Mini and a laptop on one network you control. Note the EC20 firmware
   version. Copy `.env.example` to `.env` and set `EC20_STEER_IP`. Never commit the address. Name the bench camera
   and the sandbox Edge team out loud in the session.
2. T1 step 6, T2, and T6 step 13, in `docs/test-plan.md`. Results go there and in
   `docs/ec20-visca-findings.md`, with no addresses or room names.
3. T3 with the Pearl Mini as the source check.
4. T7, all 13 steps. Steps 10 and 11 decide whether a recall is enough to correct tracking, and step 13 decides
   whether the bridge can tell that the camera has drifted.
5. Build the REST client (`rest.py`, with the sign-in in `.env`), the `tracking` and `rest-position` commands, and
   the T8 rows for them. If the bench says a recall corrects tracking, build the drift check: read the camera's
   position, compare it with where the talker is, and recall only when they disagree.
6. T4 needs a real ceiling array and T5 needs a Dante source and a Pearl Nano. Both wait on hardware. Shure: the
   MXA925 command strings page was read on December 19, 2026 and `docs/protocol-notes/shure.md` matches it for the
   talker position commands. Still needed: time on a real MXA array, or a capture from one, before the first site
   visit. An ATND1061 needs no bridge. If one arrives, run the checklist in `docs/atnd1061-recipe.md`.
7. Bring the hard rules in `AGENTS.md` and the "Now" paragraph in `CLAUDE.md` up to date with the stack. The
   maintainer approves the wording.
8. Still blocked on outside input: the Nureva sign-in details and real NOTIFY lines for the Yamaha parser. Ask
   Epiphan whether the REST spec is final, and what the EC20 does with a recall while tracking is on.

Before starting, read `AGENTS.md`. The short version: only the bench EC20 moves, every EC20 fact is cited from
kb.epiphan.com, and no customer names or camera addresses go in the repo.

Maintainer decisions (November 5, 2026):
- Main has no branch protection yet, because the free GitHub plan doesn't allow it on a private repo. Tim is moving
  to GitHub Pro. After that, protect main: changes only through a PR, the Linux tests, lint and the secrets scan
  must pass, and no force-push.
