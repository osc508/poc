# Ratatui widget regions, as a prototype

An experiment with joshka's idea in
[ratatui discussion 2888](https://github.com/ratatui/ratatui/discussions/2888): widgets tell the
app what regions they have inside them, and the app maps those to its own data. It asks whether an
OSC 508 tree can be built mostly from that.

- `widget-regions.patch` adds a `WidgetRegions` trait to Ratatui, and implements it for `List`,
  `Table` and `Tabs`.
- `src/semantics.rs` turns any widget's regions into OSC 508 elements.
- `src/main.rs` is a small file and package browser. It uses the same regions for mouse clicks.
- `tests/terminal.py` runs it in a pretend terminal, and compares every tree with the screen at the
  moment it arrives.

It uses the [patched crossterm](https://github.com/osc508/crossterm/tree/osc508), because
crossterm 0.29 drops the terminal's OSC 508 messages. Ratatui goes beside this repository:

```sh
git clone https://github.com/ratatui/ratatui ../../../ratatui-regions
git -C ../../../ratatui-regions checkout 6db589aae4b03d43382bbebc1c85b706ca4a25a6
git -C ../../../ratatui-regions am "$PWD/widget-regions.patch"
cargo run
python3 tests/terminal.py target/debug/ratatui-regions-demo --outline  # needs pyte
```

Tab switches view, letters filter, the arrow keys move, Enter opens and Escape quits.

## What regions leave to the app

- A key for each item, looked up by the region's index. Ids have to follow the item when it
  scrolls or the list is filtered, and only the app knows what an item is.
- Names for the widgets themselves, and which actions their items take.
- Better wording than what's on screen, where that matters. Atuin says "2 minutes ago" where it
  shows "2m ago", for example.
- Anything drawn without a widget that has regions. Here, that's the filter and the status line.

## Not covered

- Widgets other than those three. A program with a list widget of its own, such as Atuin, would
  have to implement the trait for it.
- Programs that draw inline rather than on the whole screen.
- What a screen reader says. That hasn't been tried.
