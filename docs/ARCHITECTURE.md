# Architecture

This page records what's verified about the EC20 side, what's a bench test, and what's unknown. The Epiphan facts come from kb.epiphan.com, read on 2026-11-05, with the page id beside each one. The bench results are from December 27, 2026, and are in the [findings](ec20-visca-findings.md). Nothing here comes from memory.

## The idea

A ceiling microphone array already knows which zone a talker is in. Some arrays, such as the Audio-Technica ATND1061DAN, can send a camera control command when that zone changes. If the EC20 accepts a VISCA over IP preset recall from that array, the room needs no tracking processor between them:

```text
today, often:   ceiling array  ->  tracking processor  ->  EC20
tested here:    ceiling array  ->  EC20
```

Until a real array is on the bench, `ec20-steer route` plays its part. It sends the preset recall with no header to UDP 1259, the form the bench EC20 answered. An array that sends VISCA over IP to port 52381 is a separate question, because the bench EC20 gave no reply on UDP 52381. Why is an open question for Epiphan engineering.

## Signal path

| Step | What happens | Where it lives |
|---|---|---|
| 1 | A talker speaks in zone N | The array, or a key press or mic level on the laptop |
| 2 | Zone N maps to preset P, unless the debounce drops it | `src/ec20_voice_steer/router.py`, `zones.default.json` |
| 3 | A VISCA preset recall goes to the EC20 on UDP 1259 with no header, or on UDP 52381 in the VISCA over IP header with `--header` | `src/ec20_voice_steer/visca.py` |
| 4 | Pearl Mini takes the EC20 in over NDI or RTSP and records the shot changes | Pearl Mini, no code |
| 5 | Epiphan Edge shows the recording and shares the clip | Epiphan Edge, a Claude session step, no code |

## The position bridge

Some arrays report where the talker is and can't send a camera command. For those, `ec20-steer run` sits between the array and the camera:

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
| 4 | The steerer recalls the preset, or only prints the decision in a dry run | `steer.py`, `visca.py` |

This path hasn't run against a real array or a real EC20. The VISCA client it uses ran on one bench EC20 on December 27, 2026. What each array's documentation says, and what is unverified, is in `docs/protocol-notes/`. What the EC20 does with each VISCA message is T6 in the test plan, and the answers go in `docs/ec20-visca-findings.md`.

## Verified

- The EC20 docs list Sony VISCA on port 52381, a port that can't be changed (ec20/ec20-network-settings). The bench EC20 gave no reply on UDP 52381.
- VISCA over IP is one of the EC20's network control interfaces, along with the REST API, NDI, ONVIF, and the browser interface (ec20/ec20-technical-specifications).
- Presets max is 255 (ec20/ec20-technical-specifications). `ec20-steer` accepts 0 to 254, because 0xFF ends a VISCA message and can't be a preset number in one byte.
- Auto tracking has a Zone mode that calls a preset when the target enters one of up to four zones (ec20/ec20-auto-tracking-in-the-web-interface). That's video-based, and this repo tests the audio-based route.
- Pearl Mini takes SRT, RTSP and NDI|HX network video inputs (pearl-family/network-ip-video-inputs-and-ndi-support).

## Packet format used

By default each datagram is the VISCA message alone, sent to UDP 1259. With `--header` it is an 8-byte header and the message, sent to UDP 52381. The header is the payload type (`0x0100` command, `0x0110` inquiry, `0x0200` control), the payload length, and a sequence number, all big-endian. Preset recall for camera address 1 is `81 01 04 3F 02 pp FF`, and preset save is `81 01 04 3F 01 pp FF`. The Epiphan pages confirm port 52381 and that VISCA over IP is supported. On December 27, 2026, one bench EC20 (firmware 3.6.44) answered the headerless form on UDP 1259 and gave no reply on UDP 52381 ([findings](ec20-visca-findings.md)).

A headerless message carries no sequence number. The client drops replies that were already waiting when it sends, and any completion that comes before the ACK. An ACK or an error that arrives after its command timed out can still be taken for the reply to the next one.

## Bench tests

These are in `docs/test-plan.md`:

- T1: The EC20 replies to the version inquiry and moves on a preset recall from the laptop.
- T2: Zone routing, including two talkers going back and forth faster and slower than the debounce.
- T3: Pearl Mini records the result and Epiphan Edge shares it.
- T4: A real ATND1061DAN in place of the laptop.
- T5: Dante audio from the array into the EC20, then to Pearl Nano over RTSP or SRT.
- T6: What the EC20 does with each VISCA message, with and without the header, across the preset range, and while tracking is on.
- T7: Zone tracking alone, and Zone tracking together with voice steering.

## Unknown

- Why the bench EC20 gave no reply on UDP 52381, and whether headerless VISCA on UDP 1259 and TCP 5678 is the intended third-party interface.
- Whether a VISCA preset recall wins over auto tracking when tracking is on.
- Whether dropping a zone change during the debounce, instead of deferring it, is good enough in a real room.
- Whether Dante audio is embedded in the EC20's HDMI and SDI outputs, or only in its network streams. The EC20 takes Dante audio in and has no Dante output (ec20/ec20-feature-list).
- Exactly what the array sends, and how its own hold or dwell setting interacts with the router's debounce.
