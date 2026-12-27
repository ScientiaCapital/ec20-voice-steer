# Gate 0 checklist

For the Epiphan reviewers. Gate 0 is the sign-off before anything in this repository goes to an outside site. The [review brief](review-brief.md) says what the repository is and what the gates are. This page is the list to tick. Copy it into the pull request or the message where you sign off, and write a note beside anything you didn't accept.

Each reviewer fills in their own copy. Don't write a site, a customer or a person's name in it.

## Clean scan

- [ ] The secrets scan is green on main (the `Secrets scan` job in CI, which runs gitleaks over every commit)
- [ ] No camera or array address in any tracked file. This command prints nothing:

  ```bash
  git grep -nE '\b([0-9]{1,3}\.){3}[0-9]{1,3}\b' -- . ':!uv.lock' \
    | grep -vE '192\.0\.2\.|127\.0\.0\.1|0\.0\.0\.0|255\.255\.255\.255'
  ```

- [ ] No customer, school, room or person names in the files, the commit messages or the pull requests. The one person named is the maintainer, as the package author in `pyproject.toml` and the security contact in `SECURITY.md`. Decide whether that stays or becomes a team address
- [ ] Nothing about unannounced hardware or firmware, and no timing or alignment claim across devices
- [ ] `.env`, bench logs, captures and local notes are gitignored and absent from the history

## Claims checked

- [ ] Each Epiphan product statement has a kb.epiphan.com page id beside it, or is marked as a bench test or an unknown. [ARCHITECTURE](ARCHITECTURE.md) lists them in one place
- [ ] The page ids you spot-checked say what the docs say they say
- [ ] The REST material matches what engineering considers the spec of record, and engineering has said whether the spec is final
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
- [ ] You have read what a site is told in the [site tester guide](site-tester-guide.md), and it promises a test, no support, and no firmware change
- [ ] The Edge write guard, the redaction hook and the permissions are unchanged from the Epiphan Edge Claude Kit (`bash tests/hook-test.sh` passes)

## Positioning wording

- [ ] "Proof of concept" and "not an officially supported Epiphan product" appear wherever the project is described: the README, [NOTICE](../NOTICE), the review brief and the site tester guide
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
