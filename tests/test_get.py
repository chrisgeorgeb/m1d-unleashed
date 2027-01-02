#!/usr/bin/env python3
"""Tests of get.sh: download, check and install, on a pretend printer.
    python3 tests/test_get.py"""
import hashlib, http.server, os, subprocess, sys, tarfile, threading
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
one = {'__name__': 'x', '__file__': REPO + '/tests/test_installer.py'}
sys.argv = ['x', 'pretend', 'none']
exec(compile(open(one['__file__']).read(), 'test_installer.py', 'exec'), one)
Box, files = one['Box'], {}

class Hub(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        data = files.get(self.path.split('/')[-1])
        self.send_response(200 if data else 404); self.end_headers(); self.wfile.write(data or b'')
    def log_message(self, *a):
        pass
hub = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Hub)
threading.Thread(target=hub.serve_forever, daemon=True).start()

def run(b, home=None):
    env = dict(os.environ, M1D_FROM='http://127.0.0.1:%d' % hub.server_address[1], M1D_HOME=home or b.home,
               M1D_START_WAIT='1', M1D_MOONRAKER='http://127.0.0.1:%d' % one['PORT'], M1D_VERSION_FILE=b.d + '/version',
               M1D_ROOT=b.d + '/root', M1D_SYSTEMCTL=b.d + '/systemctl')
    # As a person types it: the script comes through a pipe. The pages have their own tests
    r = subprocess.run(['bash', '-s', '--', '--no-screen'], input=open(REPO + '/get.sh', 'rb').read(), env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    return r.returncode, r.stdout.decode()

b = Box(); clean = b.all(); name = 'm1d-unleashed-0.1.0.tar.gz'
with tarfile.open(b.d + '/' + name, 'w:gz') as t:
    t.add(b.pkg, name[:-7])
data = open(b.d + '/' + name, 'rb').read()
sums = '%s  setup.exe\n%s  %s\n' % ('0' * 64, hashlib.sha256(data).hexdigest(), name)
def refused(words, **more):
    code, out = run(b, **more); assert code and words in out and b.all() == clean, out
refused('the download failed')
files.update({'SHA256SUMS': sums.encode(), name: data[:-9] + b'x' * 9}); refused('damaged')
files['SHA256SUMS'] = b'<html>'; refused('no package')
files.update({'SHA256SUMS': sums.encode(), name: data}); refused('no package for this computer', home=b.d)     # not a printer: wants the setup program
print('OK  refuses')
code, out = run(b); assert code == 0 and 'is in place' in out and b.all() != clean, out
print('OK  installs')
