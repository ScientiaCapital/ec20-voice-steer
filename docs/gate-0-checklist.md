# Gate 0 checklist

For the Epiphan reviewers. Gate 0 is the sign-off before anything in this repository goes to an outside site. The [review brief](review-brief.md) says what the repository is and what the gates are. This page is the list to tick. Copy it into the pull request or the message where you sign off, and write a note beside anything you didn't accept.

Each reviewer fills in their own copy. Don't write a site, a customer or a person's name in it.

## Clean scan

- [ ] The secrets scan is green on main (the `Secrets scan` job in CI, which runs gitleaks over every commit)
- [ ] No camera or array address in any tracked file. Run this and read every line it prints:

  ```bash
  git grep -nIE '([0-9]{1,3}\.){3}[0-9]{1,3}' -- . ':!uv.lock' ':!*.svg' \
    | grep -vE '192\.0\.2\.|127\.0\.0\.1|0\.0\.0\.0|255\.255\.255\.255'
  ```

  The filter drops the documentation range `192.0.2.0/24`, loopback, and the unspecified and broadcast addresses. What is left should be placeholders only. On December 27, 2026 it printed nine lines: a version number in `.pre-commit-config.yaml`, the multicast group from Audio-Technica's manual in `docs/atnd1061-recipe.md`, two made-up addresses in `tests/hook-test.sh`, and the multicast and public-address test cases in `tests/test_cli.py` and `tests/test_shure.py`. Any other line needs an explanation
- [ ] No customer, school, room or person names in the files, the commit messages or the pull requests. The one person named is the maintainer: as the package author in `pyproject.toml`, as the security contact in `SECURITY.md`, and in the Epiphan Edge Claude Kit's copyright line in `NOTICE`, which that license requires. Decide whether the first two stay or become a team address
- [ ] Nothing about unannounced hardware or firmware, and no timing or alignment claim across devices
- [ ] `.env`, bench logs, captures and local notes are gitignored and absent from the history

## Claims checked

- [ ] Each Epiphan product statement has a kb.epiphan.com page id beside it, or is marked as a bench test or an unknown. [ARCHITECTURE](ARCHITECTURE.md) lists them in one place
- [ ] The page ids you spot-checked say what the docs say they say
- [ ] The REST material matches what engineering considers the spec of record. Engineering has said whether the spec is final, and whether it may be cited and used as it is
- [ ] Third-party array statements cite the maker's published documents ([protocol notes](protocol-notes/))
- [ ] Every doc says plainly that nothing has run against a real EC20 or a real array

## CI green

- [ ] CI is green on main: lint, tests on Linux and macOS, the hook and permission tests, and the secrets scan
- [ ] The open pull requests you care about are green, and you have read their diffs

## Checklist run

- [ ] You ran the commands under "Check it yourself" in the [review brief](review-brief.md) from a clean clone, and each did what the brief says
- [ ] `ec20-steer --dry-run run` and `ec20-steer watch` printed decisions and contacted no camera

## Safety

- [ ] You have read the trust model and the known limits in [SECURITY.md](../SECURITY.md)
- [ ] You have read what a site is told in the [site tester guide](site-tester-guide.md)
- [ ] You have decided what an outside site may be promised. The brief proposes a test, no support, and no firmware change. The guide says today that it is a proof of concept and isn't supported like a product, and says nothing about firmware
- [ ] The Edge write guard, the redaction hook and the permissions behave as tested (`bash tests/hook-test.sh` passes), and [NOTICE](../NOTICE) records which Epiphan Edge Claude Kit commit the two hooks were copied from

## Positioning wording

- [ ] "Proof of concept" and "not an officially supported Epiphan product" appear wherever the project is described. Today both are in the README and the review brief. The site tester guide says "a proof of concept, not an Epiphan product, and it isn't supported like one". [NOTICE](../NOTICE) has the copyright and trademark lines and neither phrase. Say whether the guide and NOTICE should carry the exact words
- [ ] The trademark line in the README is right
- [ ] The Apache 2.0 license fits how Epiphan wants this shared
- [ ] The README's first paragraph says what Epiphan is comfortable saying about the EC20

## Repository home

- [ ] The repository is in an Epiphan organization, or there is a date for moving it, with the maintainers named as owners
- [ ] Main is protected: changes only through a pull request, with the checks required and no force-push
- [ ] You have agreed who reviews pull requests for main, and who may approve sharing with an outside site
- [ ] You have agreed where the reviewers hear about testing

## Sign-off

| | Reviewer one | Reviewer two |
|---|---|---|
| Role | | |
| Date | | |
| Commit reviewed | | |
| Decision: go, go with changes, or stop | | |
| Changes asked for | | |

Gate 0 is passed when both reviewers have written "go", or "go with changes" and the changes are merged.
