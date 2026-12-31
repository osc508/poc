"""A terminal for the tests: runs a command in a pty, answers DA1, keeps the screen with a small emulator."""
import fcntl, os, pty, shutil, struct, termios, threading, time, signal, json, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANE = HERE + '/pane'
def program(variable, name):
    """The Helix or lazygit to test with."""
    return shutil.which(os.environ.get(variable) or name) or sys.exit('There is no %s. Set %s to where it is.' % (name, variable))
class Term:
    def __init__(s, cmd, rows=30, cols=100, cwd=None, env=None):
        s.out = b''; s.pid, s.fd = pty.fork()
        if s.pid == 0:
            if cwd: os.chdir(cwd)
            os.environ.update(env or {}, TERM='xterm-256color'); os.execvp(cmd[0], cmd)
        s.size(rows, cols); s.alive = True; threading.Thread(target=s.loop, daemon=True).start()
    def size(s, r, c): fcntl.ioctl(s.fd, termios.TIOCSWINSZ, struct.pack('HHHH', r, c, 0, 0))
    def loop(s):
        while True:
            try: d = os.read(s.fd, 65536)
            except OSError: d = b''
            if not d: s.alive = False; return
            s.out += d
            if b'\x1b[c' in d or b'\x1b[0c' in d: os.write(s.fd, b'\x1b[?62;22c')
    def send(s, t): os.write(s.fd, t.encode())
    def stop(s):
        if s.alive: os.kill(s.pid, signal.SIGTERM)
        for _ in range(100):
            if os.waitpid(s.pid, os.WNOHANG)[0]: return
            time.sleep(.02)
def pane(*a):
    r = subprocess.run([PANE, *a], capture_output=True, text=True); return (r.stdout + r.stderr).rstrip('\n')
def wait(f, t=8):
    end = time.time() + t
    while time.time() < end:
        if (v := f()): return v
        time.sleep(.03)
    return f()
KIDS = []
def limited(cmd, seconds=45, **k):
    """A child that the kernel stops after a while, also if it's in a loop or this test is gone."""
    q = subprocess.Popen(['perl', '-e', 'alarm shift; exec @ARGV', str(seconds), *cmd], **k); KIDS.append(q); return q
def end(*_):
    for q in KIDS:
        if q.poll() is None: q.kill()
    sys.exit('stopped by its time limit')
signal.signal(signal.SIGALRM, end); signal.signal(signal.SIGTERM, end); signal.signal(signal.SIGHUP, end)
OK = []
def check(name, good, detail=''):
    OK.append(bool(good)); print(('PASS ' if good else 'FAIL ') + name + ('' if good else '\n     ' + str(detail)[:1500]), flush=True)
def finish(): print('%d of %d passed' % (sum(OK), len(OK))); sys.exit(not all(OK))
