# Site run sheet

The order of work for a first visit to a room with a Shure MXA925 and an EC20. It assumes the bench questions in
T6 and T7 of [the test plan](test-plan.md) have answers. T9 in the test plan has the lecture scripts to act out once
the bridge is running in the room, and what to record for each. Nothing on this page has been done in a real room yet.

Keep the site's name, its room names, its addresses, and the names of its people out of this repository. Notes
from the visit go in a file that isn't tracked.

## Before the visit

Know these from the bench, because they change the plan for the room:

- A preset recall doesn't hold while Presenter tracking is on: the bench EC20 refused it (T6 step 14). The bridge can
  switch tracking around a recall (`camera.switch_tracking`), but that is tested against a fake camera only. Until T8
  steps 16 and 17 pass on the bench, tracking is off in the room for voice steering, or the room uses Zone tracking
  alone. A recall in Zone mode hasn't been tried (T7 steps 5 to 7).
- VISCA and the web interface use the same preset numbers, seen on presets 1 to 8 (T6 step 13). Don't go by the preset
  previews: on the bench some were missing and one was old. Recall each preset and look.
- That the bridge ran from end to end against a real array at least once, or that this visit is the first time.

Ask the site's AV team for these in advance:

- The Control IP address of the array, or of the reporter array if Designer's Optimize tracking is on
- The array's firmware version
- The ceiling height set in Designer
- Whether the array is square or round, and which way its LED bar points
- A floor plan with the array, the camera, the lectern, the board, and the seats
- The EC20's address and firmware version, and whether auto tracking is in use today
- A network port on the same network as the array and the camera
- Whether anything else connects to the array's command port, such as a control system

Send these questions at least three weeks before the visit, so a blocked port or a separate network doesn't
surface in the room. Ask in particular whether the laptop can reach the array's command port from the network
port it will use, and whether the array's talker position rate is already set by another system.

Bring a laptop with this repository set up, and a copy of the bench results. Also bring:

- A USB-C to Ethernet adapter, a small switch, and two patch leads, in case the laptop can't join the array's
  network directly
- The EC20's remote
- A written list of the site camera's saved presets and its tracking settings, made before anything is changed
- A printed copy of this page

## In the room

1. Name the site camera out loud before anything is sent to it. Write down what is there before changing
   anything: the camera's saved presets and its tracking settings. The talker position rate is one setting for
   the whole array. Whether it survives a power cycle isn't documented, so check it at the bench.
   If the array is already reporting talker positions, `ec20-steer` leaves its rate alone. If not, it turns
   reporting on and off again when it stops. It prints which of the two it did. Write that line down. If the
   connection drops, or the bridge stops without a clean exit, the old rate is not written back until a later
   clean stop. Set it back by hand, to the value you wrote down.
2. Put the two addresses in `.env`. Run `uv run ec20-steer doctor`, then check the camera with `uv run ec20-steer version`. The troubleshooting page is [troubleshooting.md](troubleshooting.md).
3. Save the camera presets: one per spot, and one wide shot. `save` overwrites a preset with no undo, so use only
   preset numbers the site agrees to give up, and only after the existing presets are written down.
4. Copy `config.example.yaml` to `config.yaml`. Set `source.type: shure` and a first guess at `source.frame` from
   the floor plan.
5. Record the whole session. Add `--capture captures/visit.capture.jsonl` to every `watch` and `run` command
   below, so the one connection that reads the array also records it. A second reader from the same laptop is
   refused. Don't start one from another machine either: whether the array accepts a second connection is
   unverified. Use a new capture file for each run, or pass `--append`.
6. Run `uv run ec20-steer watch --config config.yaml --capture captures/visit.capture.jsonl`. Have one person
   stand at the lectern and talk. If the position moves the wrong way when they step left or forward, fix
   `rotation_deg`, `flip_x`, or `flip_y` in the frame and try again.
7. Calibrate each spot with `uv run ec20-steer calibrate`, one person talking at a time. The walkthrough is in
   [calibration.md](calibration.md).
8. For a lecture room, give the lectern and board regions `priority: 1` and the seat regions a longer
   `dwell_ms`.
9. Watch again while the room does what it really does: the presenter walks from the lectern to the board, a
   student asks a question, two people talk at once, and everyone goes quiet. Change thresholds until the
   decisions look right.
10. Run `uv run ec20-steer --dry-run run --config config.yaml` once, then without `--dry-run`. Watch the camera.

## If voice steering doesn't work in the room

- The array reports nothing: check its coverage, that talker position reporting isn't blocked by another
  controller, and the address. The capture file shows whether anything arrived.
- The laptop can't reach the array: don't move the laptop to another network on your own. Ask the site's AV team
  for a port on the array's network, or use the switch you brought. If neither works, stop voice steering and go
  to the fallback below.
- The camera ignores recalls: check tracking, then the preset numbers.
- The fallback is the EC20's own Zone tracking, set up as in T7: zones on the lectern and the board, and none
  over the seats. It needs nothing from this repository.

## Before leaving

- Stop the bridge cleanly with ctrl-c, and check its last line says the array's rate was left alone or written
  back.
- Put the camera's tracking settings back, unless the site wants the new setup left in place.
- Copy `config.yaml` and the capture file off the laptop's working folder. Both stay out of git.
- Write down what worked, what didn't, the two firmware versions, and every question that came up.

## After the visit

- Replay the capture with `source.type: replay` to tune thresholds without the room.
- Move what the visit proved about the array from "Unverified" to a dated finding in
  [the Shure protocol note](protocol-notes/shure.md), with no site name.
- A short stretch of the capture can become a test fixture, after someone checks by hand that it holds nothing
  but positions.
