# Drift check: A design note

This is a design note, not a feature. Apart from option C, the tracking switch, nothing on this page is built, and nothing more on it should be built before the bench rows named below have results. It says how the bridge could notice that the camera has drifted away from the presenter, what it could do about it, and which bench results decide between the options.

## The gap

`ec20-steer run` recalls a preset when the engine decides the shot should change: the talker moves to a new region, the room goes quiet, or talkers trade between regions. While one talker stays in one region it sends nothing. It never reads the camera.

The failure reported from lecture rooms is this: the camera's own tracking ends up on the wrong person while the presenter keeps talking at the front. In that case the array still reports the talker in the same region, so the engine sees no change and the bridge does nothing. To correct the camera, the bridge has to learn that the camera is in the wrong place, or act without knowing.

## What is known and what isn't

Documented:

- In Presenter mode the tracking start position can be the current location or a saved preset. With a preset, the camera returns to it when the target is lost for longer than the Target Retention Time (kb: ec20/ec20-auto-tracking-in-the-web-interface).
- No kb.epiphan.com page says what a preset recall does while tracking is on.

Published by Epiphan, and run on the bench EC20 (T8) ([EC20 REST API spec](https://epiphan-video.github.io/pearl_api_swagger_ui/?product=EC20), v1):

- `GET /movement/current-position` returns pan, tilt and zoom as integers. The spec gives no units.
- `POST /presets/recall` recalls a preset, and `POST /ai/param` switches tracking on and off.

Seen on one bench EC20, firmware 3.6.44 when last read, on December 27 and 28, 2026 ([findings](ec20-visca-findings.md)):

- The camera answers the VISCA position inquiry, and the pan and tilt reading differed between two presets and repeated when the camera came back (T6 steps 8 and 8a). The reading carries no zoom.
- With Presenter tracking on, the camera refused every VISCA recall with an error, and tracking carried on (T6 step 14). So options A and B below can't work with a plain VISCA recall.
- The VISCA position inquiry answers while tracking moves the camera, and the reading follows (T6 step 14).
- With tracking turned off, a recall worked and held (T6 step 16). When tracking was turned on again it picked up the person in the recalled shot (T7 steps 8 and 12, in part). That is option C. It worked by hand and from software, with one person (T8 step 14).
- A REST recall answers HTTP 200 while Presenter tracking follows someone, and tracking keeps the camera (T8 step 13). So a REST recall doesn't replace option C.
- The REST position reading differs between presets, repeats, and changed as the camera followed a person (T8 steps 3 and 13).

Unknown until the bench runs:

- Whether the failure can be reproduced at all (T7 step 9).
- Whether tracking starts on the right person after option C when someone else is in the room (T7 step 12).
- What a recall does in Zone mode (T7 step 5).
- Whether the REST position reading follows a move made in the web interface (T8 step 4), and whether it differs when the camera is on the wrong person (T8 step 15).
- Whether the VISCA position reading differs when the camera is on the wrong person (T7 step 13).

## What "drifted" means

Presenter tracking can start from a saved preset (kb: ec20/ec20-auto-tracking-in-the-web-interface), and a camera that is tracking is expected to move away from where it started as the person moves. How far the reading changes while it tracks is a bench observation, not a documented figure. So "the camera isn't where the preset put it" can't be the test for drift.

Drift is this: the array says the talker is in one region, and the camera is pointing somewhere that isn't that region. The check therefore compares the camera's reading with a window of readings for the region, not with one point. A region's window is the range of pan and tilt readings the camera reports while it frames that region. It has to be measured on the camera in the room, the same way a region's box is measured from the array by `calibrate`.

## Three options

| Option | How it works | Needs | Risk |
|---|---|---|---|
| A. Read, compare, re-assert | Read the camera's position while one talker holds a region. If the reading stays outside that region's window, recall the region's preset again | A position reading that differs between shots and repeats. A recall that moves the camera while tracking is on | A window measured badly corrects a camera that was right |
| B. Re-assert without reading | Recall the current region's preset again at intervals while its talker keeps talking | Only a recall that moves the camera while tracking is on | It can't tell right from wrong, so if a recall moves a tracking camera, every re-assert may pull a correctly tracked presenter back to the preset framing |
| C. Switch tracking around the recall | Turn tracking off, recall, turn tracking on again, by REST | `POST /ai/param` working on the camera, and tracking picking up the person in the recalled shot afterward | More writes to the camera, and tracking may start on the wrong person again |

Option A is the one to aim for, because it is the only one that acts when the camera is wrong and leaves it alone when it is right. Option B is the fallback if no position can be read. Option C is not an alternative to A or B. It is how the recall itself is made to hold, if a plain recall doesn't, and it combines with either.

## Which bench rows decide

| Bench result | What it means for the design |
|---|---|
| T7 step 9: the failure can't be reproduced | Stop, as the test plan says, and file the note. That shows only that the bench couldn't reproduce it, so ask the room that reported it how it happens |
| T7 steps 10 and 11: a recall moves the camera and tracking then follows the person in the recalled shot (T8 step 13 says whether a REST recall moves it too) | A plain recall is the correction. Build A if a position can be read, B if not |
| T7 step 11: the camera goes back to the wrong person after the recall | A recall alone isn't enough. Try option C (T7 step 12, T8 step 14) |
| T6 step 14, T7 step 10: the camera ignores a recall while tracking is on | Only option C can work, and only if T8 steps 1, 2, 11, 12 and 14 pass |
| T6 step 16 passes, every tracking-on row fails, and option C fails too (T7 step 12, T8 step 14) | Voice steering works with tracking off only. There is no drift to check, because nothing else moves the camera |
| T8 steps 3, 4 and 15: REST readings differ between shots, repeat, and follow the camera | Option A can use REST |
| T6 steps 8 and 8a, T7 step 13: the VISCA inquiry carries a position that differs between shots and repeats | Option A can use VISCA, with no REST login needed |
| Neither reading is usable | Option B, or nothing |

T6 step 14 has its answer: the camera refuses a VISCA recall while Presenter tracking is on, so the correction needs option C. REST can switch tracking on this camera (T8 steps 12 and 14). T7 step 12 with a second person comes next.

## Shape of the code, if it is built

Option C is built: `tracking.py`, behind `--switch-tracking` and `camera.switch_tracking`. The drift check itself, options A and B, is not.

- A pure function decides: given the region the talker holds, whether one talker has held it for the dwell time, the latest reading, and that region's window, return "leave it" or "re-assert". It sends nothing, so it is tested the way the engine is, with no camera.
- The steerer owns the reading and the re-assert, because it is the only part that holds the camera. A dry run has no camera to read, so it can't say whether it would re-assert. It prints that the drift check is on and skipped.
- The engine still knows nothing about cameras, and it needs two small changes. Today it keeps the current preset, not the current region, and its rate limit counts only the switches it decides itself. It would have to say which region holds the shot, and be told about a re-assert so the rate limit counts it.
- The windows live in the config file beside each region, written by a calibration step that reads the camera while someone frames the region. The config file still holds no address and no sign-in.
- The REST login stays in `.env`. A position read is a read, and it still goes only to the bench camera the maintainer named.

## Guard rails

- Re-assert only while exactly one talker holds a region. Never during silence, crosstalk, or while the engine is on the wide shot.
- A re-assert counts against the engine's recall rate limit.
- Cap the number of re-asserts in a row for one region. After the cap, stop correcting, say so in the log, and leave the camera alone until the talker changes region. A bridge that keeps fighting the camera is worse than one that gives up.
- Off by default, and switched on per config file.
- How often to read the position, and how long a reading must stay outside the window, are bench notes. No number goes in this page or in the docs before a bench run gives one, and none is a claim about timing between the camera and the array.

## Open questions

- Does zoom belong in the window? The spec lists zoom in the same reading, and its tracking settings include a figure size.
- Does a recall to the preset the camera is already on do anything visible?
- Does anything else at a site recall presets on the same camera, such as a control system? The bridge can't tell its own recall from someone else's.
- The spec lists two more things under tracking that this note doesn't use: a call that selects which person Presenter tracking follows (`POST /ai/presenter/select`), and a lost-target timeout in the tracking settings. Either could be a better correction than a preset recall. Neither has been run, and engineering would know what they are for.
