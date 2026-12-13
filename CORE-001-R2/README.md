# CORE-001-R2 — review package for the second revision

Read-only mirror of product commit **`2d3871b`** on branch `task/CORE-001` of the Forgejo
repository. Base is `main` = `c659a9b`. The commit reviewed last round, `cfce376`, is the
parent of this one.

This is **not** a product commit, **not** a merge, **not** an acceptance. The product
repository is authoritative; this directory exists so the code can be read and checked
without an account there.

Both earlier packages are left byte-identical, because they are what was actually reviewed:

| package | commit | verdict |
|---|---|---|
| `CORE-001/` | `d7c1b08` | not accepted (two P1s) |
| `CORE-001-R1/` | `cfce376` | not accepted (one new P1 + one boundary) |
| `CORE-001-R2/` | `2d3871b` | this one, awaiting review |

## What changed since `cfce376`

Two things, both from the R2 review. Five files, +331/−17.

1. **Confirmation is now bound to a hero.** `Effective()` used to report `Confirmed`
   whenever the latest reading said so, without asking which hero the reading named. So
   `Submit(radiant:0, Axe)` followed by `Observe(radiant:0, Bane, Confirmed)` produced
   `Hero = Axe, Confirmation = Confirmed`, and `BuildContext()` listed Axe under
   `ConfirmedHeroes` on the strength of a lock vision reported for Bane. The rule is now:
   no effective hero → `Unknown`; reveal → `Confirmed`; a correction carries the seat's
   standing value; a reading confers `Confirmed` only when it names the effective hero;
   otherwise a pick is `Tentative`.
2. **A null entry in `slots` is refused, not dereferenced.** `ReadSlots` walked the array
   and touched `slot.Side`; a JSON `null` element (which the deserialiser hands over
   as-is) escaped as a `NullReferenceException`. It now refuses with
   `DraftDocumentException: null_slot` and names the position.

`schema_version` stays **3**. The document's shape did not change; only how a snapshot of
it is read.

## Files

```
files/                 the 5 paths this revision touches, at 2d3871b
revision.patch         git diff cfce376..2d3871b   — the whole revision, 5 files
changes.patch          git diff c659a9b..2d3871b   — the whole task, 36 files
verify.py              the script that produced verify-output.txt
verify-output.txt      base/reviewed + patch = head, whole repository, both directions
mutations.py           puts each of six defects back and reports what goes red
negative-output.txt    the transcript of that run
test-output.txt        real dotnet build + dotnet test at 2d3871b (157 passed)
MANIFEST.json          commits, trees, per-file SHA-256, test facts
CHECKSUMS.sha256       every file here except itself, root-relative paths
```

## Reading order

1. `revision.patch` — this round is 25 KB; everything else is context.
2. `files/src/DotaBpAssistant.Core/Draft/DraftSession.cs` line 212 onwards — the rule as
   a paragraph of prose, then the five branches that implement it.
3. `files/tests/DotaBpAssistant.Core.Tests/ConfirmationBindingTests.cs` — the rule as
   eleven executable statements, including the one that reads `ConfirmedHeroes` out of the
   context, which is where the wrong hero used to surface.
4. `files/src/DotaBpAssistant.Core/Draft/DraftSession.Documents.cs` line 229 onwards — the
   null check, and the rest of `Restore`.
5. `REVIEW-NOTES.md` — per finding: the exact place, the rule, and the three judgement
   calls I made that the task book did not settle.

## Verify it yourself

Needs Python 3 (standard library only) and git; the verification does **not** need .NET.

```bash
# run at the mirror root: 15/15 OK (16 files, CHECKSUMS excludes itself)
sha256sum -c CORE-001-R2/CHECKSUMS.sha256

# re-derive the claims from a clone of the product repository
python CORE-001-R2/verify.py \
  --repo <clone-of-DotaBpAssistant> \
  --base c659a9b --reviewed cfce376 --head 2d3871b \
  --package CORE-001-R2

# and the negative side: needs the .NET 10 SDK, mutates a clean worktree and restores it
python CORE-001-R2/mutations.py --repo <clone> --dotnet <path-to-dotnet>
```

`verify.py` asserts five things: base + `changes.patch` reproduces head and reverses to
base; reviewed + `revision.patch` reproduces head and reverses to reviewed; the patched
base equals an independent export of head file by file; every file in `files/` equals
head's copy byte for byte; and `files/` lists exactly the paths `revision.patch` touches.

`mutations.py` refuses to run on a dirty worktree, restores each file with
`git checkout --`, and fails if the intended test did not go red. Six mutations: A–C are
R1's and are re-run to show those fixes still hold; D–F are this round's.

## Two things this package cannot show

- **`files/` holds only the five touched paths**, so its own tree hash is not the
  repository tree. The evidence for "this is the commit" is the two patch round trips plus
  the per-file comparison against an independent export, not one hash of this directory.
- **The transcripts are from one machine.** Absolute paths in `test-output.txt` are
  replaced with `<repo>` and `<sdk>`; `verify-output.txt` prints hashes only. Both scripts
  take every path as an argument so a reader can reproduce them elsewhere.
