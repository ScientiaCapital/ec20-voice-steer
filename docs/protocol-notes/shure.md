# Shure MXA talker positions

What `sources/shure.py` relies on, where each fact comes from, and what nobody has checked yet.

Source for everything under "Documented": Shure's MXA920 Command Strings, version 0.5 (2023-C), sections "Using a
third-party control system" and "Talker position". Checked again on 2026-12-19 against Shure's published MXA925
command strings page (shure.com/en-US/docs/commandstrings/mxa925, listed by Shure as updated 2026-10-06) and its
MXA920 page. The MXA925 page has the same Talker Position section, with the same commands, value ranges and
example line. The MXA925 page shows no version number, so it can't be compared with the MXA920 document's version
0.5. Nothing here has run against an array.

## Documented (MXA920 command strings, version 0.5)

- The array takes command strings over TCP on port 2202, at its Control IP address.
- Telnet clients must set Telnet negotiation to disabled or passive. The adapter opens a plain TCP connection and
  doesn't negotiate.
- The first command from some clients may return an error, and sending it again works. The adapter sends the
  rate command a second time after one `< REP ERR >` and stops after a second one.
- `< GET TALKER_POSITION_RATE >` asks for the current rate, and `< SET TALKER_POSITION_RATE rate >` changes it. The rate is 0 (off, the default) or 100 to 99999 ms. The
  reply is `< REP TALKER_POSITION_RATE nnnnn >`, always five digits. For an invalid rate the array reports its
  current setting. The setting persists across power cycles.
- `< SAMPLE TALKER_POSITIONS ... >` carries one or more sets of six values: lobe (1 to 8), coverage area (1 to 8
  with automatic coverage on, 0 with it off), X, Y, Z, and a reserved value set to 0. Several talkers in one
  reporting period arrive in one frame.
- X, Y, and Z are centimeters from the center of the array. X and Y run from -1524 to 1524. Z is the distance down
  from the array, 0 to 914.
- On a square array X is parallel to the LED bar and Y is perpendicular to it. On a round array X is 45 degrees to
  the LED bar.
- With no active talker in a reporting period there is no report. Talkers outside coverage areas or lobes are not
  reported.
- Shure's printed example, used as the parser's test fixture:
  `< SAMPLE TALKER_POSITIONS 1 2 -1524 321 914 0 2 3 123 -321 914 0 >`
- Shure's tips for camera systems: talkers up to 16 ft (4.9 m) from the array, about 10 ft (3 m) for framing one
  talker, and no more than 90 degrees off-axis.

## Documented on the MXA925 page (checked 2026-12-19)

- Round arrays report positions slightly less accurately than square ones, and may report less often when the
  talker is far away. Shure's advice: keep talkers within 16 ft (4.9 m) and make sure the ceiling height matches
  what is entered in Designer.
- Shure describes a `TALKER_POSITION_SENSITIVITY` command as raising the number of reports. Shure says it may have
  other unintended effects and to test thoroughly. What it does on a real array is a bench question. It is listed
  on the MXA925 page. It was not in version 0.5 of the MXA920 command strings. The adapter doesn't send it.
  Whether the MXA925 firmware on a given site has it is a check for that site.
- The talker position commands work with automatic coverage on or off.

## Reported, not re-read here

This came from earlier research into Shure's MXA920 user guide. It is not on the command strings pages, and it
was not checked for this note.

- Designer's "Optimize tracking" groups up to four arrays of the same model, and only the reporter array sends
  talker positions for the group. The adapter would connect to the reporter only.

## Unverified

- Whether a given MXA925 firmware reports exactly what the published page describes. The page is a document, not a
  run.
- The axis orientation on a real array. The `frame` in the config file (rotation and flips) absorbs a difference
  without a code change.
- Whether an array accepts more than one connection at a time.
- How a reporter array orders positions from the other arrays in its group.

## What the adapter changes on the array

As little as it can. The talker position rate is one setting for the whole array, it persists across power
cycles, and a site's control system may already depend on it.

- It first asks for the current rate with `< GET TALKER_POSITION_RATE >`.
- If the array is already reporting, the adapter keeps that rate and changes nothing. Set `source.force_rate: true`
  in the config file to use `source.rate_ms` anyway.
- If reporting is off, it sets `source.rate_ms`, and writes the old setting back when the connection ends. Set
  `source.restore_rate: false` to leave the new rate in place.
- When it stops it prints one line: the rate it found, the rate it used, and whether it wrote the old one back.
- It sends no other command.

If the connection drops without warning, such as a pulled cable, there is nothing to write the old rate back
over. The adapter remembers that it still owes the array its old rate and writes it back the next time a
connection ends cleanly.

## One reader at a time

Only one `ec20-steer` on a machine reads a given array. A second `run`, `watch`, `capture`, or `calibrate` stops
with a message that says another one is already reading it. To record while steering, give `run` or `watch` the
`--capture` option. The check can't see a reader on another machine, and whether the array accepts a second
connection at all is still unverified.

## What a Shure MXA925 site needs to provide

- The Control IP address of the array, or of the reporter array if Optimize tracking is used. It goes in `.env` as
  `EC20_STEER_SOURCE_HOST`, never in a tracked file.
- The array's firmware version.
- Whether Optimize tracking is used, and which array is the reporter.
- The ceiling height set in Designer.
- Whether the array is square or round, and which way its LED bar points in the room.
- A floor plan with the array's position, and the spots that should each get a camera preset.
- Which EC20 presets to store for those spots, and which preset is the wide shot.
