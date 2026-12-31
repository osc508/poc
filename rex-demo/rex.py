"""What `start` and `open-pane` share: Rex's command, and which pane is which."""
import json, os, re, shutil, subprocess, sys
HERE = os.path.dirname(os.path.realpath(__file__))
MAC = '~/Library/Application Support/com.superlogical.rex/RexServer/Versions/Current/Rex Server.app/Contents/MacOS/rex'
def need(variable, *names):
    """A program: what the variable names, or the first one that's there."""
    for n in [os.environ[variable]] if os.environ.get(variable) else names:
        if p := shutil.which(os.path.expanduser(n)): return os.path.abspath(p)
    sys.exit('There is no %s. Install it, or set %s to where it is. The README says how.' % (names[0], variable))
def rex(*a, check=True):
    env = {k: v for k, v in os.environ.items() if k not in ('REX_SESSION', 'REX_BLOCK', 'REX_WINDOW')}
    r = subprocess.run([need('REX', 'rex', MAC), *a], capture_output=True, text=True, env=env)
    if check and r.returncode: sys.exit('rex %s: %s' % (a[0], (r.stderr or r.stdout).strip()))
    return r.stdout
def running(pane):
    """What a pane shows, or nothing if it isn't running."""
    return subprocess.run([HERE + '/pane', pane, 'show'], capture_output=True, text=True).stdout
def block(text):
    """The id of the pane that Rex says it made."""
    m = re.search(r'"block_ids":\s*\[\s*"([^"]+)"', text)
    return m[1] if m else sys.exit("Rex didn't say which pane it made.")
def panes(session, **new):
    """The panes that are open in a session, by name, after adding `new`."""
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,40}', session): sys.exit("A session's name is letters, digits, - and _.")
    os.makedirs(HERE + '/.run', mode=0o700, exist_ok=True); f = '%s/.run/%s.json' % (HERE, session)
    d = json.load(open(f)) if os.path.exists(f) else {}
    if new: d.update(new); json.dump(d, open(f, 'w'))
    return d
