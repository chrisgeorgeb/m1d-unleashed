#!/usr/bin/env python3
"""Tests of touchscreen/install.py and start.sh in a temporary folder, with a made-up
screen program. Nothing of a real printer is touched.
    python3 tests/test_touchscreen.py"""
import hashlib, http.server, json, os, re, shutil, struct, subprocess, sys, tempfile, threading, zlib
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True

# The few lines of the main page that the installer looks for, and nothing more of it
PAGE = ('Item {\n                CustomImage {\n                    id: yulantuImage\n'
        + ''.join('                    // room %d\n' % n for n in range(40))
        + '                }\n                Pages.RootMainFunctionalInterface{\n'
          '                        return profile.restore_factory_state'
          ' || rootMain.isFactoryMode\n                    }\n                }\n}\n').encode()
SCRIPT = '#!/bin/bash\n# a made-up start script\nexec /opt/sovol_ui\n'

class Moon(http.server.BaseHTTPRequestHandler):
    job = 'standby'
    def do_GET(self):
        self.send_response(200); self.end_headers()
        self.wfile.write(json.dumps(dict(result=dict(status=dict(
            print_stats=dict(state=Moon.job))))).encode())
    def log_message(self, *a):
        pass

class Box:
    def __init__(self):
        self.d = tempfile.mkdtemp(); self.root = self.d + '/root'; Moon.job = 'standby'
        shutil.copytree(REPO + '/touchscreen', self.d + '/touchscreen')
        self.installer = self.d + '/touchscreen/install.py'
        packed = struct.pack('>I', len(PAGE)) + zlib.compress(PAGE, 1)
        self.program = b'program ' * 5000 + struct.pack('>I', len(packed)) + packed + b' end' * 5000
        for path, data in (('/opt/sovol_ui', self.program), ('/usr/local/bin/sovol_ui_wrapper.sh', SCRIPT.encode())):
            os.makedirs(os.path.dirname(self.root + path), exist_ok=True)
            with open(self.root + path, 'wb') as f:
                f.write(data)
            os.chmod(self.root + path, 0o755)
        os.makedirs(self.root + '/run')
        t = open(self.installer).read()
        t = re.sub(r'(?m)^PAGE_SIZE = .*', 'PAGE_SIZE = %d' % len(PAGE), t)
        t = re.sub(r"(?m)^PAGE_SHA = .*", "PAGE_SHA = '%s'" % hashlib.sha256(PAGE).hexdigest(), t)
        open(self.installer, 'w').write(t)
        self.env = dict(os.environ, M1D_ROOT=self.root, M1D_MOONRAKER='http://127.0.0.1:%d' % PORT,
                        M1D_PROGRAM_SHA=hashlib.sha256(self.program).hexdigest())
    def run(self, *command):
        r = subprocess.run(command, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.out = r.stdout.decode()
        assert 'Traceback' not in self.out, self.out
        return r.returncode
    def ok(self, *args):
        assert self.run(sys.executable, '-B', self.installer, *args) == 0, self.out
    def no(self, words, *args):
        before = self.all()
        assert self.run(sys.executable, '-B', self.installer, *args) != 0, self.out
        assert words in self.out, self.out
        assert self.all() == before, 'something was changed'
    def start(self, words):
        self.run('bash', self.root + '/opt/m1d-screen/start.sh')
        assert words in self.out, self.out
    def all(self):
        return {os.path.join(d, n): open(os.path.join(d, n), 'rb').read()
                for d, _, names in os.walk(self.root) for n in names}

def t_install_and_undo():
    b = Box(); clean = b.all()
    b.ok('check'); assert b.all() == clean and 'OK to install' in b.out
    b.ok(); once = b.all()
    new = once[b.root + '/opt/sovol_ui_m1d']
    assert once[b.root + '/opt/sovol_ui'] == b.program and len(new) == len(b.program)
    at = new.index(b'\x78', 40000) - 4
    assert b'/opt/m1d-screen/screen/Main.qml' in zlib.decompressobj().decompress(new[at + 4:])
    b.ok(); assert b.all() == once, 'a second install differs'
    b.ok('undo'); assert b.all() == clean, 'undo left something'
    b.ok('undo'); assert b.all() == clean
def t_refuses():
    b = Box()
    for Moon.job in ('printing', 'paused'):
        b.no('a print is', *[]); b.no('a print is', 'undo')
    Moon.job = 'standby'
    b.no('use it with', 'something')
    page = b.d + '/touchscreen/screen/Home.qml'; was = open(page).read()
    open(page, 'a').write('//'); b.no('Home.qml'); open(page, 'w').write(was)
    os.remove(page); b.no('Home.qml'); open(page, 'w').write(was)
    b.env['M1D_PROGRAM_SHA'] = '0' * 64; b.no("isn't the tested version")
def t_changed_start_script():
    b = Box()
    open(b.root + '/usr/local/bin/sovol_ui_wrapper.sh', 'w').write('#!/bin/bash\nexec /opt/other\n')
    b.no("start script isn't the expected one")
def t_failed_step():
    """The disk is full after every possible number of files. Sovol's screen stays in use
    until all files are there, and the next install puts everything right"""
    b = Box(); clean = b.all(); b.ok(); good = b.all(); b.ok('undo')
    drop = b.root + '/etc/systemd/system/sovol_ui.service.d/m1d-screen.conf'
    code = ("import os,runpy;w=os.replace;n=[int(os.environ['CUT'])]\n"
            "def f(*a):\n n[0]-=1\n if n[0]<0:os._exit(9)\n w(*a)\n"
            "os.replace=f;import sys;sys.argv=['install.py'];runpy.run_path(%r,run_name='__main__')" % b.installer)
    total = len(good) - len(clean); steps = [0, 1, 5, total // 2] + list(range(total - 5, total + 1))
    for cut in steps:
        b.env['CUT'] = str(cut); done = b.run(sys.executable, '-B', '-c', code) == 0
        assert done == (cut == total) and os.path.exists(drop) == done, (cut, total)
        b.ok(); now = b.all()
        assert {k: v for k, v in now.items() if not k.endswith('.new')} == good, cut
        b.ok('undo')
        for d, _, names in os.walk(b.root):
            for n in names:
                if n.endswith('.new'):
                    os.remove(os.path.join(d, n))
        assert b.all() == clean, cut
def t_start():
    """Sovol's own screen comes back by itself if something is wrong with ours"""
    b = Box(); b.ok(); starts = b.root + '/run/m1d-screen-starts'
    for _ in range(3):
        b.start('starting the new screen')
    b.start('3 times in 5 minutes'); os.remove(starts)
    off = b.root + '/opt/m1d-screen/off'; open(off, 'w').close(); b.start('switched off'); os.remove(off)
    main = b.root + '/opt/m1d-screen/screen/Main.qml'; os.rename(main, main + 'x')
    b.start('the pages are missing'); os.rename(main + 'x', main)
    b.start('starting the new screen'); os.remove(starts)
    open(b.root + '/opt/sovol_ui', 'ab').write(b'update'); b.start('has changed')

SERVER = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Moon)
PORT = SERVER.server_address[1]
threading.Thread(target=SERVER.serve_forever, daemon=True).start()
for name, test in list(globals().items()):
    if name.startswith('t_') and (len(sys.argv) < 2 or name in sys.argv[1:]):
        test()
        print('OK  ' + name[2:].replace('_', ' '))
