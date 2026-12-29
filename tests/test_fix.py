#!/usr/bin/env python3
"""`fix` against saved sessions written by hand. No zellij, no Claude Code: the session files sit
in a temp directory, the transcripts are empty files, and `claude --help` is not asked.

The case this file started with: the machine shuts down, every Claude Code is on its way out,
zellij saves the session once more and `ps` can no longer read the arguments of some of them. The
saved command is then `(2.1.348)` (macOS) or `[claude]` (Linux) instead of `claude`, and those
panes came back as a dead command instead of their conversation.

usage: tests/test_fix.py
"""
import os, sys, tempfile

WORK = tempfile.mkdtemp(prefix="zc-fix-")
os.environ["ZELLIJ_CLAUDE_STATE"] = os.path.join(WORK, "state")
os.environ["ZELLIJ_CLAUDE_CONFIG"] = os.path.join(WORK, "config.ini")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import load_zc  # noqa: E402

zc = load_zc()
zc._SPEC = {"--model": "req", "--resume": "opt", "--continue": "none"}
zc.PROJECTS = os.path.join(WORK, "projects")
SESSION = os.path.join(WORK, "session_info", "s")
zc.session_dir = lambda name, ids=None: SESSION
results = []

SIDS = {n: "%08d-0000-4000-8000-000000000000" % n for n in range(1, 8)}


def check(label, ok, detail=""):
    results.append((label, bool(ok)))
    print(("PASS " if ok else "FAIL ") + label + ((" -- " + str(detail)) if detail and not ok else ""), flush=True)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


for sid in SIDS.values():
    write(os.path.join(zc.PROJECTS, "-home", sid + ".jsonl"), "")


def tab(name, command, args=None, fullscreen=False):
    """A tab as zellij 0.42 saves it: tab bar, one terminal pane, status bar."""
    a = '            args %s\n' % " ".join('"%s"' % x for x in args) if args else ""
    return ('    tab name="%s" hide_floating_panes=true {\n'
            '        pane size=1 borderless=true {\n'
            '            plugin location="zellij:tab-bar"\n'
            '        }\n'
            '        pane command="%s" cwd="/home" {\n%s'
            '            start_suspended true\n'
            '        }\n'
            '        pane size=1 borderless=true {\n'
            '            plugin location="zellij:status-bar"\n'
            '        }\n'
            '    }\n') % (name, command, a)


def meta_tab(pos, name, fullscreen=False):
    return ('    tab {\n        position %d\n        name "%s"\n        active false\n'
            '        is_fullscreen_active %s\n    }\n') % (pos, name, "true" if fullscreen else "false")


def meta_panes(pos, first_id, command, fullscreen=False):
    """The three panes of `tab`, with the geometry of a 100x40 screen."""
    out = []
    for k, (y, rows, plugin) in enumerate(((0, 1, True), (1, 38, False), (39, 1, True))):
        if fullscreen and plugin:
            continue
        out.append('    pane {\n        id %d\n        is_plugin %s\n        is_floating false\n'
                   '        is_suppressed false\n        is_held %s\n        pane_x 0\n        pane_y %d\n'
                   '        pane_rows %d\n        pane_columns 100\n%s        tab_position %d\n    }\n'
                   % (first_id + k, "true" if plugin else "false", "false" if plugin else "true",
                      0 if fullscreen else y, 40 if fullscreen else rows,
                      "" if plugin else '        terminal_command "%s"\n' % command, pos))
    return "".join(out)


def session(tabs):
    """Writes the session files for [(name, command, args, fullscreen)]; pane ids go 0, 3, 6, ..."""
    layout = "layout {\n" + "".join(tab(n, c, a) for n, c, a, f in tabs) + "}\n"
    meta = ('name "s"\ntabs {\n' + "".join(meta_tab(i, t[0], t[3]) for i, t in enumerate(tabs)) + "}\n"
            "panes {\n" + "".join(meta_panes(i, 3 * i, t[1], t[3]) for i, t in enumerate(tabs)) + "}\n")
    write(os.path.join(SESSION, "session-layout.kdl"), layout)
    write(os.path.join(SESSION, "session-metadata.kdl"), meta)


def entry(n, args="claude"):
    return {"session_id": SIDS[n], "cwd": "/home", "pid": 1000 + n, "args": args}


def leaf_of(text, tab_name):
    layout = zc.parse(text)
    for t in layout.child("layout").children:
        if t.name == "tab" and t.prop("name") == tab_name:
            return [l for l in zc.leaves(t) if not l.child("plugin")][0]


# what `ps` prints for a process it cannot read
check("(2.1.348) may be Claude Code (the native build's short name is its version)", zc.maybe_claude("(2.1.348)"))
check("(claude) may be Claude Code", zc.maybe_claude("(claude)"))
check("[claude] may be Claude Code (Linux)", zc.maybe_claude("[claude]"))
check("(node) may be Claude Code (npm install)", zc.maybe_claude("(node)"))
check("(vim) is not Claude Code", not zc.maybe_claude("(vim)"))
check("a readable command is not a placeholder", not zc.maybe_claude("claude") and not zc.maybe_claude("2.1.348"))
check("no command is not a placeholder", not zc.maybe_claude(None) and not zc.maybe_claude(""))

session([("ok", "claude", ["--model", "opus"], False),
         ("mac", "(2.1.348)", None, False),
         ("linux", "[claude]", ["<defunct>"], False),
         ("vim", "(vim)", None, False),
         ("nosnap", "(2.1.348)", None, False),
         ("full", "(claude)", None, True)])
gen = {"panes": {"1": entry(1, "claude --model opus"), "4": entry(2), "7": entry(3), "10": entry(4),
                 "16": entry(6)}}
report = zc.rewrite("s", gen=gen)
text = open(os.path.join(SESSION, "session-layout.kdl")).read()


def resumed(tab_name, n):
    leaf = leaf_of(text, tab_name)
    args = zc.leaf_argv(leaf)
    return leaf.prop("command") == "claude" and args[-2:] == ["--resume", SIDS[n]] \
        and leaf.child("start_suspended") is None


check("a pane saved as claude resumes, keeping its flags", resumed("ok", 1)
      and zc.leaf_argv(leaf_of(text, "ok"))[:2] == ["--model", "opus"], report)
check("a pane saved as (2.1.348) resumes its conversation", resumed("mac", 2), report)
check("a pane saved as [claude] <defunct> resumes its conversation", resumed("linux", 3), report)
check("a pane saved as (vim) is left alone", leaf_of(text, "vim").prop("command") == "(vim)", report)
check("a placeholder with no Claude Code in the snapshot is left alone",
      leaf_of(text, "nosnap").prop("command") == "(2.1.348)", report)
check("a fullscreen tab pairs its (claude) pane by being the only one", resumed("full", 6), report)
check("the report names no Claude pane as missing", not any("not found in layout" in r and SIDS[4] not in r
                                                            for r in report), report)
check("the report says the (vim) pane was not found", any(SIDS[4] in r and "not found" in r for r in report),
      report)

failed = [label for label, ok in results if not ok]
print("\n%d/%d passed" % (len(results) - len(failed), len(results)))
sys.exit(1 if failed else 0)
