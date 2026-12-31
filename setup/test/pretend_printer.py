"""A pretend printer for the setup program: the folders of the package's own tests, a stand-in for
Moonraker, an SSH server and the releases on GitHub. python3 pretend_printer.py PACKAGE SSH_PROGRAM
Prints one JSON line, then
reads commands: print, idle, bad (Klipper doesn't start next), other (not an M1D), m1d, lose (no
network for 4 s), release VERSION SETUP (the newest release has these numbers), damaged (its
download has a fault), none (nothing is published), newer and older (another version is installed), changed and standard (the password is 'right', or
Sovol's), tries (the refused passwords), clean (is everything as before)"""
import hashlib, http.server, io, json, os, shutil, subprocess, sys, tarfile, threading
repo, program = [os.path.abspath(a) for a in sys.argv[1:3]]
def use(name, *args):
    space = {'__name__': 'x', '__file__': repo + '/tests/' + name}; sys.argv = [name] + list(args)
    exec(compile(open(space['__file__']).read(), name, 'exec'), space); return space
A, B = use('test_installer.py', 'pretend', 'none'), use('test_touchscreen.py', 'none')
Moon, macros = A['Moon'], True
b, s = A['Box'](), B['Box']()
shutil.rmtree(b.pkg + '/touchscreen'); shutil.copytree(s.d + '/touchscreen', b.pkg + '/touchscreen')
os.makedirs(b.home + '/moonraker/moonraker/components')     # so that the parts for Moonraker go in
open(b.c + 'moonraker.conf', 'w').write('[server]\n\n[authorization]\n')
get = Moon.do_GET
def do_GET(self):
    r = {'/printer/info': {'hostname': 'pretend-m1d'}, '/printer/objects/list': {'objects': ['gcode_macro _CHANGE_NOZZLE_VAR', 'gcode_macro _AUX_PREHEAT'] if macros else ['extruder']}}.get(self.path)
    if r is None or self.path == '/printer/info' and Moon.klippy != 'ready': return get(self)
    self.send_response(200); self.end_headers(); self.wfile.write(json.dumps(dict(result=r)).encode())
Moon.do_GET = do_GET
files, asked = {}, []
def release(version=None, setup=None):
    f = b.pkg + '/manifest.json'; old = open(f).read(); m = json.loads(old)
    m['version'], m['setup'] = version or m['version'], int(setup or m['setup'])
    json.dump(m, open(f, 'w')); tar = io.BytesIO()
    with tarfile.open(fileobj=tar, mode='w:gz') as t: t.add(b.pkg, 'm1d-unleashed')
    open(f, 'w').write(old); name = 'm1d-unleashed-%s.tar.gz' % m['version']; files.clear()
    files['/latest/download/SHA256SUMS'] = ('%s  %s\n%s  M1D-Unleashed-Setup.exe\n' % (hashlib.sha256(tar.getvalue()).hexdigest(), name, '0' * 64)).encode()
    files['/download/v%s/%s' % (m['version'], name)] = tar.getvalue()
class GitHub(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        asked.append(self.path); r = files.get(self.path); self.send_response(200 if r else 404); self.end_headers(); self.wfile.write(r or b'')
release(); github = http.server.ThreadingHTTPServer(('127.0.0.1', 0), GitHub); threading.Thread(target=github.serve_forever, daemon=True).start()
bins = b.d + '/bin/'; os.makedirs(bins)
for n, x in dict(sudo='[ "$1" = -n ] && shift\nexec "$@"', systemctl='echo "$@" >> %s/systemctl.log' % b.d).items():
    open(bins + n, 'w').write('#!/bin/sh\n' + x + '\n'); os.chmod(bins + n, 0o755)
env = dict(os.environ, HOME=b.home, PATH=bins + ':' + os.environ['PATH'], M1D_HOME=b.home, M1D_START_WAIT='4', M1D_MOONRAKER='http://127.0.0.1:%d' % A['PORT'],
           M1D_VERSION_FILE=b.d + '/version', M1D_ROOT=s.root, M1D_PROGRAM_SHA=s.env['M1D_PROGRAM_SHA'], PYTHONDONTWRITEBYTECODE='1', PASSWORD=b.d + '/password')
def password(p): open(b.d + '/password', 'w').write(p)
password('sovol')
ssh = subprocess.Popen([program], env=env, stdout=subprocess.PIPE)
clean, screen = b.all(), s.all()
print(json.dumps(dict(ssh=int(ssh.stdout.readline()), moonraker=A['PORT'], github=github.server_port, home=b.home)), flush=True)
for line in sys.stdin:
    w = line.strip(); r = 'ok'
    if w == 'print': Moon.job = 'printing'
    if w == 'idle': Moon.job = 'standby'
    if w == 'bad': Moon.starts = ['error', 'ready']
    if w in ('other', 'm1d'): macros = w == 'm1d'
    if w.startswith('release'): release(*w.split()[1:])
    if w == 'damaged': k = [x for x in files if x.endswith('.gz')][0]; files[k] = files[k][:-50]
    if w == 'none': files.clear()
    if w == 'asked': r = [x for x in asked if x.endswith('.gz')]
    if w in ('changed', 'standard'): password('right' if w == 'changed' else 'sovol')
    if w == 'tries': r = open(b.d + '/password.no').read().split() if os.path.exists(b.d + '/password.no') else []
    if w == 'lose': ssh.send_signal(10)
    if w in ('newer', 'older'):
        f = b.home + '/m1d-unleashed-state/state.json'; j = json.load(open(f)); j['version'] = '9.0.0' if w == 'newer' else '0.0.1'; json.dump(j, open(f, 'w'))
    if w == 'clean':
        now = {k: v for k, v in b.all().items() if not k.startswith('m1d-unleashed-setup')}
        rep = b.home + '/m1d-unleashed-state/reports/choice.json'; rep = json.load(open(rep)) if os.path.exists(rep) else None
        r = dict(reports=rep and rep['on'], printer=now == clean, screen=s.all() == screen, left=sorted(set(now) - set(clean))[:5], setup=os.path.exists(b.home + '/m1d-unleashed-setup'), parts=(json.load(open(b.home + '/m1d-unleashed-state/state.json'))['add_ons'] if os.path.exists(b.home + '/m1d-unleashed-state/state.json') else []), calls=open(b.d + '/systemctl.log').read().split('\n') if os.path.exists(b.d + '/systemctl.log') else [])
    print(json.dumps(r), flush=True)
ssh.terminate(); shutil.rmtree(b.d); shutil.rmtree(s.d)
