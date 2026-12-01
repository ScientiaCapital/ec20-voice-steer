# Yamaha RM-CG beam direction

What `sources/yamaha.py` relies on, where each fact comes from, and what is still missing. The adapter connects
and keeps the beam direction meter running. It doesn't parse the data lines yet, so it produces no position
events.

Source for everything under "Reported": earlier research into Yamaha's RM Series Remote Control Protocol
Specifications, version 3.0.0, and Yamaha's RM-CG firmware release notes. Those documents were not re-read for
this note, and nothing here has run against an RM-CG.

## Reported from Yamaha's documentation

- Commands are ASCII over TCP on port 49280. Every command ends with a line feed (0x0A), and a line feed on its
  own is a heartbeat.
- Up to eight controllers can connect at once.
- `scpmode keepalive <ms>` sets a keepalive timeout of 1000 ms or more. The adapter doesn't send it.
- `mtrstart RM:BeamDirection <interval>` starts the beam direction meter. The interval is 1 to 10000 ms, and the
  default is 40. The array answers `OK mtrstart RM:BeamDirection`.
- The meter stops after 10 seconds unless it is requested again. `mtrstop RM:BeamDirection` stops it.
- Data arrives as `NOTIFY mtr RM:BeamDirection raw ...` and carries Phi, Theta, and an HVAD flag.
- Phi runs from 0x00 (-180 degrees) to 0xB4 (180 degrees) in 2 degree steps, so the angle is (Phi - 90) × 2.
- Theta runs from 0x00 (0 degrees) to 0xB4 (90 degrees) in 0.5 degree steps, so the angle is Theta / 2.
- Values from 0xB5 to 0xFF are reserved.
- The beam direction command was added in RM-CG firmware 1.1.0. Version 3.0.0 of the spec covers firmware 3.0.0
  and later.

## What the adapter does with it

- It sends `mtrstart` with the `rate_ms` from the config file, and again every 8 seconds.
- It prints every NOTIFY line it receives, so real lines can be saved into a test fixture.
- It prints any other line as not understood and doesn't act on it.
- It has the two angle formulas, tested against the end points above.

## Missing, so there are no position events

- An example NOTIFY line. The spec describes the values and not the layout of the line.
- How many beams one NOTIFY line carries. Yamaha describes the RM-CG as forming up to four beams.
- What the HVAD flag means, and whether a beam with the flag cleared should be ignored.

To finish the adapter, run `uv run ec20-steer --dry-run run --config config.yaml` with `source.type: yamaha`
against an RM-CG, talk from two or three spots, and save the printed lines. The parser is written from those
lines, with the lines as its fixture.

## Unverified

- Whether the meter delivers data without an RM-CR processor in the system.
- Which way Phi 0 points on a mounted array, and whether Theta is measured from straight down.
- Whether the array sends anything in a quiet room.

## What a Yamaha RM-CG site needs to provide

- The array's IP address. It goes in `.env`, never in a tracked file.
- The firmware version. Use 2.0.0 or later, and 3.x where possible.
- How the array is mounted and which way it faces.
- A floor plan with the spots that should each get a camera preset, and which preset is the wide shot.
