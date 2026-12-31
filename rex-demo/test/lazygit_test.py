"""lazygit through the pane tool: stage one of two files and commit it, with the tree only."""
import json, os, re, subprocess, sys, tempfile, time
from term import *
LG = program('LAZYGIT', 'lazygit'); d = tempfile.mkdtemp(); sh = lambda c: subprocess.run(c, shell=True, cwd=d, capture_output=True, text=True).stdout
cfg = d + '-cfg'; os.mkdir(cfg)
sh('git init -q -b main; git config user.name Demo; git config user.email demo@example.com; echo a>one.txt; echo b>two.txt; git add .; git commit -qm start; echo aa>>one.txt; echo bb>>two.txt')
t = Term([PANE, 'run', 'lg-test', '--', LG], cwd=d, env={'LG_CONFIG_FILE': HERE + '/config/lazygit.yml', 'XDG_STATE_HOME': cfg})
try:
    tree = wait(lambda: (lambda x: x if 'two.txt' in x else None)(pane('lg-test', 'show')))
    check('lazygit shows a tree with both files', tree and 'one.txt' in tree, tree or pane('lg-test', 'show'))
    item = lambda text, tr: re.search(r'^\s*(\d+) \S+ .*%s' % text, tr, re.M)
    i = item('two\\.txt', tree); pane('lg-test', 'act', i[1], 'click'); pane('lg-test', 'key', 'space')
    check('only two.txt is staged', sh('git diff --cached --name-only') == 'two.txt\n', sh('git status --short'))
    pane('lg-test', 'key', 'c'); pane('lg-test', 'type', 'Change two'); pane('lg-test', 'key', 'enter')
    wait(lambda: 'Change two' in sh('git log --oneline'), 4)
    check('committed only two.txt', sh('git show --name-only --format=%s') == 'Change two\n\ntwo.txt\n', sh('git show --name-only --format=%s'))
    check('one.txt is still changed', sh('git status --short') == ' M one.txt\n', sh('git status --short'))
    check('no OSC 508 reached the terminal', b'\x1b]508;' not in t.out and b'2508' not in t.out)
    check('the socket is private', oct(os.stat('/tmp/osc508-pane-%d' % os.getuid()).st_mode)[-3:] == '700' and oct(os.stat('/tmp/osc508-pane-%d/lg-test.sock' % os.getuid()).st_mode)[-3:] == '600')
    t.size(20, 70); time.sleep(.5)
    check('a new window size arrives', '\x1b' and len(t.out) > 0 and wait(lambda: b'\x1b[20;' in t.out[-8000:], 3), t.out[-300:])
    t.send('q'); check('q typed in the terminal quits lazygit', wait(lambda: not t.alive, 4)); check('it leaves the alternate screen', b'\x1b[?1049l' in t.out)
    check('the name is gone', 'lg-test' not in pane('ls'))
finally: t.stop() if t.alive else None
finish()
