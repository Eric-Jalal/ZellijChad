#!/usr/bin/env python3
"""Keep the bar plugins in step with zellij.

ZellijChad's bars run on zellij's plugin API and borrow one piece of zellij's own status bar: the
code that reads the keymap (plugins/status-bar/src/keys.rs). Up to zellij 0.45 the bars were
copies of zellij's status-bar and tab-bar; 0.46 merged those into one shared plugin, `bars`, and
ZellijChad kept only what it needs. The branch `vendor/zellij` holds zellij's untouched bar
plugins, one commit per release, and plugins/UPSTREAM names the release ours follow.

    tools/upstream.py               where we stand: the release ours follow, zellij's latest
    tools/upstream.py check         the same for scripts: exit 1 when zellij has a newer release
    tools/upstream.py diff [TAG]    what zellij changed in its bars since ours, with the full diff
                                    of the files keys.rs comes from
    tools/upstream.py record [TAG]  put TAG's bar plugins on vendor/zellij and note TAG in
                                    plugins/UPSTREAM, once the bars are ported to it

TAG defaults to zellij's latest release. A port: read `diff`, carry what matters into keys.rs,
set zellij-tile to the new version in the plugins' Cargo.toml and TESTED in install.sh, build,
run tests/ against that zellij, then `record` and commit.

Needs git and network access to github.com; nothing else.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

UPSTREAM = "https://github.com/zellij-org/zellij"
BRANCH = "vendor/zellij"
# zellij's folders under default-plugins/ that ours come from. Up to 0.45 the bars were two
# plugins; 0.46 merged them (and compact-bar) into one, `bars`. Whichever exist in a release are
# mirrored to plugins/<name>.
DIRS = ["status-bar", "tab-bar", "bars"]
# where keys.rs comes from, under default-plugins/
BORROWED = ["bars/src/status_bar/first_line.rs", "bars/src/status_bar/one_line_ui.rs",
            "bars/src/status_bar/mod.rs"]
HERE = os.path.dirname(os.path.abspath(__file__))


def run(*cmd, cwd=None, check=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit("%s\n%s" % (" ".join(cmd), (r.stderr or r.stdout).strip()))
    return r.stdout


def ok(*cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True).returncode == 0


ROOT = run("git", "rev-parse", "--show-toplevel", cwd=HERE).strip()
BASE_FILE = os.path.join(ROOT, "plugins", "UPSTREAM")


def base():
    with open(BASE_FILE) as f:
        return f.read().split()[0]


def version(tag):
    m = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", tag)
    return tuple(int(x) for x in m.groups()) if m else None


def latest():
    """zellij's newest release tag (vX.Y.Z; pre-releases have a suffix and are skipped)."""
    out = run("git", "ls-remote", "--tags", "--refs", UPSTREAM, "v*")
    tags = [line.split("refs/tags/")[1] for line in out.splitlines() if "refs/tags/" in line]
    tags = [t for t in tags if version(t)]
    if not tags:
        sys.exit("no release tags found at " + UPSTREAM)
    return max(tags, key=version)


def mirror():
    """A small bare clone of zellij inside our .git: trees only, files fetched when asked for."""
    common = run("git", "rev-parse", "--git-common-dir", cwd=ROOT).strip()
    path = os.path.join(common if os.path.isabs(common) else os.path.join(ROOT, common),
                        "zellij-upstream.git")
    if not os.path.isdir(path):
        run("git", "init", "--quiet", "--bare", path)
        run("git", "remote", "add", "origin", UPSTREAM, cwd=path)
        run("git", "config", "remote.origin.promisor", "true", cwd=path)
        run("git", "config", "remote.origin.partialclonefilter", "blob:none", cwd=path)
    return path


def fetch(tag):
    path = mirror()
    if not ok("git", "rev-parse", "--verify", "--quiet", tag + "^{tree}", cwd=path):
        run("git", "fetch", "--quiet", "--depth", "1", "--filter=blob:none", "origin", "tag", tag,
            cwd=path)
    return path


def export(tag, dest):
    """zellij's bar plugins at TAG, as dest/plugins/<name>. Returns the names found."""
    path = fetch(tag)
    names = run("git", "ls-tree", "--name-only", tag, "default-plugins/", cwd=path).split()
    found = [d for d in DIRS if "default-plugins/" + d in names]
    if not found:
        sys.exit("%s has none of default-plugins/{%s}: zellij moved its bars again; add the new "
                 "folder to DIRS in tools/upstream.py" % (tag, ",".join(DIRS)))
    os.makedirs(os.path.join(dest, "plugins"), exist_ok=True)
    archive = subprocess.Popen(["git", "archive", tag] + ["default-plugins/" + d for d in found],
                               cwd=path, stdout=subprocess.PIPE)
    subprocess.run(["tar", "-x", "--strip-components=1", "-C", os.path.join(dest, "plugins")],
                   stdin=archive.stdout, check=True)
    if archive.wait() != 0:
        sys.exit("could not read %s from %s" % (tag, UPSTREAM))
    return found


def stand(as_check=False):
    ours, theirs = base(), latest()
    behind = version(theirs) > version(ours)
    print("the bar plugins are based on zellij %s" % ours)
    print("zellij's latest release is     %s" % theirs)
    if behind:
        print("\nnewer release: `tools/upstream.py diff` shows what changed in its bars,\n"
              "`tools/upstream.py pull` brings it in.")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write("base=%s\nlatest=%s\nbehind=%s\n" % (ours, theirs, "true" if behind else "false"))
    return 1 if (as_check and behind) else 0


def diff(tag):
    ours = base()
    with tempfile.TemporaryDirectory() as tmp:
        a, b = os.path.join(tmp, ours), os.path.join(tmp, tag)
        export(ours, a)
        found = export(tag, b)
        print("zellij %s -> %s, default-plugins/{%s}\n" % (ours, tag, ",".join(found)))
        r = subprocess.run(["git", "diff", "--no-index", "--stat", "-M30%", "--stat-width=110",
                            os.path.join(ours, "plugins"), os.path.join(tag, "plugins")],
                           cwd=tmp, capture_output=True, text=True)
        print(r.stdout.replace(ours + "/plugins/", "").replace(tag + "/plugins/", "").rstrip()
              or "no change in the bar plugins")
        for path in BORROWED:
            old, new = os.path.join(ours, "plugins", path), os.path.join(tag, "plugins", path)
            if not (os.path.exists(old) and os.path.exists(new)):
                continue
            r = subprocess.run(["git", "diff", "--no-index", "--no-color", old, new], cwd=tmp,
                               capture_output=True, text=True)
            if r.stdout:
                print("\n--- %s (keys.rs comes from here)\n" % path)
                print(r.stdout.replace(ours + "/plugins/", "").replace(tag + "/plugins/", "").rstrip())
    return 0


def record(tag):
    """TAG's bar plugins on vendor/zellij, and TAG in plugins/UPSTREAM (left uncommitted)."""
    if version(tag) is None:
        sys.exit("not a release tag: " + tag)
    if not ok("git", "rev-parse", "--verify", "--quiet", BRANCH, cwd=ROOT):
        if not ok("git", "rev-parse", "--verify", "--quiet", "origin/" + BRANCH, cwd=ROOT):
            sys.exit("no %s branch here or on origin (git fetch origin %s)" % (BRANCH, BRANCH))
        run("git", "branch", "--quiet", BRANCH, "origin/" + BRANCH, cwd=ROOT)
    subject = "zellij %s: " % tag
    have = run("git", "log", "--format=%s", BRANCH, cwd=ROOT).splitlines()
    if not any(s.startswith(subject) for s in have):
        tree = tempfile.mkdtemp(prefix="zc-vendor-")
        try:
            run("git", "worktree", "add", "--quiet", tree, BRANCH, cwd=ROOT)
            shutil.rmtree(os.path.join(tree, "plugins"), ignore_errors=True)
            found = export(tag, tree)
            run("git", "add", "-A", "plugins", cwd=tree)
            if run("git", "status", "--porcelain", cwd=tree).strip():
                run("git", "commit", "--quiet", "-m",
                    subject + "default-plugins/{%s}, untouched" % ",".join(found), cwd=tree)
                print("%s: zellij %s recorded" % (BRANCH, tag))
            else:
                print("%s: the bar plugins did not change between its tip and %s" % (BRANCH, tag))
        finally:
            run("git", "worktree", "remove", "--force", tree, cwd=ROOT, check=False)
            shutil.rmtree(tree, ignore_errors=True)
    else:
        print("%s: zellij %s is there already" % (BRANCH, tag))
    with open(BASE_FILE, "w") as f:
        f.write(tag + "\n")
    print("plugins/UPSTREAM: %s (commit it with the port; push %s too)" % (tag, BRANCH))
    return 0


def main(argv):
    cmd = argv[0] if argv else "stand"
    if cmd in ("stand", "status"):
        return stand()
    if cmd == "check":
        return stand(as_check=True)
    if cmd == "diff":
        return diff(argv[1] if len(argv) > 1 else latest())
    if cmd == "record":
        return record(argv[1] if len(argv) > 1 else latest())
    if cmd == "pull":
        sys.exit("`pull` merged zellij's bars into ours; since zellij 0.46 the bars borrow only the "
                 "keymap code: `diff`, port by hand, then `record`")
    print(__doc__.strip())
    return 0 if cmd in ("-h", "--help", "help") else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
