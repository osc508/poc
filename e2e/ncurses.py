#!/usr/bin/env python3
"""ncurses (~/osc508/ncurses-osc508, branch osc508): its menu and form demos, and the Linux kernel's nconfig, unmodified.

Build: configure --with-shared --enable-widec --prefix=$PWD/install && make libs install.libs install.includes, in
build/, then make demo_menus demo_forms in build/test, then e2e/ncurses_files/build.sh.
"""
import os
import pathlib
import tempfile

from common import ROOT, Run, Terminal, repo

r = Run("ncurses")
build = pathlib.Path(os.environ.get("NCURSES_BUILD", repo("ncurses") / "build"))
hint = "See the top of e2e/ncurses.py."
menus, forms = (r.need(build / "test" / name, hint) for name in ("demo_menus", "demo_forms"))
keys, nconf = (r.need(build / "nconf" / name, "Run e2e/ncurses_files/build.sh.") for name in ("keys", "nconf"))
tmp = tempfile.TemporaryDirectory()
ENV = {"TERMINFO": "/usr/share/terminfo"}


def press(t, spec, raw=False):
    t.write(spec) if raw else t.keys(spec)
    t.settle(0.2)


def do(t, node, action="click"):
    t.act(node, action)
    t.settle(0.2)


def at(t):
    return (t.focused() or {}).get("label")


with Terminal([menus], isolate=True, env=ENV) as t:
    t.wait_for_tree()
    t.settle(0.2)
    r.tree("menus", t)
    press(t, "<down>")
    r.tree("menus-file", t)
    press(t, "<right>")
    r.check(at(t) == "Select", "Right moves in the menu bar")
    press(t, "<down>")
    r.check(at(t) == "Tigers", "Down moves in the drop-down menu")
    r.problems("menus", t)

for timeout in ("-1", "50"):
    log = pathlib.Path(tmp.name) / "keys"
    with Terminal([keys, str(log), timeout], isolate=True, env=ENV) as t:
        t.wait_for_tree()
        t.settle(0.2)
        r.tree("ticks", t)
        press(t, "j")
        press(t, " ")
        r.check(at(t) == "Two, second" and t.focused().get("checked") is True, "ticking an item checks it")
        press(t, "<up>")
        press(t, "<esc>")
        do(t, t.find("option", "Three"))
        r.check(at(t) == "Three", "clicking an item moves to it")
        press(t, "s")
        r.check(at(t) == "Three", "the menu is described again after a shell")
        press(t, "q")
        t.close()
        r.check(log.read_text() == "106 32 27 91 65 27 115 Three", f"with a timeout of {timeout}, only what was typed reaches the program")
        r.problems("ticks", t)

with Terminal([forms], isolate=True, env=ENV) as t:
    t.settle(0.4)
    press(t, b"\x11", raw=True)
    t.wait_for_tree()
    t.settle(0.2)
    r.tree("forms", t)
    press(t, "Ann")
    r.check(t.focused().get("value") == "Ann", "typing changes the field")
    press(t, "5")
    r.check(t.focused().get("invalid") is True, "a digit in a name is invalid")
    press(t, b"\x08", raw=True)
    press(t, b"\x0e", raw=True)
    r.check(at(t) == "First Name", "Control-N moves to the next field")
    do(t, t.find("textbox", "Comments"))
    r.check(at(t) == "Comments", "clicking a field moves to it")
    press(t, "one<enter>two")
    r.tree("forms-typed", t)
    r.problems("forms", t)

linux = ROOT / "linux-main"
tools = build / "nconf" / "tools"
config = pathlib.Path(tmp.name) / ".config"
kernel = {
    **ENV, "srctree": linux, "SRCARCH": "x86", "ARCH": "x86", "KERNELVERSION": "6.0", "CC": tools / "cc",
    "LD": tools / "ld", "HOSTCC": "cc", "HOSTCXX": "c++", "CC_VERSION_TEXT": "clang", "RUSTC": "rustc", "PAHOLE": "pahole",
    "NM": "nm", "CLANG_FLAGS": "", "PAHOLE_VERSION": "0", "BINDGEN": "bindgen", "KCONFIG_CONFIG": config,
}
with Terminal([nconf, "Kconfig"], isolate=True, cwd=str(linux), env=kernel, rows=24, cols=90) as t:
    t.wait_for_tree(timeout=60)
    t.settle(0.3)
    r.tree("nconfig", t)
    press(t, "<down>")
    before = t.focused().get("checked")
    press(t, " ")
    r.check(at(t).startswith("64-bit kernel") and t.focused().get("checked") is not before, "Space toggles a setting")
    press(t, "<down><enter>")
    r.check(t.find("listbox")["label"] == "Processor type and features", "Enter opens a submenu, named by its title")
    r.tree("nconfig-submenu", t)
    press(t, "<esc>")
    t.settle(1.2)
    press(t, b"\x1bOP", raw=True)
    r.check(t.focused() is None or t.find("listbox") is None, "the help, which is drawn by hand, isn't taken for the menu")
    press(t, "<esc>")
    t.settle(1.2)
    r.check(at(t) == "Processor type and features", "the menu is described again after the help")
    press(t, b"\x1b[20~", raw=True)
    r.tree("nconfig-save", t)
    do(t, t.find("button", "don't save"))
    press(t, "<enter>")
    r.check(at(t) == "OK" and "NOT saved" in t.find("dialog")["label"], "clicking a button moves to it, and Enter presses it")
    press(t, "<enter>")
    t.close()
    r.check(t.exit_status == 0 and not config.exists(), "nconfig exits without saving")
    r.problems("nconfig", t)

r.finish()
