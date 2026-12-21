#!/bin/sh
# ZellijChad installer. Safe to run again (it updates in place).
#
#   ./install.sh               install or update
#   ./install.sh --link        symlink the scripts instead of copying (for hacking on them)
#   ./install.sh --icons plain no Nerd Font glyphs in the bars (default: nerd when the terminal has them)
#   ./install.sh --no-claude   skip the Claude Code hooks and status line
#   ./install.sh --uninstall   take everything out again
#
# Where things go (override with the variables):
#   ZELLIJ_CLAUDE_PREFIX  ~/.local           scripts in $PREFIX/bin, shell file in $PREFIX/share/zellij-claude
#   ZELLIJ_CONFIG_DIR     ~/.config/zellij   plugins in $ZELLIJ_CONFIG_DIR/plugins, config.kdl patched there
#
# Installed by Homebrew, the same script runs as `zchad setup` (same options).
set -eu

REPO=$(cd "$(dirname "$0")" && pwd)
# A package (Homebrew) brings this script along with the plugins of its release in prebuilt/ and
# a file called `packaged` that names the package's lasting path (Homebrew's opt/ link, which
# outlives upgrades). Everything is then linked there instead of copied, so upgrading the package
# updates the commands and the plugins in place and no setup has to run again.
PACKAGED_BY= PACKAGED_ROOT=
if [ -f "$REPO/packaged" ]; then
    . "$REPO/packaged"
    REPO=${PACKAGED_ROOT:-$REPO}
fi
PREFIX=${ZELLIJ_CLAUDE_PREFIX:-$HOME/.local}
BIN=$PREFIX/bin
SHARE=$PREFIX/share/zellij-claude
ZDIR=${ZELLIJ_CONFIG_DIR:-$HOME/.config/zellij}
PLUGINS=$ZDIR/plugins
CONFIG=${ZELLIJ_CONFIG_FILE:-$ZDIR/config.kdl}
OWN_CONFIG=${XDG_CONFIG_HOME:-$HOME/.config}/zellij-claude/config.ini
STATE=$HOME/.local/state/zellij-claude
RELEASE=https://github.com/Eric-Jalal/ZellijChad/releases/latest/download
# the bars made for zellij 0.42 (the release-0.42 branch)
RELEASE_042=https://github.com/Eric-Jalal/ZellijChad/releases/download/v0.3.1
TESTED=0.46.1
WASM="status-bar tab-bar zc-helper"

LINK=0 CLAUDE=1 UNINSTALL=0 ICONS=
while [ $# -gt 0 ]; do
    case $1 in
        --link) LINK=1 ;;
        --no-claude) CLAUDE=0 ;;
        --uninstall) UNINSTALL=1 ;;
        --icons) shift; ICONS=${1:-} ;;
        --icons=*) ICONS=${1#--icons=} ;;
        -h|--help) sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
    shift
done
[ -n "$PACKAGED_BY" ] && LINK=1

say() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m==>\033[0m %s\n' "$*" >&2; }

command -v python3 >/dev/null || { echo "python3 is required" >&2; exit 1; }
command -v zellij >/dev/null || { echo "zellij is required (https://zellij.dev)" >&2; exit 1; }

HOOK="$BIN/zchad hook"
# the hook that guards a session's memory runs before every tool call: it is a shell test that
# leaves at once unless some session has its memory switched off or moved
GUARD="[ -e $STATE/memory/restricted ] || exit 0; exec $BIN/zchad hook"
LINE="$BIN/zchad statusline"
# what the Claude session in a pane is doing, told to zellij 0.46 (see bin/zchad-state)
AGENT="$BIN/zchad-state"
ZSHRC=${ZDOTDIR:-$HOME}/.zshrc
SOURCE_LINE="[ -f \"$SHARE/zellij-claude.zsh\" ] && source \"$SHARE/zellij-claude.zsh\"  # zellij-claude"

# ------------------------------------------------------------------ helpers (python, no deps)

claude_settings() {  # add|remove
    [ -f "$HOME/.claude/settings.json" ] || [ "$1" = add ] || return 0
    mkdir -p "$HOME/.claude"
    [ -f "$HOME/.claude/settings.json" ] && cp "$HOME/.claude/settings.json" "$HOME/.claude/settings.json.bak-zellij-claude"
    python3 - "$1" "$HOOK" "$GUARD" "$LINE" "$AGENT" <<'EOF'
import json, pathlib, sys
mode, hook, guard, line, agent = sys.argv[1:6]
p = pathlib.Path.home() / ".claude/settings.json"
d = json.loads(p.read_text()) if p.exists() and p.read_text().strip() else {}
hooks = d.setdefault("hooks", {})
OURS_HOOK = ("zchad hook", "zellij-claude hook")
OURS_LINE = ("zchad statusline", "zellij-claude statusline")


def state(*words):
    return agent + " " + " ".join(words)


# per event: zchad's own hook, and what the session is doing now for zellij (zchad-state)
ours = {"SessionStart": [hook, state("idle")], "UserPromptSubmit": [hook, state("working")],
        "Notification": [hook], "Stop": [hook, state("done")], "SessionEnd": [hook, state("clear")],
        "PreToolUse": [guard], "PostToolUse": [state("working")],
        "PostToolUseFailure": [state("working")], "PermissionRequest": [state("blocked", "permission")],
        "PermissionDenied": [state("working")], "Elicitation": [state("blocked", "question")],
        "ElicitationResult": [state("working")], "StopFailure": [state("error")]}


def is_ours(command):
    # "zchad hook" ("zellij-claude hook" before the rename) and zchad-state, whatever version wrote them
    return command.endswith(OURS_HOOK) or "/zchad-state " in command


for ev in set(ours) | set(hooks):
    groups = hooks.setdefault(ev, [])
    for g in groups:
        g["hooks"] = [h for h in g.get("hooks", []) if not is_ours(h.get("command", ""))]
    groups[:] = [g for g in groups if g.get("hooks")]
    if mode == "add" and ev in ours:
        for command in ours[ev]:
            timeout = 5 if "/zchad-state " in command else 10
            groups.append({"hooks": [{"type": "command", "command": command, "timeout": timeout}]})
    if not groups:
        del hooks[ev]
if not hooks:
    del d["hooks"]
# the status line only where there is none: an existing one is the user's
current = (d.get("statusLine") or {}).get("command", "")
if mode == "add" and "statusLine" not in d:
    d["statusLine"] = {"type": "command", "command": line}
elif mode == "remove" and current.endswith(OURS_LINE):
    del d["statusLine"]
elif mode == "add" and not current.endswith(OURS_LINE) and "zellij-claude" not in current and "zchad" not in current:
    print("keep")
p.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
EOF
}

zshrc() {  # add|remove
    touch "$ZSHRC"
    python3 - "$1" "$ZSHRC" "$SOURCE_LINE" <<'EOF'
import re, sys
mode, path, line = sys.argv[1:4]
text = open(path).read()
# an earlier, inline version of the wrapper
text = re.sub(r"\n?# Before attaching, point every Claude pane of a dead.*?\n    command zellij \"\$@\"\n\}\n",
              "\n", text, flags=re.S)
text = "".join(l for l in text.splitlines(True) if not l.rstrip().endswith("# zellij-claude"))
text = text.rstrip("\n") + "\n" if text.strip() else ""
if mode == "add":
    text += "\n" + line + "\n"
open(path, "w").write(text)
EOF
}

install_file() {  # src dest
    mkdir -p "$(dirname "$2")"
    if [ "$LINK" = 1 ]; then ln -sf "$1" "$2"; else cp "$1" "$2.zc-new" && mv "$2.zc-new" "$2"; fi
}

# Nerd Font glyphs: Ghostty, kitty and WezTerm draw them without a patched font; elsewhere an
# installed Nerd Font is taken as a sign that the terminal uses one.
pick_icons() {
    case "${TERM_PROGRAM:-}:${TERM:-}" in
        ghostty:*|WezTerm:*|*:xterm-kitty|*:xterm-ghostty) echo nerd; return ;;
    esac
    if command -v fc-list >/dev/null 2>&1 && fc-list 2>/dev/null | grep -qi "nerd"; then echo nerd; return; fi
    if ls "$HOME/Library/Fonts" 2>/dev/null | grep -qi "nerd"; then echo nerd; return; fi
    echo plain
}

# ------------------------------------------------------------------ uninstall

if [ "$UNINSTALL" = 1 ]; then
    [ -f "$CONFIG" ] && python3 "$REPO/install/patch_config.py" "$CONFIG" --remove && say "config.kdl restored"
    claude_settings remove && say "Claude Code hooks removed"
    python3 "$REPO/install/permissions.py" remove "$PLUGINS"
    zshrc remove && say "zsh line removed from $ZSHRC"
    [ -x "$BIN/zchad" ] && "$BIN/zchad" stop-watch 2>/dev/null || true
    rm -f "$BIN/zchad" "$BIN/zellij-claude" "$BIN/zchad-state" "$BIN/claude-resume"
    for p in $WASM; do rm -f "$PLUGINS/$p.wasm"; done
    rm -rf "$SHARE"
    say "ZellijChad removed (its state stays in $STATE, its settings in $OWN_CONFIG)"
    [ "$PACKAGED_BY" = homebrew ] && say "the commands themselves go with: brew uninstall zellijchad"
    exit 0
fi

# ------------------------------------------------------------------ install

ZV=$(zellij --version | awk '{print $NF}')
# a zellij plugin runs only on the zellij version it was built for
case $ZV in
    0.46.*) BARS=current ;;
    0.4[7-9].*|0.[5-9]*|[1-9]*)
        BARS=current
        warn "zellij $ZV: ZellijChad is tested with $TESTED; if the bars do not show, tell us" ;;
    0.42.*)
        BARS=v0.3.1
        warn "zellij $ZV: installing the bars made for 0.42 (ZellijChad 0.3.1)."
        warn "what each Claude Code session is doing shows in the bars with zellij 0.46" ;;
    *) echo "zellij $ZV is not supported: ZellijChad needs zellij 0.46 (or 0.42, with the bars of ZellijChad 0.3.1)" >&2
       exit 1 ;;
esac
case "$ICONS" in
    "") ICONS=$(pick_icons) ;;
    nerd|plain) ;;
    *) echo "--icons takes nerd or plain" >&2; exit 2 ;;
esac

install_file "$REPO/bin/zchad" "$BIN/zchad"
# the name the project started under: hooks, plugins and shell lines of earlier installs call it
ln -sf zchad "$BIN/zellij-claude.zc-new" && mv -f "$BIN/zellij-claude.zc-new" "$BIN/zellij-claude"
install_file "$REPO/bin/zchad-state" "$BIN/zchad-state"
install_file "$REPO/bin/claude-resume" "$BIN/claude-resume"
install_file "$REPO/shell/zellij-claude.zsh" "$SHARE/zellij-claude.zsh"
install_file "$REPO/config.example.ini" "$SHARE/config.example.ini"
say "scripts in $BIN"

if [ ! -f "$OWN_CONFIG" ]; then
    mkdir -p "$(dirname "$OWN_CONFIG")"
    sed "s/^icons = nerd$/icons = $ICONS/" "$REPO/config.example.ini" > "$OWN_CONFIG"
    say "settings in $OWN_CONFIG (icons: $ICONS)"
else
    ICONS=$(sed -E -n 's/^icons *= *(nerd|plain) *$/\1/p' "$OWN_CONFIG" | head -1)
    ICONS=${ICONS:-nerd}
    say "settings kept: $OWN_CONFIG"
fi

sha256() {
    if command -v shasum >/dev/null; then shasum -a 256 "$1"; else sha256sum "$1"; fi | awk '{print $1}'
}

# downloads the plugins of a release and checks them against its SHA256SUMS
fetch_plugins() {  # release URL
    command -v curl >/dev/null || { echo "curl is required to download the plugins" >&2; exit 1; }
    sums=$(curl -fsSL "$1/SHA256SUMS") || { echo "could not download $1/SHA256SUMS" >&2; exit 1; }
    for p in $WASM; do
        if ! curl -fsSL "$1/$p.wasm" -o "$PLUGINS/$p.wasm.zc-new"; then
            rm -f "$PLUGINS/$p.wasm.zc-new"
            echo "could not download $p.wasm; install Rust and run: rustup target add wasm32-wasip1" >&2
            exit 1
        fi
        want=$(printf '%s\n' "$sums" | awk -v f="$p.wasm" '$2 == f || $2 == "*" f {print $1}')
        if [ -z "$want" ] || [ "$(sha256 "$PLUGINS/$p.wasm.zc-new")" != "$want" ]; then
            rm -f "$PLUGINS/$p.wasm.zc-new"
            echo "$p.wasm does not match the release's SHA256SUMS; nothing installed" >&2
            exit 1
        fi
    done
    for p in $WASM; do mv "$PLUGINS/$p.wasm.zc-new" "$PLUGINS/$p.wasm"; done
}

mkdir -p "$PLUGINS"
# the plugins a package brought along, one folder per zellij they run on
case $BARS in
    v0.3.1) PREBUILT=$REPO/prebuilt/zellij-0.42 ;;
    *) PREBUILT=$REPO/prebuilt/zellij-0.46 ;;
esac
if [ -f "$PREBUILT/zc-helper.wasm" ]; then
    say "the plugins that came with the package (${PREBUILT##*/})"
    for p in $WASM; do install_file "$PREBUILT/$p.wasm" "$PLUGINS/$p.wasm"; done
elif [ "$BARS" = v0.3.1 ]; then
    say "downloading the 0.42 plugins of ZellijChad 0.3.1"
    fetch_plugins "$RELEASE_042"
elif command -v cargo >/dev/null && rustup target list --installed 2>/dev/null | grep -q wasm32-wasip1; then
    say "building the plugins (cargo, wasm32-wasip1)"
    (cd "$REPO/plugins" && ZELLIJ_CLAUDE_BIN="$BIN/zellij-claude" cargo build --release --target wasm32-wasip1 --quiet)
    for p in $WASM; do
        cp "$REPO/plugins/target/wasm32-wasip1/release/$p.wasm" "$PLUGINS/$p.wasm.zc-new"
        mv "$PLUGINS/$p.wasm.zc-new" "$PLUGINS/$p.wasm"
    done
else
    say "downloading the prebuilt plugins (no Rust wasm32-wasip1 toolchain here)"
    fetch_plugins "$RELEASE"
fi
say "plugins in $PLUGINS"

python3 "$REPO/install/permissions.py" add "$PLUGINS"
say "plugin permissions granted"

if [ -f "$CONFIG" ]; then
    cp "$CONFIG" "$CONFIG.bak-zellij-claude"
else
    mkdir -p "$(dirname "$CONFIG")"
    zellij setup --dump-config > "$CONFIG"
fi
python3 "$REPO/install/patch_config.py" "$CONFIG" --plugins "$PLUGINS" --icons "$ICONS"
say "config.kdl patched (backup: $CONFIG.bak-zellij-claude)"

if [ "$CLAUDE" = 1 ] && [ -d "$HOME/.claude" ]; then
    kept=$(claude_settings add)
    say "Claude Code hooks added to ~/.claude/settings.json"
    if [ "$kept" = keep ]; then
        warn "your Claude Code status line is kept; to show branch, pull request and memory in it, add"
        warn "    \$($BIN/zchad segment \"\$dir\" \"\$session_id\")   to its script"
    fi
fi

zshrc add
say "zsh: $ZSHRC sources $SHARE/zellij-claude.zsh"

"$BIN/zchad" restart-watch
say "watcher running"

cat <<EOF

  ZellijChad is installed. Open a new terminal (or: source $ZSHRC), then

    zellij               pick or name a session (every session has a name)
    Alt g                the pane's menu: branch, pull request, update from the base branch, memory
    Ctrl p  u / g / m    reopen the last closed pane / the menu / Claude's memory on or off
    Ctrl t  u            reopen the last closed tab
    Alt u                reopen whatever you closed last
    Alt a                the pane that needs you, in any session (zellij 0.46)
    zchad agents         every Claude session: where, what it does, branch, pull request
    zchad status         the branch here, its pull request, what an update would do
    claude-resume        open any Claude Code conversation where it lived

  Settings: $OWN_CONFIG  (auto-update is off until you turn it on there or in the menu)

  Sessions that are running keep their old bars until they restart once (Ctrl q, then
  zellij attach <name>: their Claude panes resume). New Claude sessions get the new hooks.

EOF
if [ "$PACKAGED_BY" = homebrew ]; then
    cat <<EOF
  Installed with Homebrew: brew upgrade zellijchad updates the commands and the plugins in
  place, nothing to run again (do run zchad setup again after zellij moves to a new minor
  version). Before brew uninstall zellijchad, run zchad setup --uninstall.

EOF
fi
