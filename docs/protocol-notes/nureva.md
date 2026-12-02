# Nureva HDL310 and HDL410 sound location

What `sources/nureva.py` relies on, where each fact comes from, and what is still missing. The adapter can decode
the event stream. It can't sign in yet, so it has never connected to anything.

Source for everything under "Reported": earlier research into Nureva's local API documentation at
developers-local.nureva.com (the "Start device data stream" page) and Nureva's release notes. Those pages were not
re-read for this note, and nothing here has run against a Nureva device.

## Reported from Nureva's documentation

- The local API is REST with Server-Sent Events. The stream is
  `GET https://{ip}/api/v1/data?events=soundLocation`.
- Request headers: `Authorization: Nureva <authParameters>`, `Nureva-Client-Id`, and `Nureva-Client-Version`. The
  minimum role is `general`.
- The older WebSocket API is deprecated.
- Events arrive every 200 ms.
- Event fields: `azimuth`, `powerLevel` (dB), `time`, `coordinates` with `x` and `y` in millimeters, `triggeredZones`,
  `version`, and `flags` (including `voiceDetected` and `speakerActive`).
- The origin of the coordinates is the center back of the primary bar.
- Nureva says to use `coordinates` and not `azimuth`, and to ignore the location when `powerLevel` is 0. Voices
  are typically above 40 dB.
- `flags` are for debugging and may change.
- The device reports one location, the loudest sound.
- Coordinate ranges: HDL310 x from -3750 to 3750 and y from 1 to 7500. HDL410 x from -8382 to 8382 and y from 1 to
  16764.
- The HDL410 has a `soundLocationAlgorithm` setting that needs an accurate room layout. The HDL310 is optimized
  for azimuth.

## What the adapter does with it

- It reads `coordinates` and `powerLevel`, converts millimeters to room meters through the `frame` in the config
  file, and never reads `azimuth`.
- An event with `powerLevel` 0 is marked inactive, so the decision engine ignores it.
- `flags.voiceDetected` fills the event's speech flag when it is a true or false value. The engine uses it only
  if `require_voice` is set, which is off by default because Nureva calls the flags debug only.
- Set `min_level_db` to about 40 in the config file to drop sounds quieter than a voice.

## Missing, so the adapter refuses to start

- The login call: its path, its request body, and what it returns as `authParameters`.
- How long a token lasts and how it is renewed.
- How the device's HTTPS certificate should be checked.

`source.type: nureva` stops with a message that says it is waiting on these. Nothing about the login is guessed.

## Unverified

- Whether the event fields sit at the top of the JSON or inside a wrapper object. The parser accepts both.
- The Server-Sent Events details, such as the event name line. The parser reads `data:` lines only.
- What the device sends in a quiet room. The mock sends an event with `powerLevel` 0, which is an assumption.
- What the device does with two talkers. The mock alternates between them, which is an assumption.

## What a Nureva site needs to provide

- The device's IP address. It goes in `.env`, never in a tracked file.
- A sign-in with the `general` role. It goes in `.env` too.
- The HDL model, HDL310 or HDL410.
- A room layout that has been checked in the Nureva app.
- Where the primary bar is in the room and which way it faces, for the `frame`.
- A floor plan with the spots that should each get a camera preset, and which preset is the wide shot.
