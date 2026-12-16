//! The ZellijChad status bar: the mode in a coloured block, the focused pane's folder, branch and
//! pull request beside it, flat key hints on the right (see zc_line.rs for the line itself).
//!
//! It started as a fork of zellij's status-bar plugin. Since zellij 0.46 merged its bars into one
//! plugin, only the part that reads the keymap is still zellij's (keys.rs).
mod keys;
mod zc_line;

use std::collections::BTreeMap;
use zellij_tile::prelude::*;

#[derive(Default)]
struct State {
    tabs: Vec<TabInfo>,
    mode_info: ModeInfo,
    text_copy_destination: Option<CopyDestination>,
    display_system_clipboard_failure: bool,
    base_mode_is_locked: bool,
    icons: zc_ui::Icons,
    panes: PaneManifest,
    ui: zc_ui::UiState,
    feed: zc_ui::Feed,
    plugin_id: u32,
    timer_set: bool,
    /// what needs the user in every session (zellij 0.46+)
    global: GlobalAttention,
}

register_plugin!(State);

impl ZellijPlugin for State {
    fn load(&mut self, configuration: BTreeMap<String, String>) {
        // `icons "plain"` needs no Nerd Font
        self.icons = zc_ui::Icons::from_config(&configuration);
        set_selectable(false);
        // a file: plugin needs these to receive ModeUpdate/TabUpdate/PaneUpdate and the data
        // zchad pipes in (granted ahead in permissions.kdl)
        zc_ui::request_permission_in_turn(&[
            PermissionType::ReadApplicationState,
            PermissionType::ReadCliPipes,
        ]);
        self.plugin_id = get_plugin_ids().plugin_id;
        set_timeout(0.5);
        self.timer_set = true;
        subscribe(&[
            EventType::Timer,
            EventType::ModeUpdate,
            EventType::TabUpdate,
            EventType::PaneUpdate,
            EventType::CopyToClipboard,
            EventType::InputReceived,
            EventType::SystemClipboardFailure,
            EventType::GlobalAttentionUpdate,
        ]);
    }

    fn update(&mut self, event: Event) -> bool {
        let mut should_render = false;
        match event {
            Event::ModeUpdate(mode_info) => {
                if self.mode_info != mode_info {
                    should_render = true;
                }
                self.mode_info = mode_info;
                self.base_mode_is_locked = self.mode_info.base_mode == Some(InputMode::Locked);
                self.feed.session = self.mode_info.session_name.clone();
            },
            Event::Timer(_) => {
                // look at what the watcher left for this session (see zc_ui::Feed); only the bar
                // on screen keeps a timer, the others wake up with their tab
                self.timer_set = zc_ui::on_screen(&self.tabs, &self.panes, self.plugin_id);
                if self.timer_set {
                    if self.take_feed() {
                        should_render = true;
                    }
                    set_timeout(zc_ui::Feed::EVERY);
                }
            },
            Event::TabUpdate(tabs) => {
                if self.tabs != tabs {
                    should_render = true;
                }
                self.tabs = tabs;
                // a tab that comes on screen shows fresh data at once and looks again every second
                if !self.timer_set && zc_ui::on_screen(&self.tabs, &self.panes, self.plugin_id) {
                    self.take_feed();
                    set_timeout(zc_ui::Feed::EVERY);
                    self.timer_set = true;
                }
            },
            Event::PaneUpdate(panes) => {
                // only which pane has the focus and what its agent does matter here: a pane
                // update comes with every cursor move, and the line stays as it is for those
                let before = self.focus();
                self.panes = panes;
                if before != self.focus() {
                    should_render = true;
                }
            },
            Event::GlobalAttentionUpdate(global) => {
                let focused = zc_ui::focused_terminal(&self.tabs, &self.panes);
                let before = zc_ui::Elsewhere::of(&self.global, focused);
                self.global = global;
                if before != zc_ui::Elsewhere::of(&self.global, focused) {
                    should_render = true;
                }
            },
            Event::CopyToClipboard(copy_destination) => {
                if self.text_copy_destination != Some(copy_destination) {
                    should_render = true;
                }
                self.text_copy_destination = Some(copy_destination);
            },
            Event::SystemClipboardFailure => {
                should_render = true;
                self.display_system_clipboard_failure = true;
            },
            Event::InputReceived => {
                if self.text_copy_destination.is_some() || self.display_system_clipboard_failure {
                    should_render = true;
                }
                self.text_copy_destination = None;
                self.display_system_clipboard_failure = false;
            },
            _ => {},
        };
        should_render
    }

    /// The same data can be piped in by hand (`zellij pipe --name zc-ui -- '<json>'`); the
    /// watcher itself leaves it in a file (see zc_ui::Feed).
    fn pipe(&mut self, message: PipeMessage) -> bool {
        if message.name != zc_ui::PIPE {
            return false;
        }
        match message.payload.as_deref().and_then(zc_ui::UiState::parse) {
            Some(ui) if ui != self.ui => {
                self.icons = ui.icons(self.icons);
                self.ui = ui;
                true
            },
            _ => false,
        }
    }

    fn render(&mut self, _rows: usize, cols: usize) {
        let theme = zc_ui::Theme::new(&self.mode_info.style.colors);
        let toast = if self.display_system_clipboard_failure {
            Some(("Error using the system clipboard.", true))
        } else {
            self.text_copy_destination.map(|destination| {
                let message = match destination {
                    CopyDestination::Command => "Text piped to external command",
                    #[cfg(not(target_os = "macos"))]
                    CopyDestination::Primary => "Text copied to system primary selection",
                    #[cfg(target_os = "macos")] // primary selection does not exist on macos
                    CopyDestination::Primary => "Text copied to system clipboard",
                    CopyDestination::System => "Text copied to system clipboard",
                };
                (message, false)
            })
        };
        let focused = zc_ui::focused_pane_info(&self.tabs, &self.panes);
        let view = zc_line::View {
            mode: &self.mode_info,
            tab: self.tabs.iter().find(|t| t.active),
            pane: focused.and_then(|p| self.ui.panes.get(&p.id.to_string())),
            agent: focused.and_then(zc_ui::Agent::of),
            elsewhere: zc_ui::Elsewhere::of(&self.global, focused.map(|p| p.id)),
            alerts: &self.ui.alerts,
            icons: self.icons,
            cols,
            base_locked: self.base_mode_is_locked,
            toast,
        };
        print!("{}{}", zc_line::render(&view, &theme).text, zc_ui::fill(theme.bar));
    }
}

impl State {
    fn focus(&self) -> (Option<u32>, Option<zc_ui::Agent>) {
        let pane = zc_ui::focused_pane_info(&self.tabs, &self.panes);
        (pane.map(|p| p.id), pane.and_then(zc_ui::Agent::of))
    }

    /// Takes the session's data when the watcher wrote something new; true when it did.
    fn take_feed(&mut self) -> bool {
        match self.feed.poll() {
            Some(ui) if ui != self.ui => {
                self.icons = ui.icons(self.icons);
                self.ui = ui;
                true
            },
            _ => false,
        }
    }
}
