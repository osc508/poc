"""launch.py PROGRAM [delay]: starts one proof of concept with made-up data and settings of its own.

The same file runs on macOS, in the Linux VM and in the Windows VM. Nothing reads the real history,
repositories or settings, and nothing leaves the machine: the model, Wikipedia and the API are pretend."""
import http.server, json, os, pathlib, shutil, signal, subprocess, sys, tempfile, threading, time
name = sys.argv[1]; delay = float(sys.argv[2]) if len(sys.argv) > 2 else 0
WIN, MAC = os.name == "nt", sys.platform == "darwin"
R = pathlib.Path.home() / "osc508" if WIN else pathlib.Path(__file__).resolve().parents[3]
M = pathlib.Path.home() / "matrix"
def exe(mac, linux, win): return str(R / mac if MAC else M / linux if not WIN else R / win)
FZF = exe("fzf-osc508/bin/fzf", "bin/fzf", "fzf.exe")
HARNESS = R if WIN else R / "poc/harness"
top = pathlib.Path(tempfile.mkdtemp(prefix="m-", dir=None if WIN else "/tmp")); home = top / "home"; work = top / "project"
home.mkdir(); work.mkdir()
env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "ZELLIJ", "FZF_", "ATUIN_", "GIT_", "LG_", "POSTING_"))}
env.update(HOME=str(home), XDG_CONFIG_HOME=str(top / "c"), XDG_DATA_HOME=str(top / "d"), XDG_CACHE_HOME=str(top / "k"), XDG_STATE_HOME=str(top / "s"), TERM_PROGRAM_VERSION=env.get("TERM_PROGRAM_VERSION", ""))
if WIN: env.update(USERPROFILE=str(home), APPDATA=str(top / "c"), LOCALAPPDATA=str(top / "d"), PYTHONUTF8="1")
node = shutil.which("node", path=env["PATH"] + ":/opt/homebrew/bin") or os.path.expanduser("~/.local/share/mise/installs/node/latest/bin/node")
if MAC and not os.path.exists(node or ""): node = str(next((pathlib.Path.home() / ".local/share/mise/installs/node").glob("*/bin/node")))
def write(p, t): p.parent.mkdir(parents=True, exist_ok=True); p.write_text(t, encoding="utf-8"); return p
def uri(p): return p.as_uri()
signal.signal(signal.SIGINT, lambda *a: None)
def run(*cmd, cwd=work, **more):
    return subprocess.call([str(c) for c in cmd], cwd=cwd, env={**env, **more})
def title():
    sys.stdout.write(f"\033]0;{name}\007\033[2J\033[H"); sys.stdout.flush()

def fzf():
    if WIN: return subprocess.run([FZF, "--semantic-tree"], input=b"apple\napricot\nbanana\nblueberry\ncherry\n", env=env).returncode
    return subprocess.run([FZF, "--semantic-tree"] if WIN else [FZF], input=b"apple\napricot\nbanana\nblueberry\ncherry\n", env=env, stdout=subprocess.PIPE).returncode
def atuin():
    a = exe("atuin-osc508/target/release/atuin", "bin/atuin", "atuin.exe")
    h = write(top / "hist", "".join(f": {1767268800 + i * 100}:0;{c}\n" for i, c in enumerate(["cargo build --release", "cargo test", "git status", "ls -la", "make install"])))
    env.update(ATUIN_CONFIG_DIR=str(top / "c/atuin"), ATUIN_DAEMON__ENABLED="false", ATUIN_DAEMON__AUTOSTART="false", SHELL="powershell" if WIN else "/bin/zsh", ATUIN_SESSION="0123456789abcdef0123456789abcdef")
    write(top / "c/atuin/config.toml", "update_check = false\n")
    subprocess.run([a, "import", "zsh"], env={**env, "HISTFILE": str(h)}, capture_output=True, stdin=subprocess.DEVNULL); title()
    return run(a, "search", "-i")
def lazygit():
    g = dict(env, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", **{f"GIT_{r}_{k}": v for r in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "Tester"), ("EMAIL", "tester@example.com"), ("DATE", "2026-01-01T12:00:00Z"))})
    def git(*a): subprocess.run(["git", *a], cwd=work, env=g, check=True, capture_output=True)
    git("init", "-q", "-b", "main"); git("commit", "-q", "--allow-empty", "-m", "First commit"); write(work / "a.txt", "a\n"); git("add", "a.txt"); git("commit", "-q", "-m", "Add a"); git("branch", "feature")
    write(work / "a.txt", "a\nmore a\n"); write(work / "b.txt", "b\n"); env.update({k: v for k, v in g.items() if k.startswith("GIT_")})
    c = write(top / "lg.yml", "disableStartupPopups: true\nupdate:\n  method: never\ngit:\n  autoFetch: false\ngui:\n  showRandomTip: false\n  showCommandLog: false\n")
    return run(exe("lazygit-osc508/lazygit", "bin/lazygit", "lazygit.exe"), LG_CONFIG_FILE=c.as_posix())
def wiki():
    for n in ("open", "xdg-open"): write(top / "bin" / n, "#!/bin/sh\n").chmod(0o755)
    return run(node, R / "wiki-cli-osc508/bin/wiki", PATH=str(top / "bin") + os.pathsep + env["PATH"], NODE_OPTIONS=f"--import={uri(HARNESS / 'fake_wikipedia.mjs')}")
def nanocoder():
    sys.path.insert(0, str(HARNESS)); from fake_model import serve
    m = serve(); now = time.time() * 1000
    write(top / "c/agents.config.json", json.dumps({"nanocoder": {"providers": [{"name": "pretend", "baseUrl": f"http://127.0.0.1:{m.server_port}/v1", "models": ["pretend-model"]}]}}))
    write(top / "k/nanocoder/models.json", json.dumps({"data": {}, "fetchedAt": now, "expiresAt": now + 864e5}))
    return run(node, R / "nanocoder-osc508/dist/cli.js", NANOCODER_CONFIG_DIR=str(top / "c"), NANOCODER_DATA_DIR=str(top / "d"), NANOCODER_NO_UPDATE_CHECK="1")
def opencode():
    sys.path.insert(0, str(HARNESS)); from fake_model import serve
    m = serve(answer="Why do programmers like dark mode? Because **light attracts bugs**.", delay=.08, title="A joke")
    env["OPENCODE_CONFIG_CONTENT"] = json.dumps({"update": "disable", "model": "pretend/pretend-model", "providers": {"pretend": {
        "name": "Pretend", "package": "aisdk:@ai-sdk/openai-compatible", "settings": {"baseURL": f"http://127.0.0.1:{m.server_port}/v1", "apiKey": "none"},
        "models": {"pretend-model": {"name": "Pretend model", "limit": {"context": 100000, "output": 4000}}}}}})
    bun = shutil.which("bun") or str(R.parent / ".local/share/mise/installs/bun/1.4.4/bin/bun")
    if not MAC: bun = exe("", "bun/bun", "bun/bun.exe")
    src = (R if MAC else M / "src" if not WIN else R) / "opencode-osc508/packages/cli"
    if WIN: env["BUN_RUNTIME_TRANSPILER_CACHE_PATH"] = str(R / "bun-cache")  # the home folder is new each time, and compiling it all takes a minute there
    return run(bun, "run", "src/index.ts", "--standalone", work, cwd=src)
def posting():
    plants = [{"name": n, "water": w} for n, w in (("fern", "daily"), ("moss", "daily"), ("cactus", "monthly"))]
    class Api(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            ok = self.path.startswith("/plants"); b = json.dumps(plants if ok else {"error": "no such thing"}).encode(); time.sleep(.3)
            self.send_response(200 if ok else 404); self.send_header("content-type", "application/json"); self.send_header("content-length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def log_message(self, *a): pass
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Api); threading.Thread(target=s.serve_forever, daemon=True).start(); g = work / "garden"
    for f, t in {"add": "name: Add a plant\nmethod: POST\nurl: {}/plants\n", "list": "name: List plants\nurl: {}/plants\n", "tools": "name: List tools\nurl: {}/tools\n"}.items():
        write(g / f"{f}.posting.yaml", t.format(f"http://127.0.0.1:{s.server_port}"))
    return run(exe("posting-osc508/.venv/bin/posting", "venv/bin/posting", "venv/Scripts/posting.exe"), "--collection", g, cwd=g, POSTING_HEADING__SHOW_HOST="false")
def molerat():
    return run(exe("molerat-osc508/target/debug/examples/ratatui-pantry-osc508", "bin/ratatui-pantry-osc508", "ratatui-pantry-osc508.exe"))
def dialog():
    d = exe("dialog-osc508/build/dialog", "bin/dialog", ""); q = dict(stderr=subprocess.DEVNULL, env={**env, "ESCDELAY": "25"})
    subprocess.call([d, "--title", "Fruit", "--menu", "Pick one", "0", "0", "0", "a", "Apples", "b", "Bananas", "c", "Cherries"], **q)
    subprocess.call([d, "--title", "Basket", "--checklist", "Pick some", "0", "0", "0", "a", "Apples", "off", "b", "Bananas", "off"], **q)
    return subprocess.call([d, "--title", "Quit", "--yesno", "Save your basket?", "0", "0"], **q)
def zellij():
    z = exe("zellij-osc508/target/release/zellij", "bin/zellij", "zellij/zellij.exe"); sock = tempfile.mkdtemp(prefix="z", dir=None if WIN else "/tmp")
    env["XDG_CONFIG_HOME"] = str(home / ".config"); c = write(home / ".config/zellij/config.kdl", "show_startup_tips false\nshow_release_notes false\nshow_setup_screen false\n" + (f'layout_dir "{top.as_posix()}"\n' if WIN else ""))
    p = write(top / "p.sh", f"#!/bin/sh\nprintf 'apple\\napricot\\nbanana\\nblueberry\\ncherry\\n' | {FZF}\nsleep 1\n"); p.chmod(0o755)
    l = write(top / "l.kdl", f"""layout {{
    tab name="fruit" focus=true {{
        pane split_direction="vertical" {{
            pane command="sh" focus=true {{
                args "-c" "exec {p}"
            }}
            pane command="sh"
        }}
    }}
    tab name="second" {{
        pane command="sh"
    }}
}}
""")
    env["SHELL"] = "cmd.exe" if WIN else "/bin/sh"
    if WIN:
        for f in ("Roaming", "Local", "LocalLow"): (home / "AppData" / f).mkdir(parents=True)
        env.update(APPDATA=str(home / "AppData/Roaming"), LOCALAPPDATA=str(home / "AppData/Local"))
        q = write(top / "p.cmd", f'@type "{write(top / "list", chr(10).join(["apple", "apricot", "banana", "blueberry", "cherry", ""]))}" | "{FZF}" --semantic-tree\n@ping -n 2 127.0.0.1 >nul\n')
        l.write_text(l.read_text().replace(f'args "-c" "exec {p}"', f'args "/c" "{q.as_posix()}"').replace('command="sh"', 'command="cmd"'))
    env["ZELLIJ_SOCKET_DIR"] = sock
    try: return run(z, "--config", c, "-s", "matrix", "-n", l.as_posix())
    finally: subprocess.run([z, "kill-session", "matrix"], env=env, capture_output=True, timeout=10); shutil.rmtree(sock, True)

title(); time.sleep(delay); code = 1
try: code = globals()[name]()
finally: shutil.rmtree(top, True)
if code: print(f"(ended with {code})", file=sys.stderr)
time.sleep(float(os.environ.get("AFTER", "2.5")))
