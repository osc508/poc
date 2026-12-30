#!/usr/bin/env python3
"""Helix (~/osc508/helix-osc508, branch osc508). Build: cargo build (writes target/debug/hx)."""
import atexit
import os
import pathlib
import shutil
import signal
import tempfile
import time

from common import Run, Terminal, Timeout, repo

r = Run("helix")
hx = r.need(repo("helix") / "target" / "debug" / "hx", "Run `cargo build` in helix-osc508.")
folder = pathlib.Path(tempfile.mkdtemp(prefix="osc508-helix-"))
atexit.register(shutil.rmtree, folder, True)
(folder / "poem.txt").write_text("".join(f"line {i} alphabet alligator\n" for i in range(1, 201)))
(folder / "even.txt").write_text("".join(f"row {i:03} same length\n" for i in range(1, 201)))
(folder / "other.txt").write_text("another file\n")
(folder / "wide.txt").write_text(("漢字" * 40 + "\n") * 200)
(folder / "long.txt").write_text("a" * 20000 + "\nshort\n")
(folder / "windows.txt").write_bytes(b"one\r\ntwo\r\n")
project = pathlib.Path(tempfile.mkdtemp(prefix="osc508-helix-"))
atexit.register(shutil.rmtree, project, True)
(project / ".helix").mkdir()
(project / ".helix" / "config.toml").write_text("")
(project / "notes.txt").write_text("a project\n")


def start(file, cwd=folder, **kw):
    return Terminal([hx, file], cwd=str(cwd), isolate=True, env={"HELIX_RUNTIME": str(repo("helix") / "runtime")}, **kw)


def field(t):
    return t.focused()


def caret(t):
    return field(t)["sel"]["focus"]


def at(t, n=6):
    """The text from the caret on."""
    return field(t)["value"][caret(t):][:n]


def line(t):
    """The line the caret is on."""
    text = field(t)["value"]
    return text[text.rfind("\n", 0, caret(t)) + 1:].split("\n")[0]


def box(t, node=None):
    """Where an element is, as [column, row, columns, rows]."""
    return (node or field(t)).get("bounds")


def rows(t):
    """The rows that the options on screen are on."""
    return [box(t, option) and box(t, option)[1] for option in t.find_all("option")]


def press(t, keys):
    t.keys(keys)
    t.settle()


def act(t, node, action, **kw):
    t.act(node, action, **kw)
    t.settle()


def leave(t, command=":q!"):
    press(t, command)
    t.keys("<enter>")
    t.close()


with start("poem.txt") as t:
    t.wait_for_tree()
    t.settle()
    r.check(field(t)["role"] == "textbox" and field(t)["label"] == "poem.txt", "the focus is on the text")
    # The bottom two rows are the status line and the command line, and the line numbers are on the left.
    r.check(box(t)[0] > 0 and box(t)[1:] == [0, 100 - box(t)[0], 28], "the text has bounds")
    press(t, "j")
    r.check(at(t) == "line 2", "j moves the caret to line 2")
    press(t, "w")
    sel = field(t)["sel"]
    r.check(field(t)["value"][sel["anchor"]:sel["focus"]] == "line ", "w selects a word")
    press(t, "i")
    r.check(field(t)["sel"]["anchor"] == caret(t), "insert mode has a caret, not a selection")
    r.check(t.find("status", "Insert mode"), "and says so")
    press(t, "x")
    r.check("xline 2" in field(t)["value"], "typing changes the text")
    press(t, "<esc>")
    r.tree("text", t)
    press(t, "40j")
    first = field(t)["value"].split("\n")[0]
    press(t, "j")
    r.check(line(t).startswith("line 43 "), "the caret is on the line it moved to")
    r.check(field(t)["value"].split("\n")[0] != first, "scrolling a line replaces the text")

    press(t, " ")
    r.check(t.find("note", "Space"), "the keys that can follow Space are listed")
    press(t, "f")
    r.check(t.find("dialog", "Files"), "the file picker has a name")
    r.check(field(t)["role"] == "combobox" and t.current()["label"] == "even.txt", "the focus is on its filter, which names the first file")
    r.check(box(t)[1] == 1 and rows(t) == list(range(3, 9)), "the filter and each file have bounds")
    press(t, "<down>")
    r.check(field(t)["role"] == "option", "Down moves the focus to a file")
    press(t, "wide")
    r.check(field(t)["role"] == "combobox" and t.current()["label"] == "wide.txt", "typing brings it back to the filter")
    r.tree("picker", t)
    act(t, field(t), "set_value", value={"value": "other"})
    r.check(field(t)["value"] == "other" and t.current()["label"] == "other.txt", "set_value filters the files")
    act(t, t.find("option", "other.txt"), "click")
    r.check(field(t)["role"] == "textbox" and field(t)["value"] == "another file\n", "click opens a file")

    press(t, ":them")
    r.check(field(t)["label"] == "Command" and field(t)["value"] == "them", "the command line is a field")
    r.check(box(t)[:2] == [1, 29] and rows(t) == [28], "the command line and its completion have bounds")
    r.tree("command", t)
    press(t, "<tab>")
    r.check(field(t)["role"] == "option" and field(t)["label"] == "theme", "Tab moves the focus to a completion")
    press(t, "<esc>")

    press(t, ":")
    first = t.find_all("option")
    r.check(len({tuple(box(t, option) or ()) for option in first}) == len(first), "each command has bounds of its own")
    r.check(len(first) < first[0]["size"], "only the commands on screen are sent")
    press(t, "<stab>")
    r.check(field(t)["pos"] == field(t)["size"] and box(t), "the last command is sent once it's on screen")
    press(t, "<esc>")

    os.kill(t.pid, signal.SIGTSTP)
    t.wait(lambda: not t.session, "the end of the session")
    r.check(True, "stopping ends the session")
    time.sleep(1)
    os.kill(t.pid, signal.SIGCONT)
    t.wait(lambda: t.session and t.nodes, "a new session")
    t.settle()
    r.check(field(t)["role"] == "textbox", "continuing starts another")
    leave(t)
    r.check(t.exit_status == 0, ":q! exits")
    r.problems("text", t)

with start("poem.txt") as t:
    t.wait_for_tree()
    t.settle()
    text = field(t)["value"]
    offset = text.index("alphabet alligator\nline 4")
    act(t, field(t), "set_selection", value={"anchor": offset, "focus": offset + 8})
    r.check(field(t)["sel"] == {"anchor": offset, "focus": offset + 8}, "set_selection selects a word")
    press(t, "d")
    r.check("line 3  alligator" in field(t)["value"], "and d deletes it")
    act(t, field(t), "set_selection", value={"anchor": 0, "focus": 0})
    r.check(caret(t) == 0 and line(t) == "line 1 alphabet alligator", "set_selection moves the caret")
    text = field(t)["value"]
    act(t, field(t), "set_value", value={"value": text.replace("line 2 alphabet", "line two")})
    r.check("line two alligator\n" in field(t)["value"] and "modified" in field(t)["description"], "set_value changes the text")
    r.tree("edited", t)
    press(t, "u")
    r.check(field(t)["value"] == text, "u undoes it")
    press(t, "U")
    leave(t, ":wq")
    r.problems("edited", t)
lines = (folder / "poem.txt").read_text().splitlines()
r.check(lines[1:3] == ["line two alligator", "line 3  alligator"] and len(lines) == 200, "the rest of the file is as it was")

with start("windows.txt") as t:
    t.wait_for_tree()
    t.settle()
    act(t, field(t), "set_value", value={"value": field(t)["value"].replace("two", "new\ntwo")})
    leave(t, ":wq")
    r.problems("windows", t)
r.check((folder / "windows.txt").read_bytes() == b"one\r\nnew\r\ntwo\r\n", "set_value keeps Windows line endings")

with start("even.txt") as t:
    t.wait_for_tree()
    t.settle()
    press(t, "40j")
    wrong = []
    for n in range(42, 72):
        t.keys("j")
        try:
            t.wait(lambda: line(t).startswith(f"row {n:03}"), timeout=2)
        except Timeout:
            wrong.append(n)
    r.check(not wrong, f"the caret is on the right line for 30 lines of scrolling {wrong or ''}".rstrip())
    leave(t)
    r.problems("even", t)

with start("wide.txt", rows=90, cols=200) as t:
    t.wait_for_tree()
    t.settle()
    press(t, "80j")
    r.check(len(field(t)["value"].encode()) <= 16384 and at(t, 2) == "漢字", "text over 16 KiB keeps the lines around the caret")
    leave(t)
    r.problems("wide", t)

with start("long.txt") as t:
    t.wait_for_tree()
    t.settle()
    r.check(field(t)["value"] == "a" * 4096 and caret(t) == 0, "a line over 16 KiB is sent in parts")
    press(t, "gl")
    value = field(t)["value"]
    r.check(value == "a" * (20000 - 4 * 4096) + "\n" and at(t) == "a\n", "the part with the caret in it")
    act(t, field(t), "set_value", value={"value": value[:-1] + "b\n"})
    leave(t, ":wq")
    r.problems("long", t)
r.check((folder / "long.txt").read_text() == "a" * 20000 + "b\nshort\n", "set_value keeps the other parts")

with start("notes.txt", project) as t:
    t.wait_for_tree()
    t.settle()
    question = t.find("alertdialog", "Trust this workspace?")
    r.check(question and "arbitrary code" in question["description"], "the question about trust is a dialog")
    r.check(field(t)["label"] == "Trust" and field(t)["selected"], "the focus is on the first answer")
    r.check(len(set(rows(t))) == 2 and None not in rows(t), "both answers have bounds")
    r.tree("trust", t)
    press(t, "<down>")
    r.check(field(t)["label"] == "Never", "Down moves the focus to the second")
    act(t, t.find("option", "Trust"), "focus")
    r.check(field(t)["label"] == "Trust", "focus moves it back")
    act(t, t.find("option", "Never"), "click")
    r.check(not t.find_all("alertdialog") and field(t)["role"] == "textbox", "click answers, and the focus goes to the text")
    leave(t)
    r.problems("trust", t)

with start("poem.txt", support=False) as t:
    t.settle(1)
    leave(t)
    r.check(t.exit_status == 0 and t.queried and not t.sessions and not t.stats["sequences"] and not t.errors,
            "a terminal without support gets one question and nothing else")

r.finish()
