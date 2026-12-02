# EC20 VISCA findings

What the bench found about the EC20 and VISCA. Each finding has a date, the camera's firmware version, and the
evidence: the command that was run and the reply, copied from the run. The questions are the rows of T6 in
[the test plan](test-plan.md).

No finding is recorded yet. Nothing in this repository has run against a real EC20.

## Rules for this page

- A finding is something a run showed. A guess, or a report from somewhere else, goes under "Reported elsewhere"
  until a run confirms it.
- No camera address, room, or person. Write `<bench EC20>` for the camera.
- No timing figures here. A measured time is a bench note, and it stays in the Notes cell of the test plan row
  it came from.
- A finding is true for the firmware it was seen on. A new firmware version means running the row again.

## What the documentation says

- Sony VISCA uses port 52381, and the port can't be changed (kb: ec20/ec20-network-settings).
- VISCA over IP is one of the EC20's network control interfaces (kb: ec20/ec20-technical-specifications).
- The Port tab also lists a TCP port, default 5678, and a UDP port, default 1259. The page doesn't say what
  either is for (kb: ec20/ec20-network-settings).
- The pages don't list the VISCA messages the EC20 accepts.

## Findings

| Date | Firmware | T6 step | What was run | What happened | Status |
|---|---|---|---|---|---|
| | | | | | |

Status is one of: proven, not supported, or unclear (say what would settle it).

## Reported elsewhere, not confirmed

- A third-party repository reports raw VISCA on TCP port 5678. T6 step 19 tests it.
- The standard Sony preset recall, `81 01 04 3F 02 pp FF`, is what `ec20-steer` sends. No Epiphan page documents
  it for the EC20. T6 step 5 tests it.

## Still open

Everything in T6. The first rows to run are steps 1, 2, and 5: a reply with the header, a reply without it, and a
recall that moves the camera.
