# CORE-001-R1 — review package (revision after the independent review)

Read-only mirror of product commit `cfce376` on branch `task/CORE-001`.
Base is `main` = `c659a9b`; the previously reviewed commit was `d7c1b08`, which the
independent review did **not** accept. This directory supersedes `CORE-001/` for review
purposes; `CORE-001/` is left byte-identical because it is what was actually reviewed.

Not a product commit, not a merge, not an acceptance. The product repository is the Forgejo
one; this directory exists only so the code can be read over HTTPS.

## What is in here

| Path | What it is |
|---|---|
| `files/` | The 11 paths this revision touches, at their repository-relative paths |
| `revision.patch` | `git diff d7c1b08..cfce376` — what changed since the reviewed commit |
| `changes.patch` | `git diff c659a9b..cfce376` — the whole task, base to head |
| `MANIFEST.json` | Commits, tree hashes, per-file SHA-256, dependency and test facts |
| `CHECKSUMS.sha256` | Every file here except itself |
| `README.md` | This file |
| `REVIEW-NOTES.md` | What the two P1 findings were, what changed, what I decided myself |
| `test-output.txt` | A real `dotnet build` + `dotnet test` run at `cfce376` (143 passed) |
| `verify-output.txt` | Both patches reproduce the head tree; per-file match; reverse apply |
| `negative-output.txt` | The two defects put back on purpose, and which tests went red |
| `verify.py` | The script that produced `verify-output.txt` |
| `mutations.py` | The script that produced `negative-output.txt` |

## Reading order

If you already read the `d7c1b08` package, the shortest path is:

1. `revision.patch` — 11 files, and the whole of the revision. Nothing else changed.
2. `files/src/DotaBpAssistant.Core/Draft/DraftSession.cs` — `Submit`, `Reveal`, `Effective`,
   `CheckAvailability`, `ObservationOf`. This is where the pick event stopped colliding with
   the observation.
3. `files/src/DotaBpAssistant.Core/Draft/DraftSession.Documents.cs` — `Restore` and its
   `ReadSlots` / `ValidateSlots` / `ValidateRounds` helpers. Everything is checked before a
   session is constructed.
4. `files/tests/…/PickRecordTests.cs` — 11 cases on the pick/observation split.
5. `files/tests/…/SnapshotValidationTests.cs` — 23 cases, each pinning one refusal code plus
   two "a legal snapshot must still resume" cases.
6. `REVIEW-NOTES.md` — the reasoning, and the calls I made where the review did not decide.

## How the package was checked

Both scripts take the repository and the commit ids as arguments; neither contains a path
from the machine that produced it.

```bash
# the package is the product commit, and both patches are reversible
python verify.py --repo <repo> --base c659a9b --reviewed d7c1b08 --head cfce376 \
                 --package CORE-001-R1
# run at the mirror root: 21/21 OK (22 files, CHECKSUMS excludes itself)
sha256sum -c CORE-001-R1/CHECKSUMS.sha256
```

`verify-output.txt` records five checks: base + `changes.patch` reproduces the head tree;
`d7c1b08` + `revision.patch` reproduces the same head tree; the patched base equals an
independent export of head file for file; all 11 files in `files/` equal head's copy; and
`files/` lists exactly the paths `revision.patch` touches. Both patches also apply backwards
to where they started.

Two details that are not optional on this machine:

- **`-p1`**: the patches carry `a/` and `b/` prefixes and the export root is the repository
  root, so one level is stripped.
- **`git -c core.autocrlf=false apply`**: a plain `git apply` here rewrites added lines to
  CRLF, which changes the hash without changing a character of content. Three files in this
  task (`*.slnx`, the two `*.csproj`) are **deliberately CRLF** — the .NET CLI writes them
  that way.

The export step in `verify.py` uses Python's `tarfile`, not the `tar` on `PATH`: this
repository has documentation files with Chinese names, and the Git Bash `tar` here fails on
them with "Invalid empty pathname". That is a property of this machine's tar, not of the
repository, and the script sidesteps it rather than reporting it as a package problem.

## What this package does not prove

It proves the code is the code that was committed, and that the commit is the one on the
branch. It does not prove the code is correct — that is the reviewer's job. `negative-output.txt`
is the closest thing to a correctness argument here: it shows that re-introducing either P1
defect turns specific tests red, rather than leaving the suite green.
