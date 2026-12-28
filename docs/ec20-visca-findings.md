# EC20 VISCA findings

What the bench found about the EC20 and VISCA. Each finding has a date, the camera's firmware version, and the
evidence: the command that was run and the reply, copied from the run. The questions are the rows of T6 in
[the test plan](test-plan.md).

The first run was on December 27, 2026, against one bench EC20. Each finding is what that camera did on that day. The laptop and the camera were on the same subnet with no VPN, the camera's web interface loaded from the laptop, and tracking was off throughout.

The December 27 commands below are as they were run, when `ec20-steer` sent the VISCA over IP header to UDP 52381 by default. It now sends no header to UDP 1259. To repeat a command shown without `--raw`, add `--header`. To repeat `--raw version`, add `--port 52381`. The December 28 rows ran with the new defaults and no flags, on the same camera, with tracking off.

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

Status is one of: proven, not supported, or unclear (say what would settle it).

## Reported elsewhere, not confirmed

- A third-party repository reports raw VISCA on TCP port 5678. In T6 step 19 the version inquiry answered there. No
  other message has been sent over TCP.
- Epiphan's published [EC20 REST API spec](https://epiphan-video.github.io/pearl_api_swagger_ui/?product=EC20), v1, lists, with HTTP Digest sign-in and string values
  in the JSON bodies: tracking on and off and the tracking mode (`POST /ai/param`), a pan, tilt and zoom read
  (`GET /movement/current-position`), and preset recall and save (`POST /presets/recall` and `/presets/save`, 0 to
  254). Nothing in it has run on a camera here. Its `mode` values are `tracking` and `zone`, where the web interface
  says Presenter and Zone (kb: ec20/ec20-auto-tracking-in-the-web-interface), and its examples disagree on the tracking start position and the start area letter. T8 tests each call. It doesn't say what a recall does while tracking is on.
- The standard Sony preset recall, `81 01 04 3F 02 pp FF`, is what `ec20-steer` sends. No Epiphan page documents
  it for the EC20. In T6 step 5 it moved the bench camera over UDP 1259 with no header.

## Still open

T6 steps 13 to 18 and all of T8. Also open: why UDP 52381 gave no reply, whether headerless VISCA on UDP 1259 and TCP
5678 is the intended third-party interface, whether a preset recall works over TCP, and what tracking does to a recall.
