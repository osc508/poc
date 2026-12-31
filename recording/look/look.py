#!/usr/bin/env python3
"""The one look of every demo video: Darkstar's colours, and JetBrains Mono at the same size in the picture.

Every number is here and nowhere else. A script that films gets its terminal's settings from mac(), linux() or
windows(), so a new copy of the scripts has the look by itself. Nobody's own terminal settings are read or changed,
and no font is installed: the four files in fonts/ go where only the terminal that is being filmed sees them.

    look.py ghostty        prints Ghostty's options for the Mac, one on each line, for a shell script"""
import json, os, pathlib, plistlib, shutil, subprocess, sys

NAME, FONT = "Darkstar", "JetBrains Mono"
# The same values as the Darkstar theme of Box and Ectoplasm.
TEXT, GROUND, SELECTED = "#d4e5ea", "#05181d", "#163f4b"
COLORS = ("#728186 #f1302f #758705 #9f7903 #0484ce #e5348c #088e85 #a9babf "
          "#87979c #ff776b #95ab07 #ca9a01 #39a8f8 #ff6ead #2ab3a8 #d4e5ea").split()

# The letters' size as a part of the picture's width, because the website shows every video equally wide.
# It gives lines of about 90 letters. 22 points in the Mac's 1200 is the most that leaves room for 17 lines under VoiceOver's panel.
SIZE = 22 / 1200
def pixels(width): return SIZE * width
def points(width, dpi=96): return round(pixels(width) * 72 / dpi, 1)  # the Mac has 72 points to the inch, Linux and Windows 96
MAC, LINUX, WINDOWS = points(1200, 72), points(960), points(800)  # 22, 13.2 and 11
COLUMNS, ROWS = 84, 18  # what fits in the picture on Linux, where the window doesn't fill it

FONTS = pathlib.Path(__file__).resolve().parent / "fonts"
if not FONTS.exists(): FONTS = FONTS.parent  # in the Windows VM they are next to this file
def ttf(): return sorted(FONTS.glob("JetBrainsMono-*.ttf"))
def rgb(c): return [int(c[i:i + 2], 16) for i in (1, 3, 5)]

def ghostty(size=MAC):
    """Also for Ectoplasm and GhostWin. Their font is JetBrains Mono already, from inside the app, so it isn't named: a name is only looked for on the system."""
    return [f"--font-size={size:g}", f"--background={GROUND}", f"--foreground={TEXT}", f"--cursor-color={TEXT}", f"--cursor-text={GROUND}",
            f"--selection-background={SELECTED}", f"--selection-foreground={TEXT}", *(f"--palette={i}={c}" for i, c in enumerate(COLORS))]

def kitty(size=MAC):
    pairs = {"font_family": FONT, "font_size": f"{size:g}", "background": GROUND, "foreground": TEXT, "cursor": TEXT, "cursor_text_color": GROUND,
             "selection_background": SELECTED, "selection_foreground": TEXT, **{f"color{i}": c for i, c in enumerate(COLORS)}}
    return [x for k, v in pairs.items() for x in ("-o", f"{k}={v}")]

# --- the Mac

def lend_font():
    """Makes the font usable by every app until the next logout, without installing it. Asking twice does no harm."""
    urls = ",".join(f"$.NSURL.fileURLWithPath({json.dumps(str(f))})" for f in ttf())
    subprocess.run(["osascript", "-l", "JavaScript", "-e", f"ObjC.import('CoreText'); ObjC.import('AppKit'); $.CTFontManagerRegisterFontsForURLs($([{urls}]), 3, null);"
                    f"if ($.NSFont.fontWithNameSize('JetBrainsMono-Regular', 12).isNil()) throw 'no font'"], check=True, capture_output=True, text=True)

def iterm2(suite, size=MAC):
    """Changes the default profile of the settings that only the recordings use. iTerm2's own are never touched."""
    if not suite or suite.startswith("com."): raise RuntimeError(f"not a suite of our own: {suite!r}")
    d = plistlib.loads(subprocess.run(["defaults", "export", suite, "-"], check=True, capture_output=True).stdout)
    profile = next((p for p in d.get("New Bookmarks", []) if p.get("Guid") == d.get("Default Bookmark Guid")), None)
    if profile is None: raise RuntimeError(f"iTerm2 has no default profile in {suite} yet, so open it once with that suite")
    c = lambda x: {"Color Space": "sRGB", "Alpha Component": 1.0, **{f"{n} Component": v / 255 for n, v in zip(("Red", "Green", "Blue"), rgb(x))}}
    new = {"Foreground Color": c(TEXT), "Background Color": c(GROUND), "Bold Color": c(TEXT), "Cursor Color": c(TEXT), "Cursor Text Color": c(GROUND),
           "Selection Color": c(SELECTED), "Selected Text Color": c(TEXT), **{f"Ansi {i} Color": c(x) for i, x in enumerate(COLORS)}}
    for k in [k for k in profile if k.endswith((" (Light)", " (Dark)"))]: del profile[k]
    profile.update(new, **{"Normal Font": f"JetBrainsMono-Regular {size:g}", "Use Non-ASCII Font": False, "Horizontal Spacing": 1.0, "Vertical Spacing": 1.0,
                           "Use Separate Colors for Light and Dark Mode": False, "Minimum Contrast": 0.0, "Transparency": 0.0, "Use Bright Bold": False})
    subprocess.run(["defaults", "import", suite, "-"], input=plistlib.dumps(d), check=True, capture_output=True)

def mac(runner, title=None):
    """Gives the acid test's Runner the look, before it starts its terminal."""
    term, opened, env = runner.terminal, runner.open, runner.zellij_env
    if term in ("ghostty", "zellij"): runner.open = lambda app, *more: opened(app, *more, *ghostty(), *([f"--title={title}"] if title else []))
    if term in ("kitty", "iterm2", "box"): lend_font()
    if term == "kitty": runner.open = lambda app, *more: opened(app, *kitty(), *more)  # the last argument is the program
    if term == "iterm2": iterm2(os.environ.get("ITERM_SUITE"))
    if term == "box":
        def with_settings():
            home, *rest = env(); f = home / ".config/box/config.kdl"; f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(f'font-family "{FONT}"\nfont-size {MAC:g}\nlight-theme "darkstar"\ndark-theme "darkstar"\n'); return home, *rest
        runner.zellij_env = with_settings

# --- Linux, inside session.sh, whose folders are all its own and go away after it

def linux(term, cmd, more):
    """The command and the extra environment of lindrive.py, with the look. gt.sh takes its window's size from LOOK_WINDOW."""
    data, conf = pathlib.Path(os.environ["XDG_DATA_HOME"]), pathlib.Path(os.environ["XDG_CONFIG_HOME"])
    if not data.is_relative_to("/tmp") or not conf.is_relative_to("/tmp"): raise RuntimeError("this isn't inside session.sh, so the settings would be someone's own")
    (data / "fonts").mkdir(parents=True, exist_ok=True); [shutil.copy(f, data / "fonts") for f in ttf()]
    if term in ("ghostty", "ectoplasm"):
        i = cmd.index("-e"); own = [a for a in cmd[1:i] if not a.startswith(("--font-size", "--window-width", "--window-height"))]
        return [cmd[0], *own, *ghostty(LINUX), f"--window-width={COLUMNS}", f"--window-height={ROWS}", *cmd[i:]], more
    if term == "konsole":
        f = data / f"konsole/{NAME}.colorscheme"; f.parent.mkdir(parents=True, exist_ok=True)
        part = lambda n, c: f"[{n}]\nColor={','.join(map(str, rgb(c)))}\n\n"
        f.write_text(f"[General]\nDescription={NAME}\nOpacity=1\n\n" + "".join(part(n + s, c) for s in ("", "Intense", "Faint") for n, c in (("Background", GROUND), ("Foreground", TEXT)))
                     + "".join(part(f"Color{i % 8}{'Intense' * (i > 7)}", c) for i, c in enumerate(COLORS)))
        look = {"ColorScheme": NAME, "Font": f"{FONT},{LINUX:g}", "TerminalColumns": COLUMNS, "TerminalRows": ROWS, "UseCustomCursorColor": "true", "CustomCursorColor": TEXT,
                "CustomCursorTextColor": GROUND, "BoldIntense": "true", "ScrollBarPosition": 2}
        i = cmd.index("-e"); own = [x for x in cmd[1:i] if x != "-p" and not x.startswith(("TerminalColumns", "TerminalRows"))]
        # its toolbar is light, and nobody uses it in a demo
        return [cmd[0], "--hide-toolbars", *own, *(x for k, v in look.items() for x in ("-p", f"{k}={v}")), *cmd[i:]], more
    if term == "gnome-terminal":  # its settings come from a file in the session's own folder instead of its defaults
        profile = {"use-theme-colors": "false", "background-color": f"'{GROUND}'", "foreground-color": f"'{TEXT}'", "palette": str(COLORS), "bold-color-same-as-fg": "true", "bold-is-bright": "false",
                   "cursor-colors-set": "true", "cursor-background-color": f"'{TEXT}'", "cursor-foreground-color": f"'{GROUND}'",
                   "highlight-colors-set": "true", "highlight-background-color": f"'{SELECTED}'", "highlight-foreground-color": f"'{TEXT}'",
                   "use-system-font": "false", "font": f"'{FONT} {LINUX:g}'", "scrollbar-policy": "'never'"}
        f = conf / "glib-2.0/settings/keyfile"; f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("[org/gnome/terminal/legacy/profiles:/:b1dcc9dd-5262-4d8d-a863-c897e6d979b9]\n" + "".join(f"{k}={v}\n" for k, v in profile.items())
                     + "\n[org/gnome/terminal/legacy]\ntheme-variant='dark'\n\n[org/gnome/desktop/interface]\ncolor-scheme='prefer-dark'\ntoolkit-accessibility=true\n")
        return cmd, {**more, "GSETTINGS_BACKEND": "keyfile", "LOOK_WINDOW": f"{COLUMNS}x{ROWS}"}
    raise RuntimeError(f"no look for {term} yet")

# --- the Windows VM

def windows(exe):
    """Puts the settings and the font in the terminal's own folder, where Windows Terminal reads them if there's a file called .portable.
    Returns the options for GhostWin and Ectoplasm, which have none of that. Don't make the text bigger with keys as well."""
    exe = pathlib.Path(exe)
    if exe.name.lower() != "windowsterminal.exe": return ghostty(WINDOWS)
    if not ttf(): raise RuntimeError("the font's files aren't next to look.py")
    for f in ttf():
        if not (exe.parent / f.name).exists(): shutil.copy(f, exe.parent)
    names = "black red green yellow blue purple cyan white".split(); names += ["bright" + n.title() for n in names]
    f = exe.parent / "settings/settings.json"; f.parent.mkdir(exist_ok=True); (exe.parent / ".portable").touch()
    # From the second start on, Windows Terminal takes the profiles that it made itself as deleted when settings.json doesn't list them. With none left
    # it falls back to its own look. So it forgets what it made, and there's always one profile of ours.
    (f.parent / "state.json").unlink(missing_ok=True); ours = "{05080508-0508-4508-8508-050805080508}"
    f.write_text(json.dumps({"defaultProfile": ours, "theme": "dark", "confirmCloseAllTabs": False, "schemes": [{"name": NAME, "background": GROUND, "foreground": TEXT, "cursorColor": TEXT, "selectionBackground": SELECTED, **dict(zip(names, COLORS))}],
        "profiles": {"defaults": {"colorScheme": NAME, "font": {"face": FONT, "size": WINDOWS}, "intenseTextStyle": "bold", "adjustIndistinguishableColors": "never", "opacity": 100, "useAcrylic": False}, "list": [{"guid": ours, "name": "Demo", "commandline": "cmd.exe"}]}}, indent=1), encoding="utf-8")
    return []

if __name__ == "__main__":
    if sys.argv[1:] != ["ghostty"]: sys.exit(__doc__)
    print("\n".join(ghostty()))
