"""What the update from the touchscreen must refuse: addresses, redirects, sizes, checksums and
archives. And when it may not start. Nothing leaves this computer."""

import atexit
import hashlib
import http.server
import importlib.util
import io
import os
import shutil
import sys
import tarfile
import tempfile
import threading
import urllib.parse

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
PART = HERE + '/../add-ons/m1d_update/m1d_update.py'
sp = importlib.util.spec_from_file_location('up', sys.argv[1] if sys.argv[1:] else PART)
U = importlib.util.module_from_spec(sp)
sp.loader.exec_module(U)
bad = 0


def ck(n, c, w=''):
    global bad
    bad += not c
    print('OK   ' if c else 'WRONG', n, '' if c else w)


def says(f, *a):
    try:
        return 'no error: %r' % (f(*a),)
    except U.Problem as e:
        return str(e)


real = U.allowed
good = ['https://%s/x' % h for h in U.HOSTS]
evil = [
    'http://github.com/x',
    'https://github.com.evil.example/x',
    'https://evil.example/github.com',
    'https://github.com@evil.example/x',
    'https://github.com:444/x',
    'file:///etc/passwd',
    'ftp://github.com/x',
    '//github.com/x',
    'https://evil.example\\@github.com:80/',
]
ck('allowed addresses', all(map(real, good)), good)
for u in evil:
    ck('refused address ' + u, not real(u))
ck('fetch refuses before it connects', says(U.fetch, evil[0], 9) == "This address is not allowed")


class S(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        p = s.path
        if p.startswith('/code'):
            s.send_response(int(p[5:]))
            s.end_headers()
            return
        if p.startswith('/to'):
            s.send_response(302)
            s.send_header('Location', urllib.parse.unquote(p[4:]))
            s.end_headers()
            return
        if p == '/drop':
            s.send_response(200)
            s.send_header('Content-Length', '500')
            s.end_headers()
            s.wfile.write(b'x' * 100)
            return
        b = FILE.get(p.rsplit('/', 1)[1], b'x' * 100)
        s.send_response(200)
        s.end_headers()
        s.wfile.write(b)

    def log_message(*a):
        pass


FILE = {}
h = http.server.ThreadingHTTPServer(('127.0.0.1', 0), S)
threading.Thread(target=h.serve_forever, daemon=True).start()
B = 'http://127.0.0.1:%d' % h.server_port
for k in ('http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY'):
    os.environ.pop(k, None)
U.allowed = lambda u: u.startswith(B) or real(u)
q = lambda u: B + '/to/' + urllib.parse.quote(u, safe='')
ck('a normal answer', U.fetch(B + '/a', 100) == b'x' * 100)
ck('one byte too large', says(U.fetch, B + '/a', 99) == "The file is larger than it should be")
for u in evil[:6]:
    ck(
        'refused redirect to ' + u,
        not says(U.fetch, q(u), 999).startswith('no error'),
        says(U.fetch, q(u), 999),
    )
ck('allowed redirect', U.fetch(q(B + '/a'), 999) == b'x' * 100)
for c, w in ((403, 'busy'), (429, 'busy'), (404, 'not complete'), (500, '(500)')):
    ck(
        'answer %d' % c,
        w in says(U.fetch, B + '/code%d' % c, 9),
        says(U.fetch, B + '/code%d' % c, 9),
    )
U.API = B + '/code404'
ck('no version yet', 'no published' in says(U.fetch, U.API, 9))
h2 = http.server.HTTPServer(('127.0.0.1', 0), S)
dead = 'http://127.0.0.1:%d' % h2.server_port
h2.server_close()
U.allowed = lambda u: True
ck('no network', 'cannot reach' in says(U.fetch, dead + '/a', 9))
U.FILES = B + '/'
T = tempfile.mkdtemp()
atexit.register(shutil.rmtree, T, True)
N = U.NAME + '1.0.0.tar.gz'
FILE[N] = b'z' * 50
H = hashlib.sha256(b'z' * 50).hexdigest()
new = dict(version='1.0.0', tag='v1.0.0', size=50, digest='')


def get(sums, **k):
    FILE['SHA256SUMS'] = sums.encode()
    n = dict(new, **k)
    p, w = U.download(n, T, None)
    U.verify(p, w, n)
    return 'good'


ck(
    'good file',
    says(get, H + '  ' + N + '\n') == "no error: 'good'",
    says(get, H + '  ' + N + '\n'),
)
for n, s, k in (
    ('no checksum', '', {}),
    ('checksum of another file', H + '  other.tar.gz\n', {}),
    ('two checksums', (H + '  ' + N + '\n') * 2, {}),
    ('wrong checksum', '0' * 64 + '  ' + N + '\n', {}),
    ('another checksum at GitHub', H + '  ' + N + '\n', {'digest': 'sha256:' + '1' * 64}),
    ('file shorter than named', H + '  ' + N + '\n', {'size': 51}),
    ('file longer than named', H + '  ' + N + '\n', {'size': 49}),
    ('size 0', H + '  ' + N + '\n', {'size': 0}),
    ('size too large', H + '  ' + N + '\n', {'size': U.BIGGEST + 1}),
):
    try:
        r = get(s, **k)
    except U.Problem as e:
        r = str(e)
    ck(n + ' refused', r != 'good', r)
    print('        ', r)
top = U.NAME + '1.0.0'


def tar(*items, ok=True):
    p = T + '/t.tgz'
    with tarfile.open(p, 'w:gz') as t:
        for n, d, ty in (
            [(top + '/manifest.json', b'{"version":"1.0.0"}', tarfile.REGTYPE)] if ok else []
        ) + list(items):
            i = tarfile.TarInfo(n)
            i.type = ty
            i.size = len(d)
            i.linkname = '/etc/passwd' if ty in (tarfile.SYMTYPE, tarfile.LNKTYPE) else ''
            t.addfile(i, io.BytesIO(d))
    o = tempfile.mkdtemp(dir=T)
    return says(U.unpack, p, o, '1.0.0')


R = tarfile.REGTYPE
ck('good archive', tar((top + '/a/b', b'1', R)).startswith('no error'))
for n, i in (
    ('name with ..', (top + '/../../x', b'1', R)),
    ('absolute name', ('/' + top + '/x', b'1', R)),
    ('another folder', ('x/y', b'1', R)),
    ('symbolic link', (top + '/l', b'', tarfile.SYMTYPE)),
    ('hard link', (top + '/l', b'', tarfile.LNKTYPE)),
    ('device', (top + '/l', b'', tarfile.CHRTYPE)),
    ('fifo', (top + '/l', b'', tarfile.FIFOTYPE)),
):
    ck('archive with ' + n + ' refused', 'not allowed' in tar(i), tar(i))
ck('no manifest', 'not complete' in tar((top + '/a', b'1', R), ok=False))
U.UNPACKED = 10
ck('unpacks to too much', 'not allowed' in tar((top + '/a', b'1' * 20, R)))
U.UNPACKED = 10**9
U.MOST_FILES = 1
ck('too many files', 'not allowed' in tar((top + '/a', b'1', R)))
F = lambda **k: dict(
    {
        'print_stats': {'state': 'standby'},
        'idle_timeout': {'state': 'Idle'},
        'heaters': {'available_heaters': ['e']},
        'configfile': {'save_config_pending': False},
    },
    **k
)
W = U.why_not
ck('may start when idle', W('ready', F(), {'e': {'target': 0}}) == '')
for n, a in (
    ('printing', ('ready', F(print_stats={'state': 'printing'}), {})),
    ('paused', ('ready', F(print_stats={'state': 'paused'}), {})),
    ('moving', ('ready', F(idle_timeout={'state': 'Printing'}), {})),
    ('hot', ('ready', F(), {'e': {'target': 200}})),
    ('unsaved calibration', ('ready', F(configfile={'save_config_pending': True}), {})),
    ('no answer', ('ready', None, {})),
    ('starting', ('startup', F(), {})),
):
    ck('refused while ' + n, bool(W(*a)))
print('ALL OK' if not bad else '%d WRONG' % bad)
sys.exit(bad > 0)
