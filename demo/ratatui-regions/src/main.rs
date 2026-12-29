//! A small file and package browser whose accessibility tree comes mostly from the regions of the
//! Ratatui widgets it draws. Only the filter and the status line are described by hand.

mod semantics;

use crossterm::event::{self, Event, KeyCode, MouseButton, MouseEventKind};
use osc508::{ActionKind, ActionName, Client, Element, Live, Role, Selection, Tree};
use ratatui::{
    DefaultTerminal, Frame,
    layout::{Constraint, Layout, Position, Rect},
    style::Style,
    widgets::{
        Block, List, ListState, Paragraph, Region, RegionKind, Row, Table, TableState, Tabs,
        WidgetRegions,
    },
};
use std::io;

const TABS: [&str; 2] = ["Files", "Packages"];

struct File {
    path: String,
    size: u32,
}

struct Package {
    name: &'static str,
    version: &'static str,
    license: &'static str,
}

struct App {
    files: Vec<File>,
    packages: Vec<Package>,
    tab: usize,
    filter: String,
    list: ListState,
    table: TableState,
    opened: Option<String>,
    /// What the last frame drew, for the tree and the mouse.
    drawn: Drawn,
}

/// The regions of the last frame.
#[derive(Default)]
struct Drawn {
    filter: Rect,
    tabs: Option<Region>,
    /// The list or the table, whichever the tab shows.
    content: Option<Region>,
}

impl App {
    fn new() -> Self {
        let folders = ["src", "tests", "docs", "examples"];
        let files = (0..60).map(|i| File {
            path: format!("{}/file_{i:02}.rs", folders[i % folders.len()]),
            size: 120 + 37 * u32::try_from(i).unwrap_or_default(),
        });
        let package = |(name, version, license)| Package {
            name,
            version,
            license,
        };
        let packages = [
            ("accesskit", "0.25.2", "MIT"),
            ("base64", "0.22.1", "MIT"),
            ("crossterm", "0.29.0", "MIT"),
            ("osc508", "0.3.0", "MIT"),
            ("ratatui", "0.30.2", "MIT"),
            ("rustix", "1.1.6", "Apache-2.0"),
            ("serde", "1.0.228", "MIT"),
        ];
        Self {
            files: files.collect(),
            packages: packages.map(package).into(),
            tab: 0,
            filter: String::new(),
            list: ListState::default().with_selected(Some(0)),
            table: TableState::new().with_selected(Some(0)),
            opened: None,
            drawn: Drawn::default(),
        }
    }

    fn files(&self) -> Vec<&File> {
        self.files
            .iter()
            .filter(|file| file.path.contains(&self.filter))
            .collect()
    }

    fn packages(&self) -> Vec<&Package> {
        self.packages
            .iter()
            .filter(|package| package.name.contains(&self.filter))
            .collect()
    }

    /// What identifies each item in the current tab.
    fn keys(&self) -> Vec<String> {
        if self.tab == 0 {
            self.files()
                .iter()
                .map(|file| format!("file:{}", file.path))
                .collect()
        } else {
            self.packages()
                .iter()
                .map(|package| format!("package:{}", package.name))
                .collect()
        }
    }

    fn select(&mut self, index: usize) {
        if self.tab == 0 {
            self.list.select(Some(index));
        } else {
            self.table.select(Some(index));
        }
    }

    fn selected(&self) -> usize {
        let selected = if self.tab == 0 {
            self.list.selected()
        } else {
            self.table.selected()
        };
        selected.unwrap_or_default()
    }

    fn open(&mut self, index: usize) {
        self.select(index);
        self.opened = self.keys().get(index).cloned();
    }

    fn set_filter(&mut self, filter: String) {
        self.filter = filter;
        self.select(0);
    }

    fn status(&self) -> String {
        match &self.opened {
            Some(key) => format!(
                "Opened {}",
                key.split_once(':').map_or("", |(_, name)| name)
            ),
            None => format!("{} shown", self.keys().len()),
        }
    }

    fn render(&mut self, frame: &mut Frame) {
        let [tabs_area, filter_area, content_area, status_area] = Layout::vertical([
            Constraint::Length(1),
            Constraint::Length(3),
            Constraint::Fill(1),
            Constraint::Length(1),
        ])
        .areas(frame.area());
        self.drawn.filter = filter_area;

        let tabs = Tabs::new(TABS).select(self.tab);
        frame.render_widget(&tabs, tabs_area);
        self.drawn.tabs = Some(tabs.regions(tabs_area, &()));

        let filter = Paragraph::new(self.filter.as_str());
        frame.render_widget(filter.block(Block::bordered().title("Filter")), filter_area);

        let block = Block::bordered().title(TABS[self.tab]);
        let highlight = Style::new().reversed();
        let content = if self.tab == 0 {
            // Two lines an item, so that rows and items don't match one to one.
            let items = self
                .files
                .iter()
                .filter(|file| file.path.contains(&self.filter));
            let list = List::new(items.map(|file| format!("{}\n  {} bytes", file.path, file.size)))
                .block(block)
                .highlight_symbol("> ")
                .highlight_style(highlight);
            frame.render_stateful_widget(&list, content_area, &mut self.list);
            list.regions(content_area, &self.list)
        } else {
            let packages = self.packages();
            let rows = packages
                .iter()
                .map(|p| Row::new([p.name, p.version, p.license]));
            let widths = [
                Constraint::Fill(2),
                Constraint::Fill(1),
                Constraint::Fill(1),
            ];
            let table = Table::new(rows, widths)
                .header(Row::new(["Name", "Version", "License"]).bottom_margin(1))
                .block(block)
                .highlight_symbol("> ")
                .row_highlight_style(highlight);
            let mut state = self.table;
            frame.render_stateful_widget(&table, content_area, &mut state);
            let regions = table.regions(content_area, &state);
            self.table = state;
            regions
        };
        self.drawn.content = Some(content);
        frame.render_widget(self.status(), status_area);
    }

    /// Describes the last frame.
    fn tree(&self) -> Option<Tree> {
        let (tabs, content) = (self.drawn.tabs.as_ref()?, self.drawn.content.as_ref()?);

        // From regions.
        let tabs = semantics::element(tabs, "tabs", &mut |region, element| match region.kind {
            RegionKind::Tabs => element.label = Some("Views".into()),
            _ => element.actions = vec![ActionName::Click],
        });
        let keys = self.keys();
        let content =
            semantics::element(
                content,
                TABS[self.tab],
                &mut |region, element| match region.kind {
                    RegionKind::List | RegionKind::Table => {
                        element.label = Some(TABS[self.tab].into());
                    }
                    RegionKind::ListItem | RegionKind::Row => {
                        element.key.clone_from(&keys[region.index]);
                        element.actions = vec![ActionName::Click, ActionName::Focus];
                    }
                    _ => {}
                },
            );
        let focus = semantics::selected(&content).unwrap_or_else(|| "filter".into());

        // By hand.
        let caret = self.filter.chars().count();
        let filter = Element {
            label: Some("Filter".into()),
            value: Some(self.filter.clone()),
            selection: Some(Selection {
                anchor: caret,
                focus: caret,
            }),
            actions: vec![ActionName::SetValue],
            bounds: semantics::bounds(self.drawn.filter),
            ..Element::new(Role::Searchbox, "filter")
        };
        let status = Element {
            label: Some(self.status()),
            live: Some(Live::Polite),
            ..Element::new(Role::Status, "status")
        };
        Some(Tree {
            root: Element {
                label: Some("Browser".into()),
                children: vec![tabs, filter, content, status],
                ..Element::new(Role::Group, "browser")
            },
            focus,
            ..Tree::default()
        })
    }

    /// Does what a screen reader asked for.
    fn act(&mut self, key: &str, kind: ActionKind) {
        if let ActionKind::SetValue(value) = kind {
            self.set_filter(value);
        } else if let Some(tab) = (0..TABS.len()).find(|tab| key == format!("tabs/Tab {tab}")) {
            self.tab = tab;
        } else if let Some(index) = self.keys().iter().position(|item| item == key) {
            match kind {
                ActionKind::Click => self.open(index),
                _ => self.select(index),
            }
        }
    }

    /// Does what a click of the mouse asks for, which the same regions answer.
    fn click(&mut self, at: Position) {
        let (tabs, content) = (self.drawn.tabs.as_ref(), self.drawn.content.as_ref());
        let found = tabs
            .into_iter()
            .chain(content)
            .flat_map(|region| region.at(at));
        let found: Vec<_> = found.map(|region| (region.kind, region.index)).collect();
        for (kind, index) in found {
            match kind {
                RegionKind::Tab => self.tab = index,
                RegionKind::ListItem | RegionKind::Row => self.open(index),
                _ => {}
            }
        }
    }

    /// Returns whether to go on.
    fn key(&mut self, key: KeyCode) -> bool {
        self.opened = None;
        match key {
            KeyCode::Esc => return false,
            KeyCode::Tab => self.tab = (self.tab + 1) % TABS.len(),
            KeyCode::Up => self.select(self.selected().saturating_sub(1)),
            KeyCode::Down => self.select(self.selected() + 1), // rendering clamps it
            KeyCode::Enter => self.open(self.selected()),
            KeyCode::Char(typed) => self.set_filter(format!("{}{typed}", self.filter)),
            KeyCode::Backspace => {
                self.filter.pop();
                self.select(0);
            }
            _ => {}
        }
        true
    }
}

fn run(terminal: &mut DefaultTerminal) -> io::Result<()> {
    let mut app = App::new();
    let client = Client::start("Browser");
    loop {
        terminal.draw(|frame| app.render(frame))?;
        if client.wanted()
            && let Some(tree) = app.tree()
        {
            // The terminal keeps the last tree it could take.
            let _ = client.publish(&tree);
        }
        match event::read()? {
            Event::Key(key) if key.is_press() => {
                if !app.key(key.code) {
                    return Ok(());
                }
            }
            Event::Mouse(mouse) if mouse.kind == MouseEventKind::Down(MouseButton::Left) => {
                app.click(Position::new(mouse.column, mouse.row));
            }
            Event::Sequence(sequence) => {
                client.feed(&sequence.to_bytes());
            }
            _ => {}
        }
        for action in client.drain_actions() {
            app.act(&action.key, action.kind);
        }
    }
}

fn main() -> io::Result<()> {
    ratatui::run(|terminal| {
        crossterm::execute!(io::stdout(), event::EnableMouseCapture)?;
        let result = run(terminal);
        crossterm::execute!(io::stdout(), event::DisableMouseCapture)?;
        result
    })
}
