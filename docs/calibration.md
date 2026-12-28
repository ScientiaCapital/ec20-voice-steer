# Calibration

`ec20-steer calibrate` makes a region from where someone actually stands. One person stands in a spot and talks,
the command records position samples from the array, and it writes a region around them to the config file. It
reads the array only. It never contacts a camera.

Nothing here has run against a real array yet. The steps below work against the mock array.

## Before you start

- Save the camera presets first, one for each spot and one wide shot. `calibrate` maps a region to a preset
  number. It doesn't move the camera or save presets.
- Set the array's address in `.env` as `EC20_STEER_SOURCE_HOST`.
- Copy `config.example.yaml` to `config.yaml`, set `source.type`, and set `source.frame` to where the array is in
  the room.
- Keep the room quiet apart from the one person talking. Every talker the array reports counts as a sample.

## Make a region

1. Try it without changing anything. `--dry-run` prints the region and leaves the file alone.

   ```bash
   uv run ec20-steer --dry-run calibrate --config config.yaml --region lectern --preset 1
   ```

2. Stand in the spot, talk at a normal level, and run it for real.

   ```bash
   uv run ec20-steer calibrate --config config.yaml --region lectern --preset 1
   ```

   The command prints the number of samples, their center, and their spread, then the region it wrote.

3. Repeat for each spot. Running it again with the same `--region` name replaces that region.

4. Check the result with the live view. Walk between the spots while talking. Each position is printed with the
   region it falls in, and each decision the bridge would make is marked with `>>>`. It contacts no camera.

   ```bash
   uv run ec20-steer watch --config config.yaml
   ```

   A talker who shows as "outside every region" while standing in a spot means the region is too small or in
   the wrong place. A decision that comes too early or too late is a threshold to change in the config file.

## What it writes

- For an array that reports positions, a box centered on the samples. Each side is two standard deviations from
  the center, and at least 0.5 m.
- For an array that reports only angles, a sector centered on the samples. Each side is two standard deviations
  from the center, and at least 10 degrees.
- The previous file is saved beside it as `config.yaml.bak`. Comments in the config file are not kept, so keep
  notes somewhere else.

## Options

| Option | What it does |
|---|---|
| `--region NAME` | The region to add or replace |
| `--preset N` | The EC20 preset for that region, 0 to 254 |
| `--samples N` | How many samples to record. The default is 25 |
| `--wait SECONDS` | Give up, and write nothing, after this long. The default is 30 |
| `--source TYPE` | Read this source type and ignore `source.type` in the config file |

## If it gives up

`fewer than 25 samples in 30 s: nothing was written` means the array reported too few positions in time. Check that the array is reachable,
that it is set up to report talker positions, and that the person is inside its coverage. A large spread means the
person moved, or the array heard a second talker. Run it again.
