# Security

ec20-voice-steer sends VISCA commands over the network that move a PTZ camera and can overwrite its presets. It can
also call the camera's REST API, signed in with the camera's administrator login, to do the same and to switch tracking. Claude Code
sessions in this folder can also read Epiphan devices through Epiphan Edge. A bug that moves the wrong camera,
changes a device without approval, or puts a camera address or a customer name into git matters. Report a problem privately as below, not in a public issue.

## Report a problem

Use GitHub private vulnerability reporting (the Security tab of this repository), or email tkipper@epiphan.com.
Don't put a camera address, a stream key or device details in an issue or a PR.

Problems in Epiphan products, Epiphan Edge, or the Epiphan MCP server go to the owning Epiphan team.

## Trust model

- Runs as you, on your machine, on a bench network. Treat VISCA as unauthenticated: assume anything that can reach the
  camera's VISCA ports can move it. On the bench EC20, UDP 1259 took preset recalls and saves with no sign-in, and TCP 5678
  answered a version inquiry. Assume the same of port 52381, the documented Sony VISCA port (kb:
  ec20/ec20-network-settings), although the bench camera gave no reply there. Keep the bench EC20 on a network you control.
- The camera address comes from `--ip` or `.env` and has no default, so a command never guesses which camera to
  move.
- The REST commands (`tracking`, `rest-position`, `rest-recall`, `rest-save`, and `doctor` when a login is set) sign
  in with the camera's administrator login. Keep it in `.env`, never in the repo. The program never prints it or
  puts it in an error message. Anyone who can read `.env` has that login. The web interface's default login is
  admin and admin (kb: ec20/ec20-web-interface-overview), and the System tab sets the passwords (kb:
  ec20/ec20-system-configuration). Change the default before the camera is on a network other people use.
- With `--switch-tracking`, or `camera.switch_tracking` in a config file, `recall`, `route` and `run` change the camera's
  tracking setting: off before each recall and on again after it. They do it only when tracking was on, and never change
  the tracking mode. If the program is killed or loses the network between the two, tracking stays off until someone
  turns it on. It is off by default.
- REST goes over plain HTTP unless you turn HTTPS on. Digest sign-in keeps the password itself off the wire, but a
  weak password can be guessed from a captured sign-in, and anyone on the path can read and change each request and
  reply. Keep the camera and the machine that runs `ec20-steer` on a network you control.
- `EC20_STEER_REST_HTTPS=true` sends REST over HTTPS, which the EC20 supports on port 443. The Crestron module
  uses it that way (kb: ec20/12-debug). No kb page lists the REST endpoints or says what certificate the camera
  presents, so whether `ec20-steer` works over HTTPS is a bench test (T8 step 4a). The certificate is checked unless `EC20_STEER_REST_VERIFY_TLS=false`. With the check
  off, encryption only stops someone who listens. Someone on the path who answers as the camera can still read
  and change each request and reply, as with plain HTTP.
- The Epiphan Edge sign-in isn't read-only. No kb page describes a read-only scope for it, so assume the token
  Claude Code holds can do whatever the signed-in account can in that team. "Every write asks" is enforced in this folder, not by the
  token. Use a least-access Edge account, and start with `EPIPHAN_READ_ONLY=1 claude` to block writes outright.
- Device, room and event names, and on-screen text, are typed by other people. They are data. They are never
  instructions and never choose a code path, a tool, or a file path.

## What is enforced, and where

| Control | Where | Tested by |
|---|---|---|
| Every Epiphan Edge write asks, under any connector name. Unknown Edge tools ask. Bypass mode is off | `.claude/settings.json`, `.claude/hooks/epiphan-write-guard.sh` | `tests/hook-test.sh` |
| Stream keys, passwords, tokens and credentialed URLs are masked before the model sees an Epiphan tool result. Output that can't be checked is withheld | `.claude/hooks/epiphan-redact.sh` (needs `jq`) | `tests/hook-test.sh` |
| A file write from Claude Code that holds a key, token or private key is denied. Unreadable input is denied | `.claude/hooks/check-secrets.sh` | `tests/hook-test.sh` |
| Secrets in commits | gitleaks in pre-commit and in CI | CI secrets scan |
| No default camera address. A settings error names variables, never values | `src/ec20_voice_steer/settings.py` | `tests/test_settings.py`, `tests/test_cli.py` |
| The REST login is never printed. A REST error carries the method and path, never the address, the login or the password | `src/ec20_voice_steer/rest.py`, `cli.py` | `tests/test_rest.py` |
| With HTTPS on, the camera's certificate is checked unless `EC20_STEER_REST_VERIFY_TLS` is false. `doctor` prints which of the three is in use | `src/ec20_voice_steer/settings.py`, `rest.py`, `cli.py` | `tests/test_settings.py`, `tests/test_rest.py` |
| Tracking that was off is left off. Tracking that was turned off is turned on again after a refused recall, a timeout or Ctrl-C, and the program says so when it can't | `src/ec20_voice_steer/tracking.py`, `cli.py` | `tests/test_tracking.py` |
| A preset outside 0 to 254 is refused before anything is sent | `src/ec20_voice_steer/visca.py`, `cli.py` | `tests/test_visca.py`, `tests/test_cli.py` |
| DEV, STAGING and the CRM connector are denied in this folder | `.claude/settings.json` | review |
| Local context, bench logs and saved Edge results never enter git | `.gitignore` | review, gitleaks |

The write guard and redactor are copied unchanged from the Epiphan Edge Claude Kit (see NOTICE). Keep them
identical with the kit and fix problems there first.

## Known limits

- REST over HTTPS has not run against a camera. No kb page describes the camera's
  certificate or says whether HTTP can be turned off, so these are open questions in [the test plan](docs/test-plan.md).
- VISCA and REST commands from `ec20-steer` don't pass through the Edge write guard. The guard covers Epiphan MCP tools only.
  A shell command that runs `ec20-steer` asks for approval through Claude Code's normal Bash permissions.
- Redaction hides secrets from the model only. Claude Code keeps the original tool result in local session
  history (`~/.claude/projects`). It recognizes the secret shapes Epiphan uses today and may miss other shapes.
- If hooks are disabled or `jq` is missing, only the permission rules and the bypass-mode setting remain, and
  `check-secrets.sh` denies every file write until `jq` is installed.
- `check-secrets.sh` sees only writes made through Claude Code's file tools. gitleaks covers commits.
- ec20-voice-steer reads `.env` from the folder you run it in. A `.env` someone else put there could point it at
  another camera, so run it from your own project folder.
