#!/usr/bin/env python3
"""The Device page: install, update, leave out and uninstall, with a pretend web server."""
import http.server, os, sys, threading
HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = ['x', 'pretend', 'none']     # the pretend printer of test_installer.py, not its tests
one = {'__name__': 'x', '__file__': HERE + '/test_installer.py'}
exec(compile(open(one['__file__']).read(), 'test_installer.py', 'exec'), one)
SITE_TEXT = """server {
    listen 80 default_server;
    index index.html;
    location / {
        try_files $uri $uri/ /index.html;
    }
}
"""
class Web(http.server.BaseHTTPRequestHandler):
    box = None
    def log_message(self, *a): pass
    def do_GET(self):
        page = Web.box.home + '/m1d-device/index.html'
        on = 'm1d-device begin' in open(Web.box.site).read() and os.path.exists(page)
        data = open(page, 'rb').read() if on else b'MAINSAIL'
        self.send_response(200); self.end_headers(); self.wfile.write(data)
WEB = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Web)
threading.Thread(target=WEB.serve_forever, daemon=True).start()

def printer(site=True):
    b = Web.box = one['Box'](); b.site = b.d + '/root/etc/nginx/sites-available/mainsail'
    os.makedirs(os.path.dirname(b.site), exist_ok=True)
    if site:
        open(b.site, 'w').write(SITE_TEXT)
    nginx(b, 'exit 0')
    b.env = dict(M1D_NGINX=b.d + '/nginx', M1D_URL='http://127.0.0.1:%d/m1d/' % WEB.server_address[1])
    return b
def nginx(b, does):
    open(b.d + '/nginx', 'w').write('#!/bin/sh\n%s\n' % does); os.chmod(b.d + '/nginx', 0o755)
def site(b): return open(b.site).read()
def is_on(b):
    text = site(b); page = b.home + '/m1d-device/'
    assert text.count('m1d-device begin') == 1 and text.count('location ^~ /m1d/') == 1, text
    for n in os.listdir(b.pkg + '/device-page/page'):
        assert open(page + n, 'rb').read() == open(b.pkg + '/device-page/page/' + n, 'rb').read(), n
def is_off(b):
    assert site(b) == SITE_TEXT, site(b)
    assert not [n for n in os.listdir(b.home) if n.startswith('m1d-device')], os.listdir(b.home)

def t_install_again_and_uninstall():
    b = printer(); b.ok('install'); is_on(b); b.ok('install'); is_on(b)
    b.ok('uninstall'); is_off(b)
def t_leave_out():
    b = printer(); b.ok('install', '--without', 'device_page'); is_off(b)
    b.ok('install', '--with', 'device_page'); is_on(b); b.ok('install', '--without', 'device_page'); is_off(b)
def t_put_on_by_hand_before():
    b = printer(); page = b.home + '/m1d-device/'; os.makedirs(page)
    open(page + '.m1d-device', 'w').write('Device page\n'); open(page + 'index.html', 'w').write('old')
    os.makedirs(b.home + '/m1d-device-undo'); open(b.home + '/m1d-device-undo/mainsail.before', 'w').write(SITE_TEXT)
    old = '    # m1d-device begin\n    location ^~ /m1d/ {\n        alias /old/;\n    }\n    # m1d-device end\n'
    open(b.site, 'w').write(SITE_TEXT.replace('    location /', old + '    location /', 1))
    b.ok('install'); is_on(b); assert '/old/' not in site(b); b.ok('uninstall'); is_off(b)
def t_web_server_refuses():
    b = printer(); nginx(b, 'grep -q "m1d-device begin" %s && exit 1; exit 0' % b.site)
    b.ok('install'); assert site(b) == SITE_TEXT and 'NOTE: the Device page is not in place' in b.out, b.out
    b.ok('uninstall'); assert site(b) == SITE_TEXT
def t_no_web_server():
    b = printer(site=False); b.ok('install'); assert 'left out device_page' in b.out, b.out; b.ok('uninstall')

for name, test in [(n, f) for n, f in list(globals().items()) if n.startswith('t_')]:
    test(); print('OK  ' + name[2:].replace('_', ' '))
