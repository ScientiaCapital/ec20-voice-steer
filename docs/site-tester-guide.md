# Site tester guide

For the AV person at a site that has agreed to try ec20-voice-steer in one room. It says what the program does, what
it touches, what we need from you, and how to stop and put everything back.

ec20-voice-steer is a proof of concept, not an Epiphan product, and it isn't supported like one. This is a test. It
comes with no support, and it doesn't mean the camera's firmware will change. It reads talker
positions from a ceiling array and recalls a saved preset on an Epiphan EC20 when the talker moves to a new spot. It
goes to a wide shot when the room is quiet or when talkers trade back and forth. So far it has only read simulated
arrays, and its VISCA camera commands have been tried on one EC20 on our bench. We can't promise it works in your room,
and finding out is the point of the test.

## What it does

- It reads talker positions from a Shure MXA array over the array's command strings, on TCP port 2202 at the
  array's Control IP address.
- It matches each position to a region you define (for example lectern, board, seats), and decides whether the
  shot should change.
- It sends a VISCA preset recall to the EC20 on UDP port 1259. That's the UDP port's default on the camera's Port tab
  (kb: ec20/ec20-network-settings), and the port our bench camera answered on.
- It runs as one program on one laptop. It has no cloud part, and it connects only to the two addresses you give
  it, the array and the camera.

It doesn't read audio, and it doesn't change the array's coverage areas, lobes or any other setting.

## What it changes

On the array, one thing at most: the talker position rate. That rate is one setting for the whole array, and a
control system may already depend on it.

- If the array is already reporting talker positions, the program keeps that rate and changes nothing.
- If reporting is off, the program turns it on, and writes the old setting back when it stops.
- When it stops, it prints one line that says which of the two it did. Please write that line down.
- It sends no other command to the array.

On the camera, preset recalls, and nothing else unless we ask first. Saving a preset overwrites it with no undo, so
we save only to preset numbers you have agreed to give up, after you have written down the ones already there.

## What we need from you

Please send these before the visit, so a blocked port or a separate network doesn't surface in the room.

1. The array model, firmware version, and its Control IP address. If Designer's Optimize tracking groups several
   arrays, the Control IP address of the reporter array.
2. Whether the array is square or round, which way its LED bar points in the room, and the ceiling height entered
   in Designer.
3. A floor plan with the array, the camera, the lectern, the board, and the seats.
4. The camera model, its address, its firmware version, and whether auto tracking is in use today.
5. Which presets the camera already has saved, and how the room recalls them now (a control system, a sensor, or
   straight to the camera).
6. A network port that can reach both the array and the camera. If they are on separate networks, tell us, and ask
   your network team early whether a laptop may reach the array's TCP 2202 and the camera's UDP 1259. Tell us if
   the camera's Port tab shows another UDP port. We may ask for UDP 52381 as well, the port the EC20 docs list for Sony
   VISCA, because our bench camera didn't answer there and yours may differ.
7. Whether anything else talks to the array's command port today, such as Crestron, Extron or Q-SYS, and whether it
   already uses talker position reporting.
8. Where the camera gets lost today. For example, when a student asks a question from a certain spot, or when the
   instructor walks to the board.

## What the laptop needs

- Python 3.12 or newer and `uv`, installed once. After that it needs no internet.
- The repository, set up with `uv sync`.
- A network connection to the array and the camera. It doesn't need to accept any inbound connection.
- Two lines in a file called `.env` (the addresses). Nothing is stored in the repository.

## Order of work

The short version of [the site run sheet](site-run-sheet.md), which has the detail.

1. Write down the camera's saved presets and its tracking settings before anything else.
2. Run the preflight: `uv run ec20-steer doctor`. It reads only, and checks the camera, the REST login if you set one, and that the array's port accepts a connection. If something fails, [the troubleshooting page](troubleshooting.md) says what to check.
3. Watch the array without touching the camera: `uv run ec20-steer watch --config config.yaml`. This prints each
   position and the region it falls in, and contacts no camera. Fix the room's frame (rotation and flips) until
   the positions move the right way when someone steps.
4. Make a region for each spot with `uv run ec20-steer calibrate`, one person talking at a time.
5. Run once with `--dry-run`, which prints each decision and moves nothing.
6. Run for real, and watch the camera.

## How to stop and put it back

- Stop with ctrl-c. The last line says whether the array's rate was left alone or written back.
- If the program stops without a clean exit, such as a pulled cable, it can't write the array's rate back. Set it
  back by hand to the value you wrote down. The Shure command is `< SET TALKER_POSITION_RATE rate >`, and 0 is off.
- Put the camera's tracking settings and presets back to what you wrote down in step 1, unless you want the new
  setup left in place.

## What to send back

Everything stays on the laptop unless you choose to send it.

- `ec20-steer capture` records the positions the array reports to a file. It holds positions and angles, and no
  audio. It can still show where people stood, so please look at a capture before you send it.
- Notes on what worked, what didn't, and both firmware versions.
- Any line the program printed that begins with `!`.

## Known limits

- Nothing has run against a real array or in a real room yet. On our bench, preset save and recall worked on one EC20 on
  firmware 3.6.44, with its auto tracking off. Your camera's firmware may behave differently. The Shure support was written from Shure's published
  command strings and tested against a simulated array.
- We don't yet know what the camera does with a preset recall while its own auto tracking is on. The first rooms
  may need tracking off for voice steering.
- Whether a Shure array accepts a second connection at the same time is unverified, so the program allows one
  reader per laptop, and you should keep other tools off the command port during the test.
- The thresholds in the example config are starting values. None has been tuned in a room.

## Contact

Your Epiphan contact for this test. For a problem with the program itself, see [troubleshooting](troubleshooting.md) for
what to include and what to leave out.
