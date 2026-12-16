//! What the ZellijChad status bar and tab bar share:
//!
//! * the colours both take from the zellij theme (`Theme`),
//! * how a line is painted (`Line`) and which glyphs shape it (`Icons`),
//! * what an agent in a pane is doing, as zellij tracks it (`Agent`),
//! * the data `zchad watch` leaves for the session (`UiState`, `Feed`).
use serde::Deserialize;
use std::collections::BTreeMap;
use unicode_width::UnicodeWidthStr;
use zellij_tile::prelude::*;

/// Name of the pipe message that carries a `UiState` as JSON.
pub const PIPE: &str = "zc-ui";

pub type Color = PaletteColor;

// ------------------------------------------------------------------ theme

/// The few colours the bars use, taken from whatever theme zellij runs.
#[derive(Clone, Copy, Debug)]
pub struct Theme {
    /// the line's own background
    pub bar: Color,
    /// one step lighter than the bar: blocks, the active tab
    pub raised: Color,
    pub fg: Color,
    /// quiet text: labels, inactive tabs
    pub dim: Color,
    pub red: Color,
    pub green: Color,
    pub yellow: Color,
    pub blue: Color,
    pub magenta: Color,
    pub cyan: Color,
    pub orange: Color,
}

fn mix(a: Color, b: Color, t: f32) -> Option<Color> {
    match (a, b) {
        (PaletteColor::Rgb(a), PaletteColor::Rgb(b)) => {
            let m = |x: u8, y: u8| (x as f32 + (y as f32 - x as f32) * t).round() as u8;
            Some(PaletteColor::Rgb((m(a.0, b.0), m(a.1, b.1), m(a.2, b.2))))
        },
        _ => None,
    }
}

fn unset(c: Color) -> bool {
    matches!(c, PaletteColor::EightBit(0))
}

impl Theme {
    pub fn new(s: &Styling) -> Theme {
        let bar = s.text_unselected.background;
        let fg = s.text_unselected.base;
        let orange = s.text_unselected.emphasis_0;
        let yellow = s.exit_code_error.emphasis_0;
        Theme {
            bar,
            fg,
            // a terminal-palette theme has no RGB to mix: fall back to the theme's own greys
            raised: mix(bar, fg, 0.13).unwrap_or(s.text_selected.background),
            dim: mix(bar, fg, 0.55).unwrap_or(fg),
            red: s.exit_code_error.base,
            green: s.text_unselected.emphasis_2,
            yellow: if unset(yellow) { orange } else { yellow },
            // zellij 0.46 themes keep their blue here (the ribbon's emphasis is a darker shade now)
            blue: if unset(s.exit_code_success.emphasis_3) {
                s.ribbon_unselected.emphasis_2
            } else {
                s.exit_code_success.emphasis_3
            },
            magenta: s.text_unselected.emphasis_3,
            cyan: s.text_unselected.emphasis_1,
            orange,
        }
    }

    /// The colour a mode is shown in, on both bars.
    pub fn mode(&self, mode: InputMode) -> Color {
        match mode {
            InputMode::Normal => self.blue,
            InputMode::Locked => self.red,
            InputMode::Pane | InputMode::RenamePane | InputMode::Tmux => self.green,
            InputMode::Tab | InputMode::RenameTab => self.cyan,
            InputMode::Resize | InputMode::Prompt => self.orange,
            InputMode::Move | InputMode::Session | InputMode::RenameSession => self.magenta,
            InputMode::Scroll | InputMode::Search | InputMode::EnterSearch => self.yellow,
        }
    }

    /// A colour by the name the host uses in its spans.
    pub fn role(&self, name: &str) -> Color {
        match name {
            "red" => self.red,
            "green" => self.green,
            "yellow" => self.yellow,
            "blue" => self.blue,
            "magenta" => self.magenta,
            "cyan" => self.cyan,
            "orange" => self.orange,
            "dim" => self.dim,
            _ => self.fg,
        }
    }
}

// ------------------------------------------------------------------ glyphs

/// Which icons the bars draw.
#[derive(Clone, Copy, PartialEq, Debug, Default)]
pub enum Set {
    /// GitHub's Octicons from a Nerd Font (Ghostty, kitty and WezTerm carry them built in)
    #[default]
    Nerd,
    /// plain Unicode, any font
    Plain,
}

/// How a coloured block ends.
///
/// `Flat` needs no special glyph: a block ends where its cells end, so it looks the same in every
/// terminal. The others take a Powerline glyph, which a terminal has to draw exactly as tall as
/// the cell; some (Ghostty 1.1, for one) leave a pixel row uncovered, and the edge shows a notch.
#[derive(Clone, Copy, PartialEq, Debug, Default)]
pub enum Edges {
    #[default]
    Flat,
    Round,
    Slant,
    Arrow,
}

impl Edges {
    fn parse(s: &str) -> Option<Edges> {
        match s {
            "flat" | "none" => Some(Edges::Flat),
            "round" | "rounded" => Some(Edges::Round),
            "slant" | "slanted" => Some(Edges::Slant),
            "arrow" | "powerline" => Some(Edges::Arrow),
            _ => None,
        }
    }
}

#[derive(Clone, Copy, PartialEq, Debug, Default)]
pub struct Icons {
    pub set: Set,
    pub edges: Edges,
}

impl Icons {
    pub const PLAIN: Icons = Icons {
        set: Set::Plain,
        edges: Edges::Flat,
    };

    fn new(set: Set, edges: Edges) -> Icons {
        // the edge glyphs come from the same fonts as the icons
        let edges = if set == Set::Plain { Edges::Flat } else { edges };
        Icons { set, edges }
    }

    pub fn from_config(configuration: &BTreeMap<String, String>) -> Icons {
        let set = match configuration.get("icons").map(|s| s.as_str()) {
            Some("plain") | Some("none") | Some("ascii") => Set::Plain,
            _ => Set::Nerd,
        };
        let edges = configuration
            .get("edges")
            .and_then(|e| Edges::parse(e))
            .unwrap_or_default();
        Icons::new(set, edges)
    }

    fn nerd(&self, glyph: &'static str, plain: &'static str) -> &'static str {
        match self.set {
            Set::Nerd => glyph,
            Set::Plain => plain,
        }
    }

    /// Ends a block that sits on the left: painted in the block's colour on what follows.
    pub fn close(&self) -> &'static str {
        match self.edges {
            Edges::Flat => "",
            Edges::Round => "\u{e0b4}",
            Edges::Slant => "\u{e0bc}",
            Edges::Arrow => "\u{e0b0}",
        }
    }

    /// Starts a block that sits on the right: painted in the block's colour on what precedes.
    pub fn open(&self) -> &'static str {
        match self.edges {
            Edges::Flat => "",
            Edges::Round => "\u{e0b6}",
            Edges::Slant => "\u{e0ba}",
            Edges::Arrow => "\u{e0b2}",
        }
    }

    pub fn mode(&self, mode: InputMode) -> &'static str {
        if self.set == Set::Plain {
            return "";
        }
        match mode {
            InputMode::Normal | InputMode::Tmux => "\u{f489}",           // terminal
            InputMode::Locked => "\u{f456}",                             // lock
            InputMode::Pane => "\u{f4b4}",                               // columns
            InputMode::Tab => "\u{f523}",                                // tab
            InputMode::Resize => "\u{f50c}",                             // screen-full
            InputMode::Move => "\u{f443}",                               // arrow-switch
            InputMode::Scroll | InputMode::Search | InputMode::EnterSearch => "\u{f422}", // search
            InputMode::Session => "\u{f51e}",                            // stack
            InputMode::RenameTab | InputMode::RenamePane | InputMode::RenameSession => "\u{f448}", // pencil
            InputMode::Prompt => "\u{f420}",                             // question
        }
    }

    pub fn session(&self) -> &'static str {
        self.nerd("\u{f51e}", "") // stack
    }

    pub fn folder(&self) -> &'static str {
        self.nerd("\u{f4d3}", "") // file-directory-fill
    }

    pub fn fullscreen(&self) -> &'static str {
        self.nerd("\u{f50c}", "[F]") // screen-full
    }

    pub fn sync(&self) -> &'static str {
        self.nerd("\u{f46a}", "[S]") // sync
    }

    pub fn layout(&self) -> &'static str {
        self.nerd("\u{f40e}", "") // apps
    }
}

// ------------------------------------------------------------------ agents

/// What zellij (0.46 and later) knows about the program in a pane: the state an agent reports
/// with OSC 7501 (`zchad hook` does that for Claude Code), a command that failed, a bell ...
/// None when there is nothing to tell.
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Agent {
    pub status: AttentionStatus,
    pub kind: Option<BlockedKind>,
    pub seen: bool,
}

impl Agent {
    pub fn of(pane: &PaneInfo) -> Option<Agent> {
        let a = &pane.attention;
        if a.is_muted() {
            return None;
        }
        match a.status {
            AttentionStatus::Working | AttentionStatus::NeedsYou | AttentionStatus::Failed => {},
            AttentionStatus::Done if !a.seen => {},
            _ => return None,
        }
        Some(Agent {
            status: a.status,
            kind: a.detail.kind,
            seen: a.seen,
        })
    }

    pub fn glyph(&self, icons: Icons) -> &'static str {
        status_glyph(self.status, icons)
    }

    pub fn label(&self) -> &'static str {
        match (self.status, self.kind) {
            (AttentionStatus::NeedsYou, Some(BlockedKind::Permission)) => "needs approval",
            (AttentionStatus::NeedsYou, Some(BlockedKind::Question)) => "has a question",
            (AttentionStatus::NeedsYou, Some(BlockedKind::Auth)) => "needs login",
            (AttentionStatus::NeedsYou, None) => "needs you",
            (AttentionStatus::Working, _) => "working",
            (AttentionStatus::Done, _) => "done",
            (AttentionStatus::Failed, _) => "failed",
            _ => "",
        }
    }
}

/// What needs the user outside the pane they are in, over every session (zellij 0.46+): agents
/// waiting for an answer, finished ones not looked at yet, failed ones. herdr's "never hunt for
/// the stuck one", from zellij's own attention tracking.
#[derive(Clone, Copy, PartialEq, Debug, Default)]
pub struct Elsewhere {
    pub needs_you: usize,
    pub done: usize,
    pub failed: usize,
}

impl Elsewhere {
    pub fn of(global: &GlobalAttention, focused: Option<u32>) -> Elsewhere {
        let mut e = Elsewhere::default();
        for item in global.items.iter().filter(|i| i.is_counted()) {
            if item.is_current && focused.map(PaneId::Terminal) == Some(item.item.pane_id) {
                continue;
            }
            match item.item.attention.status {
                AttentionStatus::NeedsYou => e.needs_you += 1,
                AttentionStatus::Done if !item.item.attention.seen => e.done += 1,
                AttentionStatus::Failed => e.failed += 1,
                _ => {},
            }
        }
        e
    }

    /// (status, count) for each kind there is, most urgent first.
    pub fn marks(&self) -> Vec<(AttentionStatus, usize)> {
        [
            (AttentionStatus::NeedsYou, self.needs_you),
            (AttentionStatus::Failed, self.failed),
            (AttentionStatus::Done, self.done),
        ]
        .into_iter()
        .filter(|(_, n)| *n > 0)
        .collect()
    }
}

/// A tab's marks from zellij's roll-up of its panes: the same kinds, plus agents still working.
pub fn tab_marks(tab: &TabInfo) -> Vec<(AttentionStatus, usize)> {
    let a = &tab.attention;
    if a.muted {
        return vec![];
    }
    let c = &a.counts;
    [
        (AttentionStatus::NeedsYou, c.needs_you),
        (AttentionStatus::Failed, c.failed),
        (AttentionStatus::Done, c.done),
        (AttentionStatus::Working, c.working),
    ]
    .into_iter()
    .filter(|(_, n)| *n > 0)
    .collect()
}

/// `🔔2`: the glyph, and the count when there is more than one.
pub fn mark_text(status: AttentionStatus, count: usize, icons: Icons) -> String {
    let glyph = status_glyph(status, icons);
    if count > 1 {
        format!("{}{}", glyph, count)
    } else {
        glyph.to_string()
    }
}

/// The mark for an attention state, the same on both bars.
pub fn status_glyph(status: AttentionStatus, icons: Icons) -> &'static str {
    match (status, icons.set) {
        (AttentionStatus::NeedsYou, Set::Nerd) => "\u{f476}", // bell-fill
        (AttentionStatus::Working, Set::Nerd) => "\u{f51b}",  // sparkle-fill
        (AttentionStatus::Done, Set::Nerd) => "\u{f4a4}",     // check-circle-fill
        (AttentionStatus::Failed, Set::Nerd) => "\u{f530}",   // x-circle-fill
        (AttentionStatus::NeedsYou, Set::Plain) => "!",
        (AttentionStatus::Working, Set::Plain) => "*",
        (AttentionStatus::Done, Set::Plain) => "✓",
        (AttentionStatus::Failed, Set::Plain) => "✗",
        _ => "",
    }
}

impl Theme {
    /// The colour of an attention state.
    pub fn status(&self, status: AttentionStatus) -> Color {
        match status {
            AttentionStatus::NeedsYou => self.orange,
            AttentionStatus::Failed => self.red,
            AttentionStatus::Done => self.green,
            AttentionStatus::Working => self.cyan,
            _ => self.dim,
        }
    }
}

// ------------------------------------------------------------------ painting

/// One painted piece of a line: the escape codes and how many cells they take.
#[derive(Default, Clone, Debug)]
pub struct Line {
    pub text: String,
    pub len: usize,
}

fn code(c: Color, base: u8) -> String {
    match c {
        PaletteColor::Rgb((r, g, b)) => format!("{};2;{};{};{}", base, r, g, b),
        PaletteColor::EightBit(n) => format!("{};5;{}", base, n),
    }
}

impl Line {
    pub fn new() -> Line {
        Line::default()
    }

    pub fn push(&mut self, s: &str, fg: Color, bg: Color, bold: bool) -> &mut Line {
        if s.is_empty() {
            return self;
        }
        self.text.push_str(&format!(
            "\u{1b}[0;{}{};{}m",
            if bold { "1;" } else { "" },
            code(fg, 38),
            code(bg, 48)
        ));
        self.text.push_str(s);
        self.len += s.width();
        self
    }

    pub fn add(&mut self, other: &Line) -> &mut Line {
        self.text.push_str(&other.text);
        self.len += other.len;
        self
    }

    pub fn pad(&mut self, cells: usize, bg: Color) -> &mut Line {
        if cells > 0 {
            self.push(&" ".repeat(cells), bg, bg, false);
        }
        self
    }
}

/// Paints the rest of the terminal line in `bg`.
pub fn fill(bg: Color) -> String {
    format!("\u{1b}[0;{}m\u{1b}[0K", code(bg, 48))
}

/// Cuts `s` to `cells` terminal cells, ending in an ellipsis when something was cut.
pub fn clip(s: &str, cells: usize) -> String {
    if s.width() <= cells {
        return s.to_string();
    }
    let mut out = String::new();
    for ch in s.chars() {
        let mut next = out.clone();
        next.push(ch);
        if next.width() + 1 > cells {
            break;
        }
        out = next;
    }
    out.push('…');
    out
}

// ------------------------------------------------------------------ data from the host

/// A piece of text in a named colour; `p` is its priority (1 stays longest, 9 goes first).
#[derive(Deserialize, Default, Clone, PartialEq, Debug)]
pub struct Span {
    pub t: String,
    #[serde(default)]
    pub c: String,
    #[serde(default)]
    pub p: u8,
    #[serde(default)]
    pub b: bool,
}

/// A right-hand module: an icon in a coloured box and a text beside it.
#[derive(Deserialize, Default, Clone, PartialEq, Debug)]
pub struct Module {
    #[serde(default)]
    pub i: String,
    pub t: String,
    #[serde(default)]
    pub c: String,
    #[serde(default)]
    pub p: u8,
}

/// What the status bar shows for one terminal pane.
#[derive(Deserialize, Default, Clone, PartialEq, Debug)]
pub struct PaneUi {
    /// the folder (or repository) the pane works in
    #[serde(default)]
    pub dir: String,
    /// branch, changes, pull request ...
    #[serde(default)]
    pub l: Vec<Span>,
    #[serde(default)]
    pub r: Vec<Module>,
}

#[derive(Deserialize, Default, Clone, PartialEq, Debug)]
pub struct UiState {
    /// when the watcher wrote this (seconds since 1970); data much older than that is not shown
    #[serde(default)]
    pub at: f64,
    /// "nerd" or "plain": the host's choice ([ui] icons in config.ini) wins over the plugin's own
    /// configuration, so one setting covers both bars in every session
    #[serde(default)]
    pub icons: String,
    /// "flat", "round", "slant" or "arrow" ([ui] edges in config.ini), the same way
    #[serde(default)]
    pub edges: String,
    /// by terminal pane id
    #[serde(default)]
    pub panes: BTreeMap<String, PaneUi>,
    /// marks behind a tab's name, by tab position
    #[serde(default)]
    pub tabs: BTreeMap<String, Vec<Span>>,
    /// things that need attention somewhere in the session
    #[serde(default)]
    pub alerts: Vec<Span>,
}

impl UiState {
    pub fn parse(payload: &str) -> Option<UiState> {
        serde_json::from_str(payload).ok()
    }

    pub fn icons(&self, configured: Icons) -> Icons {
        let set = match self.icons.as_str() {
            "nerd" => Set::Nerd,
            "plain" => Set::Plain,
            _ => configured.set,
        };
        let edges = Edges::parse(&self.edges).unwrap_or(configured.edges);
        Icons::new(set, edges)
    }
}

/// How the bars get their data: the watcher writes a small file per session into the directory
/// zellij gives every plugin as `/tmp`, and a bar reads it on a timer while its tab is the one on
/// screen. Reading a file asks nothing of zellij. (The first version piped the data in with
/// `zellij pipe` every few seconds; every such call is a client that connects and leaves, and a
/// session with many busy panes froze under it.)
#[derive(Default)]
pub struct Feed {
    pub session: Option<String>,
    raw: String,
}

impl Feed {
    fn path(session: &str) -> String {
        let safe: String = session
            .chars()
            .map(|c| if c.is_ascii_alphanumeric() || "._-".contains(c) { c } else { '_' })
            .collect();
        format!("/tmp/zc-ui-{}.json", safe)
    }

    /// The session's state when the file changed since the last look; None otherwise. A file the
    /// watcher has not refreshed for 90 seconds counts as empty: the watcher is gone.
    pub fn poll(&mut self) -> Option<UiState> {
        let session = self.session.as_ref()?;
        let raw = std::fs::read_to_string(Feed::path(session)).unwrap_or_default();
        if raw == self.raw {
            return None;
        }
        self.raw = raw;
        let mut ui = UiState::parse(&self.raw).unwrap_or_default();
        let now = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_secs_f64())
            .unwrap_or(0.0);
        if now > 0.0 && ui.at > 0.0 && now - ui.at > 90.0 {
            ui = UiState {
                icons: ui.icons,
                edges: ui.edges,
                ..Default::default()
            };
        }
        Some(ui)
    }

    /// Seconds between two looks of a bar that is on screen. Bars of other tabs keep no timer.
    pub const EVERY: f64 = 1.0;
}

/// Whether the tab a plugin pane sits in is the active one (true while that is not known yet).
pub fn on_screen(tabs: &[TabInfo], panes: &PaneManifest, plugin_id: u32) -> bool {
    let mine = panes
        .panes
        .iter()
        .find(|(_, list)| list.iter().any(|p| p.is_plugin && p.id == plugin_id))
        .map(|(tab, _)| *tab);
    match (mine, tabs.iter().find(|t| t.active)) {
        (Some(mine), Some(active)) => mine == active.position,
        _ => true,
    }
}

/// Asks zellij for a plugin's permissions, one plugin instance at a time.
///
/// zellij rewrites its permissions file (truncate, then write) every time a request is answered,
/// also when the answer came from that very file. A plugin that asks at that instant reads an
/// empty file and puts a permission question on screen; with two bars a tab and a few helpers a
/// session that starts with 17 tabs showed one in 1 start out of 4.
///
/// So the instances queue: whoever creates the lock file in the directory all plugins share
/// (zellij's temp directory, `/tmp` in here) waits a moment for the answer before it to be
/// written, asks, and removes the file. The request has to happen inside `load`: only then does
/// zellij keep the first ModeUpdate and TabUpdate for the plugin. The whole queue takes a few
/// milliseconds per instance; a lock nobody removes (a crash) is waited out and taken over.
pub fn request_permission_in_turn(permissions: &[PermissionType]) {
    use std::fs::{remove_file, OpenOptions};
    use std::io::ErrorKind;
    use std::thread::sleep;
    use std::time::{Duration, Instant};
    const LOCK: &str = "/tmp/zc-permission.lock";
    let started = Instant::now();
    let mut queued = true;
    loop {
        match OpenOptions::new().write(true).create_new(true).open(LOCK) {
            Ok(_) => break,
            Err(e) if e.kind() == ErrorKind::AlreadyExists => {
                if started.elapsed() > Duration::from_millis(1500) {
                    break; // left behind by something that died: take it over
                }
                sleep(Duration::from_millis(2));
            },
            Err(_) => {
                queued = false; // no shared directory here: ask right away, as zellij expects
                break;
            },
        }
    }
    if queued {
        sleep(Duration::from_millis(8)); // zellij writes the answer to the one before us
    }
    request_permission(permissions);
    if queued {
        let _ = remove_file(LOCK);
    }
}

/// The terminal pane the user is in (see `focused_terminal`), with what zellij knows about it.
pub fn focused_pane_info<'a>(tabs: &[TabInfo], panes: &'a PaneManifest) -> Option<&'a PaneInfo> {
    let id = focused_terminal(tabs, panes)?;
    let tab = tabs.iter().find(|t| t.active)?;
    panes.panes.get(&tab.position)?.iter().find(|p| !p.is_plugin && p.id == id)
}

/// The terminal pane the user is in: the focused floating pane while floating panes show,
/// the focused tiled pane otherwise. None when a plugin pane has the focus.
pub fn focused_terminal(tabs: &[TabInfo], panes: &PaneManifest) -> Option<u32> {
    let tab = tabs.iter().find(|t| t.active)?;
    let list = panes.panes.get(&tab.position)?;
    let focused = |floating: bool| {
        list.iter()
            .find(|p| p.is_focused && p.is_floating == floating && !p.is_suppressed)
    };
    let pane = if tab.are_floating_panes_visible {
        focused(true).or_else(|| focused(false))
    } else {
        focused(false)
    }?;
    if pane.is_plugin {
        None
    } else {
        Some(pane.id)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_what_the_host_sends() {
        let ui = UiState::parse(
            r#"{"v":1,"panes":{"3":{"dir":"api","l":[{"t":"main","c":"blue","p":1},{"t":"+2","c":"green","p":4}],
                "r":[{"i":"M","t":"memory on","c":"magenta","p":2}]}},"tabs":{"0":[{"t":"!","c":"red"}]}}"#,
        )
        .unwrap();
        assert_eq!(ui.panes["3"].dir, "api");
        assert_eq!(ui.panes["3"].l[1].p, 4);
        assert_eq!(ui.panes["3"].r[0].t, "memory on");
        assert_eq!(ui.tabs["0"][0].c, "red");
        assert!(ui.alerts.is_empty());
    }

    #[test]
    fn unknown_fields_and_bad_json() {
        assert!(UiState::parse(r#"{"panes":{},"later":1}"#).is_some());
        assert!(UiState::parse("not json").is_none());
    }

    #[test]
    fn clip_keeps_the_width() {
        assert_eq!(clip("zellij-claude", 20), "zellij-claude");
        assert_eq!(clip("zellij-claude", 7), "zellij…");
        assert_eq!(clip("abc", 1), "…");
    }

    #[test]
    fn line_counts_cells_not_bytes() {
        let mut l = Line::new();
        l.push("←↓ ok", PaletteColor::EightBit(1), PaletteColor::EightBit(2), true);
        assert_eq!(l.len, 5);
        assert!(l.text.starts_with("\u{1b}[0;1;38;5;1;48;5;2m"));
    }
}
