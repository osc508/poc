//! Turns what a Ratatui widget says about its regions into OSC 508 elements. Nothing here is
//! about this program, so it could be a library.

use osc508::{Bounds, Element, Role};
use ratatui::{
    layout::Rect,
    widgets::{Region, RegionKind},
};

/// A widget's elements, with everything filled in that its regions say. The widget's own element
/// gets `key`.
///
/// `describe` sees each region with its element, and adds what only the program knows. For items
/// and rows that can scroll or be filtered, that has to include a key that belongs to the thing
/// shown, because the one they come with is only their place in the list.
pub fn element(
    region: &Region,
    key: &str,
    describe: &mut impl FnMut(&Region, &mut Element),
) -> Element {
    let mut element = Element {
        bounds: bounds(region.area),
        ..Element::new(role(region.kind), key)
    };
    match region.kind {
        RegionKind::ListItem | RegionKind::Tab | RegionKind::Row => {
            element.selected = Some(region.selected);
        }
        RegionKind::Table => element.rows = Some(region.len),
        _ => {}
    }
    if region.kind == RegionKind::Row {
        element.row = Some(region.index);
    }
    // A row is named after its cells, and the rest after the lines of their text.
    element.label = Some(match region.kind {
        RegionKind::Row | RegionKind::Header | RegionKind::Footer => {
            join(region.children.iter().map(|cell| cell.text.as_str()))
        }
        _ => join(region.text.lines()),
    });
    describe(region, &mut element);

    for child in &region.children {
        let key = format!("{}/{:?} {}", element.key, child.kind, child.index);
        let mut child_element = self::element(child, &key, describe);
        match child.kind {
            RegionKind::ListItem | RegionKind::Tab => {
                child_element.pos = Some(child.index + 1);
                child_element.size = Some(region.len);
            }
            RegionKind::Cell => {
                child_element.col = Some(child.index);
                child_element.row = element.row;
                if region.kind == RegionKind::Header {
                    child_element.role = Role::ColumnHeader;
                }
            }
            _ => {}
        }
        element.children.push(child_element);
    }
    if region.kind == RegionKind::Table {
        element.cols = element.children.iter().map(|row| row.children.len()).max();
    }
    element
}

/// The key of the selected element in a widget.
pub fn selected(widget: &Element) -> Option<String> {
    let selected = widget
        .children
        .iter()
        .find(|child| child.selected == Some(true));
    selected.map(|child| child.key.clone())
}

/// Where a fullscreen program's element is.
pub fn bounds(area: Rect) -> Option<Bounds> {
    (!area.is_empty()).then_some(Bounds {
        col: area.x,
        row: area.y,
        cols: area.width,
        rows: area.height,
    })
}

/// Puts text that's apart on the screen into one label, so that it's read with pauses.
fn join<'a>(parts: impl Iterator<Item = &'a str>) -> String {
    let parts = parts.map(str::trim).filter(|part| !part.is_empty());
    parts.collect::<Vec<_>>().join(", ")
}

fn role(kind: RegionKind) -> Role {
    match kind {
        RegionKind::List => Role::Listbox,
        RegionKind::ListItem => Role::Option,
        RegionKind::Tabs => Role::TabList,
        RegionKind::Tab => Role::Tab,
        RegionKind::Table => Role::Grid,
        RegionKind::Header | RegionKind::Row | RegionKind::Footer => Role::Row,
        RegionKind::Cell => Role::GridCell,
        _ => Role::Generic,
    }
}
