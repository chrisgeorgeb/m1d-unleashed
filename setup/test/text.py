#!/usr/bin/env python3
"""The setup in a terminal. As an owner does it: get.sh or get.ps1, then the questions.
    python3 test/text.py            on a pretend printer, with the real m1d.py. Linux, with Go
    python3 test/text.py PROGRAM    only that the line gets this file, and that it asks in the terminal.
                                    PROGRAM is the file of the release. Windows needs pip install pywinpty"""
import hashlib, http.server, json, os, re, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/'
REPO, WINDOWS = HERE + '../', sys.platform == 'win32'
files = {}

class Hub(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        data = files.get(self.path.split('/')[-1])
        self.send_response(200 if data else 404); self.end_headers(); self.wfile.write(data or b'')
    def log_message(self, *a): pass
hub = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Hub)
threading.Thread(target=hub.serve_forever, daemon=True).start()
FROM = 'http://127.0.0.1:%d' % hub.server_address[1]

def offer(path):
    data = open(path, 'rb').read(); name = os.path.basename(path)
    files.update({name: data, 'SHA256SUMS': ('%s  %s\n' % (hashlib.sha256(data).hexdigest(), name)).encode()})

class Terminal:
    """A real terminal with the line in it"""
    def __init__(self, options):
        self.text, self.at, self.code = '', 0, None
        if WINDOWS:
            import winpty
            env = dict(os.environ, M1D_FROM=FROM, M1D_OPTIONS=' '.join(options))
            files['get.ps1'] = open(REPO + 'get.ps1', 'rb').read()
            self.p = winpty.PtyProcess.spawn(['powershell.exe', '-NoProfile', '-Command', 'irm %s/get.ps1 | iex' % FROM], env=env, dimensions=(40, 110))
            self.read, self.write = lambda: self.p.read(4096), self.p.write
        else:
            import pty
            env = dict(os.environ, M1D_FROM=FROM, TERM='xterm-256color')
            self.pid, fd = pty.fork()
            if not self.pid:
                os.execvpe('bash', ['bash', '-c', 'cat "$0" | bash -s -- "$@"', REPO + 'get.sh', *options], env)
            self.read, self.write = lambda: os.read(fd, 4096).decode('utf-8', 'replace'), lambda s: os.write(fd, s.encode())
        threading.Thread(target=self.follow, daemon=True).start()
    def follow(self):
        try:
            while True:
                s = self.read()
                if not s: break
                self.text += s
        except (OSError, EOFError): pass
        self.code = 0 if WINDOWS else os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])
    def plain(self):
        return re.sub(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07', '', self.text)
    def sees(self, words, wait=60):
        began = time.time()
        while time.time() - began < wait:
            i = self.plain().find(words, self.at)
            if i >= 0:
                print('OK   ', words); self.at = i + len(words); return
            if self.code is not None and time.time() - began > 2: break
            time.sleep(.1)
        sys.exit('FAIL  no "%s". It says:\n%s' % (words, self.plain()))
    def types(self, s): time.sleep(.3); self.write(s + '\r')
    def ends(self, code=0):
        for _ in range(200):
            if self.code is not None: break
            time.sleep(.1)
        assert self.code == code, (self.code, self.plain()); print('OK    it ends')

if len(sys.argv) > 1:
    offer(sys.argv[1]); t = Terminal(['-look', '127.0.0.1', '-moonraker', '9'])
    t.sees('M1D Unleashed Setup'); t.sees('No printer found'); t.types('127.0.0.1'); t.sees('No printer answers'); t.sees('No printer found')
    time.sleep(1); print(t.plain()); t.types('q'); t.ends()
    left = [x for x in os.listdir(tempfile.gettempdir()) if x.startswith('m1d-')]
    assert not left, left
    files[os.path.basename(sys.argv[1])] += b'x'; t = Terminal([]); t.sees('damaged'); sys.exit()

os.makedirs(HERE + 'out/test', exist_ok=True)
for to, what in (('ssh', './test/ssh'),): subprocess.run(['go', 'build', '-o', HERE + 'out/test/' + to, what], cwd=HERE, check=True)
subprocess.run([sys.executable, 'build.py', 'linux'], cwd=HERE, check=True, stdout=subprocess.DEVNULL)
offer(HERE + 'out/M1D-Unleashed-Setup-linux-x86_64.tar.gz')
pretend = subprocess.Popen([sys.executable, '-B', HERE + 'test/pretend_printer.py', REPO, HERE + 'out/test/ssh'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
P = json.loads(pretend.stdout.readline())
def say(w):
    pretend.stdin.write(w + '\n'); pretend.stdin.flush(); return json.loads(pretend.stdout.readline())
O = ['-look', '127.0.0.1', '-ssh', str(P['ssh']), '-moonraker', str(P['moonraker']), '-from', 'http://127.0.0.1:%d' % P['github']]
try:
    say('release')
    t = Terminal(['-refuse', '2', *O]); t.sees('Click Allow'); t.sees('Sovol M1D'); t.sees('Press Enter for 1'); t.types('')
    t.sees('Connected to'); t.sees('Ready to install'); t.sees('own risk?'); t.types(''); t.sees('own risk?'); t.types('n'); t.sees('Nothing was changed'); t.ends()
    c = say('clean'); assert c['printer'] and c['screen'] and not c['setup'], c; print('OK    no: nothing changed, no file left')
    t = Terminal([*O, '127.0.0.1']); t.sees('own risk?'); say('print'); t.types('y'); t.sees('error reporting'); t.types(''); t.sees('Allow it?'); t.types('n')
    t.sees('Installing'); t.sees('print is running'); t.types(''); t.ends(1); say('idle'); c = say('clean'); assert c['printer'], c; print('OK    refused in a print')
    say('changed'); t = Terminal([*O, '127.0.0.1']); t.sees('needs its password'); t.types('wrong'); t.sees('refused this password'); t.types('right'); t.sees('Ready to install')
    assert say('tries') == ['no', 'no'] and 'wrong' not in t.plain(), (say('tries'), t.plain()); print('OK    tried the standard password once, and shows no password')
    t.sees('own risk?'); t.types('y'); t.sees('Allow it?'); t.types('y'); t.sees('✓ Put the upgrades in place'); say('lose'); t.sees('Your M1D is unleashed', 90); t.sees('offers a short test'); t.ends()
    c = say('clean'); assert not c['printer'] and not c['screen'] and not c['setup'] and c['reports'] is True, c; print('OK    installed, with the screen and the answer')
    shown = t.plain(); say('standard')
    t = Terminal([*O, '127.0.0.1']); t.sees('is up to date'); t.types('2'); t.sees('settings are backed up'); t.ends()
    say('older'); t = Terminal([*O, '127.0.0.1']); t.sees('from 0.0.1 Beta to'); t.sees('own risk?'); t.types('y'); t.sees('Your M1D is unleashed', 90); assert 'error reporting' not in t.plain(); t.ends()
    t = Terminal([*O, '127.0.0.1']); t.sees('is up to date'); t.types('3'); t.sees('Uninstall it?'); t.types('y'); t.sees('is uninstalled', 90); t.ends()
    c = say('clean'); assert c['screen'] and not c['parts'], c; print('OK    uninstalled')
    say('other'); n = len(say('tries')); t = Terminal(O); t.sees('Another printer'); t.types('1'); t.sees('Is it an M1D?'); t.types('y'); t.sees('needs its password'); assert len(say('tries')) == n; t.types(''); t.sees('Another printer'); t.types('q'); t.ends(); print('OK    no password for another printer')
    print(shown)
finally:
    pretend.stdin.close()
print('ALL OK')
