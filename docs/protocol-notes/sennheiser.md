# Sennheiser TeamConnect Ceiling 2 beam direction

What `sources/sennheiser.py` relies on, where each fact comes from, and what nobody has checked yet.

Source for everything under "Reported": earlier research into Sennheiser's TI 1245 Sound Control Protocol
developer's guide, version 1.8.0. That document was not re-read for this note, and nothing here has run against
an array.

## Reported from Sennheiser's documentation

- Sennheiser Sound Control (SSC) is JSON on port 45, over UDP or TCP.
- The beam direction is at `/m/beam/azimuth` and `/m/beam/elevation`, in degrees.
- Subscribing:
  `{"osc":{"state":{"subscribe":[{"m":{"beam":{"azimuth":null}}},{"m":{"beam":{"elevation":null}}}]}}}`
- Notifications: `{"m":{"beam":{"azimuth":231}}}` and `{"m":{"beam":{"elevation":42}}}`.
- A subscription has a lifetime. The TeamConnect Ceiling 2 document gives a default of 0, meaning until the
  session ends. Other Sennheiser devices default to 10 seconds.
- The array sends error 310 when a subscription is terminated.
- The method list includes `/osc/state/auth/access`.
- `/beam/orientation/offset` exists, so the reported azimuth depends on how the array's orientation is set.

## What the adapter does with it

- It uses UDP, one JSON object per datagram, and sends the subscription above.
- It sends the subscription again every 5 seconds, and at once after any message that carries an error.
- Azimuth and elevation arrive separately. The adapter keeps the latest of each and reports a direction once it
  has both.
- Events carry angles only, so regions for this array are sectors. Make them with `ec20-steer calibrate`, which
  records the angles the array actually reports, orientation offset included.

## What this array can't tell the bridge

- It has one beam, so two people talking look like one beam moving back and forth. The decision engine reads a
  trade between regions inside its crosstalk window as more than one talker.
- It reports no level, so every event counts as speech, and the level and voice gates do nothing.
- Silence is noticed only by the clock: when no notification arrives for `silence_ms`, the engine goes home.
  That works only if the beam stops moving in a quiet room, which is unverified.

## Unverified

- How an SSC error is written, including error 310. The adapter treats any message with an `error` under `osc`
  as a reason to subscribe again and doesn't read the code.
- Whether the array's firmware enforces `/osc/state/auth/access`. The adapter doesn't authenticate.
- Whether notifications stop in a quiet room, and how often they arrive during speech.
- Which way azimuth 0 points and which way it increases. The mock array uses its own convention.
- How SSC messages are framed over TCP. The adapter doesn't use TCP.

## Running the mock

Port 45 is below 1024, so listening on it needs extra rights on most systems. Give the mock and the bridge a
higher port:

```bash
uv run ec20-steer mock --source sennheiser --scenario question --port 4545
EC20_STEER_SOURCE_HOST=127.0.0.1 EC20_STEER_SOURCE_PORT=4545 uv run ec20-steer --dry-run run --config config.yaml
```

The sectors that match the mock are in a comment at the end of `config.example.yaml`.

## What a Sennheiser TeamConnect Ceiling 2 site needs to provide

- The array's IP address. It goes in `.env`, never in a tracked file.
- The firmware version.
- The mounting height, and how the array's orientation is set.
- Any SSC password, if the array asks for one. The adapter can't use it yet.
- A floor plan with the spots that should each get a camera preset, and which preset is the wide shot.
