# Contributing

ec20-voice-steer is a small Epiphan proof of concept. Contributions that keep it honest (documented facts only),
safe (only a bench camera moves) and small are the most welcome.

## What helps most

1. Bench results for the rows in `docs/test-plan.md`, with the firmware version and what you saw.
2. Facts about the EC20's VISCA over IP behavior, quoted from kb.epiphan.com with the page id.
3. What a real ceiling array sends, quoted from its maker's published docs.
4. Anything else: open an issue first for anything large.

## Set up

```bash
uv sync --group dev
uv run pytest -q
bash tests/hook-test.sh
uv run ruff check . && uv run ruff format --check .
uv run mypy
uvx pre-commit install      # runs gitleaks, ruff, shellcheck, actionlint and zizmor on every commit
```

All of the code can be worked on without a camera. Tests use a fake datagram transport and make no network calls.
For bench work, copy `.env.example` to `.env` and set the bench EC20's address there.

## Rules

1. Documented facts only. Epiphan behavior comes from kb.epiphan.com, cited beside the code. If the docs don't
   cover it, it's a bench test or an open question.
2. Only a bench camera moves, and only one the maintainer named in that session. Never point `ec20-steer` at a
   camera in a room someone is using. Changing anything
   through Epiphan Edge needs approval that names the device and the effect. Don't weaken the Edge write guard, the
   redaction hook or the permissions in `.claude/settings.json`. They come from the Epiphan Edge Claude Kit, so
   change them there first.
3. No real data. No customer, consultant, school, room or person names, camera addresses, serials, device IDs, recordings,
   internal messages, customer data or CRM figures in code, fixtures, issues, PRs or commit messages. Use
   placeholders such as `192.0.2.10` and "Room 204".
4. Settings in `.env` only, read through one `Settings` class. gitleaks runs in pre-commit and CI.
5. Code style: Python 3.12+, async for all I/O, type hints on every function, `ruff` clean, no OpenAI.
6. Prose: sentence-case headings, no em dashes, no bold for emphasis. Run the Epiphan Brand check on READMEs and docs.
7. Nothing unannounced. Nothing in code or docs states or depends on hardware specs or firmware that Epiphan hasn't
   published.
8. No timing claims across devices. Recall latency, lip sync and alignment between the camera, the array and an
   encoder are bench notes in the test plan, never claims in code or docs.

## Commits and pull requests

- Use [Conventional Commits](https://www.conventionalcommits.org/) with a scope: `feat(visca): ...`,
  `docs(test-plan): ...`, `ci: ...`, `test(router): ...`.
- One concern per PR, from a branch. Never push to main.
- Fill in the Evidence section of the PR template with the commands you ran and what they printed. CI must be
  green: lint, tests on Linux and macOS, the hook tests, and the secrets scan.
- Main needs a second reviewer who is a person. Don't merge your own PR without that review. Main is
  protected: it takes changes only through a pull request with the Linux checks green, and no force-push. GitHub doesn't
  require the approval yet, so the people who work here keep that rule.

## How a change gets reviewed

1. Before the PR: run the tests, the hook tests and the lint commands under "Set up", and check the diff against the
   rules above. In a Claude Code session, the `repo-rules-reviewer` role does that check, and `fact-checker` checks
   any new product sentence against kb.epiphan.com.
2. The PR: a second person reads the diff and the evidence. Nobody merges their own PR without that review.
3. Anything an outside site sees: nothing is shared with a site before the Epiphan reviewers sign off at gate 0. The
   gates are in the [review brief](docs/review-brief.md), and the list the reviewers tick is the
   [gate 0 checklist](docs/gate-0-checklist.md). A change to the README, the site tester guide or the site run sheet
   after that sign-off goes back to them.
4. Bench results: they go in `docs/test-plan.md` with the date and the firmware version, and the reviewers get a
   short note after each test group.

## Using an AI assistant

Fine and welcome. Point it at [AGENTS.md](AGENTS.md). You are responsible for every line you submit.

## Security issues

See [SECURITY.md](SECURITY.md). Contributions are made as Epiphan work, belong to Epiphan Systems Inc., and are
licensed under the Apache License 2.0 (see [LICENSE](LICENSE)).
