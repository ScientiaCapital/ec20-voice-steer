# Audio-Technica ATND1061 recipe

The ATND1061 needs no bridge. Its camera linking can send a VISCA over IP preset recall to a camera itself, so
`ec20-steer run` isn't in the path. This page says how to set it up and how to check it. Nothing here has been
run: no ATND1061 has been on the bench.

Source for "Documented": Audio-Technica's Digital Microphone Manager User Manual
(docs.audio-technica.com/all/DigitalMicrophoneManager-UM-EN.pdf) and the matching online help pages, "Camera" and
"Using the camera linking function" (audio-technica.co.jp, Digital Microphone Manager, ATND1061), read on
2026-12-19. Neither shows a manual version number. Source for "Reported": earlier research into
Audio-Technica's firmware release notes and troubleshooting pages, not re-read for this page.

## Documented in Audio-Technica's manual

- Camera linking in Digital Microphone Manager supports VISCA over IP, and its port is 52381.
- The recall command is `8x 01 04 3F 02 pp FF`, with `pp` from 00 to 63. Audio-Technica says the value is the
  preset number minus 1, so preset 1 sends 00.
- Talk To Recall Preset is a number of seconds a talker must keep talking before the recall is sent, so a short
  utterance doesn't move the camera.
- Silent Setting has a time of silence in seconds and a position the camera returns to, so a quiet room can go to
  a wide shot.
- After a firmware update without a factory reset, the port may go back to 80. Check it after every update.
- Camera linking can be paused from IP control or GPI.
- The EC20 is not on the list of cameras with confirmed compatibility. That list is dated August 2024 and
  Audio-Technica says to check its website for the latest. Whether the EC20 accepts these recalls is what T4
  tests.

## Documented in the IP control specification

Source: Audio-Technica's ATND1061LK and ATND1061DAN IP Control Specifications, document version 9.0
(2025-09-30), read on 2026-12-19. It is a separate path from camera linking, and nothing in this repo uses it yet.

- Camera linking settings can be read and written over TCP, default port 17300. These are the camera device
  (address, port, protocol), the camera presets (a home preset and one preset, 1 to 100, for each of 15 camera area
  groups), and the camera control times: time to recall from 500 to 10000 ms, and time to go back home from 500 to
  100000 ms.
- A Talker Position Notification goes out by UDP multicast, default group 239.0.0.100 and port 17000, every 100 ms
  by default. It is off when the camera control notification setting in the network settings is off. It carries
  whether someone is speaking, the beam channel (1 to 6), an elevation angle (0 to 90), a rotation angle (0 to
  360), and the camera area number (0 for none, 1 to 15).
- Camera linking can be paused with a command (`s_camera_stop`).
- The notification gives angles and an area number, not X, Y and Z. A bridge source for this array would be a
  sector source, like the Sennheiser one.
- Up to five hosts can hold a TCP connection at once.

## Reported from earlier research

- Firmware 1.1.0 added the PTZ camera linking function.
- Camera linking is not supported on every ATND1061 model and firmware combination. Check Audio-Technica's
  compatibility list for the unit on the bench.

The EC20 side: Sony VISCA uses port 52381, and the port can't be changed (kb: ec20/ec20-network-settings).

Open question: on December 27, 2026, one bench EC20 on firmware 3.6.44 gave no reply on UDP 52381, with or without the
VISCA over IP header. It answered VISCA with no header on UDP 1259 ([findings](ec20-visca-findings.md)). Until Epiphan
engineering says why, don't assume the EC20 answers this array. Check the camera first with
`uv run ec20-steer --header version`.

## Set it up

1. Save the EC20 presets first, one for each zone and one wide shot.
2. In Digital Microphone Manager, set the camera control target to VISCA over IP, port 52381.
3. Point the target at the laptop first, not the camera, and run `uv run ec20-steer listen --bind` with the
   laptop's bench network address. Nothing moves until the packets look right.
4. Map the array's zones to preset numbers.
5. When the packets look right, point the target at the EC20.

## Checklist

These are the rows of T4 in [the test plan](test-plan.md). Record the results there.

- [ ] Each zone event shows up in `listen` as a decoded packet
- [ ] The `preset recall` lines carry the label `same bytes as ec20-steer --header`
- [ ] Which byte the array's preset 1 sends (Audio-Technica's manual says `00`), and which EC20 preset that byte
      recalls
- [ ] Whether the array's Talk To Recall Preset delay and Silent Setting do the job of the router's debounce and
      home
- [ ] No `!` lines: no missing header, no unrecognized message, no sequence jumps
- [ ] What the array sends in a quiet room, if anything, for a home shot
- [ ] With `listen --no-reply`: whether the array waits for, retries without, or ignores the camera's replies
- [ ] The port is still 52381 after a firmware update
- [ ] On the EC20: each zone recalls the right preset
- [ ] On the EC20: two people trading short lines don't make the camera thrash

If the EC20 accepts the array's recalls, record it in [the findings page](ec20-visca-findings.md) with the date
and both firmware versions.
