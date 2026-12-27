# Troubleshooting

Start with `uv run ec20-steer doctor`. It reads only: it asks the camera for its version, reads the camera's
tracking settings if a REST login is set, and opens and closes a TCP connection to the array with nothing sent. Each
line says what was checked and what came back.

| What you see | What to check |
|---|---|
| `no camera address` | Set `EC20_STEER_IP` in `.env`, or pass `--ip`. The address has no default on purpose |
| `the camera address is a public address` | The bench camera should be on a private network. Pass `--allow-public` only if it really is not |
| `camera answers VISCA over IP: no reply (timeout)` | The camera's address, that the laptop is on the camera's network, and that nothing blocks UDP 52381. The EC20's VISCA port can't be changed (kb: ec20/ec20-network-settings). Try `ec20-steer --raw version` to see whether the camera answers without the VISCA over IP header (T6 step 2) |
| `sign-in refused` | `EC20_STEER_USER` and `EC20_STEER_PASSWORD` in `.env` are the camera's administrator login. The REST API signs in with HTTP Digest (Epiphan's EC20 REST API spec) |
| `no REST login` | Both variables are needed. An empty value counts as not set |
| `array on TCP 2202` fails | The array's Control IP address, which network the laptop is on, and whether a firewall or a separate VLAN blocks TCP 2202 (Shure MXA). Don't move the laptop to another network on your own: ask the site's AV team for a port |
| `another ec20-steer is already reading it` | Only one reader per laptop. Stop the other `run`, `watch`, `capture` or `calibrate`. To record while steering, add `--capture FILE` to `run` or `watch` |
| The array reports nothing | Talker position reporting on the array, the talker being inside a coverage area, and whether another controller already sets the report rate. A capture file shows whether anything arrived |
| Positions move the wrong way when someone steps | Fix `rotation_deg`, `flip_x` or `flip_y` in `source.frame`, then `watch` again. A capture can be replayed after the fix |
| The camera never changes shot | Run with `--dry-run` first to see the decisions. Then check that the preset exists on the camera, that dwell and hysteresis aren't too long, and whether the camera's own tracking is on. What a recall does while tracking is on is still a bench question (T6 steps 14 to 16, T7) |
| The camera changes shot too often | Raise `engine.dwell_ms`, `engine.min_interval_ms` or `engine.cooldown_ms`. Give the front regions a `priority` |
| `!` lines from `listen` | A packet with no VISCA over IP header, an unrecognized message, or a sequence jump. Copy the line into your notes. Whether the camera accepts it is checked on the camera |
| The array's report rate is still changed after a crash | The program couldn't write the old rate back. Set it by hand to the value you wrote down: `< SET TALKER_POSITION_RATE rate >`, 0 is off |
| `the camera's HTTPS certificate isn't trusted by this machine` | `EC20_STEER_REST_HTTPS` is on and the camera's certificate didn't pass the check. On a bench network you control, set `EC20_STEER_REST_VERIFY_TLS=false`. With the check off, someone on the path can answer as the camera, so read the trust model in [SECURITY.md](../SECURITY.md) first |

When you report a problem, include the firmware versions of the camera and the array, the command, and the output.
Leave out addresses, room names and people's names. See [SECURITY.md](../SECURITY.md).
