## What and why

<!-- One concern per PR. Link the issue if there is one. Say which gate in docs/review-brief.md this serves, if any. -->

## Evidence

<!-- Required. The commands you ran and what they printed, copied from the run. Not what you expect them to print. -->

```
uv run pytest -q
bash tests/hook-test.sh
uv run ruff check . && uv run ruff format --check .
uv run mypy
```

## Review

<!-- Who should look, and at what. Main needs a second reviewer who is a person. Never merge your own PR. -->

- [ ] A second person has reviewed this, and it isn't merged by its author without that review
- [ ] If this changes what an outside site sees or is told (README, site tester guide, site run sheet), the Epiphan reviewers have seen it

## Checklist

- [ ] PR title follows Conventional Commits (`fix(scope): ...`); it becomes the squash commit
- [ ] No real customer, consultant, school, room or person names, camera addresses, device IDs, serials, stream keys or recordings in code, fixtures or this PR
- [ ] No internal messages, customer data, CRM figures or document contents in code, docs or commits
- [ ] EC20 behavior is cited from kb.epiphan.com, or marked as a bench test in docs/test-plan.md
- [ ] Nothing states or depends on unannounced hardware or firmware
- [ ] Bench runs used the bench EC20 the maintainer named, and results carry the date and the firmware version
- [ ] No claim about timing or alignment across cameras or devices, in code, comments, docs or chat
- [ ] Edge write guard and redaction unchanged, or changed in the Epiphan Edge Claude Kit first
- [ ] Prose passed the Epiphan Brand check
- [ ] Docs updated if behavior or setup changed
