# Audio-Technica ATND1061 recipe

The ATND1061 needs no bridge. Its camera linking can send a VISCA over IP preset recall to a camera itself, so
`ec20-steer run` isn't in the path. This page says how to set it up and how to check it. Nothing here has been
run: no ATND1061 has been on the bench.

Source for "Documented": Audio-Technica's Digital Microphone Manager user manual and its online help pages for the
ATND1061 camera settings and camera linking, read on 2026-12-19. Source for "Reported": earlier research into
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

## Reported from earlier research

- Firmware 1.1.0 added the PTZ camera linking function.
- Camera linking is not supported on every ATND1061 model and firmware combination. Check Audio-Technica's
  compatibility list for the unit on the bench.

The EC20 side: Sony VISCA uses port 52381, and the port can't be changed (kb: ec20/ec20-network-settings).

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
- [ ] The `preset recall` lines carry the label `same bytes as ec20-steer`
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
