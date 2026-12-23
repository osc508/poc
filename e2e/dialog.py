#!/usr/bin/env python3
"""dialog (~/osc508/dialog-osc508, branch osc508). Build: ./configure --with-ncursesw && make, in build/."""
import pathlib
import shlex
import tempfile

from common import Run, Terminal, repo

r = Run("dialog")
dialog = str(r.need(repo("dialog") / "build" / "dialog", "Build dialog-osc508 in its build folder."))
tmp = tempfile.TemporaryDirectory()
out = pathlib.Path(tmp.name) / "result"


class Dialog(Terminal):
    """dialog in a shell script, which keeps its answer (from stderr, as usual) in a file."""

    def __init__(self, *args, before="", tree=True, **options):
        self.case = options.pop("case")
        out.unlink(missing_ok=True)
        command = f"{before} {shlex.join([dialog, *map(str, args)])} 2>{shlex.quote(str(out))}"
        super().__init__(["sh", "-c", command], isolate=True, env={"ESCDELAY": "25"}, **options)
        self.expect_tree = tree

    def __enter__(self):
        super().__enter__()
        if self.expect_tree:
            self.wait_for_tree()
            self.settle(0.15)
        return self

    def press(self, keys):
        self.keys(keys)
        self.settle(0.15)

    def do(self, node, action, **options):
        self.act(node, action, **options)
        self.settle(0.15)

    def end(self, keys, status, answer=None):
        """Leave with some keys, and compare the exit status and what dialog wrote."""
        if keys:
            self.keys(keys)
        self.close()
        got = out.read_text()
        r.check(self.exit_status == status, f"{self.case}: exits with {status}" + ("" if self.exit_status == status else f", not {self.exit_status}"))
        if answer is not None:
            r.check(got == answer, f"{self.case}: answers {answer!r}" + ("" if got == answer else f", not {got!r}"))
        r.problems(self.case, self)


def at(t):
    return (t.focused() or {}).get("label")


items = ["a", "Apples", "b", "Bananas", "c", "Cherries", "d", "Dates"]

with Dialog("--backtitle", "Setup", "--title", "Quit", "--yesno", "Save?\\nReally?", 0, 0, case="yesno") as t:
    r.tree("yesno", t)
    t.press("<right>")
    r.check(at(t) == "No", "the arrows move between buttons")
    t.act(t.find("button", "Yes"), "click")
    t.end("", 0, "")

with Dialog("--colors", "--title", "Done", "--msgbox", "All \\Z1red\\Zn files\\nare copied", 0, 0, case="msgbox") as t:
    r.tree("msgbox", t)
    t.end("<enter>", 0, "")

with Dialog("--title", "Fruit", "--menu", "Choose one", 0, 0, 3, *items, case="menu") as t:
    r.tree("menu", t)
    names = [t.nodes[i]["label"] for i in t.find("dialog").get("labelled_by", [])]
    r.check(names == ["Fruit", "Choose one"], f"the title and prompt name the dialog: {names}")
    t.press("<down>")
    r.check(at(t) == "b, Bananas", "Down moves in the menu")
    t.press("<tab>")
    r.check(at(t) == "Cancel", "Tab moves to the next button")
    t.press("<up>")
    r.check(at(t) == "a, Apples" and "Cancel" in t.focused()["description"], "with another button, items say what Enter does")
    t.press("<tab>")
    t.press("<down><down><down>")
    r.tree("menu-scrolled", t)
    t.do(t.find("option", "c, Cherries"), "click")
    r.check(at(t) == "c, Cherries", "clicking an item moves to it")
    t.end("<enter>", 0, "c")

with Dialog("--title", "Fruit", "--inputmenu", "Rename some", 0, 60, 12, *items, case="inputmenu") as t:
    r.tree("inputmenu", t)
    t.press("<down>")
    t.do(t.find("button", "Rename"), "click")
    t.press("<end> pie")
    r.tree("inputmenu-edit", t)
    t.end("<enter>", 3, "RENAMED b Bananas pie")

for kind, answer in (("checklist", "a b d"), ("radiolist", "d")):
    states = [x for n in range(4) for x in (*items[2 * n:2 * n + 2], "on" if n == 0 else "off")]
    with Dialog("--title", "Fruit", f"--{kind}", "Choose some", 0, 0, 4, *states, case=kind) as t:
        r.tree(kind, t)
        if kind == "checklist":
            t.press("<down><space>")
            r.check(t.focused().get("checked") is True, "Space checks the item")
        t.do(t.find(label="d, Dates"), "click")
        r.check(at(t) == "d, Dates" and t.focused().get("checked") is True, "clicking an item checks it")
        t.end("<enter>", 0, answer)

nodes = ["1", "Food", "off", "0", "2", "Fruit", "off", "1", "3", "Apples", "on", "2", "4", "Drinks", "off", "0"]
with Dialog("--title", "Shop", "--treeview", "Choose", 0, 0, 4, *nodes, case="treeview") as t:
    r.tree("treeview", t)
    t.do(t.find("treeitem", "Drinks"), "click")
    t.end("<enter>", 0, "4")

with Dialog("--title", "Fruit", "--buildlist", "Choose some", 0, 0, 4, *states, case="buildlist") as t:
    r.tree("buildlist", t)
    t.do(t.find("option", "Cherries"), "click")
    r.check(at(t) == "Dates", "clicking an item moves it to the other column")
    r.tree("buildlist-moved", t)
    t.end("<enter>", 0, "a c")

with Dialog("--title", "User", "--inputbox", "Your name", 0, 0, "Zoë", case="inputbox") as t:
    r.tree("inputbox", t)
    t.press("x<left>")
    r.tree("inputbox-typed", t)
    t.press("<tab>")
    r.check(at(t) == "OK", "Tab leaves the field")
    t.do(t.find("textbox"), "click")
    r.check(t.focused()["role"] == "textbox", "clicking the field moves to it")
    t.end("<enter>", 0, "Zoëx")

with Dialog("--title", "User", "--insecure", "--passwordbox", "Password", 0, 0, case="passwordbox") as t:
    t.press("hunter2")
    r.tree("passwordbox", t)
    r.check(all(s not in t.render() for s in ("hunter2", "*******")), "the password isn't sent")
    t.end("<enter>", 0, "hunter2")

form = ["Name:", 1, 1, "Ann", 1, 10, 20, 0, 0, "Pin:", 2, 1, "12", 2, 10, 20, 0, 1, "Host:", 3, 1, "box", 3, 10, 20, 0, 2]
with Dialog("--title", "User", "--mixedform", "Fill in", 0, 0, 0, *form, case="mixedform") as t:
    r.tree("mixedform", t)
    t.press("<down><end>34")
    r.check(at(t) == "Pin:" and "1234" not in t.render(), "Down moves to the next field")
    t.do(t.find("textbox", "Name:"), "click")
    r.check(at(t) == "Name:", "clicking a field moves to it")
    t.end("<enter>", 0, "Ann\n1234\nbox\n")

text = pathlib.Path(tmp.name) / "text"
text.write_text("".join(f"Line {n}\n" for n in range(1, 41)))
with Dialog("--title", "Notes", "--editbox", text, 12, 40, case="editbox") as t:
    t.press("<down><right>é")
    r.check(t.focused()["value"].startswith("Line 1\nLéine 2\n"), "typing changes the text")
    r.tree("editbox", t)
    t.end("<tab><enter>", 0)

with Dialog("--title", "Notes", "--textbox", text, 12, 40, case="textbox") as t:
    r.tree("textbox", t)
    t.press("<down>")
    r.check(t.find(label="Line 9") is not None, "Down scrolls the text")
    r.tree("textbox-scrolled", t)
    t.end("<enter>", 0)

with Dialog("--title", "Volume", "--rangebox", "How loud", 0, 40, 0, 10, 5, case="rangebox") as t:
    r.tree("rangebox", t)
    t.do(t.find("slider"), "increment")
    r.check(t.focused().get("num") == 6, "increment raises the value")
    t.do(t.find("slider"), "decrement")
    t.do(t.find("slider"), "decrement")
    t.end("<enter>", 0, "4")

with Dialog("--title", "When", "--calendar", "Pick a day", 0, 0, 9, 12, 2026, case="calendar") as t:
    r.tree("calendar", t)
    r.check(t.focused()["description"] == "Wednesday 9 December 2026", "the button says the date")
    t.do(t.find("spinbutton", "Year"), "click")
    t.press("<tab><right>")
    r.check(at(t) == "Thursday 10 December 2026", "Right moves to the next day")
    t.do(t.find("gridcell", "Friday 25 December 2026"), "click")
    r.check(at(t) == "Friday 25 December 2026", "clicking a day moves to it")
    t.do(t.find("spinbutton", "Month"), "click")
    t.do(t.find("spinbutton", "Month"), "increment")
    r.check(t.focused().get("value") == "January", "increment changes the month")
    t.end("<enter>", 0, "25/01/2027")

with Dialog("--title", "When", "--timebox", "Pick a time", 0, 0, 9, 41, 0, case="timebox") as t:
    r.tree("timebox", t)
    t.do(t.find("spinbutton", "Hour"), "click")
    t.do(t.find("spinbutton", "Hour"), "increment")
    t.do(t.find("spinbutton", "Minute"), "click")
    t.press("<down>")
    r.check(at(t) == "Minute", "clicking a box moves to it")
    t.end("<enter>", 0)

files = pathlib.Path(tmp.name) / "files"
(files / "sub").mkdir(parents=True)
for name in ("one", "two"):
    (files / name).touch()
with Dialog("--title", "Open", "--fselect", "files/", 8, 60, case="fselect", cwd=tmp.name) as t:
    r.tree("fselect", t)
    t.do(t.find("option", "two"), "click")
    r.check(at(t) == "two", "clicking a file moves to it")
    t.press("<space>")
    r.check(t.find("textbox")["value"] == "files/two", "Space copies it to the field")
    t.end("<enter>", 0, "files/two")

with Dialog("--title", "Copy", "--gauge", "Copying", 0, 40, 0, case="gauge",
            before="(sleep .5; echo 10; sleep .5; printf 'XXX\\n50\\nHalf way\\nXXX\\n'; sleep 1) |") as t:
    r.tree("gauge", t)
    t.settle(0.8)
    r.tree("gauge-half", t)
    t.end("", 0)

with Dialog("--title", "Build", "--programbox", "Output", 14, 40, case="programbox",
            before="(echo one; sleep .4; echo two; seq 100 105; sleep .3) |") as t:
    t.settle(0.8)
    r.tree("programbox", t)
    said = " ".join(a["text"] for a in t.announcements)
    r.check(said == "one two 100 101 102 103 104 105", f"every new line is announced once: {said!r}")
    t.end("<enter>", 0)

with Dialog("--title", "Log", "--tailbox", text, 10, 40, case="tailbox") as t:
    with text.open("a") as f:
        f.write("Something new\n")
    t.settle(1)
    said = [a["text"] for a in t.announcements]
    r.check(said == ["Something new"], f"new lines are announced: {said}")
    r.tree("tailbox", t)
    t.end("<enter>", 0)

with Dialog("--title", "Wait", "--pause", "Restarting", 0, 40, 9, case="pause") as t:
    r.tree("pause", t, [(r"\b[789]/9|num=[789]", "N")])
    t.end("<enter>", 0)

for kind, args in (("infobox", ["--infobox", "Copying files", 0, 0]), ("mixedgauge", ["--mixedgauge", "Files", 0, 0, 33, "one", "0", "two", "-50"])):
    with Dialog("--title", "Please wait", *args, case=kind, tree=False) as t:
        t.close()
        r.compare(kind, "\n".join(a["text"] for a in t.announcements))
        r.problems(kind, t)

with Dialog("--title", "Help", "--hfile", text, "--hline", "F1 for help", "--msgbox", "Hello", 0, 0, case="help") as t:
    t.press("\\x1bOP")
    r.check(t.find("document") is not None, "F1 shows the help file")
    t.press("<enter>")
    r.tree("help", t)
    t.end("<enter>", 0)

with Dialog("--yesno", "Go on?", 0, 0, "--and-widget", "--menu", "Choose one", 0, 0, 3, *items, case="and-widget") as t:
    before = set(t.nodes)
    t.press("<enter>")
    # Otherwise a button with a new label is all that a screen reader hears of.
    r.check(before & set(t.nodes) == {1}, "only the root is the same in a second widget")
    r.check(at(t) == "a, Apples", "a second widget replaces the first")
    t.end("<enter>", 0, "a")

for name, options in (("without support", {"support": False}), ("without a screen reader", {"consumer": False})):
    with Dialog("--menu", "Choose one", 0, 0, 3, *items, case=name.replace(" ", "-"), tree=False, **options) as t:
        t.settle(0.5)
        t.press("<down>")
        t.end("<enter>", 0, "b")
        r.check(t.stats["sequences"] == 0, f"sends nothing to a terminal {name}")

r.finish()
