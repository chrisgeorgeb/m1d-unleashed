#!/usr/bin/env python3
"""Tests of the update from the touchscreen (m1d_update.py), on a pretend printer with a
stand-in for GitHub and Moonraker. The package's own installers do the work.
    python3 tests/test_update.py            all tests
    python3 tests/test_update.py t_good     only the tests with these names"""
import asyncio, hashlib, http.server, io, json, os, re, shutil, subprocess, sys, tarfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
NOW = json.load(open(os.path.join(REPO, 'manifest.json')))['version']
ONLY, sys.argv = sys.argv[1:], sys.argv[:1]
def part(name):
    with open(HERE + '/' + name) as f:
        text = f.read()
    space = {'__file__': HERE + '/' + name, '__name__': name}
    exec(compile(text[:text.index('\nSERVER = ')], name, 'exec'), space)
    return space
one, two = part('test_installer.py'), part('test_touchscreen.py')
Moon, m1d = one['Moon'], one['m1d']
UPDATER = 'add-ons/m1d_update/m1d_update.py'

class Web(Moon):
    """Moonraker, with the parts of the updater that the worker needs"""
    alive, heat, pending, busy = True, 0, False, 'Ready'
    def do_GET(self):
        if '/server/m1d_update' in self.path:
            self.send_response(200 if Web.alive else 404); self.end_headers()
            self.wfile.write(b'{"result":{"installed":"x"}}')
        elif 'objects/query' in self.path and ('heaters' in self.path or 'idle_timeout' in self.path):
            self.send_response(200); self.end_headers()
            self.wfile.write(json.dumps(dict(result=dict(status=dict(
                print_stats=dict(state=Moon.job), idle_timeout=dict(state=Web.busy),
                heaters=dict(available_heaters=['heater_bed', 'heater_generic Nozzle_1']),
                configfile=dict(save_config_pending=Web.pending))))).encode())
        elif 'objects/query' in self.path and 'heater_bed' in self.path:
            assert 'heater_generic%20Nozzle_1' in self.path
            self.send_response(200); self.end_headers()
            self.wfile.write(json.dumps(dict(result=dict(status={
                'heater_bed': dict(target=0.), 'heater_generic Nozzle_1': dict(target=Web.heat)}))).encode())
        else:
            Moon.do_GET(self)

class Hub(http.server.BaseHTTPRequestHandler):
    release, files, cut = {}, {}, 0
    def do_GET(self):
        name = self.path.split('/')[-1]
        data = json.dumps(Hub.release).encode() if name == 'latest' else Hub.files.get(name)
        if data is None or name == 'latest' and not Hub.release:
            self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header('Content-Length', str(len(data))); self.end_headers()
        self.wfile.write(data[:Hub.cut] if Hub.cut and name.endswith('.gz') else data)
    def log_message(self, *a):
        pass

SYSTEMCTL = """#!/bin/sh
echo "$@" >> '%(d)s/calls'
[ "$*" = "restart sovol_ui" ] || exit 0
grep -q BROKEN '%(root)s/opt/m1d-screen/screen/Main.qml' && exit 0
( sleep .4; '%(py)s' -c "
import json
r = json.load(open('%(work)srun.json'))
if r['state'] == 'working' and r['step'] == 'screen' and not r['back']:
    json.dump(r['id'], open('%(work)sshown', 'w'))" ) > /dev/null 2>&1 &
"""

def pack(folder, name, change=None):
    """The archive as GitHub's release makes it"""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode='w:gz', compresslevel=1) as t:
        t.add(folder, name)
        if change:
            change(t)
    return out.getvalue()

class Printer:
    def __init__(self):
        self.a, self.b = one['Box'](), two['Box']()
        a = self.a
        self.home, self.pkg, self.root = a.home, a.pkg, self.b.root
        self.state = a.home + '/m1d-unleashed-state/'
        self.work = self.state + 'update/'
        os.makedirs(a.home + '/moonraker/moonraker/components')
        with open(a.c + 'moonraker.conf', 'w') as f:
            f.write('[server]\nhost: 0.0.0.0\n\n[authorization]\n')
        shutil.copy(self.b.installer, self.pkg + '/touchscreen/install.py')     # knows the pretend program
        text = open(REPO + '/' + UPDATER).read()
        text = re.sub(r"(?m)^API = .*", "API = 'http://127.0.0.1:%d/latest'" % HUB, text)
        text = re.sub(r"(?m)^FILES = .*", "FILES = 'http://127.0.0.1:%d/'" % HUB, text)
        self.updater = text.replace("return u.scheme == 'https' and", "return True or").replace(
            'time.time() + 60', 'time.time() + 2')
        self.put(UPDATER, self.updater); self.sums()
        self.env = dict(os.environ, M1D_HOME=self.home, M1D_ROOT=self.root, M1D_START_WAIT='1',
                        M1D_MOONRAKER='http://127.0.0.1:%d' % PORT, M1D_VERSION_FILE=a.d + '/version',
                        M1D_PROGRAM_SHA=self.b.env['M1D_PROGRAM_SHA'], M1D_SCREEN_WAIT='2',
                        M1D_SYSTEMCTL=a.d + '/bin/systemctl', PATH=a.d + '/bin:' + os.environ['PATH'])
        os.makedirs(a.d + '/bin')
        with open(a.d + '/bin/systemctl', 'w') as f:
            f.write(SYSTEMCTL % dict(d=a.d, root=self.root, work=self.work, py=sys.executable))
        os.chmod(a.d + '/bin/systemctl', 0o755)
        Web.alive, Web.heat, Web.pending, Web.busy, Hub.cut = True, 0, False, 'Ready', 0
        self.run('m1d.py', 'install', '--restart')      # the touchscreen pages too
        assert os.path.isfile(self.state + 'package/m1d.py')
        a.edit(a.c + 'm1d-unleashed/backup_match.cfg', '\nauto: 1', '\nauto: 0')       # the owner's choice
        self.before = self.look()
        self.version('0.2.0')
    def run(self, *args):
        r = subprocess.run([sys.executable, '-B', self.pkg + '/' + args[0]] + list(args[1:]), env=self.env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        assert r.returncode == 0, r.stdout.decode()
    def put(self, path, text):
        with open(self.pkg + '/' + path, 'w') as f:
            f.write(text)
    def sums(self, **more):
        p = self.pkg + '/manifest.json'; m = json.load(open(p)); m.update(more)
        for n, a in m['add_ons'].items():
            for f in a['files']:
                a['sha256'][f] = m1d.sha(open('%s/add-ons/%s/%s' % (self.pkg, n, f), 'rb').read())
        json.dump(m, open(p, 'w'))
        t = self.pkg + '/touchscreen/'; f = json.load(open(t + 'files.json'))
        for n in f:
            f[n] = hashlib.sha256(open(t + 'screen/' + n, 'rb').read()).hexdigest()
        json.dump(f, open(t + 'files.json', 'w'))
    def version(self, v):
        """The package becomes the next version: one part changed, one gone, new pages"""
        p = self.pkg + '/add-ons/quick_home/quick_home.py'
        open(p, 'a').write('\n# new in %s\n' % v)
        self.put(UPDATER, self.updater + '\n# new in %s\n' % v)
        open(self.pkg + '/touchscreen/screen/Main.qml', 'a').write('\n// new in %s\n' % v)
        m = json.load(open(self.pkg + '/manifest.json'))
        m['order'] = [n for n in m['order'] if n != 'quick_light']; m['add_ons'].pop('quick_light', None)
        self.sums(version=v, order=m['order'], add_ons=m['add_ons'])
        self.publish(v)
    def publish(self, v, change=None, **more):
        name = 'm1d-unleashed-%s' % v; data = pack(self.pkg, name, change); f = name + '.tar.gz'
        Hub.files = {f: data, 'SHA256SUMS': ('%s  %s\n' % (hashlib.sha256(data).hexdigest(), f)).encode()}
        Hub.release = dict(dict(tag_name='v' + v, draft=False, prerelease=False, published_at='2026-12-01T00:00:00Z',
                           body='## New\n- **Faster** [homing](http://x)\n- Two\n\nWords',
                           assets=[dict(name=f, size=len(data), digest='sha256:' + hashlib.sha256(data).hexdigest()),
                                   dict(name='SHA256SUMS', size=9)]), **more)
    def look(self):
        out = {}
        for top in (self.home, self.root):
            for d, _, names in os.walk(top):
                if '/m1d-unleashed-state' not in d and '/run' not in d:
                    for n in names:
                        out[os.path.relpath(os.path.join(d, n), top)] = open(os.path.join(d, n), 'rb').read()
        return out
    def code(self):
        """The part of the updater that Moonraker loads, here without Moonraker"""
        space = {'__name__': 'x', '__file__': self.home + '/moonraker/moonraker/components/m1d_update.py'}
        was = dict(os.environ); os.environ.update(self.env)
        exec(compile(self.updater, 'm1d_update.py', 'exec'), space)
        os.environ.clear(); os.environ.update(was)
        return space
    def update(self, kill=None, **more):
        """What a touch on Update starts. Answers how it ended"""
        new = self.code()['newest']()
        run = dict(dict(id='7', state='working', step='download', share=0, text='', to=new['version'],
                        new=new, again=False, back=False), **more)
        run['from'] = NOW
        os.makedirs(self.work, exist_ok=True)
        json.dump(run, open(self.work + 'run.json', 'w')); open(self.work + 'worker.py', 'w').write(self.updater)
        p = subprocess.Popen([sys.executable, '-I', '-B', self.work + 'worker.py', '7'], env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        self.steps = []
        while p.poll() is None:
            r = json.load(open(self.work + 'run.json'))
            if r['step'] not in self.steps:
                self.steps.append(r['step'])
            if r['step'] == kill:
                os.killpg(p.pid, 9)
            time.sleep(.004)
        out = p.stdout.read().decode(); p.stdout.close()
        self.log = open(self.work + 'log.txt').read() if os.path.exists(self.work + 'log.txt') else ''
        assert 'Traceback' not in out + self.log, out + self.log
        r = json.load(open(self.work + 'run.json'))
        if not kill:
            assert not [n for n in os.listdir(self.work) if n not in ('run.json', 'worker.py', 'log.txt', 'shown', 'auto.json',
                                                                     'next', 'plan.json', 'back.json', 'found.json')]
        return r['state'], r['text']
    def stays(self, words, **more):
        got = self.update(**more)
        assert got[0] == 'failed' and words in got[1], (got, self.log)
        now = self.look()
        assert now == self.before, [k for k in set(now) | set(self.before) if now.get(k) != self.before.get(k)]
        assert json.load(open(self.state + 'state.json'))['version'] == NOW
        assert json.load(open(self.state + 'package/manifest.json'))['version'] == NOW
    def is_new(self, v='0.2.0'):
        now = self.look()
        assert ('new in ' + v).encode() in now['klipper/klippy/extras/quick_home.py']
        assert ('new in ' + v).encode() in now['opt/m1d-screen/screen/Main.qml']
        assert not [n for n in now if 'quick_light' in n]
        assert b'\nauto: 0' in now['printer_data/config/m1d-unleashed/backup_match.cfg'], "the owner's choice is gone"
        assert json.load(open(self.state + 'package/manifest.json'))['version'] == v

def t_install_puts_on_both():
    p = Printer(); before = p.look()
    assert os.path.isfile(p.root + '/opt/m1d-screen/start.sh')
    assert 'restart sovol_ui' in open(p.a.d + '/calls').read()
    # A screen program that the pages don't know: nothing changes, not even the upgrades
    def install(*more):
        r = subprocess.run([sys.executable, '-B', p.pkg + '/m1d.py', 'install', '--restart'] + list(more),
                           env=dict(p.env, M1D_PROGRAM_SHA='0' * 64), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return r.returncode, r.stdout.decode()
    code, said = install(); assert code and "touchscreen pages don't fit" in said, said
    assert p.look() == before
    code, said = install('--no-screen'); assert code == 0 and 'Touchscreen pages' not in said, said

def t_good():
    p = Printer(); assert p.update() == ('done', ''), p.log
    p.is_new(); calls = open(p.a.d + '/calls').read()
    assert 'restart moonraker' in calls, 'its own new version is not loaded'
    assert p.steps[-1] == 'screen' and 'install' in p.steps, p.steps
    # and once more, from the version that the update itself left
    p.version('0.10.0'); assert p.update() == ('done', ''), p.log; p.is_new('0.10.0')
def t_damaged_or_wrong_file():
    p = Printer(); name = 'm1d-unleashed-0.2.0.tar.gz'; good = Hub.files[name]
    Hub.files[name] = good[:-9] + b'x' + good[-8:]; p.stays('damaged')
    Hub.files[name] = good; Hub.cut = 5000; p.stays('damaged'); Hub.cut = 0
    Hub.files[name] = good + b'more'; p.stays('larger')
    Hub.files[name] = good; sums = Hub.files.pop('SHA256SUMS'); p.stays('is not complete'); Hub.files['SHA256SUMS'] = b'0' * 64 + b'  other\n'
    p.stays('checksum'); Hub.files['SHA256SUMS'] = sums
    Hub.release['assets'][0]['digest'] = 'sha256:' + '0' * 64; p.stays('damaged')
def t_bad_content():
    p = Printer()
    def add(name, **more):
        def change(t):
            i = tarfile.TarInfo(name)
            for k, v in more.items():
                setattr(i, k, v)
            t.addfile(i)
        return change
    top = 'm1d-unleashed-0.2.0/'
    for change in (add(top + '../../x'), add('/etc/x'), add('other/x'), add(top + 'l', type=tarfile.SYMTYPE, linkname='/etc/passwd'),
                   add(top + 'h', type=tarfile.LNKTYPE, linkname=top + 'm1d.py'), add(top + 'd', type=tarfile.CHRTYPE), add(top + 'a//b')):
        p.publish('0.2.0', change); p.stays('not allowed')
    p.publish('0.3.0'); p.stays('not complete')         # says 0.3.0, holds 0.2.0
def t_not_now():
    p = Printer()
    Moon.job = 'printing'; p.stays('operate'); Moon.job = 'standby'
    Web.busy = 'Printing'; p.stays('operate'); Web.busy = 'Ready'
    # A light that is switched on, or a home that begins, just then
    Web.busy = 'Printing'; threading.Timer(3., setattr, (Web, 'busy', 'Ready')).start()
    assert p.update()[0] == 'done', p.log; p.is_new(); p = Printer()
    Web.heat = 200.; p.stays('heaters'); Web.heat = 0
    Web.pending = True; p.stays('calibration'); Web.pending = False
def t_other_firmware():
    p = Printer(); k = sorted(json.load(open(p.pkg + '/sovol-versions/firmware-186.json'))['python'])[0]
    open(p.a.k + k, 'a').write('\n# changed by Sovol\n'); p.before = p.look(); p.stays('does not fit the firmware')
def t_klipper_does_not_start():
    p = Printer(); Moon.starts = ['error', 'ready']; p.stays('did not start with version 0.2.0. The old version is back')
def t_screen_does_not_start():
    p = Printer(); open(p.pkg + '/touchscreen/screen/Main.qml', 'a').write('BROKEN'); p.sums(); p.publish('0.2.0')
    p.stays('The screen did not start with version 0.2.0. The old version is back')
def t_moonraker_part_does_not_start():
    p = Printer(); Web.alive = False; p.stays('The old version is back')
def t_installer_breaks():
    p = Printer(); t = open(p.pkg + '/m1d.py').read()
    p.put('m1d.py', t.replace('    clear_compiled(removes)\n', '    os._exit(3)\n', 1)); p.publish('0.2.0')
    p.stays('failed. The old version is back')
def t_power_cut():
    p = Printer()
    for step in ('download', 'check', 'save'):
        p.update(kill=step); assert p.look() == p.before, step
    for step in ('install', 'klipper', 'screen'):
        p.update(kill=step); assert p.update(again=True) == ('done', ''), (step, p.log); p.is_new()
    # The kept old version is still the old one, when the second try fails
    p = Printer(); p.update(kill='klipper'); Web.alive = False
    p.stays('The old version is back', again=True)
def t_no_copy_of_the_old_version():
    p = Printer(); shutil.rmtree(p.state + 'package'); got = p.update()
    assert 'not installed with' in got[1] and p.look() == p.before, got
def t_upgrades_put_there_by_hand():
    p = Printer(); os.remove(p.state + 'state.json'); before = p.look(); got = p.update()
    assert got[0] == 'failed' and 'not installed with' in got[1] and p.look() == before, got
    assert not os.path.exists(p.work + 'download') and not os.path.exists(p.work + 'old')
def t_what_is_newest():
    p = Printer(); c = p.code(); n = c['newest']()
    assert n['version'] == '0.2.0' and n['changes'] == ['Faster'], n     # only the bold words
    plain = c['plain']
    assert plain('Text\n### New\n- **Device page.** More [here](a.md)\n- Only on GitHub\n### Fixed\n- **Two**: x') == ['Device page', 'Two']
    for more in (dict(tag_name='latest'), dict(prerelease=True), dict(draft=True), dict(assets=[]), dict(tag_name='v0.2.0-beta')):
        p.publish('0.2.0', **more)
        try:
            c['newest'](); raise AssertionError(more)
        except c['Problem']:
            pass
    real = {'__name__': 'x'}; exec(open(REPO + '/' + UPDATER).read(), real)
    ok = real['allowed']
    assert ok('https://release-assets.githubusercontent.com/a?b=c') and ok(real['API']) and ok(real['FILES'])
    for bad in ('http://github.com/x', 'https://github.com.evil.example/x', 'https://evil.example/github.com', 'file:///etc/passwd',
                'https://github.com@evil.example/', 'https://raw.githubusercontent.com/x', 'https://github.com:8443/x'):
        assert not ok(bad), bad
    assert real['number']('0.10.0') > real['number']('0.9.9') and real['number']('0.1.0\n') is None
def t_automatic_update_that_fails():
    p = Printer(); auto = p.work + 'auto.json'
    Web.heat = 200.; p.stays('heaters', auto=True); Web.heat = 0
    r = json.load(open(p.work + 'run.json')); assert r['quiet'] is True and not os.path.exists(auto), r
    # Klipper stands still with a fault: a touch may update, nothing else may
    Moon.klippy = 'error'; p.stays('not ready', auto=True); Moon.klippy = 'ready'
    # From the installation on, a failure is shown, and this version is not tried again
    Web.alive = False; p.stays('The old version is back', auto=True); Web.alive = True
    r = json.load(open(p.work + 'run.json')); assert r['quiet'] is False, r
    c = p.code(); a = dict(json.load(open(auto)), on=True); new = c['newest']()
    assert c['allowed_from'](a, new) is None and c['allowed_from'](dict(a, version='0.1.9'), new)
def t_automatic_update_waits():
    """The part in Moonraker, with a stand-in for Moonraker and a clock that the test moves"""
    p = Printer(); c = p.code(); started = []; clock = [1.8e9]
    class Clock:
        strptime = staticmethod(time.strptime); monotonic = staticmethod(lambda: clock[0] - 1e9)
        time = staticmethod(lambda: clock[0])
    c['time'] = Clock
    printer = {'print_stats': {'state': 'standby'}, 'idle_timeout': {'state': 'Idle'}, 'heaters': {'available_heaters': ['heater_bed']},
               'configfile': {'save_config_pending': False}, 'heater_bed': {'target': 0.}}
    class Fake:
        state = 'ready'
        def __getattr__(self, name):
            return lambda *a, **k: self
        async def query_objects(self, names, default):
            return {n: printer[n] for n in names}
        async def run_in_thread(self, f, *a):
            return f(*a)
        def getboolean(self, name, default):
            return default
        def error(self, text):
            return RuntimeError(text)
    class Ask:
        def __init__(self, **more): self.more = more
        def get_boolean(self, name): return self.more[name]
        def get_str(self, name): return self.more[name]
    moon = Fake(); part = c['M1dUpdate'](moon); do = asyncio.run
    part._begin = lambda new, again, auto: started.append((new['version'], auto))
    status = lambda: do(part._status(None))
    def go(minutes):
        for i in range(int(minutes * 3)):
            clock[0] += 20; do(part._automatic(0.))
    do(part._look()); assert part.found['new']['published'] == 1796083200, part.found
    # At first: on, but only with the pages that have the switch and the notice, and not with daily: False
    page = p.root + '/opt/m1d-screen/screen/ModUpdates.qml'; was = open(page).read() if os.path.exists(page) else ''
    open(page, 'w').write('older'); go(60); assert not started and status()['auto'] is False, 'the owner would not see it'
    open(page, 'w').write('ui.post("/server/m1d_update/auto")'); part.daily = False; go(60); assert status()['auto'] is False and not started
    part.daily = True; go(.4); assert status()['auto'] is True and not os.path.exists(p.work + 'auto.json')
    do(part._auto(Ask(on=False))); go(60); assert not started and status()['auto'] is False, 'switched off'
    do(part._later(Ask())); assert status()['auto'] is False
    os.remove(p.work + 'auto.json'); part.quiet = None; go(.4); assert status()['auto'] is True
    go(29); assert not started and not status()['soon']
    # The page says nothing of a light that was switched on, and a touch on Update waits for it
    idle = printer['idle_timeout']; idle.update(state='Printing', printing_time=1.); assert status()['why'] == ''
    idle['printing_time'] = 5.; assert status()['why'] == c['BUSY']; idle['printing_time'] = 1.
    naps = []; real = c['asyncio'].sleep
    async def nap(s): naps.append(s); (len(naps) == 3 and idle.update(state='Ready'))
    c['asyncio'].sleep = nap; assert do(part._why_not_start()) == '' and len(naps) == 3
    idle['state'] = 'Printing'; assert do(part._why_not_start()) == c['BUSY'] and len(naps) == 11
    printer['print_stats']['state'] = 'printing'; assert status()['why'] == c['BUSY']; printer['print_stats']['state'] = 'standby'
    idle['state'] = 'Idle'; c['asyncio'].sleep = real
    # Each of these begins the 30 minutes again
    for name, key, bad in (('print_stats', 'state', 'printing'), ('print_stats', 'state', 'paused'), ('idle_timeout', 'state', 'Printing'),
                           ('heater_bed', 'target', 60.), ('configfile', 'save_config_pending', True)):
        good = printer[name][key]; printer[name][key] = bad; go(200); assert not started, bad
        printer[name][key] = good; go(29); assert not started and not status()['soon'], bad
    for state in ('error', 'shutdown', 'startup', 'disconnected'):
        moon.state = state; go(200); moon.state = 'ready'; go(29); assert not started, state
    # After a print its result stays for 12 hours
    printer['print_stats']['state'] = 'complete'; go(60 * 11); assert not started; printer['print_stats']['state'] = 'standby'
    part.quiet = None; go(30.4); assert 0 < status()['soon'] <= 60 and not started, status()
    printer['idle_timeout']['state'] = 'Printing'; go(2); assert not started and not status()['soon'], 'a job during the notice'
    printer['idle_timeout']['state'] = 'Idle'; go(30.4); assert status()['soon']
    do(part._later(Ask())); go(60 * 23); assert not started and status()['autoFrom'], 'not now'
    # Withdrawn in the meantime
    was = Hub.release; Hub.release = {}; go(120); assert not started and not status()['fresh']; Hub.release = was; do(part._look())
    go(33); assert started == [('0.2.0', True)], started
    # Each version three times at most, a day apart
    go(60 * 23); assert len(started) == 1; go(60 * 24 * 6); assert len(started) == 3, started
    # Not before the version is public for 2 days, and never without a date
    do(part._auto(Ask(on=True))); del started[:]
    for when, hours, n in (('2027-01-20T00:00:00Z', 47, 0), ('2027-01-20T00:00:00Z', 50, 1), (None, 99, 0)):
        os.remove(p.work + 'auto.json'); do(part._auto(Ask(on=True))); p.publish('0.2.0', published_at=when)
        clock[0] = 1800403200.; do(part._look()); part.quiet = None; go(60 * hours); assert (len(started) > 0) == bool(n), (when, hours, started); del started[:]
    # A touch still works without the wait, and an update by hand is not an automatic one
    do(part._install(Ask(version='0.2.0'))); assert started == [('0.2.0', False)]
    do(part._auto(Ask(on=False))); go(60 * 60); assert len(started) == 1
    shutil.rmtree(p.state + 'package')
    try:
        do(part._auto(Ask(on=True))); raise AssertionError('by hand')
    except RuntimeError:
        pass

class Fake:
    """Stands in for Moonraker"""
    state = 'ready'
    printer = {'print_stats': {'state': 'standby'}, 'idle_timeout': {'state': 'Idle'}, 'heaters': {'available_heaters': []},
               'configfile': {'save_config_pending': False}}
    def __getattr__(self, name): return lambda *a, **k: self
    async def query_objects(self, names, default): return {n: self.printer[n] for n in names}
    async def run_in_thread(self, f, *a): return f(*a)
    def getboolean(self, name, default): return default
    def error(self, text): return RuntimeError(text)
class To:
    def __init__(self, to): self.to = to
    def get_str(self, name): return self.to
class Sovol(Printer):
    """And the next firmware by Sovol"""
    def __init__(self):
        Printer.__init__(self); self.list = self.root + '/var/lib/dpkg/info/mp5905-client.list'
        os.makedirs(os.path.dirname(self.list)); open(self.list, 'w').close(); os.utime(self.list, (1.79e9, 1.79e9))
        with open(self.a.d + '/version', 'w') as f: f.write('[x]\nfirmware_version = 186\n')
        self.run('m1d.py', 'install', '--restart'); self.version('0.3.0')
        self.stock = self.root + '/opt/sovol_ui'
        os.makedirs(self.work, exist_ok=True); self.moon = Fake(); self.part = self.code()['M1dUpdate'](self.moon); self.part.component_init()
    def knows(self, *numbers):
        """The published version was tested with these"""
        at = self.pkg + '/sovol-versions/firmware-'
        had = [n for n in os.listdir(self.pkg + '/sovol-versions')]; one_ = open(self.pkg + '/sovol-versions/' + had[0]).read()
        for n in had: os.remove(self.pkg + '/sovol-versions/' + n)
        for n in numbers: open(at + n + '.json', 'w').write(one_)
        self.publish('0.3.0'); Hub.files['firmware.json'] = json.dumps({'sovol': [int(n) for n in numbers]}).encode()
        Hub.release['assets'].append(dict(name='firmware.json', size=9))
        asyncio.run(self.part._look()); return asyncio.run(self.part._status(None))
    def ready(self, to='187_10_1001', bad=''):
        """The page asks, and the worker makes ready"""
        got = []; self.part._begin = lambda new, again, auto, more: got.append(dict(more, new=new))
        try:
            asyncio.run(self.part._firmware(To(to)))
        except RuntimeError as e:
            assert bad and bad in str(e), e; return
        assert not bad; return self.update(**got[0])
    def sovols(self, ago=10, macro=''):
        self.a.factory()
        with open(self.a.c + 'nozzle_changer.cfg', 'a') as f: f.write(macro)
        with open(self.a.c + 'moonraker.conf', 'w') as f: f.write('[server]\nhost: 0.0.0.0\n\n[authorization]\n')
        with open(self.a.d + '/version', 'w') as f: f.write('[x]\nfirmware_version = 187\n')
        t = time.time() - ago; os.utime(self.list, (t, t)); self.after_sovol = self.look()
    def after(self, words):
        file = self.state + 'package/' + UPDATER
        r = subprocess.run([sys.executable, '-I', '-B', file, 'after'], env=dict(self.env, M1D_PATIENCE='3'), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = r.stdout.decode(); assert r.returncode == 0 and 'Traceback' not in out and words in out, (words, out)
    def installed(self): return json.load(open(self.state + 'state.json'))['version']
    def ours(self): return m1d.INCLUDE in open(self.a.c + 'printer.cfg').read()
    def result(self): return json.load(open(self.work + 'run.json'))
def t_firmware_units():
    p = Sovol(); d = p.root + '/etc/systemd/system/'
    assert sorted(n for n in os.listdir(d) if 'firmware' in n) == ['m1d-firmware.path', 'm1d-firmware.service', 'm1d-firmware.timer']
    calls = open(p.a.d + '/calls').read(); assert 'enable --now --quiet m1d-firmware.path m1d-firmware.timer' in calls
    p.run('m1d.py', 'install'); assert open(p.a.d + '/calls').read().count('daemon-reload') == calls.count('daemon-reload'), 'written again'
    p.run('m1d.py', 'uninstall', '--restart'); assert not [n for n in os.listdir(d) if 'firmware' in n]
    p.sovols(); assert os.path.exists(p.state + 'package/' + UPDATER); p.after('nothing to do'); assert not p.ours()
def t_firmware_and_ours_together():
    p = Sovol(); p.after('nothing to do')
    st = p.knows('186', '187'); assert st['firmware'] == {'now': '186', 'fits': {'186': '0.2.0', '187': '0.3.0'}, 'plan': False} and st['fresh'], st
    p.ready('../x', 'not a firmware'); p.moon.printer = dict(Fake.printer, print_stats={'state': 'printing'}); p.ready(bad='while printer is operating'); p.moon.printer = Fake.printer
    with open(p.a.c + 'moonraker.conf', 'a') as f: f.write('\n[simplyprint]\n')
    asyncio.run(p.part._auto(type('A', (), {'get_boolean': lambda s, n: False})()))
    assert p.ready() == ('done', '') and p.result()['kind'] == 'ready' and p.installed() == '0.2.0', p.log
    assert os.listdir(p.state + 'settings') and os.path.isdir(p.work + 'next')
    p.after('nothing to do')                    # the owner did not go on
    release, Hub.release = Hub.release, {}      # no network is needed any more
    p.sovols(); assert not p.ours(); p.after('done: '); assert p.ours() and p.installed() == '0.3.0'
    r = p.result(); assert (r['kind'], r['state'], r['to'], r['firmware'], r['sections']) == ('return', 'done', '0.3.0', '187', ['simplyprint']), r
    assert '\nauto: 0' in open(p.a.c + 'm1d-unleashed/backup_match.cfg').read(), "the owner's choice"
    assert not os.path.exists(p.work + 'plan.json') and not os.path.exists(p.work + 'next'); p.after('nothing to do'); Hub.release = release
def t_firmware_not_known_yet():
    p = Sovol(); st = p.knows('186'); assert '187' not in st['firmware']['fits']
    assert p.ready() == ('done', '') and not os.path.exists(p.work + 'next')
    p.sovols(); p.after('no version for firmware 187 yet'); assert p.look() == p.after_sovol, 'it stays as Sovol made it'
    # Then one is published, but it is looked for once a day, and used only after 2 days
    st = p.knows('187'); assert st['firmware']['fits']['187'] == '0.3.0'
    p.after('no version'); n = json.load(open(p.work + 'after.json')); json.dump(dict(n, looked=0), open(p.work + 'after.json', 'w'))
    now = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()); was = Hub.release['published_at']; Hub.release['published_at'] = now
    p.after('no version'); json.dump(dict(n, looked=0), open(p.work + 'after.json', 'w')); Hub.release['published_at'] = was
    # Not at once: the printer is in use
    os.utime(p.list, (time.time() - 9e5,) * 2); Web.busy = 'Printing'; p.after('operate'); Web.busy = 'Ready'; p.after('not idle'); assert not p.ours()
    Web.busy = 'Idle'; p.after('done: '); assert p.ours() and p.installed() == '0.3.0'
def t_firmware_by_usb():
    # Without our page: only if Automatic Updates was on
    p = Sovol(); p.knows('186', '187'); back = p.work + 'back.json'; b = json.load(open(back)); assert set(b) == {'on', 'moonraker'}, b
    json.dump(dict(b, on=False), open(back, 'w')); p.sovols(); p.after('did not ask'); assert p.look() == p.after_sovol
    json.dump(dict(b, on=True), open(back, 'w')); Moon.job = 'printing'; p.after('operate'); Moon.job = 'standby'; assert not p.ours()
    p.after('done: '); assert p.ours()
def t_firmware_and_ours_does_not_start():
    p = Sovol(); p.knows('186', '187'); p.ready(); p.sovols(); Moon.starts = ['error', 'ready']
    p.after("works with the original software"); assert p.look() == p.after_sovol, 'not as Sovol left it'
    for _ in range(3): p.after('no version')    # never again by itself
    assert not p.ours()
def t_firmware_changes_a_macro():
    p = Sovol(); p.knows('186', '187'); p.ready(); p.sovols(macro='\n[gcode_macro _GRAB_NOZZLE]\ngcode:\n    G4 P1\n')
    p.after('no version'); assert p.look() == p.after_sovol
def t_firmware_with_another_screen():
    p = Sovol(); p.knows('186', '187'); p.ready(); p.sovols(); open(p.stock, 'ab').write(b'new'); pages = p.look()
    p.after('new screen pages do not fit'); assert p.ours() and p.result()['state'] == 'failed'
    assert open(p.stock, 'rb').read().endswith(b'new')
def t_firmware_power_cut():
    p = Sovol(); p.knows('186', '187'); p.ready(); p.sovols(); file = p.state + 'package/' + UPDATER
    q = subprocess.Popen([sys.executable, '-I', '-B', file, 'after'], env=p.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    while q.poll() is None:
        if p.result()['step'] == 'install' and p.result().get('kind') == 'return': os.killpg(q.pid, 9); break
        time.sleep(.004)
    q.wait(); p.after('done: ' if not p.ours() else 'nothing to do'); assert p.ours() and p.installed() == '0.3.0'

SERVER = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Web); PORT = SERVER.server_address[1]
one['PORT'] = two['PORT'] = PORT
HUBS = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Hub); HUB = HUBS.server_address[1]
for s in (SERVER, HUBS):
    threading.Thread(target=s.serve_forever, daemon=True).start()
for name, test in list(globals().items()):
    if name.startswith('t_') and (not ONLY or name in ONLY):
        test()
        print('OK  ' + name[2:].replace('_', ' '), flush=True)
