"""The edit path against a real Helix in the pane tool, without a model. An argument picks the group: a, b, c or d."""
import json, os, re, subprocess, sys, tempfile, threading, time
from term import *
HX = program('HX', 'hx'); group = sys.argv[1]; ROUNDS = 10; ONE = os.environ.get('ONE_UNDO') == '1'; NAME = 'hx-test-' + group + os.environ.get('ONE_UNDO', '')
d = os.path.realpath(tempfile.mkdtemp()); f = d + '/code.py'
LINES = ['def f%d():' % (i // 3) if i % 3 == 0 else '    x = %d' % i if i % 3 == 1 else '' for i in range(150)]
def write(p, l): open(p, 'w').write('\n'.join(l) + '\n')
def read(p=f): return open(p).read().split('\n')[:-1]
def start(rows=30):
    t = Term([PANE, 'run', NAME, '--', HX, '-c', HERE + '/config/helix.toml', f], rows=rows, cwd=d, env={'XDG_CONFIG_HOME': d + '/cfg', 'XDG_CACHE_HOME': d + '/cache'})
    if not wait(lambda: 'textbox' in pane(NAME, 'show')): print(pane(NAME, 'show'), t.out[-500:]); sys.exit(1)
    return t
def launch(old, now, delay=0, all=0, p=f):
    q = limited(['bun', HERE + '/test/edit.ts', NAME, p, str(delay), str(all)], stdin=-1, stdout=-1, stderr=-1, text=True)
    q.stdin.write(json.dumps({'old': '\n'.join(old), 'now': '\n'.join(now)})); q.stdin.close(); return q
def result(q): out, err = q.stdout.read(), q.stderr.read(); q.wait(); return json.loads(out or '{"ok": null}'), err
def edit(*a, **k): return result(launch(*a, **k))
def desc(): return re.search(r'textbox.*?description="([^"]*)"', pane(NAME, 'show'))[1]
def save(): t.send('\x1b'); time.sleep(.3); t.send(':w\r'); wait(lambda: 'modified' not in desc(), 3); time.sleep(.1)
write(f, LINES); t = start(); body = lambda n: ['    line_%d = %d' % (i, i) for i in range(n)]
try:
    if group == 'a':
        s = pane(NAME, 'show'); check('the tree has the text and the caret', 'caret=0' in s and 'set_selection' in s, s)
        r, e = edit(LINES[3:5], [LINES[3], '    y = 1', '    return y']); want = LINES[:3] + [LINES[3], '    y = 1', '    return y'] + LINES[5:]
        check('an edit on screen is saved', r['ok'] and read() == want, (r, e)); print('    ', r)
        pre = read(); r, e = edit(['def f40():', '    x = 121'], ['def f40():', '    z = 1', '    x = 121', '    w = 2'])
        i = pre.index('def f40():'); check('an edit off screen is saved', r['ok'] and read() == pre[:i+1] + ['    z = 1', '    x = 121', '    w = 2'] + pre[i+2:], (r, e)); print('    ', r)
        check('and is scrolled to', 'def f40' in pane(NAME, 'show')); pre = read()
        r, e = edit(['    z = 1'], body(70)); i = pre.index('    z = 1'); check('an edit taller than the screen (70 lines, 28 fit)', r['ok'] and read() == pre[:i] + body(70) + pre[i+1:], (r, e)); print('    ', r)
        n = 1 if ONE else r['lines']; t.send('u' * (n - 1)); time.sleep(1); mid = pane(NAME, 'show'); t.send('u'); time.sleep(.3)
        pane(NAME, 'type', ':w'); pane(NAME, 'key', 'enter'); check('undo with u, one press for each line', read() == pre and mid != pane(NAME, 'show'), (n, len(read()), len(pre))); print('     presses:', n)
    if group == 'b':
        r, e = edit(['    x = '], ['    y = ']); check('many matches fail and change nothing', not r['ok'] and 'Found' in r['error'] and read() == LINES, r); print('    ', r['error'])
        r, e = edit([''], ['x']); check('an empty search fails at once', not r['ok'] and read() == LINES, r)
        r, e = edit(['nothing like this'], ['x']); check('no match fails', not r['ok'] and 'Could not find' in r['error'], r)
        r, e = edit(['    x = 1'], ['    x = 9'], all=1); check('replaceAll', r['ok'] and read() == [l.replace('    x = 1', '    x = 9') for l in LINES], (r, e)); print('    ', r)
        now = read(); t.send('gg'); t.send('Ounsaved\x1b'); wait(lambda: 'modified' in desc())
        check('typing in the terminal is not on disk yet', read() == now)
        r, e = edit(['unsaved', now[0]], ['unsaved', 'more', now[0]]); check('unsaved text can be matched, and is kept', r['ok'] and read() == ['unsaved', 'more'] + now, (r, e, read()[:4]))
        g = d + '/other.txt'; write(g, ['one', 'two', 'three']); t.send('gg'); t.send('Okeep\x1b'); wait(lambda: 'modified' in desc()); pre = read()
        r, e = edit(['two'], ['2', '2b'], p=g); check('a file that is not open is opened', r['ok'] and read(g) == ['one', '2', '2b', 'three'] and read() == pre, (r, e))
        r, e = edit(['more'], ['MORE']); check('the first file still has its unsaved line', r['ok'] and read()[:3] == ['keep', 'unsaved', 'MORE'], (r, e, read()[:4]))
        h = d + "/it's 100% odd.txt"; write(h, ['a']); r, e = edit(['a'], ['é 👩‍💻 b', '\ttab'], p=h); check('an odd file name, emoji and a tab', r['ok'] and read(h) == ['é 👩‍💻 b', '\ttab'], (r, e))
        t.send('q' * 0 + ':q!\r'); wait(lambda: not t.alive, 3)
        if t.alive: t.stop()
        r, e = edit(['x'], ['y']); check('no Helix pane: a clear error', not r['ok'] and 'No Helix pane' in r['error'], r); print('    ', r['error'])
    if group == 'd':
        raw = lambda p, b: open(p, 'wb').write(b); get = lambda p: open(p, 'rb').read()
        g = d + '/end.txt'; raw(g, b'one\ntwo'); r, e = edit(['two'], ['2'], p=g); check('a file without a line break at the end stays like that', r['ok'] and get(g) == b'one\n2', (r, e, get(g)))
        raw(d + '/.editorconfig', b'root = true\n[*]\ninsert_final_newline = true\ntrim_trailing_whitespace = true\n')
        g = d + '/space.txt'; raw(g, b'one  \ntwo'); r, e = edit(['two'], ['2 '], p=g); check('an .editorconfig changes nothing else', r['ok'] and get(g) == b'one  \n2 ', (r, e, get(g)))
        for what, b in [('Windows line endings', b'a\r\nb\n'), ('a control character', b'a\x1b[31m\nb\n'), ('text that is not UTF-8', b'\xff\nb\n'), ('a byte order mark', b'\xef\xbb\xbfb\n'), ('a very long line', b'x' * 20000 + b'\nb\n')]:
            g = d + '/odd.txt'; raw(g, b); r, e = edit(['b'], ['c'], p=g); check('a file with %s is refused' % what, not r['ok'] and r['kind'] == 'EditError' and get(g) == b, r)
        g = d + '/plain.txt'; raw(g, b'one\ntwo\n'); r, e = edit(['two'], ['a\x1bb'], p=g); check('new text with a control character is refused', not r['ok'] and get(g) == b'one\ntwo\n', r)
        r, e = edit(['two'], ['2'], p=g); raw(g, b'zero\none\n2\n'); r, e = edit(['2'], ['3'], p=g); check('a file that something else changed is read again', r['ok'] and get(g) == b'zero\none\n3\n', (r, e, get(g)))
        for n in ("%sh{touch OOPS}.txt", '$(touch OOPS) `touch OOPS`;.txt', "a' b\" #c.txt", '-x:3.txt'):
            h = d + '/' + n; raw(h, b'a\n'); r, e = edit(['a'], ['b'], p=h); check('a file called %s is only a file' % n, r['ok'] and get(h) == b'b\n' and not any('OOPS' == x for x in os.listdir(d)), (r, e, os.listdir(d)))
    if group == 'c':
        # Someone types elsewhere on the screen during the edit.
        q = launch(['    x = 13', ''], body(30) + [''], delay=60); time.sleep(1.2); t.send('ggOtyped here\x1b'); r, e = result(q); now = read()
        i = LINES.index('    x = 13'); want = LINES[:i] + body(30) + LINES[i+1:]
        if ONE: save(); check('typing goes into the edit in insert mode: it stops and keeps the typing', not r['ok'] and 'typed' in r['error'] and any('typed here' in l for l in read()), (r, e, [l for l in read() if 'typed' in l])); print('    ', r, e.strip()); t.stop(); write(f, LINES); t = start()
        else:
            check('typing elsewhere: the edit goes on and keeps the typing', r['ok'] and r['retried'] and now == ['typed here'] + want, (r, e, now[:3], len(now), len(want))); print('    ', r, e.strip())
        write_before = read(); q = launch(['    x = 133'], body(40), delay=60); time.sleep(1.2); t.send('ofirst\x1b'); time.sleep(1.6); t.send('ggOsecond\x1b'); r, e = result(q); s = pane(NAME, 'show')
        check('typing twice: it stops with a clear message', not r['ok'] and 'typed' in r['error'], (r, e)); print('    ', r.get('error'))
        save(); now = read(); check('and both typings are in the text', any('first' in l for l in now) and any('second' in l for l in now) if ONE else '    first' in now and 'second' in now, [l for l in now if 'first' in l or 'second' in l or 'line' in l])
        # Many keys at random moments: every typed mark has to survive, whatever the edit does.
        lost = 0; seen = []
        for k in range(ROUNDS):
            old = read(); q = launch(['    x = 1', ''], ['    x = 1'] + ['    r%d_%d = 0' % (k, i) for i in range(12)] + [''], delay=20); marks = []
            for m in range(3): time.sleep(.13 + .11 * k * (m + 1) % .4); marks.append('MARK_%d_%d' % (k, m)); t.send('o' + marks[-1] + '\x1b')
            r, e = result(q); seen.append(r['ok']); time.sleep(.7); save(); gone = [m for m in marks if m not in '\n'.join(read())]; lost += len(gone); print('    ', gone, r, e.strip(), [l for l in read() if 'MARK' in l][-3:]) if gone else None
        check('%d marks typed during %d edits all survive' % (3 * ROUNDS, ROUNDS), not lost, lost); print('     edits that went through:', seen)
finally:
    for q in KIDS:
        if q.poll() is None: q.kill()
    if t.alive: t.stop()
finish()
