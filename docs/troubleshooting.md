# Troubleshooting

Start with `uv run ec20-steer doctor`. It reads only: it asks the camera for its version, reads the camera's
tracking settings if a REST login is set, and opens and closes a TCP connection to the array with nothing sent. Each
line says what was checked and what came back.

| What you see | What to check |
|---|---|
| `no camera address: pass --ip or set EC20_STEER_IP in .env` | Set `EC20_STEER_IP` in `.env`, or pass `--ip`. The address has no default on purpose |
| `the camera address (--ip or EC20_STEER_IP) is a public address` | The bench camera should be on a private network. Pass `--allow-public` only if it really is not |
| `FAIL  camera answers headerless VISCA on UDP 1259: no reply (timeout)` | The camera's address, that the laptop is on the camera's network, that nothing blocks UDP 1259, and that the UDP port on the camera's Port tab is 1259, its default (kb: ec20/ec20-network-settings). Then try `ec20-steer --header version`, which uses the documented Sony VISCA port, 52381 |
| `is EC20_STEER_PORT in .env left from an older version?` | Delete the `EC20_STEER_PORT=52381` line from `.env`. Older copies of `.env.example` set it, and it overrides the default |
| `the camera refused the recall`, or `reply=refused` from `run` or `route` | Turn the camera's auto tracking off and try again, or add `--switch-tracking` (`camera.switch_tracking: true` for `run`), which does that around each recall. On the bench EC20 every recall sent while Presenter tracking was on got the error `906041ff`, and recalls worked again once tracking was off (T6 steps 14 and 16) |
| `TRACKING IS STILL OFF` | The program turned tracking off for a recall and couldn't turn it on again. It tries again on the next recall and when it exits. To do it yourself, run `ec20-steer tracking on` or use the Track switch in the web interface |
| `no completion within 10 s` after an ACK | Check that the preset is saved on the camera. On the bench, a recall of a preset that wasn't saved got an ACK, no completion, and no movement (T6 step 6). For a long move, raise `EC20_STEER_COMPLETION_S` |
| `sign-in refused` | `EC20_STEER_USER` and `EC20_STEER_PASSWORD` in `.env` are the camera's administrator login. The REST API signs in with HTTP Digest (Epiphan's EC20 REST API spec) |
| `no REST login: set EC20_STEER_USER and EC20_STEER_PASSWORD in .env` | Both variables are needed. An empty value counts as not set |
| `FAIL  array on TCP 2202` | The array's Control IP address, which network the laptop is on, and whether a firewall or a separate VLAN blocks TCP 2202 (Shure MXA). Don't move the laptop to another network on your own: ask the site's AV team for a port |
| `another ec20-steer (process N) is already reading this array` | Only one reader per laptop. Stop the other `run`, `watch`, `capture` or `calibrate`. To record while steering, add `--capture FILE` to `run` or `watch` |
| The array reports nothing | Talker position reporting on the array, the talker being inside a coverage area, and whether another controller already sets the report rate. A capture file shows whether anything arrived |
| Positions move the wrong way when someone steps | Fix `rotation_deg`, `flip_x` or `flip_y` in `source.frame`, then `watch` again. A capture can be replayed after the fix |
| The camera never changes shot | Run with `--dry-run` first to see the decisions. Then check that the preset exists on the camera, that dwell and hysteresis aren't too long, and whether the camera's own tracking is on. The bench EC20 refused recalls while Presenter tracking was on (T6 step 14) |
| The camera changes shot too often | Raise `engine.dwell_ms`, `engine.min_interval_ms` or `engine.cooldown_ms`. Give the front regions a `priority` |
| `!` lines from `listen` | A packet with no VISCA over IP header, an unrecognized message, or a sequence jump. Copy the line into your notes. `listen` plays port 52381, so it flags every packet with no header, including what `ec20-steer` sends by default. Whether the camera accepts it is checked on the camera |
| The array's report rate is still changed after a crash | The program couldn't write the old rate back. Set it by hand to the value you wrote down: `< SET TALKER_POSITION_RATE rate >`, 0 is off |
| `the camera's HTTPS certificate isn't trusted by this machine` | `EC20_STEER_REST_HTTPS` is on and the camera's certificate didn't pass the check. On a bench network you control, set `EC20_STEER_REST_VERIFY_TLS=false`. With the check off, someone on the path can answer as the camera, so read the trust model in [SECURITY.md](../SECURITY.md) first |

When you report a problem, include the firmware versions of the camera and the array, the command, and the output.
Leave out addresses, room names and people's names. See [SECURITY.md](../SECURITY.md).
