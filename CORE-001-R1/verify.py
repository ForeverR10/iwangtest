#!/usr/bin/env python3
"""Prove a CORE-001 review package is the product commit it claims to be.

Nothing in here is specific to one machine: the repository, the three commits and the
package directory all arrive as arguments, and the transcript is meant to be published
verbatim (it is what verify-output.txt contains).

Six claims, in five printed sections (the reverse apply belongs to the first two):

  1. base + changes.patch reproduces the head tree, and applying it backwards returns to
     base (whole repository, not just the touched files)
  2. reviewed + revision.patch reproduces the head tree, and reverses to reviewed
  3. the patched base tree is identical to an independent export of head, file by file
  4. every file in files/ equals head's copy of that path, byte for byte
  5. files/ lists exactly the paths revision.patch touches

Exit code is 0 only when all of them pass.
"""
import argparse
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

GIT = ["git", "-c", "core.autocrlf=false"]


def run(cmd, cwd=None, stdin=None, check=True):
    done = subprocess.run(cmd, cwd=cwd, input=stdin, capture_output=True)
    if check and done.returncode != 0:
        sys.exit(
            "command failed: {}\nstdout:\n{}\nstderr:\n{}".format(
                " ".join(cmd),
                done.stdout.decode("utf-8", "replace"),
                done.stderr.decode("utf-8", "replace"),
            )
        )
    return done


def text(cmd, cwd=None):
    return run(cmd, cwd=cwd).stdout.decode("utf-8", "replace").strip()


def export(repo, commit, dest):
    """git archive -> a plain directory, no .git, exact blob bytes.

    Extracted with Python's tarfile rather than the `tar` on PATH: the repository has
    documentation files with Chinese names, and the Git Bash tar on this class of machine
    mangles them ("Invalid empty pathname"). tarfile reads the ustar headers as UTF-8 and
    writes the names faithfully.
    """
    os.makedirs(dest, exist_ok=True)
    archive = run(["git", "archive", commit], cwd=repo).stdout
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as bundle:
        for member in bundle.getmembers():
            if not member.isfile():
                continue
            target = os.path.join(dest, *member.name.split("/"))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with bundle.extractfile(member) as source, open(target, "wb") as sink:
                shutil.copyfileobj(source, sink)


def snapshot(directory):
    """Relative path -> sha256, for every file. Used instead of `diff -r`, for the same
    reason export() avoids the system tar."""
    found = {}
    for root, _, names in os.walk(directory):
        if ".git" in root.split(os.sep):
            continue
        for name in names:
            full = os.path.join(root, name)
            found[os.path.relpath(full, directory).replace(os.sep, "/")] = sha256(full)
    return found


def tree_hash(directory):
    """Tree hash of a working directory, with no line-ending rewriting on the way in."""
    run(["git", "init", "-q", "."], cwd=directory)
    run(GIT + ["add", "-A"], cwd=directory)
    return text(GIT + ["write-tree"], cwd=directory)


def changed_paths(repo, before, after):
    return text(["git", "diff", "--name-only", before, after], cwd=repo).splitlines()


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


class Report:
    def __init__(self):
        self.failures = 0

    def check(self, ok, label, detail=""):
        mark = "MATCH" if ok else "MISMATCH"
        print("[{}] {}{}".format(mark, label, ("  " + detail) if detail else ""))
        if not ok:
            self.failures += 1


def round_trip(report, repo, patch, start, start_tree, expected_tree, label, scratch):
    work = os.path.join(scratch, label)
    export(repo, start, work)
    before = tree_hash(work)

    report.check(before == start_tree,
                 "{}: export {} hashes to {}".format(label, start[:7], before),
                 "(expected {})".format(start_tree))

    run(GIT + ["apply", "-p1", "--whitespace=nowarn", patch], cwd=work)
    after = tree_hash(work)
    report.check(after == expected_tree,
                 "{}: {} + patch -> tree".format(label, start[:7]),
                 "{} (expected {})".format(after, expected_tree))

    # Taken before the reverse apply, which puts the tree back at `start`.
    forward = snapshot(work)

    run(GIT + ["apply", "-p1", "-R", "--whitespace=nowarn", patch], cwd=work)
    back = tree_hash(work)
    report.check(back == before,
                 "{}: patch applied backwards returns to {}".format(label, start[:7]))

    return forward


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--base", required=True, help="the branch this task started from (main)")
    parser.add_argument("--reviewed", required=True, help="the commit the reviewer looked at")
    parser.add_argument("--head", required=True, help="the commit this package mirrors")
    parser.add_argument("--package", required=True, help="the package directory, e.g. CORE-001-R1")
    args = parser.parse_args()

    repo = os.path.abspath(args.repo)
    package = os.path.abspath(args.package)
    report = Report()
    scratch = tempfile.mkdtemp(prefix="core001-verify-")
    try:
        head_tree = text(["git", "rev-parse", args.head + "^{tree}"], cwd=repo)
        base_tree = text(["git", "rev-parse", args.base + "^{tree}"], cwd=repo)
        reviewed_tree = text(["git", "rev-parse", args.reviewed + "^{tree}"], cwd=repo)
        print("base     {} {}".format(args.base[:12], base_tree))
        print("reviewed {} {}".format(args.reviewed[:12], reviewed_tree))
        print("head     {} {}".format(args.head[:12], head_tree))
        print()

        changes = os.path.join(package, "changes.patch")
        revision = os.path.join(package, "revision.patch")

        print("--- 1. base + changes.patch (forward and reverse) --------------------")
        patched = round_trip(report, repo, changes, args.base, base_tree, head_tree, "base", scratch)

        print()
        print("--- 2. reviewed + revision.patch (forward and reverse) --------------")
        round_trip(report, repo, revision, args.reviewed, reviewed_tree, head_tree, "reviewed", scratch)

        print()
        print("--- 3. patched base vs an independent export of head ----------------")
        head_export = os.path.join(scratch, "head-export")
        export(repo, args.head, head_export)
        reference = snapshot(head_export)
        same = patched == reference
        report.check(same, "every file of patched-base equals head-export, by hash",
                     "" if same else "only in patched: {} / only in export: {} / differing: {}".format(
                         sorted(set(patched) - set(reference)),
                         sorted(set(reference) - set(patched)),
                         sorted(k for k in set(patched) & set(reference) if patched[k] != reference[k])))

        print()
        print("--- 4. files/ equals head, byte for byte ----------------------------")
        files_root = os.path.join(package, "files")
        listed = 0
        bad = []
        for root, _, names in os.walk(files_root):
            if ".git" in root.split(os.sep):
                continue
            for name in names:
                source = os.path.join(root, name)
                relative = os.path.relpath(source, files_root).replace(os.sep, "/")
                mirror = os.path.join(head_export, relative)
                listed += 1
                if not os.path.exists(mirror):
                    bad.append((relative, "missing in head"))
                elif sha256(source) != sha256(mirror):
                    bad.append((relative, "differs"))
        report.check(not bad, "{} files in files/ compare equal to head".format(listed))
        for relative, why in bad[:10]:
            print("    {}: {}".format(relative, why))

        print()
        print("--- 5. files/ lists exactly the paths revision.patch touches --------")
        touched = set(changed_paths(repo, args.reviewed, args.head))
        present = set()
        for root, _, names in os.walk(files_root):
            if ".git" in root.split(os.sep):
                continue
            for name in names:
                present.add(os.path.relpath(os.path.join(root, name), files_root).replace(os.sep, "/"))
        report.check(present == touched, "files/ == paths in revision.patch",
                     "" if present == touched else "only in files/: {} / only in patch: {}".format(
                         sorted(present - touched), sorted(touched - present)))

        print()
        if report.failures:
            print("FAILED: {} check(s)".format(report.failures))
            return 1
        print("ALL CHECKS PASSED")
        return 0
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
