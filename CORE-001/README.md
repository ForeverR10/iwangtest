# CORE-001 — review package

Read-only mirror of product commit `d7c1b08` on branch `task/CORE-001`
(base: `main` = `c659a9b`). **Not** a product commit, **not** a merge, **not** an
acceptance. The product repository is the Forgejo one; this directory exists only so the code
can be read over HTTPS.

## What is in here

| Path | What it is |
|---|---|
| `files/` | The 32 paths this commit touches, at their repository-relative paths |
| `changes.patch` | `git diff c659a9b..d7c1b08`, the only difference between base and head |
| `MANIFEST.json` | Commits, tree hashes, per-file SHA-256 before/after, dependency and test facts |
| `CHECKSUMS.sha256` | Every file here except itself |
| `README.md` | This file |
| `REVIEW-NOTES.md` | What was built, which ruling lives where, and the calls I made where the task book was silent |
| `test-output.txt` | A real `dotnet build` + `dotnet test` run at `d7c1b08` (102 passed) |
| `verify-output.txt` | Base + patch = head, whole repository; per-file match; reverse apply |

## Reading order

1. `files/src/DotaBpAssistant.Core/README.md` — the usage document: model, state machine,
   precedence table, Q1–Q4 mapping, v1 compatibility, limits.
2. `files/src/DotaBpAssistant.Core/Draft/DraftSession.cs` — the whole machine and every
   precedence rule. If you read one file, read this one.
3. `files/src/DotaBpAssistant.Core/Serialization/DraftJson.cs` — the version gate.
4. `files/tests/DotaBpAssistant.Core.Tests/` — the executable specification, 102 cases.
5. `REVIEW-NOTES.md` — the reasoning and the judgement calls.

## How the package was checked

From a machine with the mirror checked out (no absolute paths anywhere):

```bash
sha256sum -c CORE-001/CHECKSUMS.sha256          # run at the repository root, 38/38 OK
```

`verify-output.txt` is the transcript of a script that

1. exports `c659a9b` with `git archive`, hashes the export (`c1079b3…` — the base tree),
2. applies `changes.patch` with `-p1`, hashes it again (`d6ca834…` — the head tree),
3. compares the result with an independent export of `d7c1b08` using `diff -r`,
4. compares all 32 files in `files/` against that export,
5. applies the patch backwards and checks it lands on the base tree again.

Two details that are not optional on this machine:

- **`-p1`**: the patch carries `a/` and `b/` prefixes and the export root is the repository
  root, so one level is stripped.
- **`git -c core.autocrlf=false apply`**: a plain `git apply` here rewrites added lines to
  CRLF, which changes the hash without changing a character of content. Three files in this
  commit (`*.slnx`, the two `*.csproj`) are **deliberately CRLF** — the .NET CLI writes them
  that way — and the flag keeps everything else at LF.

## What this package does not prove

It proves the code is the code that was committed, and that the commit is the one on the
branch. It does not prove the code is correct: that is the reviewer's job, and the test list
in `REVIEW-NOTES.md` says what is and is not covered.
