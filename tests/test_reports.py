#!/usr/bin/env python3
"""Tests of the error reports and usage counts (m1d_report.py) with a stand-in for Moonraker, and
of the owner's choice in m1d.py. Nothing leaves this computer.
    python3 tests/test_reports.py            all tests
    python3 tests/test_reports.py t_off      only the tests with these names"""
import asyncio, http.server, json, os, pty, re, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
ONLY, sys.argv = sys.argv[1:], sys.argv[:1]
with open(HERE + '/test_installer.py') as f:
    text = f.read()
one = {'__file__': HERE + '/test_installer.py', '__name__': 'installer'}
exec(compile(text[:text.index('\nSERVER = ')], 'test_installer.py', 'exec'), one)
Box, m1d = one['Box'], one['m1d']
PART = REPO + '/add-ons/m1d_report/m1d_report.py'

class State:
    def __init__(self, name, message=''):
        self.name, self.message = name, message
    def __str__(self):
        return self.name

class Server:
    """The parts of Moonraker that the add-on uses"""
    def __init__(self, box):
        self.state, self.job, self.printer, self.handlers, self.ways = State('ready'), {'state': 'standby'}, {}, {}, {}
        self.asked = 0
        os.environ.update(M1D_HOME=box.home, M1D_VERSION_FILE=box.d + '/version', M1D_ROOT=box.d + '/root')
        self.space = {'__name__': 'm1d_report', '__file__': PART}
        exec(compile(open(PART).read(), 'm1d_report.py', 'exec'), self.space)
        self.part = self.space['load_component'](self)
        self.folder = box.home + '/m1d-unleashed-state/reports/'
        self.log = box.home + '/printer_data/logs/klippy.log'
        os.makedirs(os.path.dirname(self.log), exist_ok=True)
        open(self.log, 'a').close()
    def get_server(self): return self
    def get_event_loop(self): return self
    def register_timer(self, f): self.look_ = f; return self
    def start(self, delay): pass
    def stop(self): pass
    def register_endpoint(self, path, ways, f): self.ways[path.split('/')[-1]] = f
    def register_event_handler(self, name, f): self.handlers[name] = f
    async def run_in_thread(self, f, *args): return f(*args)
    def lookup_component(self, name): return self
    def get_last_stats(self): return self.job
    async def query_objects(self, what, default): self.asked += 1; return self.printer
    # What the tests do
    def look(self): asyncio.run(self.look_(0.))
    def line(self, l): self.handlers['server:gcode_response'](l)
    def ends(self, how, **more):
        self.job = dict(more, state=how); self.handlers['job_state:state_changed'](how, {}, self.job)
    def begins(self):
        self.job = {'state': 'printing'}; self.handlers['job_state:state_changed']('started', {}, self.job)
    def stop_with(self, message):
        self.state = State('shutdown', message); self.handlers['server:klippy_shutdown']()
    def write(self, text):
        with open(self.log, 'a') as f: f.write(text)
    def waits(self):
        p = self.folder + 'queue.json'
        out = json.load(open(p)) if os.path.exists(p) else []
        assert all(self.space['fits'](r) for r in out), out
        return out

def printer(which='on'):
    b = Box(); mk = b.home + '/moonraker/moonraker/components'; os.makedirs(mk)
    with open(b.c + 'moonraker.conf', 'w') as f:
        f.write('[server]\n\n[authorization]\n')
    with open(b.d + '/version', 'w') as f:
        f.write('firmware_version = 186\n')
    b.ok('install', *(['--reports', which] if which else []))
    s = Server(b); s.look(); return b, s
def trace(b, file='extras/print_guard.py', message='KeyError: secret-model.gcode', end='\n'):
    return ('Internal error on command:"SECRET"\nTraceback (most recent call last):\n'
            '  File "%s/klipper/klippy/%s", line 12, in _check\n    x = d["secret"]\n'
            '  File "/home/sovol/my_secret/hidden.py", line 7, in secret_name\n    y\n%s%s' % (b.home, file, message, end))

SECRETS = ('secret', 'SECRET', 'gcode', '192.168', 'hunter2', '/home', 'Traceback')
def private(s):
    t = json.dumps(s.waits())
    assert not [w for w in SECRETS if w in t], t

def t_install_is_counted():
    b, s = printer(); r = s.waits()
    assert len(r) == 1 and r[0]['what'] == 'new' and r[0]['before'] is None and r[0]['firmware'] == '186', r
    b.ok('install'); s.look(); r = s.waits(); assert r[-1]['what'] == 'again' and r[-1]['before'] == json.load(open(REPO + '/manifest.json'))['version'], r
    st = b.home + '/m1d-unleashed-state/state.json'; j = json.load(open(st)); j['version'] = '0.0.9'; json.dump(j, open(st, 'w'))
    b.ok('install'); s.look(); assert s.waits()[-1]['what'] == 'update', s.waits()
    one['Moon'].starts = ['error', 'ready']; assert b.run('install', '--restart') != 0; s.look()
    assert s.waits()[-1]['what'] == 'failed', s.waits()
def t_off():
    """No yes: nothing is kept, not even the usage of today"""
    for which in ('off', None):
        b, s = printer(which); s.write(trace(b)); s.look(); s.line('!! Failed to grab nozzle T3 after retries')
        s.begins(); s.ends('complete', total_duration=4000.); s.stop_with('Lost communication with MCU'); s.look()
        assert [f for f in (os.listdir(s.folder) if os.path.isdir(s.folder) else []) if f != 'choice.json'] == [], which
        assert which or 'error reports are off, usage counts are off' in b.out, b.out
def t_faults():
    b, s = printer('errors'); assert s.waits() == [], 'an install was counted without a yes'
    s.write(trace(b)); s.look(); r = s.waits()
    assert len(r) == 1 and r[0]['error'] == 'KeyError' and r[0]['where'] == ['print_guard.py:_check:12', 'other:7'], r
    s.write(trace(b)); s.look(); assert [x['count'] for x in s.waits()] == [2]
    # A file that nobody else has isn't named
    s.write(trace(b, 'extras/my_secret_part.py')); s.look(); assert s.waits()[-1]['where'] == ['other:12', 'other:7'], s.waits()
    # Written in two halves
    t = trace(b, message='ValueError: 10.0.0.9'); s.write(t[:150]); s.look(); n = len(s.waits())
    s.write(t[150:]); s.look(); assert len(s.waits()) == n + 1 and s.waits()[-1]['error'] == 'ValueError', s.waits()
    s.write('MCU x: Timer too close\n' * 3); s.look(); assert (s.waits()[-1]['cause'], s.waits()[-1]['count']) == ('timer_too_close', 3)
    # Klipper began a new log
    os.rename(s.log, s.log + '.1'); s.write(trace(b, message='OSError: x')); s.look(); assert s.waits()[-1]['error'] == 'OSError'
    private(s)
def t_before_ready():
    """Klipper says some things while it starts that are no faults"""
    new = 'Start printer at Wed (1.0 1.0)\n'; stats = 'Stats 5.0: gcodein=0\n'
    b, s = printer('errors'); button = trace(b, 'extras/gcode_button.py', 'CommandError: Printer is not ready')
    faults = lambda: [x for x in s.waits() if x['cause'] == 'fault']
    def starts(*pieces, state='ready'):
        s.state = State('startup')
        for p in pieces: s.write(p); s.look()
        s.state = State(state, 'Internal error'); s.look()
    starts(new + button + stats); assert faults() == [], faults()
    starts(new + button, stats); starts(new, button, stats); starts(new + button, new + stats); assert faults() == [], faults()
    starts(new + stats + button); assert [x['count'] for x in faults()] == [1], faults()
    starts(new + trace(b, message='OSError: x'), stats); assert faults()[-1]['error'] == 'OSError' and len(faults()) == 2, faults()
    starts(new, button, state='error'); assert sum(x['count'] for x in faults()) == 3, faults()
    s.look(); assert sum(x['count'] for x in faults()) == 3, 'counted twice'
    # Moonraker began in the middle of a start
    b, s = printer('errors'); s.part.reader = None; s.state = State('startup'); s.look(); s.write(button); s.look()
    s.state = State('ready'); s.write(stats); s.look(); assert faults() == [], faults()
    s.write(button); s.look(); assert len(faults()) == 1, faults(); private(s)
def t_messages():
    b, s = printer('errors'); s.begins()
    for l, cause, head in (('!! Failed to grab nozzle T3 after retries', 'pick_up', 3), ("!! T5 couldn't be put back in its dock. Check", 'put_back', 5),
                           ("// Feeder 2's filament is stuck. Check for", 'clog', 2), ('!! secret-model.gcode hunter2 at 10.0.0.4', 'unknown', None),
                           ('// AuxFeed Load Failed - /home/x', 'load', None), ('!! Channel 1 Filament Broken', 'runout', 1)):
        n = len(s.waits()); s.line(l); r = s.waits()
        assert len(r) == n + 1 and (r[-1]['cause'], r[-1]['head']) == (cause, head), (l, r[-1:])
    n = s.waits()
    for l in ('// Homing', 'ok T:20', '!! Must home axis first: 1 2 3', '!! Unknown command:"SECRET"', 'echo: secret', '', None): s.line(l)
    assert s.waits() == n; private(s)
def t_typed_wrong():
    """A command that somebody typed wrong is no error of the printer"""
    b, s = printer('errors'); wrong = "!! Error evaluating 'gcode_macro X:gcode': secret"
    for l in (wrong, '!! HEAD_LIMIT_TEST needs BED=EMPTY', "!! Option 'secret' is needed"): s.line(l)
    assert s.waits() == [], s.waits()
    s.line('!! Failed to grab nozzle T3 after retries'); assert [r['cause'] for r in s.waits()] == ['pick_up'], s.waits()
    s.begins(); s.line(wrong); assert [(r['cause'], r['printing']) for r in s.waits()] == [('pick_up', False), ('unknown', True)], s.waits()
    s.ends('complete'); s.line(wrong.replace('X', 'Y')); assert len(s.waits()) == 2
    # What an older version counted goes out, and the real errors stay
    old = dict(s.waits()[1], printing=False, version='0.1.1'); keep = [dict(old, printing=True), dict(old, cause='heater'), dict(old, version='0.1.4')]
    json.dump([old, dict(old, version='0.1.2')] + keep, open(s.folder + 'queue.json', 'w')); s.look(); assert s.waits() == keep, s.waits(); private(s)
def t_stop():
    b, s = printer(); s.begins(); s.line('!! Lost communication with MCU \'secret\''); s.stop_with("Lost communication with MCU 'secret'"); s.look(); s.look()
    r = [x for x in s.waits() if x['type'] == 'error']; assert len(r) == 1 and r[0]['count'] == 1 and r[0]['cause'] == 'board_lost' and r[0]['printing'], r
    assert json.load(open(s.folder + 'week.json'))['failed'] == 1
    s.state, s.job = State('ready'), {'state': 'standby'}; s.look(); s.stop_with('Shutdown due to webhooks request'); s.look()
    assert len([x for x in s.waits() if x['type'] == 'error']) == 1, 'a stop by the owner is no fault'
    s.state = State('ready'); s.look(); s.state = State('error', "Section 'secret' is not a valid config section"); s.look()
    assert s.waits()[-1]['cause'] == 'configuration'; private(s)
def t_usage():
    b, s = printer('usage'); n = len(s.waits())
    s.write(trace(b)); s.line('!! Failed to grab nozzle T3 after retries'); s.look(); assert len(s.waits()) == n, 'an error without a yes'
    for how in ('complete', 'complete', 'cancelled', 'error'):
        s.begins(); s.ends(how, filename='secret.gcode', total_duration=9000.)
    s.begins(); s.job = {'state': 'standby'}; s.look()      # Klipper was restarted in this one
    p = s.folder + 'week.json'; w = json.load(open(p)); w['week'] = '2020-01'; json.dump(w, open(p, 'w'))
    s.printer = {'head_change_speed': {'level': 'fast'}, 'head_change_stats': {'prints': [
        {'file': 'secret.gcode', 'finished': time.time() - 99, 'changes': 40, 'retries': 1}, {'file': 'x', 'finished': 5, 'changes': 9}]}}
    s.look(); s.look(); u = [r for r in s.waits() if r['type'] == 'usage']
    assert len(u) == 1, u; u = u[0]
    assert (u['complete'], u['cancelled'], u['failed'], u['changes'], u['retries'], u['hours'], u['speed']) == (2, 1, 2, 40, 1, '10-49', 'fast'), u
    assert 'm1d_report' in u['parts'] and not u['screen']; private(s)
def t_only_the_fields():
    b, s = printer(); fits = s.space['fits']; good = s.waits()[0]
    assert fits(good) and not fits(dict(good, more=1)) and not fits({}) and not fits([]) and not fits(None)
    for k in good:
        for bad in ('10.0.0.4', 'a b', {'a': 1}, ['x'], -1, '0.1.0\n'):
            assert not fits(dict(good, **{k: bad})), (k, bad)
    s.part._add('error', cause='my secret', head=None, step=None, error=None, where=[], count=1, printing=False)
    assert s.waits() == [good]
    # What somebody else wrote in the file, and what is too old, goes out
    json.dump([good, dict(good, day='2020-01-01'), {'type': 'x', 'secret': 1}, 5], open(s.folder + 'queue.json', 'w')); s.look(); assert s.waits() == [good]
def t_change_the_choice():
    b, s = printer(); s.line('!! Failed to grab nozzle T3 after retries'); assert len(s.waits()) == 2
    b.ok('reports'); assert '2 reports wait' in b.out and 'pick_up' in b.out and 'error reports are on, usage counts are on' in b.out, b.out
    b.ok('reports', 'usage'); s.look(); assert [r['type'] for r in s.waits()] == ['install']
    b.ok('install'); assert 'error reports are off, usage counts are on' in b.out, b.out
    b.ok('reports', 'off'); assert s.waits() == []; s.look(); assert os.listdir(s.folder) == ['choice.json']
    class Ask:
        def get_boolean(self, n): return n == 'errors'
    asyncio.run(s.ways['choose'](Ask())); st = asyncio.run(s.ways['status'](None))
    assert st['errors'] and not st['usage'] and st['asked'] and not st['sending'] and st['waiting'] == [], st
    # A new question makes the old answer invalid
    c = json.load(open(s.folder + 'choice.json')); json.dump(dict(c, text=99), open(s.folder + 'choice.json', 'w'))
    s.line('!! Failed to grab nozzle T3 after retries'); s.look(); assert s.waits() == []
    b.ok('install'); assert 'error reports are off, usage counts are off' in b.out
    b.ok('undo'); assert not os.path.exists(s.folder)
def terminal(b, answers):
    """m1d.py install at a terminal, as a person sees it"""
    os.environ.update(M1D_HOME=b.home, M1D_START_WAIT='1', M1D_MOONRAKER='http://127.0.0.1:%d' % PORT, M1D_VERSION_FILE=b.d + '/version',
                      M1D_ROOT=b.d + '/root', M1D_SYSTEMCTL=b.d + '/systemctl')
    pid, fd = pty.fork()
    if not pid:
        os.execv(sys.executable, [sys.executable, '-B', b.pkg + '/m1d.py', 'install', '--no-screen'])
    out = b''; answers = list(answers)
    while True:
        try:
            more = os.read(fd, 9999)
        except OSError:
            break
        if not more:
            break
        out += more
        if out.count(b'/N] ') + out.count(b'/n] ') > 0 and out.endswith(b'] ') and answers:
            time.sleep(.3)      # like a person. Python misses a Ctrl+C that comes just before it reads
            os.write(fd, answers.pop(0))
    code = os.waitpid(pid, 0)[1]; os.close(fd); return code, out.decode()
def t_question():
    def fresh():
        b = Box(); os.makedirs(b.home + '/moonraker/moonraker/components')
        with open(b.c + 'moonraker.conf', 'w') as f: f.write('[server]\n\n[authorization]\n')
        return b
    path = '/m1d-unleashed-state/reports/choice.json'
    for answers, want in (([b'\n', b'\n'], (True, True)), ([b'n\n', b'what\n', b'N\n'], (False, False)), ([b'y\n', b'no\n'], (True, False))):
        b = fresh(); code, out = terminal(b, answers); c = json.load(open(b.home + path))
        assert code == 0 and (c['errors'], c['usage']) == want and 'THIS VERSION SENDS NOTHING' in out, out
    code, out = terminal(b, []); assert code == 0 and '[Y/n]' not in out and 'error reports are on, usage counts are off' in out, 'asked again: ' + out
    b = fresh(); before = b.all(); code, out = terminal(b, [b'\x03']); assert code and 'nothing was changed' in out and b.all() == before, out
    b = fresh(); p = b.pkg + '/manifest.json'; j = json.load(open(p)); j['reports']['ticked'] = False; json.dump(j, open(p, 'w'))
    code, out = terminal(b, [b'\n', b'\n']); c = json.load(open(b.home + path)); assert '[y/N]' in out and not c['errors'] and not c['usage'], out
def t_sending():
    """Without an address: nothing. With one, once a day, and only after a yes"""
    got = []
    class Web(http.server.BaseHTTPRequestHandler):
        code = 200
        def do_POST(self):
            got.append((dict(self.headers), json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
            self.send_response(Web.code); self.send_header('Location', '/x'); self.end_headers()
        def log_message(self, *a): pass
    web = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Web); threading.Thread(target=web.serve_forever, daemon=True).start()
    real = {'__name__': 'x'}; exec(open(PART).read(), real); assert real['ENDPOINT'] == '' and not real['send']([]), 'it has an address'
    b, s = printer(); assert s.space['ENDPOINT'] == ''; s.look(); assert not got and not os.path.exists(s.folder + 'sent.json')
    at = 'http://127.0.0.1:%d/v1' % web.server_port
    s.space['ENDPOINT'] = at; s.job = {'state': 'printing'}; s.look(); assert not got, 'in a print'
    s.job = {'state': 'standby'}; Web.code = 307; s.look(); assert len(got) == 1 and s.waits(), 'followed to another place'
    Web.code = 200; s.look(); assert len(got) == 1, 'twice on one day'
    os.remove(s.folder + 'sent.json'); want = s.waits(); s.look(); assert len(got) == 2 and s.waits() == [] and got[-1][1] == {'reports': want}, got
    assert set(got[-1][0]) <= {'Accept-Encoding', 'Content-Length', 'Host', 'User-Agent', 'Content-Type', 'Connection'} and got[-1][0]['User-Agent'] == 'm1d-unleashed', got[-1]
    assert asyncio.run(s.ways['status'](None))['last'] == want
    b.ok('reports', 'off'); s.look(); s.line('!! Failed to grab nozzle T3 after retries'); s.look(); assert len(got) == 2
    for bad in ('http://example.com/', 'ftp://x', 'file:///etc/passwd'):
        s.space['ENDPOINT'] = bad; assert not s.space['send']([])
    web.shutdown()
def t_same_question():
    real = {'__name__': 'x'}; exec(open(PART).read(), real)
    assert real['TEXT'] == json.load(open(REPO + '/manifest.json'))['reports']['text']
    # The page has to name what the reports hold
    page = REPO + '/enhancements/error-and-usage-reports.md'
    if not os.path.exists(page):
        return
    t = open(page).read()
    missing = [f for fields in real['FIELDS'].values() for f in fields if '`%s`' % f not in t]; assert not missing, missing
    assert not [c for c, _ in real['CAUSES'] if c and '`%s`' % c not in t]

SERVER = http.server.ThreadingHTTPServer(('127.0.0.1', 0), one['Moon'])
PORT = one['PORT'] = SERVER.server_address[1]
threading.Thread(target=SERVER.serve_forever, daemon=True).start()
bad = 0
for name, test in [(n, f) for n, f in list(globals().items()) if n.startswith('t_') and (not ONLY or n in ONLY)]:
    try:
        test(); print('OK   ' + name)
    except Exception:
        import traceback; traceback.print_exc(); print('FAIL ' + name); bad += 1
sys.exit(bad and '%d FAILED' % bad)
