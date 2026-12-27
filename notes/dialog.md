# dialog

Notes on the [proof of concept](https://github.com/osc508/dialog/pull/1).

- `osc508.c` and `osc508.h` are copies from the [C library](https://github.com/osc508/c).
- Nothing changes in terminals without OSC 508 support, apart from a short query at startup. `DIALOG_OSC508=0` turns that off too.
- Background tailboxes (`--tailboxbg`) shown beside another widget aren't described yet.
