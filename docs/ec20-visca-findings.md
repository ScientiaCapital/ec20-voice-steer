# EC20 VISCA findings

What the bench found about the EC20 and VISCA. Each finding has a date, the camera's firmware version, and the
evidence: the command that was run and the reply, copied from the run. The questions are the rows of T6 in
[the test plan](test-plan.md).

The first run was on December 27, 2026, against one bench EC20. Each finding is what that camera did on that day. The laptop and the camera were on the same subnet with no VPN, the camera's web interface loaded from the laptop, and tracking was off throughout that day.

The December 27 commands below are as they were run, when `ec20-steer` sent the VISCA over IP header to UDP 52381 by default. It now sends no header to UDP 1259. To repeat a command shown without `--raw`, add `--header`. To repeat `--raw version`, add `--port 52381`. The December 28 rows ran with the new defaults and no flags, on the same camera. Tracking was off, except where a row says it was on.

## Rules for this page

- A finding is something a run showed. A guess, or a report from somewhere else, goes under "Reported elsewhere"
  until a run confirms it.
- No camera address, room, or person. Write `<bench EC20>` for the camera.
- No timing figures here. A measured time is a bench note, and it stays in the Notes cell of the test plan row
  it came from.
- A finding is true for the firmware it was seen on. A new firmware version means running the row again.

## What the documentation says

- Sony VISCA uses port 52381, and the port can't be changed (kb: ec20/ec20-network-settings). The bench camera's Port
  tab showed Sony Visca 52381 greyed out, with no on/off switch and no UDP or TCP choice. It gave no reply on this
  port in the runs below, which is a question for Epiphan engineering.
- VISCA over IP is one of the EC20's network control interfaces (kb: ec20/ec20-technical-specifications).
- The Port tab also lists a TCP port, default 5678, and a UDP port, default 1259. The page doesn't say what
  either is for (kb: ec20/ec20-network-settings). The bench camera's Port tab showed HTTP Port 80, RTSP Port 554, TCP
  Port 5678, and UDP Port 1259, and the camera answered VISCA with no header on the last two.
- While tracking is on, the pan, tilt and zoom controls in the web interface are disabled
  (kb: ec20/ec20-web-interface-overview). The page doesn't say what happens to a preset recall sent over VISCA.
- The web interface shows a thumbnail of each saved preset, a snapshot from the moment the preset was created that
  doesn't update (kb: ec20/ec20-web-interface-overview). The bench camera's previews didn't match that. See the
  previews finding below.
- The pages don't list the VISCA messages the EC20 accepts.

## Findings

| Date | Firmware | T6 step | What was run | What happened | Status |
|---|---|---|---|---|---|
| December 27, 2026 | 3.6.44 (the camera's Device Info page) | 1, 2 | `ec20-steer version` and `ec20-steer --raw version` to UDP 52381, and `doctor` | No reply (timeout), with or without the VISCA over IP header | Unclear: ask Epiphan engineering |
| December 27, 2026 | 3.6.44 (the camera's Device Info page) | 19 | `ec20-steer probe-tcp --tcp-port 52381` | "connection refused or unreachable" | Unclear: ask Epiphan engineering |
| December 27, 2026 | 3.6.44 (the camera's Device Info page) | 1, 2 | `ec20-steer --raw --port 1259 version` | `COMPLETION 90500052ff`. With the header (`--port 1259 version`) there was no reply | Proven for the headerless form on UDP 1259 |
| December 27, 2026 | 3.6.44 (the camera's Device Info page) | 19 | `ec20-steer probe-tcp` | `tcp port 5678: connected, sent 81090002ff, COMPLETION 90500052ff` | Proven for the version inquiry only. Sending a recall over TCP would settle the rest |
| December 27, 2026 | 3.6.44 (the camera's Device Info page) | 3, 5, 7 | `ec20-steer --raw --port 1259 save N` and `recall N` on presets 1 and 2 | Each got ACK (`9041ff` or `9042ff`), then completion (`9051ff` or `9052ff`), and the camera went to the saved position. A second `save 2` at a new position replaced the first | Proven |
| December 27, 2026 | 3.6.44 (the camera's Device Info page) | None (T1 steps 2 and 3) | `save 1` and `save 2` as above, then the web interface's preset list | "Total 2 / 50" with presets 1 and 2, each with "No preview". Call in the web interface moved the camera to the saved positions | Proven that the two share a list. Why there's no preview is unclear: ask Epiphan engineering |
| December 27, 2026 | 3.6.44 (the camera's Device Info page) | 8, 9 | `ec20-steer --raw --port 1259 position` and `moveto -886 124` | A read `pan 0 tilt 0` and B read `pan -886 tilt 124`, and the readings repeated. `moveto` to the position the camera already held got ACK and completion | Proven for the inquiry. Unclear for `moveto`: a move to a different position would settle it |
| December 27, 2026 | 3.6.44 (the camera's Device Info page) | 6, 10 to 12 | `ec20-steer --raw --port 1259 recall N` with N = 0, 11, 12, 30, 49, 50, 51, 100, 254, none saved | ACK only, no completion and no error, and the position reading didn't change. The person at the bench watched and saw no movement. Zoom and focus weren't measured | Unclear whether this is the designed reply: ask Epiphan engineering |
| December 27, 2026 | 3.6.44 (the camera's Device Info page) | None (T1 step 4) | `ec20-steer --raw --port 1259 recall 1` after moving the camera away | With the default 1 second wait: ACK, no completion, and the camera still returned to A. With `--timeout 5`: ACK, then completion | Proven that the default wait ended before the completion of a recall that had to travel |
| December 28, 2026 | Not read again (3.6.44 on December 27) | 1 | `ec20-steer version` and `doctor` | `COMPLETION 90500052ff`, and `doctor` said the camera answers headerless VISCA on UDP 1259 | Proven for the new defaults |
| December 28, 2026 | Not read again (3.6.44 on December 27) | 5, 8 | `ec20-steer recall 2`, then `recall 1`, with `position` before, between and after | Each recall got `ACK 9042ff`, then `COMPLETION 9052ff`. The position read `pan 0 tilt 0`, then `pan -886 tilt 124`, then `pan 0 tilt 0`, the A and B readings from December 27 | Proven that both recalls that had to travel completed within the new default wait |
| December 28, 2026 | Not read again (3.6.44 on December 27) | 13, 10 | `ec20-steer recall N` with N = 1 to 5, tracking off. The web interface listed presets 1 to 4, and 3 and 4 were saved there | 1 to 4 each got ACK, then completion, and four different positions. 5, not saved, got ACK only, and the camera didn't move | Proven that the web interface and VISCA use the same preset numbers |
| December 28, 2026 | Not read again (3.6.44 on December 27) | 14 | `ec20-steer recall N` with N = 2, 2, 1, 4, Presenter tracking on, one person in frame | `ERROR 906041ff` each time, with no ACK. `position` answered, and its readings kept changing as tracking moved the camera | Proven for Presenter mode: the camera refuses a recall while tracking is on. Zone mode not tried. Whether this is intended: ask Epiphan engineering |
| December 28, 2026 | Not read again (3.6.44 on December 27) | 16 | Tracking turned off in the web interface, then `recall 2` and `recall 1` | Each got ACK, then completion, and the position reading held | Proven |
| December 28, 2026 | Not read again (3.6.44 on December 27) | None (T7 steps 8 and 12, in part) | After the recall of preset 1, tracking turned on again in the web interface | The person at the bench reported that tracking picked them up right away and followed them from side to side | Proven once, by hand, with one person. The case with a second person in the room hasn't been run |
| December 28, 2026 | Not read again (3.6.44 on December 27) | None (T1 step 3) | The previews in the web interface's preset list | Presets 1, 2 and 4 showed "No preview". Preset 3 showed a picture of a different place, taken before the camera came to this bench. On December 27 the list held only presets 1 and 2. Presets 5 to 8, saved in the web interface later that day, each showed a picture ("Total 8 / 50"), and 1 to 4 hadn't changed. | Unclear why: ask Epiphan engineering. Until then, don't use the previews to tell presets apart |
| December 28, 2026 | Not read again (3.6.44 on December 27) | 13 | `ec20-steer recall N` with N = 5 to 8, tracking off, all saved in the web interface. Then 5 and 8 again with `--timeout 15` | Each got ACK, and the position reading then matched no other preset. 6 and 7 completed within the default wait. 5 and 8 completed only with the longer wait | Proven for the numbers up to 8. No completion within the default wait doesn't mean that the recall failed or that the preset isn't saved |
| December 28, 2026 | Not read again (3.6.44 on December 27) | None (T8 step 1) | `ec20-steer tracking status`, over plain HTTP | Signed in with Digest, and the tracking settings printed, with `mode: tracking`, `startPosition: current` and `startArea: a` | Proven |
| December 28, 2026 | Not read again (3.6.44 on December 27) | None (T8 steps 2, 11, 12) | `ec20-steer tracking on --mode tracking` and `tracking off` | The Track switch in the web interface followed, and the camera followed a person as Presenter does | Proven for on, off and Presenter. Zone mode not tried |
| December 28, 2026 | Not read again (3.6.44 on December 27) | None (T8 step 3) | `ec20-steer rest-position` at presets 1 to 8 | The pan, tilt and zoom readings differ between presets, and presets 1 and 8 read the same on a second visit. The VISCA pan and tilt readings are about 14.4 times larger | Proven that it can tell presets apart. The units: ask Epiphan engineering |
| December 28, 2026 | Not read again (3.6.44 on December 27) | None (T8 step 13) | `ec20-steer rest-recall 2` while Presenter tracking was following one person | HTTP 200, a brief zoom change, then tracking carried on following the person | Proven that HTTP 200 doesn't mean the camera goes to the preset. Whether that is intended: ask Epiphan engineering |
| December 28, 2026 | Not read again (3.6.44 on December 27) | None (T8 step 13) | `ec20-steer rest-recall 2` with tracking on and nobody being followed | HTTP 200, and the camera went slowly to preset 2's pan and tilt. The zoom reading ended at 3570, where a VISCA recall of the same preset reads 0 | Unclear why the zoom differs. Running it again with tracking off would settle whether tracking is the cause |
| December 28, 2026 | Not read again (3.6.44 on December 27) | None (T8 step 14) | `tracking off`, `recall N` (VISCA), `tracking on`, with N = 1 to 8 | The first recall right after `tracking off` got `ERROR 906041ff` every time, and the next try was accepted. Each pan and tilt reading matched its preset. On preset 1, tracking then picked up the person in the shot | Proven with one person. A sender has to try again after switching tracking off |

Status is one of: proven, not supported, or unclear (say what would settle it).

## Reported elsewhere, not confirmed

- A third-party repository reports raw VISCA on TCP port 5678. In T6 step 19 the version inquiry answered there. No
  other message has been sent over TCP.
- Epiphan's published [EC20 REST API spec](https://epiphan-video.github.io/pearl_api_swagger_ui/?product=EC20), v1, lists, with HTTP Digest sign-in and string values
  in the JSON bodies: tracking on and off and the tracking mode (`POST /ai/param`), a pan, tilt and zoom read
  (`GET /movement/current-position`), and preset recall and save (`POST /presets/recall` and `/presets/save`, 0 to
  254). The findings above say which of these ran on the bench camera. `/presets/save` hasn't. Its `mode` values are `tracking` and `zone`, where the web interface
  says Presenter and Zone (kb: ec20/ec20-auto-tracking-in-the-web-interface), and its examples disagree on the tracking start position and the start area letter. It doesn't say what a recall does while tracking is on.
- The standard Sony preset recall, `81 01 04 3F 02 pp FF`, is what `ec20-steer` sends. No Epiphan page documents
  it for the EC20. In T6 step 5 it moved the bench camera over UDP 1259 with no header.

## Still open

T6 steps 15, 17 and 18, T8 steps 4 to 10 and 15, and T8 step 14 with `rest-recall`. Also open: why UDP 52381 gave no reply, whether headerless VISCA on UDP 1259 and TCP
5678 is the intended third-party interface, whether a preset recall works over TCP,
whether refusing a recall while tracking is on is intended, why a REST recall that tracking overrides still answers
HTTP 200, what Zone mode does with a recall, and why the preset
previews are missing or wrong.
