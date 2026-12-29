#!/usr/bin/env python3
"""`fix` and `revive` against saved sessions written by hand. No zellij, no Claude Code: the
session files sit in a temp directory, the transcripts are empty files, `claude --help` is not
asked, and revive's zellij calls are recorded instead of made.

The cases this file started with: zellij 0.42 saves what runs in a pane from `ps`, and
  - a Claude Code on its way out (the machine shuts down) has no readable arguments, so a shell
    pane running it is saved as `(2.1.348)` (macOS) or `[claude]` (Linux);
  - for a command pane `ps` is asked for the pane process's child, so a Claude Code at work is
    saved as `caffeinate -i -t 300` or a command it ran.
Both came back as a dead command instead of their conversation.

usage: tests/test_fix.py
"""
import os, sys, tempfile, time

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

SIDS = {n: "%08d-0000-4000-8000-000000000000" % n for n in range(1, 20)}
CAFFEINATE = ["-i", "-t", "300"]


def check(label, ok, detail=""):
    results.append((label, bool(ok)))
    print(("PASS " if ok else "FAIL ") + label + ((" -- " + str(detail)) if detail and not ok else ""), flush=True)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


for sid in SIDS.values():
    write(os.path.join(zc.PROJECTS, "-home", sid + ".jsonl"), "")


def tab(name, command, args=None):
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


def meta_panes(pos, first_id, spawned, fullscreen=False):
    """The three panes of `tab` on a 100x40 screen. `spawned` is what zellij writes as
    terminal_command: the command a command pane was opened with, nothing for a shell."""
    out = []
    for k, (y, rows, plugin) in enumerate(((0, 1, True), (1, 38, False), (39, 1, True))):
        if fullscreen and plugin:
            continue
        out.append('    pane {\n        id %d\n        is_plugin %s\n        is_floating false\n'
                   '        is_suppressed false\n        is_held %s\n        pane_x 0\n        pane_y %d\n'
                   '        pane_rows %d\n        pane_columns 100\n%s        tab_position %d\n    }\n'
                   % (first_id + k, "true" if plugin else "false", "false" if plugin else "true",
                      0 if fullscreen else y, 40 if fullscreen else rows,
                      '        terminal_command "%s"\n' % spawned if spawned and not plugin else "", pos))
    return "".join(out)


def session(tabs, where=SESSION):
    """Writes the session files for [(name, command, args, spawned, fullscreen)]. The terminal
    pane of tab i has the id 3i + 1."""
    layout = 'layout {\n    cwd "/home"\n' + "".join(tab(n, c, a) for n, c, a, s, f in tabs) + "}\n"
    meta = ('name "s"\ntabs {\n' + "".join(meta_tab(i, t[0], t[4]) for i, t in enumerate(tabs)) + "}\n"
            "panes {\n" + "".join(meta_panes(i, 3 * i, t[3], t[4]) for i, t in enumerate(tabs)) + "}\n")
    write(os.path.join(where, "session-layout.kdl"), layout)
    write(os.path.join(where, "session-metadata.kdl"), meta)


def entry(n, args="claude"):
    return {"session_id": SIDS[n], "cwd": "/home", "pid": 1000 + n, "args": args}


def leaf_in(text, tab_name):
    for t in zc.parse(text).child("layout").children:
        if t.name == "tab" and t.prop("name") == tab_name:
            return [l for l in zc.leaves(t) if not l.child("plugin")][0]


def resumes(text, tab_name, n, flags=()):
    leaf = leaf_in(text, tab_name)
    args = zc.leaf_argv(leaf)
    return leaf.prop("command") == "claude" and args[-2:] == ["--resume", SIDS[n]] \
        and args[:len(flags)] == list(flags) and leaf.child("start_suspended") is None


# ------------------------------------------------------------ what `ps` prints

check("(2.1.348) may be Claude Code (the native build's short name is its version)", zc.maybe_claude("(2.1.348)"))
check("(claude) may be Claude Code", zc.maybe_claude("(claude)"))
check("[claude] may be Claude Code (Linux)", zc.maybe_claude("[claude]"))
check("(node) may be Claude Code (npm install)", zc.maybe_claude("(node)"))
check("(vim) is not Claude Code", not zc.maybe_claude("(vim)"))
check("a readable command is not a placeholder", not zc.maybe_claude("claude") and not zc.maybe_claude("2.1.348"))
check("no command is not a placeholder", not zc.maybe_claude(None) and not zc.maybe_claude(""))
check("a pane opened as claude --model opus --resume X was Claude Code",
      zc.spawned_argv("claude --model opus --resume %s" % SIDS[1]) == ["--model", "opus", "--resume", SIDS[1]])
check("a pane opened as caffeinate, or as a shell, was not", zc.spawned_argv("caffeinate -i") is None
      and zc.spawned_argv(None) is None)

# ------------------------------------------------------------ fix

session([("ok", "claude", ["--model", "opus"], "claude --model opus", False),
         ("mac", "(2.1.348)", None, None, False),
         ("linux", "[claude]", ["<defunct>"], None, False),
         ("vim", "(vim)", None, None, False),
         ("nosnap", "(2.1.348)", None, None, False),
         ("full", "(claude)", None, None, True),
         ("busy", "caffeinate", CAFFEINATE, "claude --model opus --resume %s" % SIDS[7], False),
         ("busy-nosnap", "caffeinate", CAFFEINATE, "claude --resume %s" % SIDS[8], False),
         ("shell-vim", "vim", ["notes.md"], None, False)])
gen = {"panes": {"1": entry(1, "claude --model opus"), "4": entry(2), "7": entry(3), "10": entry(4),
                 "16": entry(6), "19": entry(7, "claude --model opus --resume " + SIDS[7]), "25": entry(9)}}
report = zc.rewrite("s", gen=gen)
text = open(os.path.join(SESSION, "session-layout.kdl")).read()

check("a pane saved as claude resumes, keeping its flags", resumes(text, "ok", 1, ["--model", "opus"]), report)
check("a pane saved as (2.1.348) resumes its conversation", resumes(text, "mac", 2), report)
check("a pane saved as [claude] <defunct> resumes its conversation", resumes(text, "linux", 3), report)
check("a pane saved as (vim) is left alone", leaf_in(text, "vim").prop("command") == "(vim)", report)
check("a placeholder with no Claude Code in the snapshot is left alone",
      leaf_in(text, "nosnap").prop("command") == "(2.1.348)", report)
check("a fullscreen tab pairs its (claude) pane by being the only one", resumes(text, "full", 6), report)
check("a Claude Code at work, saved as caffeinate, resumes with the flags it was opened with",
      resumes(text, "busy", 7, ["--model", "opus"]), report)
check("so does one the snapshot missed, from the id it was opened with", resumes(text, "busy-nosnap", 8), report)
check("a shell pane that runs vim now is left alone", leaf_in(text, "shell-vim").prop("command") == "vim", report)
missing = [r for r in report if "not found in layout" in r]
check("the report misses only the (vim) and the vim pane",
      len(missing) == 2 and any(SIDS[4] in r for r in missing) and any(SIDS[9] in r for r in missing), report)

# ------------------------------------------------------------ revive
# The session came back without fix (zellij's session manager, say): the panes run what the
# layout said, held. The watcher keeps a copy of the previous server's files and the snapshot.

OLD, NEW = 1700000000, 1700000900
old = [("r-busy", "caffeinate", CAFFEINATE, "claude --resume %s" % SIDS[11], False),
       ("r-mac", "(2.1.348)", None, None, False),
       ("r-vim", "(vim)", None, None, False),
       ("r-done", "claude", ["--resume", SIDS[14]], "claude --resume %s" % SIDS[14], False)]
session(old, os.path.join(zc.COPIES, "s", str(OLD)))
# what zellij opened them with this time is what the layout said
session([(n, c, a, (c + " " + " ".join(a or [])).strip(), f) for n, c, a, s, f in old])
write(os.path.join(zc.STATE, "retired", "s-1-%d.json" % OLD), zc.json.dumps({
    "server_start": time.strftime("%a %b %d %H:%M:%S %Y", time.localtime(OLD)), "name": "s",
    "panes": {"1": entry(11), "4": entry(12), "7": entry(13), "10": entry(14)}}))

calls, opened = [], {}
zc.zj = lambda name, *a, **k: calls.append(a) or ""
zc.clients = lambda name: ["1 terminal_1 N/A"]
zc.busy_panes = lambda name: set()
zc.active_tab = lambda name: "r-done"
zc.wait_active = lambda name, t: True
zc.tab_names = lambda name: [t[0] for t in old]
zc.open_tab = lambda name, t, index, layout, cwd, hide=False: opened.update({t: (index, layout)})
zc.time.sleep = lambda s: None
done, note = zc.revive("s", NEW, force=True)
lay = {t: zc.parse(v[1]).child("layout") for t, v in opened.items()}


def revived(tab_name, n):
    if tab_name not in lay:
        return False
    leaf = [l for l in zc.leaves(lay[tab_name]) if not l.child("plugin")][0]
    return leaf.prop("command") == "claude" and zc.leaf_argv(leaf)[-2:] == ["--resume", SIDS[n]]


check("revive reopens the tab whose Claude Code was saved as caffeinate", revived("r-busy", 11), (note, opened))
check("revive reopens the tab whose Claude Code was saved as (2.1.348)", revived("r-mac", 12), (note, opened))
check("revive leaves (vim) and an already resuming pane alone", set(opened) == {"r-busy", "r-mac"}, opened)
check("revive puts the tabs back where they were", opened.get("r-busy", (None,))[0] == 0
      and opened.get("r-mac", (None,))[0] == 1, opened)
check("revive goes back to the tab that was in front", calls[-1:] == [("go-to-tab-name", "r-done")], calls)

failed = [label for label, ok in results if not ok]
print("\n%d/%d passed" % (len(results) - len(failed), len(results)))
sys.exit(1 if failed else 0)
