"""The filter on its own: every way to cut the output in two, and in single bytes."""
import base64, json, importlib.machinery, importlib.util, os, sys, tempfile
from term import PANE, check, finish
sys.dont_write_bytecode = True
l = importlib.machinery.SourceFileLoader('pane', PANE); m = importlib.util.module_from_spec(importlib.util.spec_from_loader('pane', l)); l.exec_module(m)
def feed(parts):
    sent = []; p = m.Pane(sent.append); out = p.filter(b'\x1b[?2508h\x1b[?2509h\x1b[?2510h'); return p, sent, out
def message(p, u, n=0, more=0, key=None):
    b = base64.b64encode(json.dumps(u).encode()); return b'\x1b]508;t=update:f=1:k=%s;%s\x1b\\' % ((key or p.key).encode(), b)
tree = {'seq': 1, 'full': True, 'root': 1, 'focus': 1, 'nodes': [{'id': 1, 'role': 'textbox', 'value': 'héj\n', 'selection': {'anchor': 1, 'focus': 1}, 'actions': ['set_value', 'set_selection']}]}
bad = 0
p, _, _ = feed(0); size = len(b'A\x1b[31mB\x1b[?2508$p' + message(p, tree) + b'C\x1b[?25l\x1b]0;title\x07\x1b[?2026hD\x1b')
for cut in list(range(1, size)) + [0]:
    p, sent, o = feed(0); d = b'A\x1b[31mB\x1b[?2508$p' + message(p, tree) + b'C\x1b[?25l\x1b]0;title\x07\x1b[?2026hD\x1b'
    parts = [d[:cut], d[cut:]] if cut else [d[i:i+1] for i in range(len(d))]
    o += b''.join(p.filter(x) for x in parts)
    if o + p.flush() != b'A\x1b[31mBC\x1b[?25l\x1b]0;title\x07\x1b[?2026hD\x1b' or p.key.encode() in o or p.root != 1 or b'\x1b[?2508;1$y' not in sent: bad += 1
check('output cut anywhere: ours taken out, the rest unchanged', not bad, bad)
p, sent, _ = feed(0); p.filter(message(p, tree, key='1.2.3')); check('an update with the wrong key is ignored', p.root is None)
p.filter(b'\x1b]508;t=update:f=1;e30\x1b\\'); check('an update without a key is ignored', p.root is None)
p.filter(message(p, tree)); check('tree has the caret', 'caret=1' in p.show(True), p.show(True))
check('the key is not in the tree output', p.key not in p.show(True))
sent.clear(); check('set_value sent', p.act(1, 'set_value', 'a\x1b\nb') is None and base64.b64decode(sent[0].split(b';')[2][:-2]) == b'{"value": "a\\nb"}', sent)
q, _, _ = feed(0); kid = {'id': 2, 'role': 'button'}; q.filter(message(q, dict(tree, nodes=[dict(tree['nodes'][0], children=[2]), kid]))); had = 2 in q.nodes
q.filter(message(q, {'seq': 2, 'nodes': tree['nodes']})); check('an element that is no longer in the tree is gone', had and 2 not in q.nodes)
p.filter(message(p, dict(tree, full=False, seq=9))); check('a gap in the numbers asks for a full tree', sent[-1] == b'\x1b[?508;2;1y', sent[-1])
# Printed text can have anything in it.
q, sent, _ = feed(0); q.filter(message(q, tree)); had = q.show(True)
for t in (b'\x1b]508;t=clear:k=\xe9\x07', b'\x1b]508;t=clear:k=\x07', b'\x1b]508;t=clear\x07', b'\x1b]508;\xff\xfe\x07', b'\x1b]508;t=update:f=1:k=0.0.0;!!\x07'): q.filter(t)
check('printed messages without the key change nothing', q.show(True) == had)
bad = [message(q, u) for u in ({}, {'full': True}, [], {'full': True, 'root': 1, 'nodes': [{}]}, {'full': True, 'root': 1, 'nodes': 5})] + [b'\x1b]508;t=update:n=x:k=%s;e30\x07' % q.key.encode(), b'\x1b]508;t=update:k=%s;!!!\x07' % q.key.encode()]
for b in bad: q.filter(b)
q.filter(message(q, tree)); check('broken messages do not stop it', q.show(True) == had, q.show(True))
# The key is only for the program. The terminal must never get it, whatever happens to a message.
k = q.key.encode(); out = b''
for x in (b'\x1b]508;t=update:k=' + k + b';abc\x1b[31mred', b'\x1b]508;t=update:k=' + k + b';' + b'a' * 200000, b'a' * 70000, b'end\x1b', b'\\after', b'\x1b]508', b';t=update:k=' + k + b';e30\x07', b'\x1b]508;t=update:k=' + k): out += q.filter(x)
out += q.flush(); check('the key never reaches the terminal, also from cut-off and endless messages', k not in out and out == b'\x1b[31mredafter', out[:300])
# Only the current user can use the folder.
def refused(f):
    try: m.folder(); return False
    except SystemExit as e: return 'not private' in str(e)
d = os.path.realpath(tempfile.mkdtemp()); m.DIR = d + '/a'
check('it makes a private folder', m.folder() == d + '/a' and os.stat(d + '/a').st_mode & 0o777 == 0o700)
os.chmod(m.DIR, 0o755); check('a folder that others can read is refused', refused(0))
os.mkdir(d + '/b', 0o700); os.symlink(d + '/b', d + '/c'); m.DIR = d + '/c'; check('a symlink in its place is refused', refused(0))
open(d + '/f', 'w').close(); m.DIR = d + '/f'; check('a file in its place is refused', refused(0))
m.DIR = d + '/b'; me = os.getuid; os.getuid = lambda: me() + 1; check("another user's folder is refused", refused(0)); os.getuid = me
for n in ('../x', 'a/b', '', 'a b', 'x' * 41):
    try: m.path(n); check('the name %r is refused' % n, False)
    except SystemExit: pass
finish()
