# Test plan

Fill in as you go. Each row answers one question. Use a bench EC20 only, and keep its IP address in `.env`, not in this file.

## T1: The EC20 accepts VISCA from a third-party sender

First bench run: December 27, 2026, one bench EC20, firmware 3.6.44 as shown on its Device Info page. The laptop and the camera were on the same subnet with no VPN, and tracking was off (Presenter mode selected, Track switch off). Steps 2 to 5 ran as `ec20-steer --raw --port 1259 ...`. Step 6 wasn't run.

Those runs used the old defaults: the VISCA over IP header, UDP 52381, and a 1 second wait for each reply. The defaults are now no header, UDP 1259, and up to 10 seconds for a completion after an ACK (5 until T6 step 13 showed two recalls that took longer). To repeat step 1 as it ran, use `ec20-steer --header version`.

Second run: December 28, 2026, the same bench EC20, with the new defaults and no flags. `version`, `doctor`, `recall 2` and `recall 1` ran, with `position` before, between and after the recalls. Firmware wasn't read again. Tracking was off. What the camera did comes from its position readings.

| Step | Command | Expected | Result | Notes |
|---|---|---|---|---|
| 1 | `uv run ec20-steer version` | ACK or completion, not a timeout | No reply (timeout) on the default port and framing. `COMPLETION 90500052ff` with `--raw --port 1259` | Meant to confirm that UDP 52381 is open. On this bench it gave no reply: 3 runs, timeout at 1001 ms, and `doctor` reported the same. `--raw version` on 52381 (2 runs) and `--port 1259 version` with the header also got no reply. `--raw --port 1259`: completion after 6 ms, and 11 ms on a later run. December 28, 2026, no flags: `COMPLETION 90500052ff` (11 ms), and `doctor` passed on UDP 1259 |
| 2 | `uv run ec20-steer save 1` at position A | ACK | `ACK 9041ff`, then `COMPLETION 9051ff` | `--raw --port 1259`. ACK after 11 ms. Preset 1 then showed in the web interface's preset list |
| 3 | Move the camera in the web interface, then `uv run ec20-steer save 2` | ACK | `ACK 9042ff`, then `COMPLETION 9052ff` | `--raw --port 1259`. ACK after 12 ms. A first `save 2` before the camera was moved also got ACK (`9041ff`, 11 ms) and completion (`9051ff`), so both presets held one position until this run. The web interface showed "Total 2 / 50", presets 1 and 2, each with "No preview", and Call moved the camera to the saved positions |
| 4 | `uv run ec20-steer recall 1` | The camera returns to A | The camera returned to A (seen at the bench). ACK, and a completion when the wait was long enough | `--raw --port 1259`. Already on A: `ACK 9042ff` (10 ms), `COMPLETION 9052ff`, no movement. After moving away, default wait: `ACK 9042ff` (11 ms), no completion within 1 s. With `--timeout 5`: `ACK 9041ff` (4 ms), `COMPLETION 9051ff`. Move not timed. The default wait then, 1 s, was shorter than a recall that has to travel. It is now up to 10 s. December 28, 2026, no flags, from B: `ACK 9042ff` (5 ms), `COMPLETION 9052ff`, and `position` then read pan 0 tilt 0, which is A |
| 5 | `uv run ec20-steer recall 2` | The camera goes to B | The camera went to B (seen at the bench). `ACK 9042ff`, then `COMPLETION 9052ff` | `--raw --port 1259 --timeout 5`. ACK after 9 ms. The camera was seen going between both positions. December 28, 2026, no flags, from A: `ACK 9042ff` (5 ms), `COMPLETION 9052ff`, and `position` then read pan -886 tilt 124, which is B |
| 6 | Recall while auto tracking is on | Does the preset win, or does tracking take over? | Tracking keeps the camera. Each recall was refused with `ERROR 906041ff`, and the camera never went to the preset | December 28, 2026, Presenter mode, one person in frame. `recall 2`, `recall 2`, `recall 1`, `recall 4`: the error after 2 to 3 ms each, and no ACK. The same rows as T6 step 14. Zone mode wasn't tried |

Third run: December 28, 2026, later the same day, the same bench EC20 and defaults. Presets 1 to 4 were recalled with tracking off, then recalls were sent with Presenter tracking on and one person in frame, and again after tracking was turned off. The results are in step 6 and in T6 steps 13, 14 and 16.

## T2: Zone to preset routing with the array stand-in

Run `uv run ec20-steer route`. Each recall is appended to `docs/run.log`, which is gitignored.

| Step | Expected | Result |
|---|---|---|
| Keys 1–4 | The camera hits presets 1–4, and the debounce holds under 1.5 s | |
| Key 0 | Wide shot | |
| Back and forth, slow: keys 1, 2, 1, 2 with 3 s between presses | Every press moves the camera, and it ends on preset 2 | |
| Back and forth, fast: keys 1, 2, 1, 2 with about 0.5 s between presses | The debounce drops the presses inside 1.5 s, and the camera doesn't thrash. Note which preset it ends on | |
| Back and forth, then quiet: key 1, key 2 within 1 s, then nothing | Today the router drops the key 2 event, so the camera stays on preset 1 while zone 2 is the last talker. Note whether that's acceptable or whether a dropped zone should be recalled when the debounce ends | |
| Mic mode (`route --mic`) | Loud is preset 1, quiet is preset 2, with no thrash | |

## T3: Pearl Mini and Epiphan Edge

| Step | Expected | Result |
|---|---|---|
| Pearl Mini takes the EC20 in over NDI or RTSP | The source is live in a channel | |
| Record a 60 s run of T2, including the back and forth rows | The clip shows a shot change on each zone event | |
| Get the clip from Epiphan Edge | A link to share | |

## T4: A real ATND1061DAN (when one is available)

Check the array against the laptop first, so nothing moves until its packets look right. The EC20 docs list Sony VISCA on port 52381, a port that can't be changed (kb: ec20/ec20-network-settings). The page names no transport, and `ec20-steer` and `listen` use UDP. The bench EC20 gave no reply there over UDP on December 27, 2026 (T1 step 1), so run `ec20-steer --header version` against the camera before moving the array to it.

| Step | Expected | Result |
|---|---|---|
| Run `uv run ec20-steer listen --bind` with the laptop's bench network address (it binds 127.0.0.1 without one) and point the array's camera control target at that address, port 52381 | Each zone event shows up as a decoded packet | |
| Talk in zone 1, then zone 2 | `preset recall` lines carry the label `same bytes as ec20-steer --header` | |
| Read the preset numbers | Note which byte the array's preset 1 sends. Audio-Technica's manual says the byte is the preset number minus 1, so `00`. Then check on the camera, in the next part of T4, which EC20 preset that byte recalls | |
| Set Talk To Recall Preset and the Silent Setting in Digital Microphone Manager, then talk briefly and stay quiet | Note whether a short utterance is held back by the array, and whether a quiet room sends a home recall. Compare with the router's debounce and home in the back and forth rows | |
| Watch for `!` lines | No missing header, no unrecognized message, and no sequence jumps. Note any that appear. Whether the EC20 accepts them is checked on the camera next | |
| Leave the room quiet | Note what the array sends, if anything, for a home or default shot | |
| Run `listen --no-reply` | Note whether the array waits for, retries without, or ignores the camera's replies | |

Then move the array to the real camera:

- Point the array's camera control target at the EC20's IP address, port 52381, VISCA over IP
- Map the array's zones to presets 1–6 in A-T Digital Microphone Manager
- Run T2 and T3 again with people talking in the room, including two people trading short lines

## T5: The EC20 brings Dante audio to a Pearl Nano

Pearl Nano has no Dante input. The EC20 takes Dante audio in (two channels, one stereo pair) and has no Dante output (kb: ec20/ec20-feature-list). Its audio input can be set to Line In, the built-in microphones, or Dante, and Dante needs the free license activated in Audinate Activator first (kb: ec20/ec20-audio-configuration). Pearl Nano takes one network source at a time, RTSP or SRT, with audio embedded (kb: pearl-nano/pearl-nano-av-inputs, pearl-nano/pearl-nano-tech-specs). If this works, a room with Dante ceiling mics streams from Pearl Nano with no Dante adapter in between.

Bench Dante source: the ceiling array if one is available, or any Dante mic, mixer, or a laptop running Dante Virtual Soundcard.

| Step | Expected | Result | Notes |
|---|---|---|---|
| 1 | Activate the EC20 Dante license, route the Dante source to the EC20 in Dante Controller, set Input Type to Dante | The audio meter in the EC20 web interface moves when someone talks | |
| 2 | Add the EC20 to Pearl Nano as an RTSP source | Video and Dante audio arrive together, and the Pearl Nano audio meter moves | Documented path |
| 3 | Repeat with SRT instead of RTSP | Same as step 2 | Note any difference in delay |
| 4 | Connect EC20 HDMI to Pearl Nano instead, with the Dante source talking | Unknown in the docs. A first informal try reported that the Dante audio arrived over HDMI. Repeat it and confirm the Pearl Nano audio meter moves | Write down the EC20 and Pearl Nano firmware and the date |
| 4a | Repeat step 4 with the EC20 SDI output | The docs don't say whether SDI carries it either | |
| 4b | With step 4 working, change the EC20 Input Type to Line In, then back to Dante | The audio follows the setting, so the meter proves which source it is hearing | Rules out the built-in microphones |
| 5 | Stream from Pearl Nano to a test endpoint and record locally | The stream and the recording carry the Dante audio | |
| 6 | Run T2 at the same time, with the array steering the camera | Shots change on each zone event and the audio stays continuous | Watch lip sync and note it, but don't claim it in docs |
| 7 | Watch the Pearl Nano in Epiphan Edge | The device and its recording show in Edge | |
| 8 | Route the array's single mixed output to the EC20 in Dante Controller: for a Shure MXA array the automix output, for an ATND1061DAN set Dante Tx#6 to Automix and use CH6/AutoMix, for a Sennheiser TeamConnect Ceiling 2 the output that carries the room mix | Expected, not yet confirmed: the EC20 meter moves, with no mixer in between. Note whether one channel fills both sides of the stereo pair | Sources: Shure MXA925 guide (Dante channels), ATND1061 user manual v9 (Dante channel list), TeamConnect Ceiling 2 firmware 1.6.4 release notes. The Sennheiser channel assignment isn't read yet |

## T6: What the EC20 does with each VISCA message

The Epiphan pages list Sony VISCA on port 52381, which can't be changed (kb: ec20/ec20-network-settings), and VISCA over IP as a network control (kb: ec20/ec20-technical-specifications). They don't name the transport, and `ec20-steer` uses UDP. They don't list the VISCA messages, so every row here is a question. Write the date and the firmware version beside the results. Findings go in `docs/ec20-visca-findings.md`, and measured times stay in the Notes cells here.

`save` overwrites a preset with no undo. Run a `save` row only on a preset number the maintainer named for this test.

First bench run: December 27, 2026, one bench EC20, firmware 3.6.44 as shown on its Device Info page, tracking off. Steps 1 to 12 and 19 ran. Unless Notes say otherwise, steps 3 to 12 ran as `ec20-steer --raw --port 1259 ...` with `--timeout` set to 5 or 3 seconds. On December 28, 2026, step 13, then steps 14 and 16, ran on the same camera with the new defaults and no flags. Firmware wasn't read again. Steps 15, 17 and 18 haven't been run.

The defaults have changed since that run (see T1). To repeat step 1 as it ran, use `ec20-steer --header version`. For step 2, use `ec20-steer --raw --port 52381 version`. The sequence reset question in step 4 needs `--header` and a camera that answers it.

### Header, replies, and sequence numbers

| Step | Command | Expected | Result | Notes |
|---|---|---|---|---|
| 1 | `uv run ec20-steer version` | A reply. Note ACK, completion, or both, and the raw hex | No reply (timeout) | The default framing at the time, on UDP 52381. Now `--header version`. Same run as T1 step 1: timeout at 1001 ms. With the header on UDP 1259 (`--port 1259`) there was no reply either |
| 2 | `uv run ec20-steer --raw version` | Unknown. A reply means the EC20 accepts VISCA with no VISCA over IP header on UDP 52381 | No reply (timeout) on UDP 52381 | Run twice. Now `--raw --port 52381 version`. With `--port 1259` the headerless form answered `COMPLETION 90500052ff`, and it was the only UDP form that answered |
| 3 | `uv run ec20-steer --raw recall N` on a saved preset | Unknown. Note whether the camera moves and what it replies | On UDP 1259 the camera moved: ACK, then completion | `--raw --port 1259`. Replies and times are in T1 steps 4 and 5 |
| 4 | `uv run ec20-steer recall N`, twice in a row | Note whether the second command (a new connection, sequence number 1 again after a reset) is answered | The second `recall 1`, already on preset 1, was answered: `ACK 9042ff`, `COMPLETION 9052ff`. Position reading unchanged | Tells an array maker whether a sequence reset is needed. `--raw --port 1259`, ACK after 5 ms. No header means no sequence number went out, so the sequence reset question is still open |

### Preset recall, save, pan and tilt, and inquiry

| Step | Command | Expected | Result | Notes |
|---|---|---|---|---|
| 5 | `uv run ec20-steer recall N` on a saved preset | The camera moves. Note ACK, completion, or both | Both: ACK, then completion, and the camera moved (seen at the bench) | `--raw --port 1259`. Same runs as T1 steps 4 and 5. Move not timed |
| 6 | `uv run ec20-steer recall N` on a preset that was never saved | Unknown. Note error, ACK, or silence, and whether the camera moves | `recall 30`: ACK only (`9041ff`), no completion and no error. Position reading unchanged at pan -886 tilt 124 | `--raw --port 1259`. ACK after 8 ms, then waited 5 s |
| 7 | `uv run ec20-steer save N` on the named preset, then move the camera and `recall N` | The camera returns to the saved position | `save 2` was sent twice, at two positions, and `recall 2` afterwards went to the second position (seen at the bench) | `--raw --port 1259`. `save 1` wasn't overwritten at a new position |
| 8 | `uv run ec20-steer position` | Unknown. A completion that carries a position is printed as `pan P tilt T` | At B: `COMPLETION 90500f0c080a0000070cff`, printed `pan -886 tilt 124` | Standard Sony form, not documented for the EC20. T8 step 3 reads the position over REST. `--raw --port 1259`, reply after 50 ms. At A: `COMPLETION 90500000000000000000ff`, `pan 0 tilt 0`. Back at B the reading was the same as before, and it was identical five more times in the session |
| 8a | If step 8 printed a position: `uv run ec20-steer position` at preset A, then at preset B, then at A again | Unknown. The readings differ between A and B and repeat at A. Note the numbers | A: `pan 0 tilt 0`. B: `pan -886 tilt 124`. A again: `pan 0 tilt 0` | December 28, 2026, new defaults, tracking off, one round. Same numbers as December 27. The VISCA version of T8 step 3. It says whether the reading is good enough to tell two shots apart |
| 9 | `uv run ec20-steer moveto P T` with a position read in step 8 | Unknown. Note whether the camera moves, and run step 8 again | `moveto -886 124` with the camera already there: `ACK 9041ff`, `COMPLETION 9051ff`. Position reading unchanged | Standard Sony form, not documented for the EC20. `--raw --port 1259`, ACK after 26 ms. A move to a different position wasn't tried |

### Preset range

The docs give three numbers. Presets max is 255 (kb: ec20/ec20-technical-specifications). The web interface shows saved presets out of a maximum, for example "Total 3 / 50" (kb: ec20/ec20-web-interface-overview). The Q-SYS plugin's control panel labels its presets 0 to 11, and its properties show a Number of Presets setting (kb: ec20/control-panel). These rows find what VISCA accepts. They use `recall` only, so nothing is overwritten.

| Step | Command | Expected | Result | Notes |
|---|---|---|---|---|
| 10 | `recall 0`, `recall 1`, `recall 11`, `recall 12` | Note the reply for each | 1 (saved): ACK `9041ff`, completion `9051ff`, reading became pan 0 tilt 0. 0, 11 and 12: ACK only, no completion and no error, reading stayed pan -886 tilt 124 | `--raw --port 1259`, camera starting at B, `position` after each recall, waited 3 s. Then `recall 2` got ACK and completion and the reading returned to pan -886 tilt 124 |
| 11 | `recall 49`, `recall 50`, `recall 51` | Note the reply for each | ACK only for each, no completion and no error. Reading stayed pan -886 tilt 124 | Around the maximum in the web interface's example. `--raw --port 1259`, waited 3 s. None of these had been saved |
| 12 | `recall 100`, `recall 254` | Note the reply for each | ACK only for each, no completion and no error. Reading stayed pan -886 tilt 124 | 254 is the highest number one VISCA byte can carry. `--raw --port 1259`, waited 3 s. Neither had been saved. No number in steps 10 to 12 was refused with an error. The socket digit in the session's replies varied between 1 and 2 and didn't follow the preset number |
| 13 | Save a preset in the web interface, note its number there, then `recall` that number and the number below it | Tells whether VISCA preset numbers start at 0 or 1 | The numbers match. Presets 3 and 4, saved in the web interface, came back with `recall 3` and `recall 4` | December 28, 2026, tracking off. Positions read after each recall: preset 1 pan 0 tilt 0, preset 2 pan -886 tilt 124, preset 3 pan -264 tilt 483, preset 4 pan -2119 tilt 16. Each got ACK, then completion. `recall 5`, not saved, got ACK, no completion within 5 s, and no movement. The list showed "Total 4 / 50". Presets 5 to 8 were then saved in the web interface and recalled, tracking off: preset 5 pan 1617 tilt 804, preset 6 pan 1617 tilt 285, preset 7 pan 2288 tilt 285, preset 8 pan 2448 tilt 161, which was also the reading before the first of these recalls. 6 and 7 got ACK, then completion. 5 and 8 got ACK and reached their positions, but no completion within 5 s. With `--timeout 15` both completed, and each command took 6 to 7 s in all |

### Auto tracking

Tracking is turned on and off in the web interface, and the remote's F3 and F4 keys start and stop it. In Presenter mode, with a saved preset as the tracking start position, the camera returns to that preset when it loses the target for longer than the Target Retention Time. That time defaults to six seconds and can be set up to 10 (kb: ec20/ec20-auto-tracking-in-the-web-interface). The pages don't say what a VISCA recall does while tracking is on.

| Step | Command | Expected | Result | Notes |
|---|---|---|---|---|
| 14 | Tracking on in Presenter mode, someone in frame, then `recall N` | Does the camera go to the preset and stay, go and come back, or ignore the recall? | It refuses the recall. Each one got `ERROR 906041ff` and no ACK, and tracking kept moving the camera | December 28, 2026, one person in frame. `recall` 2, 2, 1 and 4, the error after 2 to 3 ms each. `position` answered throughout and its readings kept changing, for example from pan 310 to pan -1206 |
| 15 | Tracking on with a saved preset as the tracking start position, nobody in frame, then `recall N` on another preset | Does the camera stay on the recalled preset or return to the tracking start preset? | | Wait longer than the Target Retention Time set on the camera |
| 16 | Tracking off in the web interface, then `recall N` | The camera goes to the preset and stays | It does. `recall 2`, then `recall 1`, each got ACK, then completion | December 28, 2026, right after step 14. Turning tracking off left the camera where it was. The position reading stayed the same for about 7 s after each recall, when the check ended |

### Recalls in quick succession

| Step | Command | Expected | Result | Notes |
|---|---|---|---|---|
| 17 | `recall A`, then `recall B` before the camera has stopped | Unknown. Note where the camera ends, and each reply | | |
| 18 | `uv run ec20-steer run` with `min_interval_ms: 0` and the `question` scenario | Note whether any recall is dropped or answered with an error | | Use a copy of `config.example.yaml` |

### TCP port 5678

The Port tab lists a TCP port with the default value 5678 and a UDP port with the default value 1259, and doesn't say what either is for (kb: ec20/ec20-network-settings). A third-party repository reports raw VISCA on TCP 5678. That is a report, not a documented fact, until this row says otherwise.

| Step | Command | Expected | Result | Notes |
|---|---|---|---|---|
| 19 | `uv run ec20-steer probe-tcp` | Unknown. The command sends the version inquiry with no header and prints the reply, a timeout, or a refused connection | `tcp port 5678: connected, sent 81090002ff, COMPLETION 90500052ff` | December 27, 2026. Only the version inquiry was sent over TCP. `probe-tcp --tcp-port 52381` printed "connection refused or unreachable" |

## T7: Zone tracking, alone and with voice steering

Zone tracking is the EC20's own, video-based way to pick a shot. The tracked area is divided into up to four zones, A to D, each with a saved camera position, and when the tracking target enters a zone the camera calls that zone's position. One zone is the Tracking Start Area: the camera goes there when tracking is turned on and returns there when the target is lost. Tracking has to be off while the zones are set up (kb: ec20/ec20-auto-tracking-in-the-web-interface).

This test answers two questions. Can Zone tracking alone keep the camera on the person at the front of a room while other people move in the seats? And can it run at the same time as voice steering, with Zone tracking following the presenter and a voice recall taking the shot for a question from the seats? The pages don't say what a VISCA recall does while Zone tracking is on.

Set up two zones at the front, a lectern and a board, and none over the seats. Save one more preset, outside the zones, that frames the seats. Write the date and the firmware version beside the results.

### Zone tracking alone

| Step | What to do | Expected | Result | Notes |
|---|---|---|---|---|
| 1 | Tracking on in Zone mode. One person walks from the lectern zone to the board zone and back | The camera calls each zone's position as the person enters it | | Documented behavior |
| 2 | The person at the front stands still while a second person walks around in the seats | Unknown. Does the camera stay on the zone at the front? | | The case a lecture room cares about |
| 3 | The person at the front leaves the frame | The camera moves to the Tracking Start Area | | Note how long it waits |
| 4 | Two people stand in two different zones | Unknown. Note which zone the camera shows and whether it switches | | |

### Zone tracking with a voice recall

| Step | What to do | Expected | Result | Notes |
|---|---|---|---|---|
| 5 | Zone tracking on, someone in the lectern zone, then `uv run ec20-steer recall N` on the seats preset | Unknown. Does the camera go to the seats preset and stay, go and come back, or ignore the recall? | | Note each reply |
| 6 | The same as step 5, with nobody in any zone | Unknown. Does the camera stay on the seats preset or return to the Tracking Start Area? | | |
| 7 | After step 5, the person in the lectern zone moves to the board zone | Unknown. Does Zone tracking take the shot back? | | This is the handover the combined setup needs |
| 8 | Tracking off in the web interface, `recall N`, then tracking on again | Unknown. Does the recall hold while tracking is off, and what does the camera do when tracking comes back on? | Not run in Zone mode. In Presenter mode, by hand: the recall held while tracking was off, and tracking then picked up the person in the recalled shot | December 28, 2026, one person, starting from preset 1. The person at the bench reported that it picked them up right away and followed them from side to side for about 10 s. The remote's F3 key starts tracking and F4 exits it (kb: ec20/ec20-auto-tracking-in-the-web-interface) |

### Pulling a lost camera back

This is a failure reported from lecture rooms, not something the Epiphan pages describe: Presenter tracking is on, and the camera ends up following someone in the seats while the presenter is still talking at the front. These rows first try to reproduce it, then test whether a recall corrects it. In Presenter mode the tracking start position can be the current location or any saved preset (kb: ec20/ec20-auto-tracking-in-the-web-interface). Set it to a saved preset at the front, and save a preset for each place the presenter talks from.

| Step | What to do | Expected | Result | Notes |
|---|---|---|---|---|
| 9 | Presenter tracking on. Try to get the camera to follow a second person into the seats while the first person keeps talking at the lectern | Unknown. Note whether the camera can be made to follow the wrong person, and how | | If it can't be reproduced, say so and stop here |
| 10 | Now `uv run ec20-steer recall N` on the lectern preset | Unknown. Does the camera go to the lectern preset? | | Note each reply |
| 11 | Keep watching after step 10 | Unknown. Does tracking pick up the person at the lectern, go back to the person in the seats, or stop? | | This decides whether a recall is enough to correct tracking |
| 12 | Repeat steps 9 to 11 with tracking turned off just before the recall and on again just after it | Note whether tracking starts on the person in the recalled shot | Partly run: with one person it did, by hand (step 8) and from software (T8 step 14). The wrong-person case hasn't been run | By hand in the web interface or with the remote, or with `ec20-steer tracking off` and `tracking on` |
| 13 | `uv run ec20-steer position` while the camera is on the wrong person, and again on the lectern preset | Unknown. If both replies carry a position, the bridge could tell that the camera has drifted | | Depends on T6 steps 8 and 8a, or on T8 step 3, which reads the position over REST |


### Which setup fits

Fill this in from the rows above and from T6 steps 14 to 16.

| Setup | Who moves the camera | Works if | Verdict |
|---|---|---|---|
| Voice only | `ec20-steer run`, from the array's positions | A recall holds with tracking off (T6 step 16) | Works on the bench for the recall itself, on one EC20. Not run with an array |
| Zone only | The EC20's Zone tracking | The camera stays on the front zones while people move in the seats (step 2) | |
| Both | Zone tracking at the front, voice recalls for the seats | A recall holds while Zone tracking is on, and Zone tracking takes the shot back (steps 5 and 7) | |
| Tracking, corrected by voice | Presenter tracking, with a voice recall when it is on the wrong person | A recall moves the camera and tracking then follows the person in the recalled shot (steps 10 and 11) | A plain recall can't do it: the camera refuses recalls while Presenter tracking is on (T6 step 14). Tracking has to be switched off for the recall and on again after it (step 12) |

Tracking is documented in the web interface and on the remote, and the Crestron module's help pages list tracking on, off and toggle inputs and a tracking mode input (1 for Presenter, 2 for Zone) (kb: ec20/8-tracking). The Q-SYS plugin also sets tracking on or off and the mode (kb: ec20/control-panel). The Crestron pages don't list what the module sends to the camera, though some mention REST requests (kb: ec20/12-debug, ec20/3-connection, ec20/cannot-connect-to-the-device). Epiphan's EC20 REST API spec (T8) lists `POST /ai/param` with `enable` and `mode`, and `ec20-steer tracking on|off` calls it. If a recall only holds with tracking off, the combined setup can switch tracking from software with that call. That worked on the bench EC20 in Presenter mode, with one person (T8 steps 12 and 14).

## T8: The REST API

Epiphan's published [EC20 REST API spec](https://epiphan-video.github.io/pearl_api_swagger_ui/?product=EC20), v1, lists calls for tracking, position and presets. The first run was on December 28, 2026, on the bench EC20 from T1 and T6, over plain HTTP. Firmware wasn't read again (3.6.44 on December 27). A row with no result is a question until a run answers it. The kb.epiphan.com pages don't list the REST calls. Crestron module help pages mention them: the module uses HTTP REST requests, on port 80 by default (kb: ec20/cannot-connect-to-the-device), and the camera uses digest authentication (kb: ec20/12-debug). The spec says every call signs in with HTTP Digest using the camera's administrator login and sends each value in the JSON body as a string. Put the login in `.env` as `EC20_STEER_USER` and `EC20_STEER_PASSWORD`, never in this file. Write the date and the firmware version beside the results. Findings go in `docs/ec20-visca-findings.md`, and measured times stay in the Notes cells here.

`rest-save` overwrites a preset with no undo. Run a `rest-save` row only on a preset number the maintainer named for this test. `tracking on` and `tracking off` change how the camera behaves until someone changes it back, so note the starting state in step 1 and put it back at the end.

### Reads

| Step | Command | Expected | Result | Notes |
|---|---|---|---|---|
| 1 | `uv run ec20-steer tracking status` | The camera's tracking fields print. Copy every value exactly | `enable: off`, `mode: tracking`, `debugMode: default`, `hintCue: on`, `targetLostTimeOut: 5`, `presenterTracking: figureSize full, customFigureSize 80, figurePosition middle, startPosition current`, `zoneTracking: startArea a` | The spec's `mode` values are `tracking` and `zone`, and the web interface says Presenter and Zone (kb: ec20/ec20-auto-tracking-in-the-web-interface). The spec's examples disagree on the start position (`current` or `currentLocation`) and the start area (`a` or `A`). This row says which the camera uses. December 28, 2026: the login worked, and the reading changed nothing |
| 2 | Turn tracking off and on in the web interface, running step 1 after each | The `enable` value follows the web interface | Only the other direction was watched: the Track switch in the web interface followed `tracking on` and `tracking off` | December 28, 2026, seen by the person at the bench |
| 3 | `uv run ec20-steer rest-position` at preset A, then at preset B, then at A again | Unknown. The readings differ between A and B and repeat at A. Note the numbers and whether the zoom value moves with the preset | They differ, and presets 1 and 8 read the same on a second visit. The zoom value differs too | December 28, 2026. Preset 1 `pan 0 tilt 0 zoom 0`, preset 2 `pan -61 tilt 8 zoom 0`, preset 8 `pan 170 tilt 11 zoom 4912`. The spec doesn't give units. The VISCA pan and tilt readings for the same presets are about 14.4 times larger. Whether the REST numbers are degrees is a question for Epiphan engineering |
| 4 | Move the camera in the web interface, then `rest-position` | The reading follows the camera | | |
| 4a | Set `EC20_STEER_REST_HTTPS=true` in `.env`, then `uv run ec20-steer tracking status`. If it says the certificate isn't trusted, note that, then repeat with `EC20_STEER_REST_VERIFY_TLS=false` | Unknown. The same fields as step 1 print | | The EC20 supports HTTPS on port 443 (kb: ec20/12-debug). No kb page describes the certificate. Note what the browser says about it at `https://` and the camera's address. Set both variables back afterward |

### Presets

| Step | Command | Expected | Result | Notes |
|---|---|---|---|---|
| 5 | `uv run ec20-steer rest-save N` on the named preset, move the camera, then `rest-recall N` | The camera returns to the saved position | | Note the reply and the time |
| 6 | `uv run ec20-steer save N` (VISCA), move the camera, then `rest-recall N` | Unknown. Does a preset saved over VISCA come back over REST, and does the number mean the same preset? | | Tells whether the two paths share one preset store |
| 7 | `uv run ec20-steer rest-save N`, move the camera, then `recall N` (VISCA) | The reverse of step 6 | | |
| 8 | `uv run ec20-steer rest-recall N` on a preset that was never saved | Unknown. Note the reply and whether the camera moves | | Compare T6 step 6 |
| 9 | `rest-recall 0`, then `rest-recall 1`, on saved presets | Note which numbers the camera accepts | | Compare T6 steps 10 to 13. The spec says 0 to 254 |
| 10 | The same recall by `recall N` and by `rest-recall N`, three times each, to the same preset from the same start | Note the settled time for each path | | A bench note for one camera, not a claim in the docs |

### Tracking and recalls

| Step | Command | Expected | Result | Notes |
|---|---|---|---|---|
| 11 | `uv run ec20-steer tracking on --mode zone`, then check the web interface | The camera shows Zone tracking on | `zone` not run. `tracking on --mode tracking` is Presenter | Which `--mode` value is Presenter and which is Zone is part of the answer. December 28, 2026: with `--mode tracking` the camera followed one person around the room, as Presenter does |
| 12 | `uv run ec20-steer tracking off` | The web interface shows tracking off | It does, and `tracking status` read `enable: off` | December 28, 2026 |
| 13 | Tracking on by REST, someone in frame, then `rest-recall N` | Does the camera go to the preset and stay, go and come back, or ignore the recall? | Tracking wins. The REST recall answered HTTP 200, the zoom changed briefly, and the camera carried on following the person. The VISCA recall is refused with an error instead | Same question as T6 step 14 and T7 step 5. Note whether `rest-recall` and `recall` behave the same. December 28, 2026, `rest-recall 2`: the zoom reading left 0 for about 3 s. `rest-position` answered throughout, and its readings changed as the camera followed the person. An earlier try with nobody followed also got HTTP 200, and the camera went to preset 2's pan and tilt over about 25 s. Its zoom stopped at 3570, where a VISCA recall of preset 2 reads 0 |
| 14 | `tracking off`, then `rest-recall N`, then `tracking on` | The recall holds while tracking is off. Note what the camera does when tracking comes back | Works with `recall N` (VISCA) in place of `rest-recall N`, on presets 1 to 8. Tracking then picked up the one person in the preset 1 shot | Same question as T7 step 8, switched from software. December 28, 2026: each pan and tilt reading matched its preset exactly. The first recall right after `tracking off` got `ERROR 906041ff` every time (9 runs), and the next try, up to about 1 s later, was accepted. The camera started following the person about 2 s after `tracking on` |
| 15 | Tracking on in Presenter mode, the camera on the wrong person, then `rest-position`, then `rest-recall` on the lectern preset and `rest-position` again | If the two readings differ, the bridge could tell that the camera has drifted | | Same question as T7 step 13 |
| 16 | Tracking on, then `uv run ec20-steer recall N --switch-tracking`. Then the same with tracking off | With tracking on: the camera goes to the preset and tracking is on again afterward. With tracking off: the camera goes to the preset and tracking stays off | | Run `tracking status` after each |
| 17 | Tracking on, then `uv run ec20-steer run` with `camera.switch_tracking: true`, `engine.go_home: false` and the `walk` scenario. Then again, pressing Ctrl-C during a recall | Each decision moves the camera, and tracking is on after each recall and after Ctrl-C | | Use a copy of `config.example.yaml`, with presets the maintainer named |

## T9: A lecture, acted out

T1 to T8 ask whether a command works. This test asks whether the whole thing holds up in a lecture: one person presents at the front, other people sit in the seats, and the camera has to stay on the presenter or come back to them. It can be run in two places. A small room with one or two people answers the camera questions. A real lecture room with a real array answers the rest, and nothing here has run in one.

Record only numbers and plain descriptions: replies, position readings, counts and seconds. No pictures, no recordings, and nothing about who took part.

### Layout

A lecture room is mostly angles as seen from the camera, so a small room copies the angles and not the distances. The table shrinks a room with the lectern 10 m from the camera down to 4 m. The scaling is this project's own arithmetic, not a published standard: sideways distance = distance from the camera × tan(angle).

| Spot | Distance from the camera | Distance to the side | Angle from the camera |
|---|---|---|---|
| Lectern | 4.0 m | 0 | 0° |
| Board | 4.0 m | 1.0 m | 14° |
| Front-row seat, nearest the middle | 2.8 m | 0.4 m | 8° |
| Front-row seat, at the end | 2.8 m | 1.6 m | 30° |

In a real room, use the room's own lectern, board and front row, and write the distances and the camera's height beside the results.

A small room is not a lecture room. People appear larger to the camera than they would from the back of a hall, and a camera on a desk looks up where a mounted one looks down. Write the camera's height beside the results, so nobody reads a small-room result as a result for a hall.

### Before the first script

| What to write down | Where it comes from |
|---|---|
| Date and firmware version | `uv run ec20-steer version` |
| Camera height, and the distance to the lectern | A tape measure |
| Tracking mode, Tracking Start Position or Tracking Start Area, Target Retention Time, Figure Size | The tracking page of the web interface (kb: ec20/ec20-auto-tracking-in-the-web-interface) |
| The preset for the lectern, the board, and the seats | The preset page. Recall each one and look, because a preview can be missing or old (see the open questions below) |
| What plays the array | A real array, a replayed capture, a person sending each recall by hand, or a scripted scenario |

In Presenter mode, set the Tracking Start Position to the lectern preset. The camera then returns there when it loses the person (kb: ec20/ec20-auto-tracking-in-the-web-interface).

### Scripts

Run each script three times or more, and write how many runs went each way. S1, S2 and S6 need one person. The others need two or more.

| Script | What happens | What to watch for |
|---|---|---|
| S1 | The presenter talks at the lectern for 60 s. Anyone else sits still | The baseline. Does the camera stay on the presenter? |
| S2 | The presenter walks to the board, talks there for 20 s, and walks back | Does the camera follow, lose them, or jump to a preset? |
| S3 | Someone in the front row asks a question for 10 s, seated. The presenter answers for 20 s | Does the shot go to the seats and come back? |
| S4 | The same as S3, with the person asking standing up | Does tracking take the person asking and keep them? |
| S5 | Someone walks across in front of the presenter, who keeps talking | Does the camera leave with them? If it does, does it come back on its own? |
| S6 | The presenter steps out of the shot for 15 s and comes back | Where does the camera wait, and does it pick the presenter up again? |
| S7 | Two people stand at the lectern for 20 s, then one leaves | Which one does the camera keep? |
| S8 | With the camera on the wrong person after S4 or S5, the presenter talks for 30 s, and the lectern preset is recalled | Does the correction hold, and who does tracking follow afterward? |

### What to record for each run

| Measure | How |
|---|---|
| Was the presenter in the shot the whole time? | Yes or no, from the person watching the camera's picture |
| Seconds on the wrong person | A stopwatch, from the moment the camera leaves the presenter |
| Seconds to get the presenter back | A stopwatch. Write "slight" if it took 10 s or less and "severe" if longer. These two words are this test's own labels |
| Shot changes nobody wanted | A count |
| Each reply from `ec20-steer` | Copied from the terminal, with the address left out |
| Position readings | `uv run ec20-steer rest-position`, when the camera is right and when it is wrong |

Times go in the Notes cells here and nowhere else in this repository.

### The four setups

Run the scripts once for each setup that the earlier tests allow.

| Setup | Who moves the camera | Needs | S1 | S2 | S3 | S4 | S5 | S6 | S7 | S8 |
|---|---|---|---|---|---|---|---|---|---|---|
| Presenter tracking alone | The EC20 | Nothing | | | | | | | | |
| Zone tracking alone | The EC20 | Zones set up (T7 step 1) | | | | | | | | |
| Voice alone, tracking off | `ec20-steer` | A recall with tracking off (T6 step 16) | | | | | | | | |
| Presenter tracking, corrected by voice | The EC20, with `ec20-steer` switching tracking around each recall | T8 steps 16 and 17 | | | | | | | | |

### What this test can't show yet

- With a person sending each recall by hand, the test shows what the camera does. It shows nothing about how well an array locates a talker, and nothing about the bridge's own decisions.
- `ec20-steer run` sends a recall only when the talker changes region. If tracking leaves the presenter while the presenter keeps talking at the lectern, `run` sends nothing, so S5 doesn't correct itself today ([drift-check.md](drift-check.md)). In S8 the recall is sent by hand. Say so beside the result.
- If S4 and S5 never get the camera onto the wrong person, write that down and stop. There is then nothing for S8 to correct.

## Open questions to log

- Does a recall of a preset that isn't saved change zoom or focus? On December 27, 2026 the person at the bench watched and saw no change, and the pan and tilt reading stayed the same, but the VISCA reading has no zoom value. Check it next time with `rest-position`, which reads zoom (T8 step 3), or with a preview frame before and after (T6 steps 6 and 10 to 12).
- Why did UDP 52381 give no reply on firmware 3.6.44, with or without the header, when the web interface labels it Sony Visca? A question for Epiphan engineering (T1 step 1, T6 steps 1 and 2).
- Is headerless VISCA on UDP 1259 and TCP 5678 the intended third-party interface? Only the version inquiry has been sent over TCP (T6 step 19).
- Is an ACK with no completion the designed reply for a preset that isn't saved (T6 steps 6 and 10 to 12)?
- Why are the preset previews in the web interface missing or wrong? The docs describe a snapshot from the moment the preset was created (kb: ec20/ec20-web-interface-overview). On December 28, 2026, presets 1 and 2, saved over VISCA, and preset 4, saved in the web interface, showed "No preview". Preset 3, also saved in the web interface, showed a picture of a different place from before the camera came to the bench. Presets 5 to 8, saved in the web interface later that day, each showed a picture ("Total 8 / 50"), and 1 to 4 hadn't changed. A question for Epiphan engineering (T1 step 3).
- How long from the packet to a settled camera on a preset recall? Two recalls on December 28, 2026 completed after the default 5 second wait had ended (T6 step 13), so the default may need to be longer.
- Is the camera meant to refuse a recall with `906041ff` while Presenter tracking is on (T1 step 6, T6 step 14)? What is the supported way for a third party to switch tracking off and on around a recall? Questions for Epiphan engineering.
- How does the array's own hold or dwell setting compare with the router's debounce in the back and forth rows?
- Is Dante audio embedded in the EC20's HDMI and SDI outputs, or only in its network streams (T5 steps 4 and 4a)? One informal try said HDMI carries it. Confirm and record firmware.
- Which preset numbers can VISCA save and recall, and is 0 one of them? Presets 1 to 8 have the same numbers in both places: 1 and 2 saved over VISCA, 3 to 8 in the web interface. Nothing has been saved as 0 or above 8 (T6 steps 10 to 13).
- What does the EC20 do when a second recall arrives before the first move ends (T6 step 17)?
- Does Zone tracking keep the camera on the front of the room while people move in the seats (T7 step 2)?
- Does a preset recall hold while Zone tracking is on, and does Zone tracking take the shot back afterward (T7 steps 5 and 7)?
- When Presenter tracking is on the wrong person, does turning tracking off, recalling, and turning it on again put it back on the right one (T7 step 12)? A plain recall is refused (T6 step 14).
- Does `POST /ai/param` switch the camera to Zone mode (T8 step 11)? It switches tracking on and off, and `tracking` is Presenter.
- In what units does `GET /movement/current-position` report? The reading differs between presets and repeats (T8 step 3).
- Is HTTP 200 meant to be the reply to a REST recall that tracking then overrides (T8 step 13)? A question for Epiphan engineering.
- Do presets saved over VISCA and over REST share one store, and do they behave the same while tracking is on (T8 steps 6, 7 and 13)?
- Does the REST API answer over HTTPS, and what certificate does the camera present (T8 step 4a)? Not documented.
- Can HTTP be turned off on the camera, so the login can't be sent without encryption? Not documented. A question for Epiphan engineering.
