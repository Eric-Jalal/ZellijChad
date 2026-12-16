#!/usr/bin/env python3
"""Agents, end to end, on zellij 0.46 or later. A real zellij client in a pty, in a throwaway
session with its own zchad beside the real one, and a stand-in for Claude Code: a process called
claude that runs zchad-state for every word the test writes into its fifo, from inside its pane
the way Claude Code's hooks do.

  - zchad-state's sequence reaches zellij: the pane is working, then needs approval, then done,
  - the status bar names the focused agent's state, the tab bar marks the tab of one elsewhere,
    and the status bar counts what needs you in other panes,
  - zchad agents lists the session with zellij's state for it,
  - zchad send refuses to type into an agent that waits on a permission dialog, and types
    (and presses Enter) otherwise,
  - zchad wait returns when the agent's turn ends,
  - zchad next goes to the pane that needs you.

usage: tests/e2e_agents.py        (zellij 0.46 on PATH; ZELLIJ_SOCKET_DIR keeps it apart)
"""
import json, os, re, stat, subprocess, sys, tempfile, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import Client, ZC_PATH, load_zc, quiet_options  # noqa: E402

NAME = "zc-agents-test"
WORK = os.path.realpath(tempfile.mkdtemp(prefix="zc-e2e-agents-"))
STATE = os.path.join(WORK, "state")
ZC = os.path.abspath(ZC_PATH)
STATE_CMD = os.path.join(HERE, "..", "bin", "zchad-state")
FIFO = os.path.join(WORK, "fifo")
SID = str(uuid.uuid4())
ZC_ENV = {"ZELLIJ_CLAUDE_STATE": STATE, "ZELLIJ_CLAUDE_CONFIG": os.path.join(WORK, "config.ini"),
          "ZELLIJ_CLAUDE_ONLY": NAME, "ZELLIJ_CLAUDE_BIN": ZC, "ZELLIJ_CLAUDE_QUIET": "3",
          "PATH": os.path.join(WORK, "bin") + ":" + os.environ["PATH"]}
results = []
zc_mod = load_zc()
if zc_mod.version_tuple() < (0, 46, 0):
    print("SKIP: zellij %s does not track agents (0.46 does)" % zc_mod.zellij_version())
    sys.exit(0)


def check(label, ok, detail=""):
    results.append((label, bool(ok)))
    print(("PASS " if ok else "FAIL ") + label + ((" -- " + str(detail)) if detail and not ok else ""), flush=True)


def write(path, text, executable=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    if executable:
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)


def zc(*args, timeout=30):
    env = dict(os.environ, **ZC_ENV)
    env["ZELLIJ_SESSION_NAME"] = NAME
    return subprocess.run([sys.executable, ZC] + list(args), env=env, capture_output=True, text=True,
                          timeout=timeout)


def config():
    # ZC_TEST_PLUGINS: another build of the plugins (the 0.42 one, say)
    plugins = os.environ.get("ZC_TEST_PLUGINS") or os.path.join(HERE, "..", "plugins", "target", "wasm32-wasip1", "release")
    cfg = os.path.join(WORK, "config.kdl")
    with open(cfg, "w") as f:
        f.write(subprocess.run(["zellij", "setup", "--dump-config"], capture_output=True, text=True).stdout)
        f.write(quiet_options() + 'theme "catppuccin-mocha"\n')
    subprocess.run([sys.executable, os.path.join(HERE, "..", "install", "patch_config.py"), cfg,
                    "--plugins", plugins], check=True)
    subprocess.run([sys.executable, os.path.join(HERE, "..", "install", "permissions.py"), "add",
                    os.path.realpath(plugins)], check=True)
    return cfg


# the stand-in: called claude, keeps its --resume, and runs zchad-state with what comes in. It is
# Python, not /bin/sh: macOS shows the environment of its own binaries to nobody (Claude Code is
# not one), and zchad reads a Claude process's ZELLIJ_PANE_ID from it
STAND_IN = """import subprocess, sys
fifo, state = sys.argv[1], sys.argv[2]
while True:
    with open(fifo) as f:
        for line in f:
            subprocess.run([state] + line.split())
"""
# a framework Python on macOS starts its Python.app over again, which drops the name: that one
APP = os.path.join(sys.base_prefix, "Resources", "Python.app", "Contents", "MacOS", "Python")
PYTHON = APP if os.path.exists(APP) else sys.executable
write(os.path.join(WORK, "bin", "claude"),
      "#!/bin/bash\nexec -a claude %s -c '%s' %s %s \"$@\"\n" % (PYTHON, STAND_IN, FIFO, STATE_CMD),
      executable=True)
os.mkfifo(FIFO)
write(ZC_ENV["ZELLIJ_CLAUDE_CONFIG"], "[git]\nfetch = off\n[remotes]\n* = pr=off fetch=off\n")
os.makedirs(STATE, exist_ok=True)
open(os.path.join(STATE, "osc7501"), "w").close()

c = Client(config(), NAME, cols=200, rows=30, cwd=WORK, env=ZC_ENV)


def tell(*words):
    # never blocks: with nobody reading (the stand-in did not start) opening fails at once
    for _ in range(20):
        try:
            fd = os.open(FIFO, os.O_WRONLY | os.O_NONBLOCK)
            break
        except OSError:
            c.pump(0.25)
    else:
        raise RuntimeError("the stand-in for Claude is not reading its fifo")
    os.write(fd, (" ".join(words) + "\n").encode())
    os.close(fd)
    c.pump(1.5)


def pane_attention(pane):
    out = json.loads(c.action("list-panes", "-a", "-j").stdout or "[]")
    for p in out:
        if not p["is_plugin"] and p["id"] == pane:
            return p["attention"]["status"], p["attention"]["detail"]["kind"]
    return None


def wait_for(what, where, secs):
    end = time.time() + secs
    while time.time() < end:
        c.pump(0.5)
        if re.search(what, where()):
            return True
    return False


try:
    c.pump(5)
    # a command pane with the stand-in by its full path: no shell, no PATH lookup that could
    # find the real Claude Code
    layout = os.path.join(WORK, "agent.kdl")
    write(layout, 'layout {\n pane size=1 borderless=true { plugin location="tab-bar"; }\n'
          ' pane command="%s" cwd="%s" { args "--resume" "%s"; }\n'
          ' pane size=1 borderless=true { plugin location="status-bar"; }\n}\n'
          % (os.path.join(WORK, "bin", "claude"), WORK, SID))
    c.action("new-tab", "--name", "agent", "--layout", layout)
    c.pump(2)
    panes = json.loads(c.action("list-panes", "-a", "-j").stdout)
    pane = [p["id"] for p in panes if not p["is_plugin"] and p.get("tab_name") == "agent"][0]
    record = os.path.join(STATE, "ui", NAME + ".json")
    known = False
    for _ in range(8):  # what a hook does: snapshot once the stand-in runs
        snap = zc("snapshot")
        known = wait_for(SID, lambda: open(record).read() if os.path.exists(record) else "", 3)
        if known:
            break
    check("the watcher knows the agent's pane", known, snap.stderr)

    tell("working")
    check("zchad-state: zellij has the pane working", pane_attention(pane) == ("Working", None),
          pane_attention(pane))
    check("status bar: the focused agent works", wait_for(r"working", lambda: c.row(-1), 5), c.row(-1))
    tell("blocked", "permission")
    check("zchad-state: the pane needs approval", pane_attention(pane) == ("NeedsYou", "Permission"),
          pane_attention(pane))
    check("status bar: needs approval", wait_for(r"needs approval", lambda: c.row(-1), 5), c.row(-1))

    rows = json.loads(zc("agents", "--json").stdout or "[]")
    mine = [r for r in rows if r["session"] == NAME and r["pane"] == pane]
    check("zchad agents: the pane, with zellij's state", mine and mine[0]["state"] == "needs approval"
          and mine[0]["session_id"] == SID, rows)

    refused = zc("send", "%s:%d" % (NAME, pane), "yes please")
    c.pump(1)
    check("zchad send: refused while a permission dialog waits",
          refused.returncode != 0 and "permission" in refused.stderr, (refused.returncode, refused.stderr))

    c.action("go-to-tab", "1")
    c.pump(1.5)
    check("tab bar: the agent's tab is marked from another tab", wait_for("", lambda: c.row(0), 5),
          c.row(0))
    check("status bar: counts what needs you elsewhere", wait_for("", lambda: c.row(-1), 5), c.row(-1))
    c.key(b"\x1ba", 1.5)  # Alt a
    check("Alt a: goes to the pane that needs you", wait_for(r"needs approval", lambda: c.row(-1), 5),
          c.row(-1))
    c.action("go-to-tab", "1")
    c.pump(1.5)
    first = [p["id"] for p in json.loads(c.action("list-panes", "-a", "-j").stdout)
             if not p["is_plugin"] and p.get("tab_name") != "agent"][0]
    nxt = subprocess.run([sys.executable, ZC, "next"], capture_output=True, text=True,
                         env=dict(os.environ, **ZC_ENV, ZELLIJ="0", ZELLIJ_SESSION_NAME=NAME,
                                  ZELLIJ_PANE_ID=str(first)))
    check("zchad next (from a pane): goes to the pane that needs you",
          wait_for(r"needs approval", lambda: c.row(-1), 5), (nxt.returncode, nxt.stderr, c.row(-1)))

    tell("working")
    c.action("go-to-tab-name", "agent")
    c.pump(1)
    sent = zc("send", "%s:%d" % (NAME, pane), "hello from zchad")
    check("zchad send: typed into the pane", sent.returncode == 0
          and wait_for(r"hello from zchad", lambda: "\n".join(c.rows()), 5), sent.stderr)

    hooks = os.path.join(STATE, "claude", SID + ".json")
    write(hooks, json.dumps({"state": "busy", "at": time.time()}))
    waiter = subprocess.Popen([sys.executable, ZC, "wait", "%s:%d" % (NAME, pane), "--timeout", "20"],
                              env=dict(os.environ, **ZC_ENV), stdout=subprocess.PIPE, text=True)
    time.sleep(1.5)
    check("zchad wait: still waiting while the turn runs", waiter.poll() is None)
    write(hooks, json.dumps({"state": "idle", "at": time.time(), "stopped": time.time()}))
    out, _ = waiter.communicate(timeout=10)
    check("zchad wait: returns when the turn ends", waiter.returncode == 0 and out.strip() == "idle",
          (waiter.returncode, out))
finally:
    c.close()
print("SUMMARY %d/%d passed" % (sum(ok for _, ok in results), len(results)))
if results and all(ok for _, ok in results):
    import shutil
    shutil.rmtree(WORK, ignore_errors=True)
else:
    print("(left for a look: %s)" % WORK)
sys.exit(0 if results and all(ok for _, ok in results) else 1)
