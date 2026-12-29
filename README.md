<div align="center">

# ZellijChad

**zellij with bars that know your branch, your pull request and what every Claude Code session is doing. And sessions that survive anything.**

[Website](https://zellijchad.dev) · [Install](#install) · [The bars](#the-bars) · [Agents](#agents) · [Git](#git-branch-pull-request-staying-up-to-date) · [Claude Code](#claude-code) · [Keys](#keys)

[![zellij 0.46](https://img.shields.io/badge/zellij-0.46-a6e3a1?style=flat-square&labelColor=1e1e2e)](https://zellij.dev)
[![Claude Code](https://img.shields.io/badge/Claude_Code-resumes-cba6f7?style=flat-square&labelColor=1e1e2e)](https://docs.anthropic.com/en/docs/claude-code)
[![plugins](https://img.shields.io/badge/plugins-Rust_%E2%86%92_WASM-fab387?style=flat-square&labelColor=1e1e2e)](plugins)
[![macOS](https://img.shields.io/badge/macOS-tested-89b4fa?style=flat-square&labelColor=1e1e2e)](#compatibility)
[![license](https://img.shields.io/badge/license-MIT-f9e2af?style=flat-square&labelColor=1e1e2e)](LICENSE)

<img src="docs/hero.png" alt="zellij with ZellijChad: a tab bar where tab api shows a working agent, tab web a conflict and an agent that needs approval, tab docs an agent that is done; a Claude Code pane; a status bar with the mode, the folder, the agent working, the branch, how far it is behind main and the pull request" width="900">

<sub>A real session, painted by <a href="tools/screenshots.py">tools/screenshots.py</a>. The colours come from your zellij theme (here catppuccin-mocha).</sub>

</div>

---

## What you get

| | Plain zellij | With ZellijChad |
|---|---|---|
| Ten Claude sessions in ten tabs | Which one is waiting for you? | **Each tab shows its agents:** working, **needs approval**, done since you looked, failed. The status bar counts what needs you in every other session, and <kbd>Alt</kbd> <kbd>a</kbd> takes you there |
| One agent should hand work to another | Copy and paste between panes | `zchad agents` lists them all, `zchad send` types a prompt into one, `zchad wait` waits for its turn to end |
| The machine reboots, or the zellij server crashes | Tabs come back; every command pane waits for Enter and **Claude Code starts a brand new conversation** | Every Claude pane runs `claude --resume <its id>` and carries on |
| You close a pane or a tab by mistake | Gone | **`Ctrl p u`** / **`Ctrl t u`** / **`Alt u`** brings it back, same place, same directory |
| The status bar | Key hints | The mode as a block, then **the pane's folder, its agent's state, branch, changes and pull request**, flat key hints, Claude's memory |
| Your branch falls behind `main` | You find out at merge time | `↓3 behind main` in the bar; with auto-update on it is **rebased or merged by itself** when that is safe |
| The branch or its pull request conflicts with `main` | You find out at merge time | A red warning in the status bar **and on the tab**, in every session |
| A Claude session should not use its memory | Edit settings, restart | **`Ctrl p m`**: off for that session only |
| You run `zellij` | A random name like `adept-salamander` | It lists your sessions and **asks for a name** |
| A busy session on macOS | Can die with `Too many open files (os error 24)` | The server starts with a high limit |

## Install

With [Homebrew](https://brew.sh):

```sh
brew install eric-jalal/tap/zellijchad
zchad setup
```

Or from a clone:

```sh
git clone https://github.com/Eric-Jalal/ZellijChad
cd ZellijChad
./install.sh
```

Then open a new terminal. Sessions that are already running pick the new bars up when they restart once (`Ctrl q`, then `zellij attach <name>`: their Claude panes resume).

**With Homebrew** the formula ([Eric-Jalal/homebrew-tap](https://github.com/Eric-Jalal/homebrew-tap)) installs the commands, the plugins of the release (checked against the formula's sha256) and zellij. Homebrew may not touch your home directory, so `zchad setup` does the rest: it is `./install.sh` with the same options, and it links everything to Homebrew's copy. `brew upgrade zellijchad` then updates the commands and the plugins in place, with nothing to run again. Run `zchad setup` again when zellij moves to a new minor version, and `zchad setup --uninstall` before `brew uninstall zellijchad`. One thing to know: if Homebrew installed your zellij and it is older than 0.46, `brew install` upgrades it, and the new zellij cannot attach to sessions that the old one still runs. Finish those first, or keep the old zellij with `brew install --ignore-dependencies eric-jalal/tap/zellijchad`.

**Needs:** zellij 0.46, Python 3, zsh, git 2.38 or newer for the conflict forecast. The [GitHub CLI](https://cli.github.com) is used for pull requests when it is there. From a clone, Rust with `rustup target add wasm32-wasip1` builds the three plugins locally; without it the installer downloads them from the [latest release](https://github.com/Eric-Jalal/ZellijChad/releases/latest) and checks them against its `SHA256SUMS`.

**Still on zellij 0.42?** The installer gives you the bars made for 0.42 ([ZellijChad 0.3.1](https://github.com/Eric-Jalal/ZellijChad/releases/tag/v0.3.1): the same look, flat edges and Octicons included) with everything else of this version. The agent states in the bars need zellij 0.46. zellij 0.43 to 0.45 are not supported.

**Icons:** GitHub's [Octicons](https://primer.style/octicons/), from a Nerd Font, when the terminal has them (Ghostty, kitty and WezTerm do, without a patched font), plain Unicode otherwise. `./install.sh --icons plain` or `icons = plain` in the settings decides.

<details>
<summary><b>What the installer changes</b> (all of it undone by <code>./install.sh --uninstall</code>)</summary>

| Where | What |
|---|---|
| `~/.local/bin/` | `zchad`, `zchad-state`, `claude-resume`, and `zellij-claude`, a link to `zchad` under the name the project started with. With Homebrew these are links to its copy |
| `~/.config/zellij/plugins/` | `status-bar.wasm`, `tab-bar.wasm` (the bars), `zc-helper.wasm` (runs the keys in the background). With Homebrew, links to the plugins in its copy |
| `~/.config/zellij/config.kdl` | the keys, the two bar aliases, the helper, `serialization_interval 1`, `on_force_close "detach"`. Every change sits between `// >>> zellij-claude` and `// <<< zellij-claude`; a line it replaces is kept and restored on uninstall. Your own bindings win: a key that is taken is left alone. A backup is saved as `config.kdl.bak-zellij-claude` |
| `~/.config/zellij-claude/config.ini` | the settings, written once from [config.example.ini](config.example.ini) and never overwritten |
| zellij's `permissions.kdl` | grants the plugins their permissions up front, so no question appears in a one-line bar |
| `~/.claude/settings.json` | hooks: `zchad hook` on `SessionStart`, `Stop`, `SessionEnd`, `UserPromptSubmit` and `Notification`, a `PreToolUse` guard that is a shell test unless some session's memory is switched off, and `zchad-state` on the events that change what a session is doing. A status line if you have none. Skip all with `--no-claude` |
| `~/.zshrc` | one `source` line for the `zellij` wrapper |

Options (for `./install.sh` and `zchad setup` alike): `--link` symlinks the scripts (for hacking on them), `--icons nerd|plain`, `--no-claude`, `--uninstall`. Paths follow `ZELLIJ_CLAUDE_PREFIX` and `ZELLIJ_CONFIG_DIR`.
</details>

## The bars

The status bar, left half and right half of a wide terminal:

<img src="docs/status-left.png" alt="status bar, left: NORMAL, the folder api, the agent working, branch feat/refunds, 3 behind main, 1 to push, pull request 128 with green checks" width="640">

<img src="docs/status-right.png" alt="status bar, right: the mode keys under Ctrl, the direct keys under Alt, marks for an agent that needs you and one that is done in other tabs, a warning count, memory on" width="900">

| You see | It means |
|---|---|
| a coloured block: `NORMAL`, `PANE`, `LOCKED` … | the mode, in the mode's colour (the session's name in the tab bar takes the same colour) |
| `api` | the folder or repository the focused pane works in |
| `working`, `needs approval`, `has a question`, `failed` | what the agent in the focused pane is doing ([Agents](#agents)) |
| `feat/refunds` | the branch (`@a1b2c3d` when detached) |
| `↓3 behind main` | three commits behind its base: the pull request's base branch, else the default branch |
| `↑1 to push` `↓2 to pull` | against the branch's own copy on the remote |
| `+2` `~1` `?1` | staged, changed, untracked files |
| `#128` then a check, a cross or a dot | the pull request and its checks (the dot: still running); `approved`, `changes requested`, `draft`, `merged` |
| red `conflicts with main` | bringing the base in would conflict (nothing is touched), or the pull request says so |
| `rebased 2m ago` | ZellijChad just brought the branch up to date |
| `auto` | auto-update is on for this repository |
| a bell, a check, a cross at the right | agents that need you, are done or failed in other panes and sessions, with a count |
| `memory on` / `memory off` | the memory of the Claude session in the pane |

When the terminal is narrow the least important pieces go first: file counts, then the long labels, then the direct keys. How the pane stands (the branch, the pull request and its checks, the agent's state, warnings) stays.

Inside a mode the bar shows that mode's keys, as zellij does:

<img src="docs/status-pane.png" alt="status bar in pane mode: n new, arrows move focus, x close, u reopen, g git, m memory, c rename, f fullscreen, w floating" width="900">

A conflict, in the status bar and as a mark on its tab:

<img src="docs/status-conflict.png" alt="status bar: branch fix/header, conflicts with main in red" width="640">

<img src="docs/tabs.png" alt="tab bar: the session dev, tab 1 api with a working agent, tab 2 web with a conflict and an agent that needs approval, tab 3 docs with an agent that is done" width="480">

Marks behind a tab's name: a bell (an agent there needs you), a check (one finished since you last looked), a cross (one failed), a sparkle (one is working), a count when there is more than one, and a red warning for git (a conflict, a rebase left half done, a failed update).

**Edges.** The blocks end flat by default, where their cells end, so the bars look the same in every terminal. `edges = round`, `slant` or `arrow` in the settings gives them Powerline caps; some terminals draw those a pixel short of the cell (Ghostty 1.1 does), which shows as a notch.

## Agents

zellij 0.46 tracks what every pane needs: it marks panes, rolls the marks up to tabs and sessions, keeps an inbox and sends desktop notifications. Programs tell it their state with a short escape sequence (OSC 7501). Claude Code does not send it, so ZellijChad does it for Claude Code: `zchad-state`, a few lines of `sh`, runs from Claude Code's hooks and tells zellij on the pane's own terminal:

| Claude Code | zellij hears |
|---|---|
| you send a prompt, a tool finishes | working |
| a permission dialog opens | needs approval |
| it asks you something | has a question |
| the turn ends | done (until you look at the pane) |
| the turn fails | failed |

From there it is everywhere at once: the status bar, the tab bar, zellij's own frame markers, inbox and notifications.

- <kbd>Alt</kbd> <kbd>a</kbd> goes to the pane that needs you, in whichever session it is. The status bar shows the key while something does.
- `zchad agents` lists every Claude Code session in every running zellij session: where it is, what it does, its branch and pull request. `--json` for scripts and for other agents.

  ```text
  PANE     TAB      STATE           BRANCH              PR        WHERE
  work:12  api      needs approval  feat/refunds ↓3     #128 ✓   ~/code/api
  work:15  web      working         fix/header                   ~/code/web
  eric:3   docs     done            main                         ~/code/docs
  ```

- `zchad send work:15 "run the tests again"` types into an agent's pane and presses Enter. It refuses while that pane waits on a permission dialog, because the text could answer it; `--force` if you mean it.
- `zchad wait work:15` returns when the agent's turn ends or it asks something (`--until idle|blocked|any`, `--timeout`). It reads the hooks' state files, so a script or another agent can wait on one without asking zellij anything on a timer.
- `zchad next` is <kbd>Alt</kbd> <kbd>a</kbd> from a shell.

The idea of a terminal that knows what its agents are doing comes from [herdr](https://github.com/ogulcancelik/herdr). ZellijChad brings it to zellij, on zellij's own tracking, next to the git side.

## Git: branch, pull request, staying up to date

For every pane, ZellijChad works out the repository it is in and keeps a small record of it: status, how the branch stands against its base, and whether bringing the base in would conflict. That last answer comes from `git merge-tree --write-tree`, which merges in memory and never touches the work tree. Background reads take no git locks, so they do not get in the way of the git commands you or Claude run.

A Claude Code session that was started in a folder above several repositories shows the one it works in: the newest file it wrote, else the newest directory a command ran in.

**Pull requests** come from the GitHub CLI: number, state, checks, review, and whether GitHub sees a conflict.

**Auto-update** is off until you turn it on (`update = auto` in the settings, or `Alt g` then `a` for one repository). Then a branch that is behind its base is brought up to date by itself:

- fast-forwarded when it has no commits of its own,
- **rebased** when it was never pushed,
- **merged** when it is already on the remote, so published commits are not rewritten.

It only ever happens when the work tree has no uncommitted changes, the base comes in without a conflict, no rebase or merge is under way, the branch has stood still for a few seconds and no Claude is at work in that tree. The tip from before is kept in `refs/zellij-claude/backup/<branch>` and `zchad undo` puts it back. A failed attempt is aborted and leaves the branch as it was. Nothing is ever pushed.

A Claude session working in the tree is told on its next prompt that the branch moved (and when the branch starts to conflict), so it reads files again instead of trusting what it saw before.

### The pane menu: `Alt g`

<img src="docs/menu.png" alt="the pane menu: branch, standing against origin/main, changes, pull request, auto-update, memory, and the keys u update, a auto-update, f fetch, o open the pull request, m memory, s send memory to git, p choose where memory lives" width="700">

`u` fetches and updates now, `a` steps auto-update through off, auto, rebase, merge for this repository, `f` fetches, `o` opens the pull request (or the page that creates one), `z` undoes the last update.

### Two GitHub accounts on one machine

Which repository is asked with which command, fetched or updated is set per remote, by the host as the remote URL writes it. An ssh host alias tells accounts apart:

```ini
[remotes]
# git@github.com-work:acme/app.git  ->  github.com-work/acme/app
github.com-work/* = pr=gh-work update=off
github.com/me/*   = update=auto
*                 = pr=off fetch=off
```

The first matching line wins. `pr=` names the GitHub CLI command that answers (a wrapper that runs `gh` as another account, for example), `pr=off` asks nobody, `fetch=off` keeps ZellijChad off the network for those repositories.

## Claude Code

- **Sessions resume.** After a crash or a reboot every Claude pane runs `claude --resume <its id>` in the directory the conversation started in. A closed Claude pane comes back the same way.
- **You see who needs you.** See [Agents](#agents). On zellij 0.42 the tab marks come from the hooks' state files instead: working, asking, done since you last looked.
- **Memory per session.** `Ctrl p` `m` switches the memory of the Claude session in the pane off or on. Off means off for that session only: a hook refuses its reads and writes of Claude Code's memory files and of memory servers, the session is told so, and a resume starts Claude Code with `autoMemoryEnabled: false`. Other sessions are not touched.
- **Memory where you want it.** `Alt g` then `p` lists what the session can keep its memory in: Claude Code's own memory files, and what it is connected to (MCP servers of every scope, enabled plugins). Choosing one closes the others for that session.
- **Memory to a git remote.** `zchad memory remote <url>` makes the memory directory its own repository; after a turn that changed it, it is committed and pushed. A command of your own does the sending when you name one under `[memory.sync]`. `Alt g` then `s` switches that off for one session.
- **The status line inside Claude Code** shows the same branch, standing and pull request. The installer sets it when you have none; in your own script it is one call: `zchad segment "$dir" "$session_id"`.

## Keys

| Key | Does |
|---|---|
| <kbd>Alt</kbd> <kbd>a</kbd> | the pane that needs you, in any session (zellij 0.46) |
| <kbd>Alt</kbd> <kbd>g</kbd> | the pane's menu: branch, pull request, update, auto-update, memory |
| <kbd>Ctrl</kbd> <kbd>p</kbd> then <kbd>g</kbd> | the same menu |
| <kbd>Ctrl</kbd> <kbd>p</kbd> then <kbd>m</kbd> | the memory of the Claude session in this pane: off or on |
| <kbd>Ctrl</kbd> <kbd>p</kbd> then <kbd>u</kbd> | reopen the last closed **pane** (closing a tab's only pane counts) |
| <kbd>Ctrl</kbd> <kbd>t</kbd> then <kbd>u</kbd> | reopen the last closed **tab**, with its splits, sizes and directories, at its old position |
| <kbd>Alt</kbd> <kbd>u</kbd> | reopen **whatever you closed last** |

The status bar shows them, as it shows every other key. What comes back from a reopen: Claude panes resume their conversation, shells open in the directory they were in, other commands (`npm run dev`, a log tail …) come back paused until you press <kbd>Enter</kbd>. The last 30 closes per session are remembered; `zchad closed` lists them.

## Sessions always have a name

```text
$ zellij
zellij sessions
  1) api [Created 2days 4h ago]
  2) notes [Created 6days ago] (EXITED - attach to resurrect)
session (number or name): work
```

Pick a number to attach (or resurrect), or type a new name. `zellij -l compact` asks too. `zellij attach x`, `zellij -s x` and every `zellij action …` work as before.

## Settings

`~/.config/zellij-claude/config.ini`, read again whenever it changes. [config.example.ini](config.example.ini) explains every line; the short of it:

```ini
[ui]
icons = nerd            # or plain
edges = flat            # or round, slant, arrow

[git]
update = off            # off | auto | rebase | merge
fetch = on
fetch_every = 300       # seconds
pr_every = 120

[remotes]
# <host>/<owner>/<repo> pattern = pr=<command>|off  fetch=on|off  update=off|auto|rebase|merge

[memory.sync]
# <memory directory> = <command that sends it to its git remote>
```

`zchad config` prints what is in effect.

## How it works

```mermaid
flowchart LR
    subgraph live["While you work"]
        H["Claude Code hooks"] --> S["snapshot<br/>pane → conversation"]
        H --> ST["zchad-state<br/>OSC 7501 on the pane"]
        ST --> Z["zellij's attention:<br/>panes, tabs, sessions, inbox"]
        W["watcher<br/>zellij's session files, once a second"] --> C["closed panes and tabs"]
        W --> G["per work tree: status, base,<br/>conflict forecast, pull request"]
        G --> U["update when safe<br/>(fast-forward, rebase, merge)"]
        G --> B["status bar · tab bar"]
        Z --> B
        G --> L["Claude Code status line"]
    end
    subgraph back["Coming back"]
        A["zellij attach work"] --> F["fix the saved layout:<br/>claude → claude --resume id"]
        F --> R["conversations resume"]
        K["Alt g · Ctrl p u · Alt u …"] --> P["zc-helper plugin → zchad"]
    end
    S --> F
    S --> B
    C --> P
```

- **`zchad`** is one Python file, no dependencies. Claude Code hooks tell it which conversation runs in which pane; it matches panes to zellij's saved layout by geometry.
- **`zchad-state`** is plain `sh`, run by the hooks that change what a session is doing (a prompt, a finished tool, a permission dialog, the end of a turn). A hook has no terminal of its own, so it writes to the terminal of the Claude process it belongs to. It takes a few milliseconds and does nothing outside zellij or on a zellij that does not read the sequence.
- **Before you attach** to a dead session, the shell wrapper runs `zchad sync`: the saved layout is rewritten so each Claude pane starts with `--resume`, and zellij's own bars are pointed at the new ones.
- **The watcher** (`zchad watch`, one per machine, started on demand, exits when no session runs, restarts itself after an upgrade) reads zellij's session files once a second. One thread remembers what was closed and revives a session that came back without the fix. A second keeps the work tree records and leaves what the bars show in a small file per session, in the directory zellij gives its plugins as `/tmp`; the bar on screen reads it once a second. Agent states do not wait for that: zellij hands them to the bars the moment they change. Slow work (fetch, the GitHub CLI, an update) runs in a small pool so nothing waits for it.
- **No periodic zellij calls.** The watcher reads zellij's files and writes its own. It calls the zellij CLI only for what a key or a command asks for (reopen, the menu, `zchad agents`), for a revive after a crash, and once for a session that has no saved layout yet. An earlier build piped the bars' data in with `zellij pipe` every few seconds, and a session with 46 panes froze under it: every CLI call is a client that connects and leaves, and zellij touches its panes for each.
- **Three small WASM plugins.** `status-bar` and `tab-bar` draw the bars; the status bar reads the keymap with code taken from zellij's own status bar (`plugins/status-bar/src/keys.rs`). The status bar redraws when the mode, the focus, the focused agent or the data changes, not on every cursor move. `zc-helper` receives the keys (`MessagePlugin`) and runs `zchad` on the host, so nothing flashes on screen.

## Keeping up with zellij

ZellijChad is not a fork of zellij. It runs on the zellij you have installed. The bars started as copies of zellij's status bar and tab bar; since zellij 0.46 merged its bars into one shared plugin, ZellijChad keeps only the part that reads the keymap. They are kept in step like this:

- The branch [`vendor/zellij`](https://github.com/Eric-Jalal/ZellijChad/tree/vendor/zellij) holds zellij's untouched bar plugins, one commit per release, and `plugins/UPSTREAM` names the release ours follow.
- `tools/upstream.py` says which release that is and what zellij's latest is. `tools/upstream.py diff` shows what zellij changed in its bars since, with the full diff of the files `keys.rs` comes from. After the port (carry what matters into `keys.rs`, move the plugins to the new `zellij-tile`, run the tests against that zellij), `tools/upstream.py record` puts the release on the vendor branch and notes it in `plugins/UPSTREAM`.
- A weekly check opens an issue here when zellij publishes a release.

Where it stands: ZellijChad follows **zellij 0.46.1**, the latest release.

## Commands

```text
zchad agents [--json]     every Claude Code session: where, what it does, branch, pull request
zchad send TARGET TEXT    type into an agent's pane and press Enter (TARGET: [SESSION:]PANE)
zchad wait TARGET         until the agent's turn ends or it asks something
zchad next                the pane that needs you, in any session
zchad status [DIR]        branch, standing, pull request, what an update would do
zchad update [DIR]        fetch, then fast-forward, rebase or merge the base in, if that is safe
zchad undo [DIR]          put the branch back where it was before the last update
zchad auto MODE [DIR]     off | auto | rebase | merge, for this repository
zchad memory [on|off]     show or switch a session's memory (--session NAME --pane ID, or --sid ID)
zchad memory providers    what the session can keep its memory in
zchad memory remote URL   make the memory directory a git repository with this remote
zchad check               dry run: what a resurrection would resume, pane by pane
zchad closed [NAME]       what can be reopened
zchad revive NAME         put a session's held Claude panes back on their conversations now
zchad config              where the settings are and what they say
zchad setup [OPTIONS]     after brew install: wire zchad into zellij, Claude Code and zsh (--uninstall)
claude-resume [TEXT]      pick any recent Claude Code conversation and reopen it in its zellij tab
```

Everything it does is logged to `~/.local/state/zellij-claude/log`.

## FAQ

<details>
<summary><b>How do I see which Claude Code session needs me, across zellij tabs and sessions?</b></summary>

With zellij 0.46 and ZellijChad, each tab shows a bell when an agent there waits for an approval or an answer, the status bar counts what needs you in every other session, and <kbd>Alt</kbd> <kbd>a</kbd> takes you to it. `zchad agents` lists them all in a shell. Claude Code's hooks tell zellij through `zchad-state`; zellij does the rest.
</details>

<details>
<summary><b>How do I show the git branch and the pull request in zellij's status bar?</b></summary>

Plain zellij cannot: its status bar knows modes and keys, and a plugin is not told a pane's directory. ZellijChad runs a small watcher beside zellij that reads each pane's directory from zellij's session files, asks git and the GitHub CLI, and leaves the result in a file that its status bar reads.
</details>

<details>
<summary><b>Is there a zellij status bar that looks like NvChad or lualine?</b></summary>

That is what these bars are after: a mode block, a folder block, flat text, a module at the right. The edges are flat by default; rounded, slanted or arrow ones are a setting away. The colours are taken from your zellij theme, so it follows catppuccin, tokyo-night, gruvbox and the rest.
</details>

<details>
<summary><b>The slanted or rounded edges show a notch at the top</b></summary>

Those edges are Powerline glyphs, and the terminal has to draw them exactly as tall as the cell. Some draw them a pixel short (Ghostty 1.1 does, with some fonts), and the colour behind shows through. That is why the default is `edges = flat`, which needs no glyph at all.
</details>

<details>
<summary><b>Will it rebase my branch behind my back?</b></summary>

Not unless you turn auto-update on, and then only a branch whose work tree is clean, that is not in the middle of anything, that comes in without a conflict and that no Claude is working in. A branch that is already pushed is merged, not rebased. The old tip is kept and `zchad undo` restores it. Nothing is pushed.
</details>

<details>
<summary><b>How do I restore a zellij session after a reboot or a crash?</b></summary>

`zellij attach <name>`. zellij resurrects the tabs and panes from its cache; with ZellijChad the Claude Code panes resume their conversations, shells open in their directories and other commands wait for Enter. With `serialization_interval 1` the layout is at most a second old.
</details>

<details>
<summary><b>Can I reopen a closed pane or tab in zellij (undo close)?</b></summary>

Not in plain zellij. With ZellijChad: <kbd>Ctrl</kbd> <kbd>p</kbd> <kbd>u</kbd> for a pane, <kbd>Ctrl</kbd> <kbd>t</kbd> <kbd>u</kbd> for a tab, <kbd>Alt</kbd> <kbd>u</kbd> for whatever was closed last.
</details>

<details>
<summary><b>A zellij plugin bar shows "This plugin asks permission to …" and I cannot answer it</b></summary>

zellij rewrites its permissions file every time a plugin loads, and a plugin that loads at that instant reads it half written and asks again, in a one-line bar. With many tabs that happens often. ZellijChad's plugins queue for their request, a few milliseconds apart, and the watcher puts their entries back if another session's start lost them.
</details>

<details>
<summary><b>zellij crashed with "Too many open files (os error 24)"</b></summary>

On macOS, processes started from the GUI usually get a soft limit of 256 open files, terminal shells included, and a zellij server started from such a shell inherits it. Each pane and each plugin holds file handles, so a session with a dozen tabs reaches 256 and the server dies, often while resurrecting. The wrapper raises the soft limit before zellij starts. A server that is already running keeps its old limit until it restarts once.
</details>

<details>
<summary><b>Claude Code started a new conversation in every pane after zellij came back</b></summary>

That is what plain resurrection does: it reruns `claude`. ZellijChad records each pane's conversation through Claude Code's hooks and makes the pane run `claude --resume <id>`. If it happened before you installed ZellijChad, `claude-resume` lists recent conversations and reopens one in its old tab.
</details>

<details>
<summary><b>Does it work with tmux?</b></summary>

No, it is built on zellij's session files, plugin system and attention tracking.
</details>

## Compatibility

- **zellij 0.46.** Tested with 0.46.1; a newer zellij gets a warning from the installer. **zellij 0.42** runs this version of `zchad` with the bars made for 0.42 (ZellijChad 0.3.1, from the `release-0.42` branch), without the agent states. zellij 0.43 to 0.45 are not supported.
- **macOS:** tested end to end (`tests/`), on zellij 0.46.1 and 0.42.2. **Linux:** the paths follow zellij's (`$XDG_RUNTIME_DIR`, `~/.cache/zellij`, `/proc`), not tested yet; reports welcome.
- **zsh** for the wrapper (named sessions, file limit). Everything else does not depend on the shell.
- **GitHub** for pull requests, through its CLI. Branch, standing and auto-update work with any remote.
- **Claude Code** with the `PermissionRequest`, `Elicitation` and `PostToolUse` hook events for the full set of agent states (2.1 has them); with fewer events the states are coarser.
- Running sessions pick up the keys at once (zellij reloads its config) but keep their old bars until they restart once.

## Tests

```sh
tests/test_git.py     # 65 checks: update rules, rebase and merge against throwaway repositories, a canned GitHub CLI, memory
tests/test_fix.py     # 24 checks: fix and revive on saved sessions written by hand, busy or shutting-down Claude panes too
tests/e2e_git.py      # 23 checks in a real zellij session: bars, auto-update, conflict, the menu, the memory key
tests/e2e_agents.py   # 14 checks on zellij 0.46: zchad-state, both bars, Alt a, zchad agents, send, wait, next
tests/e2e_reopen.py   # the reopen keys, directories, the hidden helper
tests/e2e_crash.py    # kills a zellij server and checks both ways back: watcher revive and sync + fix
```

The session tests drive a real zellij client in a pty. They run in throwaway sessions and leave yours alone; with `ZELLIJ_CLAUDE_STATE` set they get a `zchad` of their own, and with `ZELLIJ_SOCKET_DIR` another zellij version can run beside yours.

## Uninstall

```sh
./install.sh --uninstall                                 # from a clone
zchad setup --uninstall && brew uninstall zellijchad     # with Homebrew
```

## Credits

The bars started as modified copies of [zellij](https://github.com/zellij-org/zellij)'s status bar and tab bar, and `plugins/status-bar/src/keys.rs` is taken from zellij 0.46.1's (MIT, Copyright (c) 2020 Zellij contributors). The look owes its idea to [NvChad](https://nvchad.com), and so does the name. Knowing what each agent is doing is [herdr](https://github.com/ogulcancelik/herdr)'s idea. ZellijChad is MIT licensed and is not affiliated with the zellij, NvChad or herdr projects.

The project started as `zellij-claude`. That name still works as a command, and the settings and state directories keep it.
