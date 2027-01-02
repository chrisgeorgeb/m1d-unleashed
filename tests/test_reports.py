#!/usr/bin/env python3
"""Tests of the reports (m1d_report.py) with a stand-in for Moonraker, and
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

ADDRESS = 'http://127.0.0.1:9/v1'       # nobody listens there. t_sending has its own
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
        os.environ.update(M1D_HOME=box.home, M1D_VERSION_FILE=box.d + '/version', M1D_ROOT=box.d + '/root', M1D_REPORTS=ADDRESS)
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
    address(b); b.ok('install', *(['--reports', which] if which else []))
    s = Server(b); s.look(); return b, s
def address(b, to=ADDRESS):
    p = b.pkg + '/manifest.json'; j = json.load(open(p)); j['reports']['address'] = to; json.dump(j, open(p, 'w'))
def trace(b, file='extras/print_guard.py', message='KeyError: secret-model.gcode', end='\n'):
    return ('Internal error on command:"SECRET"\nTraceback (most recent call last):\n'
            '  File "%s/klipper/klippy/%s", line 12, in _check\n    x = d["secret"]\n'
            '  File "/home/sovol/my_secret/hidden.py", line 7, in secret_name\n    y\n%s%s' % (b.home, file, message, end))

SECRETS = ('secret', 'SECRET', 'gcode', '192.168', 'hunter2', '/home', 'Traceback')
def private(s):
    t = json.dumps(s.waits())
    assert not [w for w in SECRETS if w in t], t

def errors(s): return [r for r in s.waits() if r['type'] == 'error']
def installs(s): return [r['what'] for r in s.waits() if r['type'] == 'install']
def t_install_is_counted():
    b, s = printer(); r = s.waits(); assert sorted(x['type'] for x in r) == ['active', 'install'] and installs(s) == ['new'] and r[0]['firmware'] == '186', r
    b.ok('install'); s.look(); assert installs(s) == ['new'], 'the same version again is nothing new'
    st = b.home + '/m1d-unleashed-state/state.json'; j = json.load(open(st)); j['version'] = '0.0.9'; json.dump(j, open(st, 'w'))
    b.ok('install'); s.look(); assert installs(s) == ['new', 'update'], s.waits()
    one['Moon'].starts = ['error', 'ready']; assert b.run('install', '--restart') != 0; s.look()
    assert installs(s) == ['new', 'update', 'failed'], s.waits()
class Ask:
    def __init__(self, on): self.on = on
    def get_boolean(self, n): assert n == 'on'; return self.on
class Said(Exception): pass
def ask(s, name):
    s.error = lambda text, status: Said(status)
    return asyncio.run(s.ways[name](None))
def result(b, name, data):
    with open(b.home + '/klipper/klippy/extras/' + name + '.saved', 'w') as f: json.dump(data, f)
LIMIT = {'steps': [{'setting': 'swap_accel', 'value': 5000, 'error': 1.6, 'passed': False}], 'setting': 'swap_accel', 'value': 5000, 'from': 1, 'to': 6, 'done': 0, 'count': 0,
         'retries': 0, 'bumps': 0, 'late_commands': 0, 'position_error': 1.6, 'state': 'failed', 'finished': 5, 'problem': 'the T1 to T6 left-right motor lost its place by 1.6 mm'}
def t_put_back():
    b, s = printer(); cause = s.space['cause_of']
    for l in ('PLACE T4 verify FAILED: slot4=0(need 1) (slot=0 lock=1) -> Phase2 purge=3', 'PLACE T4 purge 1/3 -> re-verify', 'PLACE T4: 3 purges exhausted -> Phase3 SAFE_XY_HOME',
              'PLACE T4 retry 1/3: SAFE_XY_HOME -> re-place', 'PLACE T4: all slots full, no nozzle on hotend, direct place success'): s.line('// ' + l); assert cause(l)[0] == 'unknown', l
    s.look(); assert not errors(s), 'it only tries again'
    for l in ('Failed to place nozzle T4 after retries', 'PLACE T4: ALL RETRIES exhausted -> FAULT', 'E4 PLACE T4 failed: no retries left, tool change aborted', 'PLACE T4: slot already occupied, cannot place',
              'PLACE T4: no reliably attached nozzle, cannot place', 'PLACE T4: all slots full but nozzle lock did not open', "T4 couldn't be put back"): assert cause(l) == ('put_back', 4), l
    s.line('!! Failed to place nozzle T4 after retries'); s.look(); assert [r['cause'] for r in errors(s)] == ['put_back']
def t_failed_test():
    b, s = printer(); result(b, 'head_limit_test', dict(LIMIT, finished=4)); s.look()
    got = errors(s); assert len(got) == 1 and got[0]['cause'] == 'test' and got[0]['error'] == 'head_limit_test', got
    words = [s.space['Messages']().words(l) for l in got[0]['log']]
    assert words == ['Step of acceleration 5000: 1.6 mm off, passed False', 'Failed at acceleration 5000', 'Change 0 of 0, T1 to T6', 'Extra tries 0, bumps 0, late commands 0, 1.6 mm off', LIMIT['problem']], words
    s.look(); assert len(errors(s)) == 1 and errors(s)[0]['count'] == 1
    for state in ('passed', 'limit', 'stopped'): result(b, 'head_limit_test', dict(LIMIT, state=state, finished=6)); s.look()
    assert len(errors(s)) == 1, 'only a failure'
    result(b, 'self_test', {'results': {'boards': {'time': 9, 'state': 'failed', 'text': 'secret words', 'rows': [{'name': 'Toolhead 0 board', 'value': 'No answer', 'state': 'failed'}, {'name': 'secret', 'value': 'Good', 'state': 'passed'}]}}}); s.look()
    got = errors(s)[-1]; words = [s.space['Messages']().words(l) for l in got['log']]; assert got['error'] == 'self_test_boards' and words == ['Result: Toolhead 0 board', 'Result: No answer'], (got, words); private(s)
    b, s = printer('off'); result(b, 'head_limit_test', LIMIT); s.look(); asyncio.run(s.ways['choose'](Ask(True))); s.look(); assert not errors(s), 'from before the yes'
LOG = """Start printer at Thu Dec 31 03:28:18 2026 (1798687698.6 346499.9)
===== Config file =====
[stepper_x]
position_max: 300
serial = /dev/secret
[gcode_macro SECRET]
gcode = hunter2
[printer]
max_accel = 10000
=======================
Failed to grab nozzle T3 after retries
T3 couldn't be picked up. Look at secret
File opened:secret-model.gcode Size:5
print job from 10.0.0.5
10.0.0.5
Wi-Fi hunter2
max_accel: 2000.000000
mcu 'extruder_mcu': got {'oid': 3, 'next_clock': 55, 'value': 7, '#name': 'analog_in_state', '#sent_time': 3.5}
mcu 'extruder_mcu': got {'oid': 3, '#output': 'my secret text'}
%sStats 9.1: gcodein=0 mcu: mcu_awake=0.003 Nozzle_3: target=220 temp=219.6 secret_fan: speed=1 sysload=0.5 buffer_time=1.2
Stats 9.1 secret
"""
def t_logs():
    b, s = printer('off'); s.write(LOG % trace(b)); result(b, 'head_limit_test', dict(LIMIT, secret='secret name'))
    got = ask(s, 'logs'); assert got == dict(sending=True, printing=False, code=None, day=None), got
    got = ask(s, 'logs_show'); t = got['text']; assert got['tests'] == ['head_limit_test'] and 'print_guard.py:_check:12' in t and 'other:7' in t and 'KeyError: ?' in t, t
    assert ask(s, 'logs_save') == dict(file='m1d-unleashed-logs.txt')
    with open(os.path.dirname(s.log) + '/m1d-unleashed-logs.txt') as f: t = f.read()
    for w in SECRETS + ('10.0.0',): assert w not in t.replace('gcodein', '') or w == 'Traceback', (w, t)
    for w in ('Failed to grab nozzle T3', '[stepper_x]\nposition_max = 300\n[printer]\nmax_accel = 10000', 'max_accel: 2000.000000', "'analog_in_state'", 'Stats 9.1: gcodein=0 mcu: mcu_awake=0.003 Nozzle_3: target=220 temp=219.6',
              'Start printer at Thu Dec 31', LIMIT['problem'], '"?": "?"', 'The log, cleaned. '): assert w in t, (w, t)
    assert t.isascii() and not s.waits(), 'no report without the yes'
    s.job = {'state': 'printing'}
    for n in ('logs_show', 'logs_send', 'logs_save'):
        try: ask(s, n); assert 0
        except Said as e: assert e.args == (409,)
    s.job = {'state': 'standby'}; assert ask(s, 'logs_send') == dict(code=None, why='no_network')
def t_logs_sent():
    b, s = printer('off'); s.write(LOG % ''); came, reply = [], [200, b'{"code": "K7QP-X92M"}']
    class Receiver(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            came.append((self.path, self.headers['content-type'], self.rfile.read(int(self.headers['content-length']))))
            self.send_response(reply[0]); self.send_header('content-length', str(len(reply[1]))); self.end_headers(); self.wfile.write(reply[1])
        def log_message(self, *a): pass
    r = http.server.HTTPServer(('127.0.0.1', 0), Receiver); threading.Thread(target=r.serve_forever, daemon=True).start()
    s.space['LOGS_TO'] = 'http://127.0.0.1:%d/v1/logs' % r.server_port
    got = ask(s, 'logs_send'); assert got['code'] == 'K7QP-X92M', got
    import gzip
    path, kind, body = came[0]; head, packed = body.split(b'\n', 1); head = json.loads(head); assert (path, kind) == ('/v1/logs', 'application/x-m1d-logs') and sorted(head) == ['secret', 'summary', 'version'] and re.fullmatch('[0-9a-f]{32}', head['secret'])
    assert 'Failed to grab nozzle T3' in gzip.decompress(packed).decode() and 'Failed to grab nozzle T3' in head['summary'] and not any(w in head['summary'] for w in ('hunter2', '10.0.0', '.gcode'))
    assert ask(s, 'logs')['code'] == 'K7QP-X92M'; s.look(); assert ask(s, 'logs')['code'] == 'K7QP-X92M', 'also without reports'
    reply[:] = [503, b'']; assert ask(s, 'logs_send') == dict(code=None, why='full') and ask(s, 'logs')['code'] == 'K7QP-X92M'; assert ask(s, 'logs_delete') == dict(deleted=False)
    reply[:] = [200, b'{"code": "<b>"}']; assert ask(s, 'logs_send')['why'] == 'refused'
    reply[:] = [204, b'']; assert ask(s, 'logs_delete') == dict(deleted=True) and json.loads(came[-1][2]) == dict(code='K7QP-X92M', secret=head['secret']) and ask(s, 'logs')['code'] is None
    r.shutdown()
def t_first_yes():
    """A yes after the install: the install goes out soon, once, and as what it was"""
    soon = lambda s: json.load(open(s.folder + 'sent.json'))['next'] <= time.time() + 60
    b, s = printer(None); choose = lambda on: asyncio.run(s.ways['choose'](Ask(on))); s.look(); assert not os.path.exists(s.folder + 'sent.json')
    choose(True); assert installs(s) == ['new'] and soon(s), s.waits()
    choose(True); s.look(); b.ok('install'); b.ok('reports', 'on'); s.look(); assert installs(s) == ['new'], s.waits()
    choose(False); s.look(); assert s.waits() == []; choose(True); assert installs(s) == ['new'], 'it was never sent, so it counts now'
    b.ok('reports', 'off'); s.look(); b.ok('reports', 'on'); s.look(); assert installs(s) == ['new'] and soon(s), s.waits()
    json.dump([], open(s.folder + 'queue.json', 'w')); choose(False); choose(True); assert installs(s) == [], 'it was sent, so it does not count again'
    # An update without an answer, then a yes: no new printer
    b, s = printer(None); st = b.home + '/m1d-unleashed-state/state.json'; j = json.load(open(st)); assert j['how'] == 'new'
    json.dump(dict(j, version='0.0.9'), open(st, 'w')); b.ok('install'); assert json.load(open(st))['how'] == 'update'; b.ok('install'); assert json.load(open(st))['how'] == 'update'
    assert not os.path.exists(s.folder); choose(True); assert installs(s) == ['update'], s.waits()
    b, s = printer(None); json.dump(dict(json.load(open(b.home + '/m1d-unleashed-state/state.json')), how='secret'), open(b.home + '/m1d-unleashed-state/state.json', 'w')); choose(True); assert installs(s) == ['new']; private(s)
    # With the yes in the installer, on a version that is already in
    b, s = printer(None); b.ok('install', '--reports', 'on'); s.look(); assert installs(s) == ['new'] and soon(s), s.waits()
    b, s = printer(None); choose(False); s.look(); assert s.waits() == [] and os.listdir(s.folder) == ['choice.json']
def t_update():
    """An update restarts Moonraker and can go back: nothing goes out before it ended"""
    got = []
    def begin():
        b, s = printer(); s.space['send'] = lambda r: got.append(r) or True; del got[:]; s.look(); new = s.waits()[0]['version']
        json.dump({'next': time.time() - 1, 'reports': []}, open(s.folder + 'sent.json', 'w')); json.dump([], open(s.folder + 'queue.json', 'w'))
        os.makedirs(b.home + '/m1d-unleashed-state/update', exist_ok=True)
        run = {'id': '%d' % (time.time() * 1000), 'state': 'working', 'step': 'klipper', 'from': '0.0.9', 'to': new}
        def tell(**more): run.update(more); json.dump(run, open(b.home + '/m1d-unleashed-state/update/run.json', 'w'))
        def record(*what): json.dump([dict(type='install', day=time.strftime('%Y-%m-%d', time.gmtime()), version=v, firmware='186', what=w) for v, w in what], open(s.folder + 'installs.json', 'w'))
        return b, s, new, tell, record
    now = lambda s: (json.dump(dict(json.load(open(s.folder + 'sent.json')), next=time.time() - 1), open(s.folder + 'sent.json', 'w')), s.look())
    what = lambda: [[(r['type'], r['version'], r.get('what') or r.get('step')) for r in m if r['type'] != 'active'] for m in got]
    b, s, new, tell, record = begin(); tell(); record((new, 'update')); s.look(); s.look(); assert not got and s.waits() == [], 'it still runs'
    tell(state='done'); s.look(); assert json.load(open(s.folder + 'sent.json'))['next'] <= time.time() + 60; now(s); assert what() == [[('install', new, 'update')]], got
    # A second one on the same day waits for the usual time
    at = json.load(open(s.folder + 'sent.json'))['next']; record((new, 'update')); s.look(); assert json.load(open(s.folder + 'sent.json'))['next'] == at; now(s); assert len(got) == 1 and len(s.waits()) == 1, 'twice on one day'
    s.space['today'] = lambda: '2099-01-01'; now(s); assert len(got) == 2
    # The new version went in and back out
    b, s, new, tell, record = begin(); tell(back=True); record((new, 'update'), ('0.0.9', 'update')); s.look(); assert not got
    tell(state='failed', step='screen'); s.look(); now(s); assert what() == [[('install', new, 'failed'), ('error', new, 'screen')]], got
    # The installer reversed it itself
    b, s, new, tell, record = begin(); tell(); record((new, 'failed')); s.look(); tell(state='failed'); s.look(); now(s); assert what() == [[('install', new, 'failed'), ('error', new, 'klipper')]], got
    # A power cut left it: not for ever
    b, s, new, tell, record = begin(); tell(id='%d' % ((time.time() - 4000) * 1000)); record((new, 'update')); s.look(); now(s); assert what() == [[('install', new, 'update')]], got
def t_active():
    """In use: once in 7 days"""
    b, s = printer(); n = lambda: len([r for r in s.waits() if r['type'] == 'active']); s.look(); assert n() == 1
    p = s.folder + 'active.json'; at = json.load(open(p))['at']; json.dump({'at': at - 6.9 * 86400}, open(p, 'w')); s.look(); assert n() == 1
    json.dump({'at': at - 7.1 * 86400}, open(p, 'w')); s.look(); s.look(); assert n() == 2
def t_off():
    """No yes: nothing is kept"""
    for which in ('off', None):
        b, s = printer(which); s.write(trace(b)); s.look(); s.line('!! Failed to grab nozzle T3 after retries')
        s.stop_with('Lost communication with MCU'); s.look()
        assert [f for f in (os.listdir(s.folder) if os.path.isdir(s.folder) else []) if f != 'choice.json'] == [], which
        assert 'Reports are off' in b.out, b.out
        # An answer in an installer is enough: the touchscreen asks only without one
        assert asyncio.run(s.ways['status'](None))['asked'] == (which == 'off')
    b, s = printer('on'); assert asyncio.run(s.ways['status'](None))['asked']
def t_no_address():
    """Without an address: no question, nothing is kept, also not after an old yes"""
    b, s = printer(); s.space['ENDPOINT'] = ''; s.look(); s.line('!! Failed to grab nozzle T3 after retries'); s.look()
    assert os.listdir(s.folder) == ['choice.json'] and not asyncio.run(s.ways['status'](None))['sending']
    b = Box(); os.makedirs(b.home + '/moonraker/moonraker/components')
    with open(b.c + 'moonraker.conf', 'w') as f: f.write('[server]\n\n[authorization]\n')
    address(b, ''); code, out = terminal(b, []); assert code == 0 and 'eports' not in out.replace('m1d_report', '').split('Version')[-1] and not os.path.exists(b.home + '/m1d-unleashed-state/reports'), out
    b.ok('reports', 'on'); assert 'makes no reports' in b.out and not os.path.exists(b.home + '/m1d-unleashed-state/reports'), b.out
def t_faults():
    b, s = printer(); s.write(trace(b)); s.look(); r = errors(s)
    assert len(r) == 1 and r[0]['error'] == 'KeyError' and r[0]['where'] == ['print_guard.py:_check:12', 'other:7'], r
    s.write(trace(b)); s.look(); assert [x['count'] for x in errors(s)] == [2]
    # A file that nobody else has isn't named
    s.write(trace(b, 'extras/my_secret_part.py')); s.look(); assert errors(s)[-1]['where'] == ['other:12', 'other:7'], s.waits()
    # Written in two halves
    t = trace(b, message='ValueError: 10.0.0.9'); s.write(t[:150]); s.look(); n = len(s.waits())
    s.write(t[150:]); s.look(); assert len(s.waits()) == n + 1 and s.waits()[-1]['error'] == 'ValueError', s.waits()
    s.write('MCU x: Timer too close\n' * 3); s.look(); assert (s.waits()[-1]['cause'], s.waits()[-1]['count']) == ('timer_too_close', 3)
    # The advice of the noise cancelling only names it. The console shows it too
    n, advice = len(s.waits()), "phase_correction: advice: the link 'nozzle_mcu' (CAN) cannot carry the full correction (x); step compression coarsened to 50.0 us instead of a 'Timer too close' shutdown. The print continues. "
    s.write(advice + '\n'); s.line('// ' + advice); s.look(); assert len(s.waits()) == n and [x['count'] for x in s.waits() if x.get('cause') == 'timer_too_close'] == [3], s.waits()
    s.write(advice + "\nMCU 'mcu' shutdown: Timer too close\n"); s.look(); assert [x['count'] for x in s.waits() if x.get('cause') == 'timer_too_close'] == [4], s.waits()
    # Klipper began a new log
    os.rename(s.log, s.log + '.1'); s.write(trace(b, message='OSError: x')); s.look(); assert s.waits()[-1]['error'] == 'OSError'
    private(s)
STATS = ('Stats 99.5: gcodein=0 mcu: mcu_awake=0.018 bytes_retransmit=7 bytes_invalid=0 main_mcu: bytes_retransmit=5 bytes_invalid=1 Nozzle_3: target=220 temp=219.6 pwm=0.4'
         ' Nozzle_2: target=0 temp=20.0 secret_heater: target=99 temp=98.0 sd_pos=1 heater_bed: target=55 temp=54.9 print_time=9.1 buffer_time=2.131 sysload=0.73 cputime=4.4\n')
def t_log_lines():
    """With a fault go the last messages before it, but only what the software itself wrote"""
    b, s = printer(); words = lambda: [l for r in asyncio.run(s.ways['status'](None))['waiting'] if r['type'] == 'error' for l in r['log']]
    s.write('Heater Nozzle_5 within range of 111.000\n'); s.look()
    s.write('Heater Nozzle_3 approaching new target of 220.000\nmy secret note\nExtruder \'secret_one\' now syncing with \'extruder\'\n' + STATS
            + 'Heater Nozzle_3 within range of 220.000\nStarting secret.gcode 10.0.0.4 hunter2\nd\xe9j\xe0 vu within range\n' + trace(b) + 'Heater Nozzle_4 within range of 200.000\n')
    s.look(); r = errors(s); assert len(r) == 1, r
    assert words() == ['Heater Nozzle_5 within range of 111.000', 'Heater Nozzle_3 approaching new target of 220.000', "Extruder '?' now syncing with 'extruder'",
                       'Heater Nozzle_3 within range of 220.000', 'Internal error on command:"?"', 'Load 0.73, motion buffer 2.131 s, repeated messages to the boards 12, damaged messages 1',
                       'Heater Nozzle_3 set to 220, measured 219.6', 'Heater heater_bed set to 55, measured 54.9'], words()
    private(s)
    # A message on the console: up to that message, also if the log went on. The same fault again keeps the first lines
    b, s = printer(); s.write("Heater Nozzle_3 within range of 220.000\nFailed to grab nozzle T3 after retries\nHeater Nozzle_4 within range of 200.000\n")
    s.line('!! Failed to grab nozzle T3 after retries'); s.look(); w = words(); assert w and 'Nozzle_4' not in str(w) and 'Nozzle_3 within' in w[0], w
    s.write('Heater Nozzle_6 within range of 200.000\n'); s.line('!! Something else'); time.sleep(.01); s.part.last = None, 0.; s.line('!! Failed to grab nozzle T3 after retries'); s.look()
    assert errors(s)[0]['count'] == 2 and words() == w, errors(s)
    # Nothing from before the yes
    b, s = printer('off'); s.write('Heater Nozzle_5 within range of 111.000\n'); b.ok('reports', 'on'); s.look(); s.write(trace(b)); s.look(); assert len(errors(s)) == 1 and 'Nozzle_5' not in str(words()), words()
    # Much of it: at most 30 lines, and quickly
    s.write(''.join('Heater Nozzle_%d within range of %d.000\n' % (i % 7, i) + STATS for i in range(20000)) + trace(b, message='OSError: x')); t = time.time(); s.look()
    n = len(errors(s)[-1]['log']); assert 20 <= n <= 30 and time.time() - t < 3, (n, time.time() - t)
def t_messages_list():
    """The list has only texts of the software, and each number is right"""
    import hashlib
    l = json.load(open(REPO + '/add-ons/m1d_report/messages.json')); assert len(l) > 1000
    assert all(hashlib.sha256(t.encode()).hexdigest()[:8] == n and t.isascii() and '\n' not in t and '`' not in t for n, t in l.items())
def t_before_ready():
    """Klipper says some things while it starts that are no faults"""
    new = 'Start printer at Wed (1.0 1.0)\n'; stats = 'Stats 5.0: gcodein=0\n'
    b, s = printer(); button = trace(b, 'extras/gcode_button.py', 'CommandError: Printer is not ready')
    faults = lambda: [x for x in errors(s) if x['cause'] == 'fault']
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
    b, s = printer(); s.part.reader = None; s.state = State('startup'); s.look(); s.write(button); s.look()
    s.state = State('ready'); s.write(stats); s.look(); assert faults() == [], faults()
    s.write(button); s.look(); assert len(faults()) == 1, faults(); private(s)
def t_full_console():
    """Nothing reads Klipper's old console, so it gets full. That is no fault"""
    b, s = printer(); at = b.home + '/klipper/klippy/gcode.py'
    full = ('Traceback (most recent call last):\n  File "%s", line 473, in _respond_raw\n    os.write(self.fd, (msg+"\\n").encode())\n'
            'BlockingIOError: [Errno 11] Resource temporarily unavailable\n' % at)
    typed = ('Write g-code response\nTraceback (most recent call last):\n  File "%s", line 223, in _process_commands\n    handler(gcmd)\n'
             'gcode.CommandError: Must home axis first\n\nDuring handling of the above exception, another exception occurred:\n\n' % at)
    s.write('Write g-code response\n' + full + 'Stats 5.0: gcodein=0\n'); s.write(typed + full + 'Stats 6.0: gcodein=0\n'); s.look(); assert errors(s) == [], errors(s)
    # What was left out just before takes no older fault with it
    b2, s2 = printer(); s2.write(trace(b2) + (typed + full).replace(b.home, b2.home).replace('_process_commands', 'cmd_default')); s2.look(); assert [r['error'] for r in errors(s2)] == ['KeyError'], errors(s2)
    # A real fault beside it still counts, and the same kind in another place too
    s.write(trace(b) + full); s.write(full.replace('_respond_raw', '_other')); s.look(); assert [r['error'] for r in errors(s)] == ['KeyError', 'BlockingIOError'], errors(s)
def t_only_one_report():
    """A stop of the printer is one report. What Klipper writes after it, or about a board that isn't fitted, is none"""
    b, s = printer(); k = b.home + '/klipper/klippy/'
    def python(last, *steps): return 'Traceback (most recent call last):\n' + ''.join('  File "%s%s", line 9, in %s\n    x\n' % (k, f, n) for f, n in steps) + last + '\n'
    board = python("serialhdl.error: mcu 'hot_mcu': Serial connection closed", ('serialhdl.py', '_get_identify_data'), ('serialhdl.py', '_error'))
    after = (python('TypeError: initializer for ctype', ('klippy.py', 'invoke_shutdown'), ('mcu.py', '_analyze_shutdown'), ('serialhdl.py', 'dump_debug'))
             + python("gcode.CommandError: MCU 'x' shutdown: ADC out of range", ('extras/delayed_gcode.py', '_gcode_timer_event'), ('gcode.py', '_process_commands'), ('gcode.py', 'cmd_default')) * 3)
    s.write('Start printer at Wed (1.0 1.0)\n' + board * 2 + 'Stats 5.0: gcodein=0\n'); s.look(); s.write(after); s.stop_with("MCU 'x' shutdown: ADC out of range"); s.look()
    assert [(r['cause'], r['count']) for r in errors(s)] == [('temperature_reading', 1)], errors(s)
    s.state = State('ready'); s.look(); s.write('Start printer at Wed (1.0 1.0)\n' + board * 2); s.state = State('error', "mcu 'x': Unable to connect"); s.look(); s.look()
    assert [r['cause'] for r in errors(s)] == ['temperature_reading', 'board_lost'], errors(s)
    # The same kinds in another place still count
    s.state = State('ready'); s.write('Stats 5.0: gcodein=0\n' + python('TypeError: x', ('mcu.py', '_analyze_shutdown')) + python('gcode.CommandError: x', ('gcode.py', 'run_script'))); s.look(); assert len(errors(s)) == 4, errors(s)
def t_number():
    """The random number: only after a yes to this question, the same until No Thanks, and made from nothing of the printer"""
    at = lambda s: s.folder + 'number.json'; number = lambda s: json.load(open(at(s)))['number']; choose = lambda s, on: asyncio.run(s.ways['choose'](Ask(on)))
    for which in ('off', None):
        b, s = printer(which); assert not os.path.exists(at(s)), which
    b, s = printer(); n = number(s); assert re.fullmatch('[0-9a-f]{16}', n); b2, s2 = printer(); assert number(s2) != n
    b.ok('install'); b.ok('reports', 'on'); choose(s, True); s.part = s.space['load_component'](s); s.look(); assert number(s) == n, 'it stays'
    b.ok('reports'); assert n in b.out, b.out; assert asyncio.run(s.ways['status'](None))['number'] == n and n not in json.dumps(s.waits())
    choose(s, False); assert not os.path.exists(at(s)); choose(s, True); m = number(s); assert m != n
    b.ok('reports', 'off'); assert not os.path.exists(at(s)); b.ok('reports', 'on'); s.look(); assert number(s) not in (n, m)
    # An old yes sends nothing and has no number
    c = json.load(open(s.folder + 'choice.json')); assert c['text'] == 3; json.dump(dict(c, text=2), open(s.folder + 'choice.json', 'w')); s.look(); assert s.waits() == [] and not os.path.exists(at(s)) and not asyncio.run(s.ways['status'](None))['asked']
    choose(s, True); json.dump({'number': 'my name'}, open(at(s), 'w')); s.look(); assert re.fullmatch('[0-9a-f]{16}', number(s))
    b.ok('undo'); assert not os.path.exists(s.folder)
def t_messages():
    b, s = printer()
    for l, cause in (('!! Failed to grab nozzle T3 after retries', 'pick_up'), ("!! T5 couldn't be put back in its dock. Check", 'put_back'),
                     ("// Feeder 2's filament is stuck. Check for", 'clog'), ('// AuxFeed Load Failed - /home/x', 'load')):
        n = len(s.waits()); s.line(l); s.look(); r = s.waits(); assert len(r) == n + 1 and r[-1]['cause'] == cause, (l, r[-1:])
    n = s.waits()
    # Not faults: filament that ran out, answers to a command, and what somebody typed wrong
    for l in ('// Homing', 'ok T:20', '!! Must home axis first: 1 2 3', '!! Unknown command:"SECRET"', 'echo: secret', '', None, '!! Channel 1 Filament Broken',
              '!! secret-model.gcode hunter2 at 10.0.0.4', "!! Error evaluating 'gcode_macro X:gcode': secret"): s.line(l)
    s.look(); assert s.waits() == n; private(s)
def t_stop():
    b, s = printer(); s.line('!! Lost communication with MCU \'secret\''); s.stop_with("Lost communication with MCU 'secret'"); s.look(); s.look()
    r = errors(s); assert len(r) == 1 and r[0]['count'] == 1 and r[0]['cause'] == 'board_lost', r
    s.state = State('ready'); s.look(); s.stop_with('Shutdown due to webhooks request'); s.look()
    assert len(errors(s)) == 1, 'a stop by the owner is no fault'
    s.state = State('ready'); s.look(); s.state = State('error', "Section 'secret' is not a valid config section"); s.look(); s.look()
    assert errors(s)[-1]['cause'] == 'configuration'
    s.state = State('ready'); s.look(); s.stop_with('Something secret'); s.look(); assert errors(s)[-1]['cause'] == 'unknown'; private(s)
def t_only_the_fields():
    b, s = printer(); fits = s.space['fits']; keep = s.waits(); good = dict({k: keep[0][k] for k in ('day', 'version', 'firmware')}, type='error', count=1, cause='fault', step=None, error='KeyError', where=['a.py:b:1'], log=['0123abcd T3 1.5 ?'])
    assert fits(good) and not fits(dict(good, more=1)) and not fits({}) and not fits([]) and not fits(None)
    for k in good:
        for bad in ('10.0.0.4', 'a b', {'a': 1}, ['x'], -1, '0.1.0\n'):
            assert not fits(dict(good, **{k: bad})), (k, bad)
    for l in ('0123abcd secret', 'secret', '0123abcd 10.0.0.4', '0123abcd 1\n', '0123abcd' + ' 1' * 9): assert not fits(dict(good, log=[l])), l
    s.part._add('error', cause='my secret', step=None, error=None, where=[], count=1, log=[])
    assert s.waits() == keep
    # What somebody else wrote in the file, and what is too old, goes out
    json.dump([good, dict(good, day='2020-01-01'), {'type': 'x', 'secret': 1}, 5], open(s.folder + 'queue.json', 'w')); s.look(); assert s.waits() == [good]
def t_change_the_choice():
    b, s = printer(); s.line('!! Failed to grab nozzle T3 after retries'); s.look(); assert len(s.waits()) == 3
    b.ok('reports'); assert '3 reports wait' in b.out and 'pick_up' in b.out and 'Reports are on' in b.out, b.out
    b.ok('install'); assert 'Reports are on' in b.out, b.out
    b.ok('reports', 'off'); s.look(); assert os.listdir(s.folder) == ['choice.json']
    b.ok('install'); assert 'Reports are off' in b.out, b.out
    status = lambda: asyncio.run(s.ways['status'](None))
    asyncio.run(s.ways['choose'](Ask(True))); st = status(); assert st['on'] and st['asked'] and st['sending'] and [r['type'] for r in st['waiting']] == ['install'], st
    assert [r['type'] for r in st['example']] == ['error', 'install', 'active'] and st['about'].startswith('https://')
    s.look(); asyncio.run(s.ways['choose'](Ask(False))); st = status(); assert not st['on'] and st['asked'] and st['waiting'] == [], st
    b.ok('reports', 'on')
    # A new question makes the old answer invalid
    c = json.load(open(s.folder + 'choice.json')); json.dump(dict(c, text=1), open(s.folder + 'choice.json', 'w')); assert not status()['asked']
    s.line('!! Failed to grab nozzle T3 after retries'); s.look(); assert s.waits() == []
    b.ok('install'); assert 'Reports are off' in b.out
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
        if out.endswith(b'yes or no: ') and answers:
            time.sleep(.3)      # like a person. Python misses a Ctrl+C that comes just before it reads
            os.write(fd, answers.pop(0))
    code = os.waitpid(pid, 0)[1]; os.close(fd); return code, out.decode()
def t_question():
    def fresh():
        b = Box(); os.makedirs(b.home + '/moonraker/moonraker/components')
        with open(b.c + 'moonraker.conf', 'w') as f: f.write('[server]\n\n[authorization]\n')
        address(b, 'https://reports.example.com/v1'); return b
    path = '/m1d-unleashed-state/reports/choice.json'
    for answers, want in (([b'\n', b'what\n', b'yes\n'], True), ([b'N\n'], False), ([b'y\n'], True)):
        b = fresh(); code, out = terminal(b, answers); c = json.load(open(b.home + path))
        assert code == 0 and c['on'] == want and 'one message to reports.example.com' in out and out.count('yes or no') == len(answers), out
    code, out = terminal(b, []); assert code == 0 and 'yes or no' not in out and 'Reports are on' in out, 'asked again: ' + out
    b = fresh(); before = b.all(); code, out = terminal(b, [b'\x03']); assert code and 'nothing was changed' in out and b.all() == before, out
    b = fresh(); b.ok('install'); assert 'yes or no' not in b.out and not os.path.exists(b.home + path) and 'Reports are off' in b.out, b.out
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
    b, s = printer(); at = 'http://127.0.0.1:%d/v1' % web.server_port; s.space['ENDPOINT'] = at; p = s.folder + 'sent.json'; now = time.time
    first = json.load(open(p))['next']; assert not got and first <= now() + 60, 'an install goes soon'
    os.remove(p); s.look(); first = json.load(open(p))['next']; assert not got and now() - 60 < first < now() + 86400, 'else the first time is random'
    s.look(); assert json.load(open(p))['next'] == first, 'the time must stay'
    due = lambda: json.dump({'next': now() - 1, 'reports': []}, open(p, 'w'))
    due(); s.job = {'state': 'printing'}; s.look(); assert not got, 'in a print'
    s.job = {'state': 'standby'}; Web.code = 307; s.look(); assert len(got) == 1 and s.waits(), 'followed to another place'
    n = json.load(open(p))['next']; assert now() + 86000 < n < now() + 90100, n
    Web.code = 200; s.look(); assert len(got) == 1, 'twice on one day'
    due(); want = s.waits(); s.look(); assert len(got) == 2 and s.waits() == [] and got[-1][1] == {'number': json.load(open(s.folder + 'number.json'))['number'], 'reports': want}, got
    due(); s.look(); assert len(got) == 2, 'nothing new'
    json.dump({'next': 9e12}, open(p, 'w')); s.line('!! Failed to grab nozzle T3 after retries'); s.look(); assert json.load(open(p))['next'] < now() + 86401, 'the clock was wrong'
    due(); want = s.waits(); s.look(); assert len(got) == 3
    assert asyncio.run(s.ways['status'](None))['last'] == want
    # No, and yes again: not twice on one day. Version 3 kept no day
    b.ok('reports', 'off'); s.look(); s.line('!! Failed to grab nozzle T3 after retries'); s.look(); assert len(got) == 3 and set(json.load(open(p))) == {'day'}
    b.ok('reports', 'on'); s.look(); s.line('!! Failed to grab nozzle T3 after retries'); s.look(); j = json.load(open(p)); json.dump(dict(j, next=now() - 1), open(p, 'w')); s.look(); assert len(got) == 3 and s.waits()
    assert s.part._sent_day({'next': now() + 86400, 'reports': want}) == s.space['today']()
    # No network: again in an hour or two, also on the same day
    s.space['ENDPOINT'] = 'http://127.0.0.1:9/v1'; due(); s.look(); j = json.load(open(p)); assert now() + 3500 < j['next'] < now() + 7201 and j['day'] is None and s.waits(), j
    s.space['ENDPOINT'] = at; json.dump(dict(j, next=now() - 1), open(p, 'w')); s.look(); assert len(got) == 4 and s.waits() == []; b.ok('reports', 'off'); s.look()
    for bad in ('http://example.com/', 'ftp://x', 'file:///etc/passwd'):
        s.space['ENDPOINT'] = bad; assert not s.space['send']([])
    web.shutdown()
def t_same_question():
    real = {'__name__': 'x'}; exec(open(PART).read(), real)
    os.environ.pop('M1D_REPORTS', None); real = {'__name__': 'x'}; exec(open(PART).read(), real); mine = json.load(open(REPO + '/manifest.json'))['reports']
    assert (real['TEXT'], real['ENDPOINT']) == (mine['text'], mine['address'])
    # The page has to name what the reports hold
    page = REPO + '/enhancements/error-and-usage-reports.md'
    if not os.path.exists(page):
        return
    t = open(page).read()
    assert 'A random number' in t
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
