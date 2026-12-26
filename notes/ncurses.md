# ncurses

Notes on the [proof of concept](https://github.com/osc508/ncurses/pull/1).

- `osc508.c` and `osc508.h` are copies from the [C library](https://github.com/osc508/c).
- Nothing is sent until a program shows a menu or form. In terminals without OSC 508 support, only a short query is added then. `NCURSES_NO_OSC508=1` turns that off too.
- ncurses doesn't know the title of a menu or the label of a field, so both are taken from the text next to them on the screen. That's a guess, and can be wrong.
- Marks that programs write into menu items, such as `[*]`, `<M>` and `--->`, become checked states and "submenu".
- Windows that a program draws by hand aren't described. In nconfig, those are the help and the search box.
- Forms work in ncurses' own `demo_forms`, which isn't in the recordings.

