#!/usr/bin/env python3
"""Tests of m1d.py on a pretend printer: folders in a temporary place and a small
stand-in for Moonraker. Nothing of a real printer is touched.
    python3 tests/test_installer.py                 all tests, with made-up Sovol files
    python3 tests/test_installer.py pretend t_undo  only the tests with these names
    python3 tests/test_installer.py SOVOL_FILES     with a copy of Sovol's own files
SOVOL_FILES holds config/ (as in /home/sovol/patch/config) and klippy/. They are not in
this package. Files of klippy that are missing there are made up, and the known versions
are adjusted to match."""
import difflib, glob, http.server, io, json, os, re, shutil, subprocess, sys, tarfile, tempfile
import threading, traceback
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [REPO, REPO + '/tests']
sys.dont_write_bytecode = True
import m1d, pretend_sovol
REAL = (sys.argv[1:] or [os.environ.get('SOVOL_FILES') or 'pretend'])[0]
PRETEND = REAL == 'pretend'
SRC = pretend_sovol.make(tempfile.mkdtemp() + '/sovol') if PRETEND else os.path.abspath(REAL)

class Moon(http.server.BaseHTTPRequestHandler):
    klippy, job, starts, posts, crash = 'ready', 'standby', [], [], None
    database = None
    def do_DELETE(self):
        Moon.database.pop(self.path.split('key=')[1])
        self.send_response(200); self.end_headers(); self.wfile.write(b'{"result":"ok"}')
    def do_GET(self):
        if 'database' in self.path:
            self.send_response(200 if Moon.database else 404); self.end_headers()
            self.wfile.write(json.dumps(dict(result=dict(value=Moon.database))).encode())
            return
        if 'server/info' in self.path and Moon.klippy == 'ready' and Moon.crash is not None:
            Moon.crash -= 1
            if Moon.crash < 0:
                Moon.klippy, Moon.crash = 'shutdown', None
        r = dict(klippy_state=Moon.klippy) if 'server/info' in self.path else \
            dict(state_message="Section 'x' is not a valid config section") if 'printer/info' in self.path else \
            dict(status=dict(print_stats=dict(state=Moon.job)))
        self.send_response(200); self.end_headers()
        self.wfile.write(json.dumps(dict(result=r)).encode())
    def do_POST(self):
        Moon.posts.append(self.path)
        if 'database' in self.path:
            d = json.loads(self.rfile.read(int(self.headers['Content-Length'])).decode())
            assert d['namespace'] == 'm1d_screen'
            Moon.database = dict(Moon.database or {}, **{d['key']: d['value']})
            self.send_response(200); self.end_headers(); self.wfile.write(b'{"result":"ok"}')
            return
        if Moon.starts:
            Moon.klippy = Moon.starts.pop(0)
        self.send_response(200); self.end_headers(); self.wfile.write(b'{"result":"ok"}')
    def log_message(self, *a):
        pass

class Box:
    def __init__(self):
        self.d = tempfile.mkdtemp()
        self.home = self.d + '/home'
        self.pkg = self.d + '/pkg'
        self.c = self.home + '/printer_data/config/'
        self.k = self.home + '/klipper/klippy/'
        shutil.copytree(REPO, self.pkg, ignore=shutil.ignore_patterns('tests', '.git', '.github'))
        os.makedirs(self.home + '/patch')
        self.factory()
        for f in os.listdir(self.pkg + '/sovol-versions'):
            p = self.pkg + '/sovol-versions/' + f
            base = json.load(open(p))
            for n in base['python']:
                base['python'][n] = m1d.sha(open(self.k + n, 'rb').read())
            if PRETEND:
                base['macros'] = pretend_sovol.fingerprints(SRC + '/config/')
            json.dump(base, open(p, 'w'))
        Moon.klippy, Moon.job, Moon.starts = 'ready', 'standby', []
        Moon.posts, Moon.crash, Moon.database = [], None, None
        self.env = {}
        with open(self.d + '/systemctl', 'w') as f:
            f.write('#!/bin/sh\nexit 0\n')
        os.chmod(self.d + '/systemctl', 0o755)
    def factory(self):
        """What a Sovol update does: its own files again, ours left lying around"""
        for to in (self.home + '/patch/config/', self.c):
            os.makedirs(to, exist_ok=True)
            for f in os.listdir(SRC + '/config'):
                shutil.copy(SRC + '/config/' + f, to)
            # A copy of a printer that had the upgrades holds a value of ours
            t = open(to + 'saved_variables.cfg').read()
            open(to + 'saved_variables.cfg', 'w').write(re.sub('heads_loaded = .*\n', '', t))
        for d in ('extras', 'kinematics'):
            os.makedirs(self.k + d, exist_ok=True)
        for v in os.listdir(REPO + '/sovol-versions'):
            for n in json.load(open(REPO + '/sovol-versions/' + v))['python']:
                if os.path.exists(SRC + '/klippy/' + n):
                    shutil.copy(SRC + '/klippy/' + n, self.k + n)
                else:
                    open(self.k + n, 'w').write('# ' + n)
    def run(self, *args, screen=False):
        if args[0] == 'install' and not screen:         # test_touchscreen.py has the pages
            args += ('--no-screen',)
        env = dict(os.environ, M1D_HOME=self.home, M1D_START_WAIT='1',
                   M1D_MOONRAKER='http://127.0.0.1:%d' % PORT, M1D_VERSION_FILE=self.d + '/version',
                   M1D_ROOT=self.d + '/root', M1D_SYSTEMCTL=self.d + '/systemctl',
                   M1D_DOWNLOAD_PAUSE='0', **self.env)
        r = subprocess.run([sys.executable, '-B', self.pkg + '/m1d.py'] + list(args),
                           env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.out = r.stdout.decode()
        assert 'Traceback' not in self.out, self.out
        return r.returncode
    def ok(self, *args):
        assert self.run(*args) == 0, self.out
    def no(self, words, *args):
        before = self.all()
        assert self.run(*args) != 0, self.out
        assert words in self.out, self.out
        assert self.all() == before, 'something was changed'
    def all(self, state=False):
        out = {}
        for d, _, names in os.walk(self.home):
            if state or 'm1d-unleashed-state' not in d:
                for n in names:
                    out[os.path.relpath(os.path.join(d, n), self.home)] = open(os.path.join(d, n), 'rb').read()
        return out
    def edit(self, path, old, new):
        t = open(path).read()
        assert old in t, (path, old)
        open(path, 'w').write(t.replace(old, new, 1))

def t_install_and_undo():
    b = Box(); clean = b.all()
    b.ok('check'); assert 'Not installed' in b.out
    b.ok('install')
    cfg = open(b.c + 'printer.cfg').read()
    assert cfg.count(m1d.INCLUDE) == 1
    assert m1d.MARKER not in cfg or cfg.index(m1d.INCLUDE) < cfg.index(m1d.MARKER)
    b.ok('check'); assert 'All files are in place' in b.out, b.out
    once = b.all(); b.ok('install'); assert b.all() == once, 'second install differs'
    b.ok('undo'); assert b.all() == clean, 'undo left something'
    b.ok('undo'); assert b.all() == clean
SHAPER = '#*# [input_shaper]\n#*# shaper_type_x = mzv\n#*# shaper_freq_x = 41.7\n'
def ready_for_update():
    """A printer with choices of its owner in every place that the backup looks at"""
    b = Box(); u = b.c + 'm1d-unleashed/'
    b.ok('install', '--with', 'head_change_speed')
    b.edit(u + 'backup_match.cfg', '\nauto: 1', '\nauto: 0')
    b.edit(u + 'optional_fans.cfg', 'variable_fan3: 1', 'variable_fan3: 0')
    b.edit(b.c + 'extruder.cfg', 'max_temp: ', 'max_temp: 1')
    open(b.c + 'head_change_speed.saved', 'w').write('gentle')
    with open(b.c + 'saved_variables.cfg', 'a') as f:
        f.write("backup_spool_active = True\nhead_maker_t3 = 'Sunlu'\n"
                "head_makers_own = 'Local make'\nhead_type_t3 = 'Wood/PLA/#885522'\n")
    t = open(b.c + 'printer.cfg').read()
    t = m1d.above(t) + m1d.SAVE_CONFIG
    open(b.c + 'printer.cfg', 'w').write(t + '#*#\n' + SHAPER + '#*#\n#*# [tool T1]\n#*# gcode_z_offset = 0.164\n')
    with open(b.c + 'moonraker.conf', 'a') as f:
        f.write('\n[simplyprint]\n[secretplace]\npassword: hunter2\n')
    with open(b.c + 'other.cfg', 'w') as f:
        f.write('[gcode_macro X]\nvariable_api_token: "hunter2"\ngcode:\n')
    b.edit(b.c + 'printer.cfg', m1d.INCLUDE, m1d.INCLUDE + '\n[include other.cfg]')
    Moon.database = {'colours': 'dark', 'once': {'set': 1}, 'region': 'UK'}
    return b
NAME = 'm1d-settings-backup.tar.gz'
def look_at_settings(b, speed=True):
    u = b.c + 'm1d-unleashed/'
    assert '\nauto: 0' in open(u + 'backup_match.cfg').read(), b.out
    assert 'variable_fan3: 0' in open(u + 'optional_fans.cfg').read()
    assert open(b.c + 'head_change_speed.saved').read() == 'gentle'
    v = open(b.c + 'saved_variables.cfg').read()
    assert "head_maker_t3 = 'Sunlu'" in v
    assert "head_makers_own = 'Local make'" in v and "head_type_t3 = 'Wood/PLA/#885522'" in v
    assert 'backup_spool_active' not in v
    assert Moon.database == {'colours': 'dark', 'region': 'UK'}, Moon.database
    assert os.path.exists(b.k + 'extras/head_change_speed.py')
def t_backup_content():
    b = ready_for_update(); before = b.all()
    Moon.job = 'printing'; b.no('a print is running', 'save'); Moon.job = 'standby'
    for _ in range(5):
        b.ok('save')
        import time; time.sleep(1.05)
    after = b.all(); data = after.pop('printer_data/config/' + NAME)
    assert after == before, 'the backup changed something'
    folder = b.home + '/m1d-unleashed-state/settings/'
    assert len([n for n in os.listdir(folder) if n.endswith('.tar.gz')]) == 3
    assert os.stat(b.home + '/m1d-unleashed-state').st_mode & 0o77 == 0
    sys.path.insert(0, REPO + '/add-ons/upgrade_backup')
    import upgrade_backup as tool
    files, info = tool.load(b.c + NAME)
    assert not any(b'hunter2' in d for d in files.values())
    assert not any('moonraker.conf' in n for n in files), list(files)
    assert 'simplyprint' in info['moonraker'] and 'other.cfg' in info['note'][0], info
    assert info['parts']['head_change_speed']['version'] >= 3 and info['measured'][-1] == 'tool T1'
    assert 'NOTE: Not in it, because of a possible password: other.cfg' in b.out, b.out
    assert json.load(open(folder + 'last.json'))['state'] == 'done'
def t_backup_after_update():
    """The update puts Sovol's files back and leaves ours lying around"""
    b = ready_for_update(); b.ok('save')
    b.factory(); Moon.database = {}
    t = open(b.c + 'printer.cfg').read(); open(b.c + 'printer.cfg', 'w').write(m1d.above(t))
    b.ok('install')
    look_at_settings(b)
    assert re.search(r'extruder.cfg \[\S+\] max_temp: you had 1([\d.]+), now it is \1\n', b.out), b.out
    assert 'input_shaper, tool T1' in b.out and 'install --shaper' in b.out, b.out
    cfg = open(b.c + 'printer.cfg').read()
    assert '41.7' not in cfg and '0.164' not in cfg
    b.ok('install', '--shaper'); cfg = open(b.c + 'printer.cfg').read()
    assert cfg.count(SHAPER) == 1 and '0.164' not in cfg and cfg.index(m1d.INCLUDE) < cfg.index(m1d.MARKER)
    assert all(l.startswith('#') for l in cfg[cfg.index(m1d.MARKER):].splitlines() if l.strip())
    b.ok('install', '--shaper'); assert open(b.c + 'printer.cfg').read() == cfg
    b.ok('check'); assert 'tool T1' in b.out and '--shaper' not in b.out, b.out
def t_backup_newer_settings_win():
    """A backup from before an uninstall doesn't replace what was set after it"""
    b = ready_for_update(); b.ok('save')
    b.edit(b.c + 'm1d-unleashed/backup_match.cfg', '\nauto: 0', '\nauto: 1')
    b.ok('uninstall'); b.ok('install')
    assert 'come from the backup' not in b.out, b.out
    assert '\nauto: 1' in open(b.c + 'm1d-unleashed/backup_match.cfg').read()
def t_backup_cleared_disk():
    """Only the copy on a stick or a computer is left"""
    b = ready_for_update(); b.ok('save')
    copy = b.d + '/copy.tar.gz'; shutil.copy(b.c + NAME, copy)
    shutil.rmtree(b.home); os.makedirs(b.home + '/patch'); b.factory(); Moon.database = {}
    b.no("can't be read", 'install', '--from', b.d + '/nothing.tar.gz')
    bad = bytearray(open(copy, 'rb').read()); bad[len(bad) // 2] ^= 255
    open(b.d + '/bad.tar.gz', 'wb').write(bad)
    b.no('STOPPED', 'install', '--from', b.d + '/bad.tar.gz')
    b.ok('install', '--from', copy)
    look_at_settings(b)
    shutil.rmtree(b.home); os.makedirs(b.home + '/patch'); b.factory(); Moon.database = {}
    shutil.copy(copy, b.c + NAME)           # the copy in the config folder is found too
    b.ok('install'); look_at_settings(b)
    b.ok('uninstall'); assert not os.path.exists(b.c + NAME)
def t_backup_by_hand():
    """Upgrades that were copied to the config folder by hand, before the package"""
    b = Box()
    for n in ('one_job', 'head_change_speed', 'upgrade_backup'):
        shutil.copy(b.pkg + '/add-ons/%s/%s.py' % (n, n), b.k + 'extras/')
        shutil.copy(b.pkg + '/add-ons/%s/%s.cfg' % (n, n), b.c)
        t = open(b.c + 'printer.cfg').read(); i = t.find(m1d.MARKER); i = len(t) if i < 0 else i
        open(b.c + 'printer.cfg', 'w').write(t[:i].rstrip('\n') + '\n[include %s.cfg]\n' % n + t[i:])
    open(b.c + 'head_change_speed.saved', 'w').write('gentle')
    r = subprocess.run([sys.executable, '-B', b.k + 'extras/upgrade_backup.py', b.home, 'checked'],
                       stdout=subprocess.PIPE, env=dict(os.environ, M1D_VERSION_FILE='/none',
                       M1D_MOONRAKER='http://127.0.0.1:%d' % PORT))
    s = json.loads(r.stdout.decode()); assert r.returncode == 0 and s['state'] == 'done', s
    copy = b.d + '/copy.tar.gz'; shutil.copy(b.c + NAME, copy)
    b.factory(); b.ok('install')            # the files of the add-ons are still there
    assert os.path.exists(b.c + 'm1d-unleashed/head_change_speed.cfg')
    shutil.rmtree(b.home); os.makedirs(b.home + '/patch'); b.factory()
    b.ok('install', '--from', copy)
    assert os.path.exists(b.c + 'm1d-unleashed/head_change_speed.cfg')
    assert open(b.c + 'head_change_speed.saved').read() == 'gentle'
def t_backup_fails():
    b = Box(); b.ok('install'); b.ok('save')
    folder = b.home + '/m1d-unleashed-state/settings/'
    good = json.load(open(folder + 'last.json'))
    os.remove(b.c + 'printer.cfg')
    r = subprocess.run([sys.executable, '-B', b.k + 'extras/upgrade_backup.py', b.home, 'checked'],
                       stdout=subprocess.PIPE, env=dict(os.environ, M1D_MOONRAKER='http://127.0.0.1:9'))
    s = json.loads(r.stdout.decode())
    assert r.returncode == 1 and s['state'] == 'failed' and s['text'] and s['time'] == good['time'], s
def t_own_risk():
    p = Box()
    p.ok('install')
    # Shown first, before anything is changed
    assert p.out.lstrip().startswith('M1D Unleashed is an independent project'), p.out[:200]
    assert p.out.index('warranty') < p.out.index('is in place'), p.out

def t_choices():
    b = Box()
    b.no('no add-on called', 'install', '--with', 'nonsense')
    b.no("can't be left out", 'install', '--without', 'quick_change')
    b.ok('install', '--with', 'head_torture_test', '--without', 'quick_light')
    for _ in range(2):
        assert os.path.exists(b.k + 'extras/head_torture_test.py')
        assert not os.path.exists(b.k + 'extras/quick_light.py')
        b.ok('install')          # the choice is remembered
    b.ok('install', '--with', 'quick_light', '--without', 'head_torture_test')
    assert os.path.exists(b.k + 'extras/quick_light.py')
    assert not os.path.exists(b.k + 'extras/head_torture_test.py')
def t_old_name():
    """The older Backup Spool, installed by hand, goes out. The switch comes in its place"""
    b = Box(); clean = b.all()
    open(b.c + 'backup_spool.cfg', 'w').write('[gcode_macro _BACKUP_SPOOL]\nvariable_enabled: 1\ngcode:\n')
    b.edit(b.c + 'printer.cfg', '\n[include Macro.cfg]', '\n[include Macro.cfg]\n[include backup_spool.cfg]')
    b.ok('install')
    assert not os.path.exists(b.c + 'backup_spool.cfg')
    assert '[include backup_spool.cfg]' not in open(b.c + 'printer.cfg').read()
    assert open(b.c + 'm1d-unleashed/upgrades.cfg').read().split()[-1] == 'backup_match.cfg]'
    assert '\nauto: 1' in open(b.c + 'm1d-unleashed/backup_match.cfg').read()
    b.ok('undo'); assert b.all() == clean
def t_old_name_newer():
    """backup_match was installed by hand, under the name of the file it replaced"""
    b = Box(); clean = b.all()
    for _ in range(2):
        text = open(b.pkg + '/add-ons/backup_match/backup_match.cfg').read()
        open(b.c + 'backup_spool.cfg', 'w').write(text.replace('\nauto: 1', '\nauto: 0'))
        shutil.copy(b.pkg + '/add-ons/backup_match/backup_match.py', b.k + 'extras')
        cfg = open(b.c + 'printer.cfg').read().split('\n')
        at = max(i for i, l in enumerate(cfg) if l.startswith('[include '))
        cfg.insert(at + 1, '[include backup_spool.cfg]')
        open(b.c + 'printer.cfg', 'w').write('\n'.join(cfg))
        if _ == 0:
            b.ok('undo'); assert b.all() == clean
    b.ok('install')
    assert not os.path.exists(b.c + 'backup_spool.cfg')
    assert '[include backup_spool.cfg]' not in open(b.c + 'printer.cfg').read()
    assert '\nauto: 0' in open(b.c + 'm1d-unleashed/backup_match.cfg').read()
    assert not os.path.exists(b.c + 'm1d-unleashed/backup_spool.cfg')
    b.ok('undo'); assert b.all() == clean
def t_refuses():
    b = Box()
    Moon.job = 'printing'; b.no('a print is running', 'install')
    Moon.job = 'paused'; b.no('a print is paused', 'undo')
    Moon.job = 'standby'; Moon.klippy = 'startup'; b.no('still starting', 'install')
    Moon.klippy = 'ready'
    open(b.pkg + '/add-ons/quick_change/quick_change.py', 'a').write('#')
    b.no('damaged', 'install')
def t_settings_kept():
    b = Box(); b.ok('install')
    b.edit(b.c + 'm1d-unleashed/faster_swap.cfg', 'variable_dock_speed: 2400', 'variable_dock_speed: 1800')
    b.edit(b.c + 'm1d-unleashed/optional_fans.cfg', 'variable_fan3: 1', 'variable_fan3: 0')
    b.edit(b.c + 'Macro.cfg', 'variable_heat_while_homing: 1', 'variable_heat_while_homing: 0')
    b.ok('check'); assert 'dock_speed = 1800' in b.out
    before = b.all()
    b.ok('install'); assert b.all() == before
    # A Sovol update of the same version: our folder survives
    b.factory(); b.no('', 'nonsense'); b.ok('check'); assert 'Not complete' in b.out
    Moon.klippy = 'error'        # Klipper needn't run for this
    b.ok('install')
    assert 'variable_dock_speed: 1800' in open(b.c + 'm1d-unleashed/faster_swap.cfg').read()
    # The same, and the update deleted our folder and .py files as well
    b.factory(); shutil.rmtree(b.c + 'm1d-unleashed'); os.remove(b.k + 'extras/quick_change.py')
    b.ok('install')
    assert 'variable_dock_speed: 1800' in open(b.c + 'm1d-unleashed/faster_swap.cfg').read()
    assert 'variable_fan3: 0' in open(b.c + 'm1d-unleashed/optional_fans.cfg').read()
def t_macro_setting_after_update():
    b = Box(); b.ok('install')
    b.edit(b.c + 'Macro.cfg', 'variable_heat_while_homing: 1', 'variable_heat_while_homing: 0')
    b.ok('save'); b.factory(); b.ok('install')
    assert 'variable_heat_while_homing: 0' in open(b.c + 'Macro.cfg').read()
def t_lost_measurements():
    b = Box()
    b.edit(b.c + 'printer.cfg', '#*# [tool T1]', '#*# [tool T1]')
    b.ok('install'); b.factory()
    t = open(b.c + 'printer.cfg').read()
    open(b.c + 'printer.cfg', 'w').write(t[:t.index('#*# [input_shaper]')])
    for command in ('check', 'install', 'install', 'save'):
        b.ok(command); assert 'tool T1' in b.out and 'input_shaper' in b.out, (command, b.out)
    kept = open(b.home + '/m1d-unleashed-state/yours/printer-with-all-measurements.cfg').read()
    assert '#*# [tool T1]' in kept and 'gcode_z_offset' in kept
def t_new_sovol_version():
    b = Box(); b.ok('install'); b.factory()
    b.edit(b.c + 'nozzle_changer.cfg', '[gcode_macro _GRAB_NOZZLE]\n', '[gcode_macro _GRAB_NOZZLE]\nvariable_new: 1\n')
    b.no('_grab_nozzle (changed)', 'install')
    assert '=== nozzle_changer.cfg' in open(b.home + '/m1d-unleashed-state/report.txt').read()
    b.factory()
    open(b.k + 'extras/nozzle_changer.py', 'a').write('\n# new\n')
    b.no('extras/nozzle_changer.py (changed)', 'install')
    b.factory()
    # A change that doesn't concern us, and moves the lines, is fine
    b.edit(b.c + 'Macro.cfg', '[gcode_macro _global_var]\n', '# a new line\n[gcode_macro SOVOL_NEW]\ngcode:\n    M400\n[gcode_macro _global_var]\n')
    clean = open(b.c + 'Macro.cfg').read()
    b.ok('install'); b.ok('undo')
    assert open(b.c + 'Macro.cfg').read() == clean
def t_undo_after_update():
    b = Box(); b.ok('install'); b.factory()
    b.edit(b.c + 'Macro.cfg', '[gcode_macro _global_var]\n', '[gcode_macro SOVOL_NEW]\ngcode:\n    M400\n[gcode_macro _global_var]\n')
    clean = open(b.c + 'Macro.cfg').read()
    b.ok('undo'); assert open(b.c + 'Macro.cfg').read() == clean, "an old Macro.cfg came back"
def t_owner_edits_in_macro():
    b = Box(); b.ok('install')
    b.edit(b.c + 'Macro.cfg', 'variable_pause_resume_travel_speed: 150', 'variable_pause_resume_travel_speed: 140')
    b.ok('install')              # a value an owner may change
    b.ok('undo'); assert 'travel_speed: 140' in open(b.c + 'Macro.cfg').read()
    b = Box(); b.ok('install')
    b.edit(b.c + 'Macro.cfg', '    _FLOW_CHECK_BEFORE N={N}\n', '')
    b.no("can't be taken out", 'undo')
def t_restart():
    b = Box(); clean = b.all()
    Moon.starts = ['error', 'ready']
    assert b.run('install', '--restart') != 0
    assert 'reversed, and Klipper runs again' in b.out, b.out
    assert b.all() == clean, 'not everything was put back'
    b.ok('check'); assert 'Not installed' in b.out, b.out
    Moon.starts = ['ready']; b.ok('install', '--restart'); assert 'without errors' in b.out
def t_crash_after_start():
    # Klipper is ready, and stops a moment later. The boards then need a restart too
    b = Box(); clean = b.all()
    Moon.starts = ['ready', 'error', 'shutdown', 'ready']; Moon.crash = 3
    assert b.run('install', '--restart') != 0
    assert 'reversed, and Klipper runs again' in b.out, b.out
    assert b.all() == clean
    assert [p.split('?')[0].split('/')[-1] for p in Moon.posts] == \
        ['restart', 'firmware_restart'] * 2, Moon.posts
    # A good install while the boards are still stopped from an earlier crash
    Moon.posts = []; Moon.klippy = 'shutdown'; Moon.starts = ['shutdown', 'ready']
    b.ok('install', '--restart'); assert len(Moon.posts) == 2
def t_all_parts():
    b = Box(); clean = b.all()
    parts = m1d.load_json(b.pkg + '/manifest.json', None)['add_ons']
    b.ok('install')
    assert 'left out simplyprint_reason' in b.out and not os.path.exists(b.home + '/moonraker')
    for n, a in parts.items():
        if not a.get('to') and n + '.py' in a['files']:     # there is no Moonraker here
            assert os.path.exists(b.k + 'extras/%s.py' % n), n
    # A change by Sovol only matters to who uses that part
    path = b.k + 'extras/resonance_tester.py'; old = open(path).read()
    open(path, 'a').write('# new\n')
    b.no('resonance_tester', 'install')
    b.ok('install', '--without', 'vibration_test'); b.ok('check')
    b.no('resonance_tester', 'install', '--with', 'vibration_test')
    open(path, 'w').write(old)
    b.ok('install', '--with', 'all', '--without', 'blend_lift')
    assert os.path.exists(b.k + 'extras/vibration_test.py')
    assert not os.path.exists(b.k + 'extras/blend_lift.py')
    # The maintenance record survives an update that clears the folder, and an undo
    left = b.c + 'maintenance.saved'
    open(left, 'w').write('{"hours": 5}'); b.ok('save')
    os.remove(left); b.factory(); b.ok('install'); assert open(left).read() == '{"hours": 5}'
    os.remove(left); b.ok('install'); assert not os.path.exists(left)
    open(left, 'w').write('x'); b.ok('undo'); assert b.all() == clean
    b.ok('install'); assert open(left).read() == 'x'
def t_shown_if():
    """A part for hardware that this printer doesn't have is installed, but the installer doesn't name it"""
    b = Box(); b.ok('install'); assert 'chamber' not in b.out.lower() and os.path.exists(b.k + 'extras/chamber_heat.py'), b.out
    b.ok('check'); assert 'chamber' not in b.out.lower(), b.out
    p = b.c + 'saved_variables.cfg'; s = open(p).read(); open(p, 'w').write(s + 'chamber_hot_online = False\n')
    b.ok('install'); assert 'chamber' not in b.out.lower(), b.out
    open(p, 'w').write(s + 'chamber_hot_online = True\n'); b.ok('install'); assert 'OK  chamber_heat' in b.out, b.out
def t_requires():
    """head_limit_test can't run without head_change_speed"""
    b = Box(); has = lambda n: os.path.exists(b.k + 'extras/%s.py' % n)
    b.ok('install', '--with', 'head_limit_test')
    assert has('head_limit_test') and has('head_change_speed')
    b.ok('install', '--without', 'head_change_speed')
    assert not has('head_limit_test') and not has('head_change_speed')
def t_simplyprint():
    """A part for Moonraker: only for the version it was made for, and out again"""
    b = Box(); clean = b.all(); name = 'simplyprint_reason'
    folder = b.home + '/moonraker/moonraker/components/'
    b.no('no folder', 'install', '--with', name)
    os.makedirs(folder); open(folder + 'simplyprint.py', 'w').write('another version')
    conf = '[server]\n\n[simplyprint]\n'; open(b.c + 'moonraker.conf', 'w').write(conf)
    b.no("wasn't made for", 'install', '--with', name)
    b.ok('install', '--with', 'all'); assert name not in open(b.c + 'moonraker.conf').read()
    b.ok('uninstall')
    p = b.pkg + '/manifest.json'; m = json.load(open(p))
    m['add_ons'][name]['needs'] = {k: m1d.sha(b'another version') for k in m['add_ons'][name]['needs']}
    json.dump(m, open(p, 'w')); clean = b.all()
    # Put in by hand before: it stays, and is ours from then on
    open(folder + name + '.py', 'w').write('old')
    open(b.c + 'moonraker.conf', 'w').write('[server]\n\n[%s]\n\n[simplyprint]\n' % name)
    b.ok('install'); text = open(b.c + 'moonraker.conf').read()
    assert text.count('[%s]' % name) == 1 and open(folder + name + '.py').read() != 'old'
    b.ok('uninstall'); assert not os.path.exists(folder + name + '.py')
    assert name not in open(b.c + 'moonraker.conf').read()
def t_web_guard():
    """A part for Moonraker in the normal install: left out where it doesn't fit"""
    b = Box(); name = 'web_guard'
    p = b.pkg + '/manifest.json'; m = json.load(open(p))       # the other parts for Moonraker have their own tests
    for n in ('m1d_update', 'm1d_report'):
        m['order'].remove(n); del m['add_ons'][n]
    json.dump(m, open(p, 'w'))
    part = b.home + '/moonraker/moonraker/components/web_guard.py'
    conf = b.c + 'moonraker.conf'; text = lambda: open(conf).read()
    first = '[server]\nhost: 0.0.0.0\n\n[authorization]\ncors_domains:\n    *.local\n'
    clean = b.all()
    b.ok('install'); assert 'left out' in b.out and not os.path.exists(part)
    b.no('no folder', 'install', '--with', name); b.ok('uninstall'); assert b.all() == clean
    os.makedirs(os.path.dirname(part)); router = os.path.dirname(part) + '/application.py'
    open(conf, 'w').write(first); open(router, 'w').write('another version')
    b.ok('check'); assert "leaves this out: web_guard doesn't fit" in b.out, b.out
    b.ok('install'); assert 'left out' in b.out and text() == first
    b.no("doesn't fit", 'install', '--with', name); b.ok('uninstall')
    needs = m1d.load_json(b.pkg + '/manifest.json', None)['add_ons'][name]['needs_text']
    good = '\n'.join(needs['moonraker/moonraker/components/application.py'])
    open(router, 'w').write(good)
    open(conf, 'w').write('[server]\n# [authorization]\n'); b.ok('install')
    assert 'left out' in b.out and not os.path.exists(part); b.ok('uninstall')
    open(conf, 'w').write(first); clean = b.all()
    b.ok('install'); assert text() == '[web_guard]\n\n' + first and os.path.exists(part)
    # The owner's own name for the printer stays in a later install, and goes out with it
    named = '[web_guard]\nnames: printer.example.com\n\n' + first
    open(conf, 'w').write(named); b.ok('install'); assert text() == named
    b.ok('check'); assert 'All files are in place' in b.out, b.out
    open(conf, 'w').write(first); b.ok('check'); assert 'moonraker.conf is' in b.out, b.out
    open(conf, 'w').write(named)
    b.ok('install', '--without', name); assert text() == first and not os.path.exists(part)
    b.ok('install', '--with', name); b.ok('uninstall'); assert b.all() == clean
    # Moonraker changed since: the next install takes it out, and the rest goes on
    b.ok('install'); open(router, 'w').write('new version'); b.ok('install')
    assert 'left out' in b.out and text() == first and not os.path.exists(part)
    open(router, 'w').write(good); b.ok('uninstall')
    # Put in by hand before, in the middle of the file
    hand = first.replace('[auth', '[web_guard]\nnames: a.example.com\n    b.example.com\n\n[auth')
    open(conf, 'w').write(hand); shutil.copy(b.pkg + '/add-ons/web_guard/web_guard.py', part)
    b.ok('install'); assert text() == hand; b.ok('uninstall'); assert b.all() == clean
def t_newer_package():
    """A changed part for Moonraker restarts it, and a part that the new package dropped is no fault"""
    b = Box(); name = 'web_guard'; path = b.pkg + '/manifest.json'
    folder = b.home + '/moonraker/moonraker/components/'; os.makedirs(folder)
    m = json.load(open(path))
    open(folder + 'application.py', 'w').write('\n'.join(
        m['add_ons'][name]['needs_text']['moonraker/moonraker/components/application.py']))
    open(b.c + 'moonraker.conf', 'w').write('[server]\n\n[authorization]\n')
    b.ok('install'); assert 'restart Moonraker' in b.out, b.out
    b.ok('install'); assert 'restart Moonraker' not in b.out, b.out
    new = b.pkg + '/add-ons/web_guard/web_guard.py'
    open(new, 'a').write('\n# new\n')
    m['add_ons'][name]['sha256']['web_guard.py'] = m1d.sha(open(new, 'rb').read())
    m['order'].remove('home_again'); del m['add_ons']['home_again']
    json.dump(m, open(path, 'w'))
    b.ok('check')
    b.ok('install'); assert 'restart Moonraker' in b.out, b.out
    assert not os.path.exists(b.k + 'extras/home_again.py')
def t_first_test():
    """Offered once: after the first install, never after an update"""
    b = Box(); clean = b.all(); f = b.c + 'first_test.saved'
    b.ok('install'); assert json.load(open(f)) == {'state': 'waiting'}
    open(f, 'w').write('{"state": "skipped"}')
    b.ok('install'); assert 'skipped' in open(f).read(), 'offered again'
    state = b.home + STATE + 'state.json'; s = json.load(open(state)); s['version'] = '0.0.1'
    json.dump(s, open(state, 'w')); os.remove(f)
    b.ok('install'); assert not os.path.exists(f), 'offered after an update'
    open(f, 'w').write('{"state": "skipped"}')
    b.ok('undo'); assert b.all() == clean, 'undo left something'
    open(f, 'w').write('{"state": "skipped"}')
    b.ok('install'); assert 'waiting' in open(f).read(), 'an old answer was used'
    b = Box(); b.ok('install', '--without', 'test_run')
    assert not os.path.exists(b.c + 'first_test.saved')
def t_forgets():
    b = Box(); left = b.c + 'backup_match.json'
    open(left, 'w').write('{}'); b.ok('install', '--with', 'backup_match')
    assert not os.path.exists(left), 'an old memory was used'
    open(left, 'w').write('{}'); b.ok('install'); assert os.path.exists(left)
    b.ok('install', '--without', 'backup_match'); assert not os.path.exists(left)
    b.ok('install', '--with', 'backup_match'); open(left, 'w').write('{}')
    b.ok('undo'); assert not os.path.exists(left)
STATE = '/m1d-unleashed-state/'
def t_backup():
    b = Box(); clean = b.all()
    # The owner has a file with a name of ours, and a file of their own
    mine, own = b.k + 'extras/quick_change.py', b.k + 'extras/my_own.py'
    open(mine, 'w').write('# mine'); open(own, 'w').write('# own'); clean = b.all()
    open(b.c + 'moonraker.conf', 'w').write('password: x'); clean = b.all()
    b.ok('install', '--with', 'all')
    o = b.home + STATE + 'original/'
    for f in m1d.SOVOL_FILES + m1d.ALSO:
        n = 'printer_data/config/' + f
        assert open(o + 'files/' + n, 'rb').read() == clean[n], n
    assert open(o + 'files/klipper/klippy/extras/quick_change.py').read() == '# mine'
    assert not os.path.exists(o + 'files/printer_data/config/moonraker.conf')
    assert open(mine).read() != '# mine'
    first = {k: v for k, v in b.all(True).items() if '/original/' in k}
    # Later installs and changes by the owner leave it alone
    b.edit(b.c + 'printer.cfg', '#*# [tool T1]', '#*# [tool T1]\n#*# new = 1')
    b.edit(b.c + 'nozzle_heater.cfg', '[', '# a note\n[')
    b.ok('install', '--without', 'quick_light'); b.ok('install')
    assert {k: v for k, v in b.all(True).items() if '/original' in k} == first
    b.ok('check'); assert 'all files in it are good' in b.out, b.out
    now = b.all()
    b.ok('uninstall')
    want = dict(clean)
    for f in ('printer.cfg', 'nozzle_heater.cfg'):
        want['printer_data/config/' + f] = now['printer_data/config/' + f].replace(
            (m1d.INCLUDE + '\n').encode(), b'')
    assert b.all() == want
    assert 'printer.cfg (only the calibration)' in b.out and 'nozzle_heater.cfg' in b.out, b.out
    assert 'uninstall is complete' in b.out
    # Once more doesn't touch the owner's file, which may be a newer one by now
    open(mine, 'w').write('# mine 2'); b.ok('uninstall'); assert open(mine).read() == '# mine 2'
    # In again, with other files than the first time: a second backup, the first one stays
    b.ok('install'); assert {k: v for k, v in b.all(True).items() if '/original/' in k} == first
    b.ok('uninstall'); assert open(mine).read() in ('# mine', '# mine 2')
def t_backup_damaged():
    b = Box(); clean = b.all(); b.ok('install')
    open(b.home + STATE + 'original/files/printer_data/config/Macro.cfg', 'a').write('#')
    b.ok('check'); assert 'DAMAGED: printer_data/config/Macro.cfg' in b.out
    b.no('no good backup', 'uninstall', '--original')
    b.ok('uninstall'); assert b.all() == clean and 'Not compared' in b.out, b.out
def t_uninstall_original():
    b = Box(); clean = b.all(); b.ok('install')
    b.edit(b.c + 'Macro.cfg', '    _FLOW_CHECK_BEFORE N={N}\n', '')
    b.no('add --original', 'uninstall')
    b.ok('uninstall', '--original'); assert b.all() == clean, b.out
    # Not over newer files by Sovol
    b.ok('install'); b.edit(b.c + 'Macro.cfg', '    _FLOW_CHECK_BEFORE N={N}\n', '')
    open(b.d + '/version', 'w').write('firmware_version=999\n')
    b.no("don't fit", 'uninstall', '--original')
def t_uninstall_after_update():
    b = Box(); open(b.d + '/version', 'w').write('firmware_version=186\n')
    b.ok('install'); b.factory(); open(b.d + '/version', 'w').write('firmware_version=187\n')
    new = '[gcode_macro SOVOL_NEW]\ngcode:\n    M400\n'
    b.edit(b.c + 'Macro.cfg', '[gcode_macro _global_var]\n', new + '[gcode_macro _global_var]\n')
    clean = b.all()
    b.ok('uninstall')
    assert not [k for k in b.all() if 'm1d-unleashed' in k or 'quick_change' in k]
    assert new in open(b.c + 'Macro.cfg').read(), 'an old file came back'
    assert 'was updated' in b.out and 'Macro.cfg' in b.out, b.out
    # In again after the update: a backup of the new version, and that is the one that counts
    b.ok('install'); names = sorted(n for n in os.listdir(b.home + STATE) if n.startswith('original'))
    assert len(names) == 2, names
    b.ok('install'); b.ok('uninstall'); assert 'was updated' not in b.out, b.out
    assert new in open(b.c + 'Macro.cfg').read()
def t_backup_of_older_install():
    # The upgrades were there before there were backups
    b = Box(); clean = b.all(); b.ok('install')
    shutil.rmtree(b.home + STATE + 'original'); b.ok('install')
    o = b.home + STATE + 'original/files/printer_data/config/'
    for f in ('Macro.cfg', 'printer.cfg'):
        assert open(o + f, 'rb').read() == clean['printer_data/config/' + f]
    b.ok('uninstall'); assert b.all() == clean and 'already in' in b.out, b.out
    b.ok('install'); shutil.rmtree(b.home + STATE + 'original')
    b.ok('uninstall'); assert b.all() == clean and 'no backup to compare' in b.out
def t_variables():
    b = Box(); path = b.c + 'saved_variables.cfg'
    text = open(path).read().rstrip('\n').replace('"', "'") + '\n'       # Sovol uses both kinds of quotes
    open(path, 'w').write(text); b.ok('install')
    ours = text.replace("map_nozzles = '0123456'", "map_nozzles = '0143256'").replace(
        'continue_printing_nozzle_enabled = False', 'continue_printing_nozzle_enabled = True')
    ours += 'heads_loaded = [1, 1]\nbackup_spool_active = True\nbackup_spool_route = [0]\n'
    open(path, 'w').write(ours.replace('was_interrupted = False', 'was_interrupted = True'))
    b.no('after a power cut', 'uninstall')
    open(path, 'w').write(ours); b.ok('uninstall')
    assert open(path).read() == text, [l for l in difflib.ndiff(text.splitlines(True), open(path).read().splitlines(True)) if l[0] != ' ']
def t_more():
    """What later add-ons may need: a part of Moonraker, a service off, measured values"""
    b = Box()
    p = b.pkg + '/manifest.json'; m = json.load(open(p)); was = json.dumps(m)
    shutil.copytree(b.pkg + '/add-ons/maintenance', b.pkg + '/add-ons/extra')
    for old, new in (('maintenance.cfg', 'extra.cfg'), ('maintenance.py', 'extra_part.py')):
        os.rename(b.pkg + '/add-ons/extra/' + old, b.pkg + '/add-ons/extra/' + new)
    open(b.pkg + '/add-ons/extra/extra.cfg', 'w').write('[extra]\n')
    files = ['extra.cfg', 'extra_part.py']
    m['add_ons']['extra'] = dict(
        title='x', kind='trial', files=files, to={'extra_part.py': 'moonraker/moonraker/components'},
        sha256={f: m1d.sha(open(b.pkg + '/add-ons/extra/' + f, 'rb').read()) for f in files},
        moonraker=['[extra_part]'], services_off=['collector'], saved=['extra.saved'],
        save_config=[dict(file='extra.saved', section='input_shaper', now='applied', before='before')])
    m['order'].append('extra'); json.dump(m, open(p, 'w'))
    conf = '[server]\npassword: secret\n'; open(b.c + 'moonraker.conf', 'w').write(conf)
    b.no('no folder', 'install', '--with', 'extra')
    os.makedirs(b.home + '/moonraker/moonraker/components')
    # A stand-in for systemctl that remembers
    open(b.d + '/on', 'w').write('enabled active')
    open(b.d + '/systemctl', 'w').write('''#!/bin/sh
cd %s; case $1 in
is-enabled) grep -q enabled on;; is-active) grep -qw active on;;
enable) echo "enabled $(cat on)" > on;; disable) sed -i s/enabled//g on;;
start) echo "$(cat on) active" > on;; stop) sed -i s/active//g on;; restart) echo $2 >> restarts;;
esac''' % b.d); os.chmod(b.d + '/systemctl', 0o755)
    service = lambda: open(b.d + '/on').read().split()
    text = open(b.c + 'printer.cfg').read()
    clean = b.all()
    # Klipper doesn't start with it: all of it goes back
    Moon.starts = ['error', 'ready']; assert b.run('install', '--with', 'extra', '--restart') != 0
    assert b.all() == clean and set(service()) == {'enabled', 'active'}, (b.out, service())
    b.ok('install', '--with', 'extra')
    assert open(b.c + 'moonraker.conf').read() == '[extra_part]\n\n' + conf and not service()
    assert os.path.exists(b.home + '/moonraker/moonraker/components/extra_part.py')
    b.ok('install')
    key, value = re.search(r'#\*# \[input_shaper\]\n#\*# (\w+) = (.*)\n', text).groups()
    # A later package without this part still takes it out
    open(p, 'w').write(was); b.ok('uninstall'); json.dump(m, open(p, 'w'))
    now = b.all()
    assert set(service()) == {'enabled', 'active'} and {k for k in now} == {k for k in clean}
    assert now['printer_data/config/moonraker.conf'] == clean['printer_data/config/moonraker.conf']
    # No copy of a password stays behind
    assert not [k for k, v in b.all(True).items() if b'password: secret' in v and 'state' in k]
    for keep in (True, False):       # the value goes back, unless measured again since
        b.ok('install', '--with', 'extra')
        b.edit(b.c + 'printer.cfg', '#*# %s = %s' % (key, value), '#*# %s = %s' % (key, 77 if keep else 78))
        json.dump(dict(applied={key: '77'}, before={key: value}), open(b.c + 'extra.saved', 'w'))
        b.ok('uninstall'); got = open(b.c + 'printer.cfg').read()
        assert got == (text if keep else text.replace('%s = %s' % (key, value), key + ' = 78')), keep
        open(b.c + 'printer.cfg', 'w').write(text)
def fetch_box(web=True):
    """A printer with Klipper's Python, and a small stand-in for the software of others"""
    b = Box()
    os.makedirs(b.home + '/klippy-env/bin')
    os.symlink(sys.executable, b.home + '/klippy-env/bin/python')
    folder = b.pkg + '/add-ons/noise_cancelling/'
    man = json.load(open(b.pkg + '/manifest.json'))
    a = man['add_ons']['noise_cancelling']; x = a['fetch']
    b.x, b.dest = x, b.home + '/' + x['to'] + '/'
    base = {'__init__.py': b'one\ntwo\nthree\n', 'same.py': b'same\n'}
    b.archive = b.d + '/' + x['name']
    with tarfile.open(b.archive, 'w:gz') as tar:
        for n, data in dict(base, **{'../../evil.py': b'evil'}).items():
            m = tarfile.TarInfo(x['inside'] + n); m.size = len(data)
            tar.addfile(m, io.BytesIO(data))
    ours = {'changes.patch': b'Text first\n--- original/__init__.py\n+++ m1d/__init__.py\n'
                             b'@@ -1,3 +1,4 @@\n one\n-two\n+# M1D\n+2\n three\n',
            'new.py': b'new = 1\n', 'start_values.json': b'{}\n', 'try_it.py':
            b'import sys\nassert open(sys.argv[2] + "/phase_correction/new.py").read()\n'
            b'open(sys.argv[2] + "/phase_correction/helper.so", "w").write("built")\n'}
    for n, data in ours.items():
        open(folder + n, 'wb').write(data)
    x['original'], x['new'] = sorted(base), ['new.py']
    b.want = {'__init__.py': b'one\n# M1D\n2\nthree\n', 'same.py': b'same\n', 'new.py': b'new = 1\n'}
    x['sha256'] = {n: m1d.sha(data) for n, data in b.want.items()}
    x['ours'] = {n: m1d.sha(data) for n, data in ours.items()}
    x['url'] = 'file://' + b.archive if web else 'http://127.0.0.1:9/nothing'
    for n in a['needs']:
        os.makedirs(os.path.dirname(b.home + '/' + n), exist_ok=True)
        open(b.home + '/' + n, 'a').close()
        a['needs'][n] = m1d.sha(open(b.home + '/' + n, 'rb').read())
    b.man = man
    b.save = lambda: json.dump(man, open(b.pkg + '/manifest.json', 'w'))
    b.save()
    b.there = lambda: {n: open(b.dest + n, 'rb').read() for n in os.listdir(b.dest)
                       if n != '__pycache__'} if os.path.isdir(b.dest) else None
    return b
def t_fetched():
    b = fetch_box(); clean = b.all()
    b.ok('install'); assert 'Downloading' in b.out and 'OK  noise_cancelling' in b.out, b.out
    assert b.there() == dict(b.want, **{'helper.so': b'built'}), b.there()
    assert not glob.glob(b.d + '/**/evil.py', recursive=True)
    assert 'noise_cancelling.cfg' in open(b.c + 'm1d-unleashed/upgrades.cfg').read()
    results = b.c + 'phase_correction/'
    assert os.listdir(results) == ['start_values.json'], 'a new printer must not have a calibration'
    b.ok('check'); assert 'All files are in place' in b.out, b.out
    # Again without internet: what is in stays
    os.remove(b.archive)
    b.ok('install'); assert 'Downloading' not in b.out and b.there()['new.py'], b.out
    # Damaged, or gone after a firmware update: from the copy on the printer
    b.edit(b.dest + 'same.py', 'same', 'other')
    b.ok('check'); assert 'phase_correction/same.py was changed' in b.out, b.out
    b.ok('install'); assert 'Downloading' not in b.out and b.there()['same.py'] == b'same\n', b.out
    shutil.rmtree(b.dest)
    b.ok('install'); assert b.there()['same.py'] == b'same\n'
    open(results + 'profile.json', 'w').write('measured')
    open(results + 'calibration-1.json', 'w').write('report')
    # Left out: its files go, the calibration stays
    b.ok('install', '--without', 'noise_cancelling')
    assert b.there() is None and os.path.exists(results + 'profile.json')
    b.ok('install', '--with', 'noise_cancelling'); assert b.there()
    b.ok('uninstall'); assert 'complete' in b.out and b.all() == clean, set(b.all()) ^ set(clean)
    assert not os.path.exists(b.dest) and not os.path.exists(results)
    # The calibration comes back with the next install
    b.ok('install'); assert open(results + 'profile.json').read() == 'measured'
    b.ok('uninstall'); assert b.all() == clean
def t_fetch_fails():
    skipped = lambda: (b.there() is None and 'NOTE: left out noise_cancelling' in b.out
                       and 'noise_cancelling' not in open(b.c + 'm1d-unleashed/upgrades.cfg').read()
                       and 'OK  faster_swap' in b.out)
    b = fetch_box(web=False)
    b.no("couldn't be downloaded", 'install', '--with', 'noise_cancelling')
    b.ok('install'); assert skipped() and "couldn't be downloaded" in b.out, b.out
    # By hand from another computer
    os.makedirs(b.pkg + '/downloads'); shutil.copy(b.archive, b.pkg + '/downloads/')
    b.ok('install'); assert b.there() and 'Downloading' not in b.out, b.out
    b = fetch_box()
    data = open(b.archive, 'rb').read()
    for bad in (data[:-30], b'<html>no</html>', b''):       # cut off, a login page, empty
        open(b.archive, 'wb').write(bad)
        b.ok('install'); assert skipped() and "isn't the version" in b.out, b.out
    with tarfile.open(b.archive, 'w:gz') as tar:            # someone changed the original
        for n, d in (('__init__.py', b'one\ntwo\nthree\nbad\n'), ('same.py', b'same\n')):
            m = tarfile.TarInfo(b.x['inside'] + n); m.size = len(d); tar.addfile(m, io.BytesIO(d))
    b.ok('install'); assert skipped() and "isn't the version" in b.out, b.out
    b = fetch_box()                                         # doesn't run in Klipper's Python
    p = b.pkg + '/add-ons/noise_cancelling/try_it.py'
    open(p, 'w').write('raise SystemExit("no numpy")')
    b.x['ours']['try_it.py'] = m1d.sha(open(p, 'rb').read()); b.save()
    b.ok('install'); assert skipped() and 'no numpy' in b.out, b.out
    b = fetch_box(); os.remove(b.home + '/klippy-env/bin/python')
    b.ok('install'); assert skipped() and "own Python isn't" in b.out, b.out
    b = fetch_box()                                         # Sovol changed what it works with
    open(b.home + '/' + sorted(b.man['add_ons']['noise_cancelling']['needs'])[0], 'a').write('#')
    b.ok('install'); assert skipped() and "wasn't made for" in b.out, b.out
def t_fetch_fails_in_update():
    """A new version of a part that works now, and no internet: nothing is taken away"""
    for bad in (None, b'<html>no</html>'):
        b = fetch_box(); b.ok('install'); assert b.there()
        shutil.rmtree(b.c + '../../m1d-unleashed-state/downloads', ignore_errors=True)
        p = b.pkg + '/add-ons/noise_cancelling/new.py'
        open(p, 'w').write('new = 2\n')
        b.x['ours']['new.py'] = b.x['sha256']['new.py'] = m1d.sha(b'new = 2\n')
        b.man['version'] = '99.0.0'; b.save()
        good = open(b.archive, 'rb').read()
        os.remove(b.archive) if bad is None else open(b.archive, 'wb').write(bad)
        before = b.all()
        b.no('Nothing was changed', 'install'); assert b.all() == before, set(b.all()) ^ set(before)
        open(b.archive, 'wb').write(good)
        b.ok('install'); assert b.there()['new.py'] == b'new = 2\n', b.out
def t_fetch_not_ours():
    """The original, put there by the owner, stays as it is"""
    for link in (False, True):
        b = fetch_box()
        real = b.home + '/theirs' if link else b.dest[:-1]
        os.makedirs(real); open(real + '/__init__.py', 'w').write('one\ntwo\nthree\n')
        if link:
            os.symlink(real, b.dest[:-1])
        clean = b.all()
        b.ok('install'); assert "isn't from this package" in b.out, b.out
        b.ok('uninstall'); assert b.all() == clean and os.path.islink(b.dest[:-1]) == link
def t_fetch_by_hand():
    """Installed by hand before, with a calibration: that stays"""
    b = fetch_box(); os.makedirs(b.dest); os.makedirs(b.c + 'phase_correction')
    open(b.dest + '__init__.py', 'w').write('# M1D old\n'); open(b.dest + 'old.py', 'w').write('x')
    open(b.c + 'phase_correction/profile.json', 'w').write('measured')
    cfg = open(b.pkg + '/add-ons/noise_cancelling/noise_cancelling.cfg').read()
    open(b.c + 'phase_correction.cfg', 'w').write(cfg.replace('fade_start: 90', 'fade_start: 80'))
    b.edit(b.c + 'printer.cfg', '[include ', '[include phase_correction.cfg]\n[include ')
    b.ok('install')
    assert set(b.there()) == set(b.want) | {'helper.so'}
    assert not os.path.exists(b.c + 'phase_correction.cfg')
    assert '[include phase_correction.cfg]' not in open(b.c + 'printer.cfg').read()
    assert 'fade_start: 80' in open(b.c + 'm1d-unleashed/noise_cancelling.cfg').read()
    assert open(b.c + 'phase_correction/profile.json').read() == 'measured'
    b.ok('uninstall'); assert not os.path.exists(b.dest) and 'complete' in b.out, b.out
def t_fetch_reversed():
    b = fetch_box(); clean = b.all(); Moon.starts = ['error', 'ready']
    assert b.run('install', '--restart') != 0 and 'reversed' in b.out, b.out
    assert b.all() == clean and not os.path.exists(b.dest), set(b.all()) ^ set(clean)

def t_dropped_part():
    # A later package without a part that this one installed
    b = Box(); clean = b.all(); b.ok('install', '--with', 'maintenance')
    p = b.pkg + '/manifest.json'; m = json.load(open(p))
    m['order'].remove('maintenance'); del m['add_ons']['maintenance']; json.dump(m, open(p, 'w'))
    b.ok('uninstall'); assert b.all() == clean
def t_screen():
    b = Box(); clean = b.all(); b.ok('install')
    root = b.d + '/root'
    def pages():
        for d in ('/opt/m1d-screen/screen', '/etc/systemd/system/sovol_ui.service.d'):
            os.makedirs(root + d)
        for f in ('/opt/sovol_ui', '/opt/sovol_ui_m1d', '/opt/m1d-screen/start.sh',
                  '/etc/systemd/system/sovol_ui.service.d/m1d-screen.conf'):
            open(root + f, 'w').write('x')
    pages(); Moon.database = dict(colours='grey', quiet=1)
    os.rename(b.pkg + '/touchscreen', b.pkg + '/away'); b.no('folder touchscreen/', 'uninstall')
    os.rename(b.pkg + '/away', b.pkg + '/touchscreen')
    b.ok('uninstall')
    left = [os.path.join(d, f) for d, _, fs in os.walk(root) for f in fs]
    assert left == [root + '/opt/sovol_ui'], left
    assert not Moon.database and b.all() == clean
    assert json.load(open(b.home + STATE + 'yours/m1d_screen.json'))['colours'] == 'grey'
def t_choices_come_back():
    """Uninstall and install again: the choices made on the touchscreen are there, once"""
    b = Box(); b.ok('install'); page = b.d + '/root/opt/m1d-screen/start.sh'
    os.makedirs(os.path.dirname(page), exist_ok=True); open(page, 'w').write('x')
    v = b.c + 'saved_variables.cfg'; own = open(v).read()
    open(v, 'a').write("head_maker_t3 = 'Sunlu'\n")
    Moon.database = {'colours': 'dark', 'once': 1, 'region': 'UK'}
    b.ok('uninstall'); assert not Moon.database and open(v).read() == own
    b.ok('install')
    assert "head_maker_t3 = 'Sunlu'" in open(v).read()
    assert Moon.database == {'colours': 'dark', 'region': 'UK'}, Moon.database
    del Moon.database['region']; b.ok('install')
    assert Moon.database == {'colours': 'dark'}, Moon.database
    b.factory(); b.ok('install'); assert Moon.database == {'colours': 'dark'}, Moon.database
def t_compiled():
    b = Box(); b.ok('install'); d = b.k + 'extras/__pycache__/'; os.makedirs(d)
    for n in ('quick_change', 'sovols_own'):
        open(d + n + '.cpython-311.pyc', 'w').write('x')
    b.ok('uninstall'); assert os.listdir(d) == ['sovols_own.cpython-311.pyc']
def t_write_fails():
    b = Box(); clean = b.all()
    # A folder in the way of one of the last files
    os.makedirs(b.home + '/m1d-unleashed-state/state.json.new')
    assert b.run('install') != 0 and 'put back' in b.out, b.out
    assert b.all() == clean

def t_power_cut():
    # The power goes off after every possible number of written files. Klipper's files
    # must fit together, and the next install must put everything right
    b = Box(); b.ok('install'); good = b.all(); b.ok('undo'); clean = b.all()
    code = ("import sys,os;sys.path.insert(0,%r);sys.argv=['m1d.py','install','--no-screen'];import m1d;"
            "w=m1d.write;n=[int(os.environ['CUT'])]\n"
            "def f(*a):\n n[0]-=1\n if n[0]<0:os._exit(9)\n w(*a)\n"
            "m1d.write=f;m1d.main()") % (b.pkg,)
    env = dict(os.environ, M1D_HOME=b.home, M1D_MOONRAKER='http://127.0.0.1:%d' % PORT)
    cut = 0
    while True:
        r = subprocess.run([sys.executable, '-B', '-c', code], env=dict(env, CUT=str(cut)),
                           stdout=subprocess.DEVNULL)
        macro = open(b.c + 'Macro.cfg').read()
        for f in ('Macro.cfg', 'printer.cfg'):
            for inc in re.findall(r'^\[include (m1d-unleashed/.*)\]', open(b.c + f).read(), re.M):
                for sub in re.findall(r'^\[include (.*)\]', open(b.c + inc).read(), re.M):
                    assert os.path.exists(b.c + 'm1d-unleashed/' + sub), (cut, sub)
        if r.returncode == 0:
            break
        assert r.returncode == 9
        b.ok('install'); assert b.all() == good, cut
        b.ok('undo'); assert b.all() == clean, cut
        cut += 3
    assert cut > 40, cut

def t_no_room():
    b = Box(); b.env = dict(M1D_ROOM='999999999')
    b.no('are free on the disk', 'install')
    b.env = {}; b.ok('install'); good = b.all()
    b.env = dict(M1D_ROOM='999999999'); b.ok('uninstall'); assert b.all() != good

def t_disk_full():
    """Writing fails after every possible number of files: the installer takes back what
    it did, or the next run puts it right. Never a crash without a message"""
    b = Box(); clean = b.all(); b.ok('install'); good = b.all(); b.ok('undo')
    for command, start, end in (('install', clean, good), ('uninstall', good, clean)):
        count = undone = 0
        while True:
            if start is good:
                b.ok('install')
            code = ("import sys,errno;sys.path.insert(0,%r);sys.argv=['m1d.py',%r,'--no-screen'];import m1d;"
                    "w=m1d.write;n=[%d]\n"
                    "def f(*a):\n n[0]-=1\n if n[0]==-1:raise OSError(errno.ENOSPC,'No space left')\n w(*a)\n"
                    "m1d.write=f;m1d.main()") % (b.pkg, command, count)
            env = dict(os.environ, M1D_HOME=b.home, M1D_MOONRAKER='http://127.0.0.1:%d' % PORT,
                       M1D_ROOT=b.d + '/root', M1D_VERSION_FILE=b.d + '/version')
            r = subprocess.run([sys.executable, '-B', '-c', code], env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            text = r.stdout.decode(); now = b.all()
            if r.returncode == 0:
                assert now == end, (command, count)
                break
            assert 'Traceback' not in text and 'No space left' in text, (command, count, text)
            undone += now == start
            b.ok(command); assert b.all() == end, (command, count)
            if start is clean:
                b.ok('uninstall'); assert b.all() == clean, (command, count)
            count += 3
        assert count > (40 if start is clean else 0), (command, count)
        assert undone, command

def cut_after(b, count, command):
    """Runs a command and switches the power off after so many files. True if it ended"""
    code = ("import sys,os;sys.path.insert(0,%r);sys.argv=['m1d.py',%r,'--no-screen'];import m1d;"
            "n=[%d]\n"
            "def cut(w):\n def f(*a):\n  n[0]-=1\n  if n[0]<0:os._exit(9)\n  w(*a)\n return f\n"
            "m1d.write=cut(m1d.write);os.remove=cut(os.remove);m1d.main()") % (b.pkg, command, count)
    env = dict(os.environ, M1D_HOME=b.home, M1D_MOONRAKER='http://127.0.0.1:%d' % PORT,
               M1D_ROOT=b.d + '/root', M1D_VERSION_FILE=b.d + '/version')
    r = subprocess.run([sys.executable, '-B', '-c', code], env=env, stdout=subprocess.DEVNULL)
    assert r.returncode in (0, 9)
    return r.returncode == 0
def t_power_cut_backup():
    b = Box(); mine = b.k + 'extras/quick_change.py'; open(mine, 'w').write('# mine')
    clean = b.all(); cut = 0
    while cut < 60:
        shutil.rmtree(b.home + STATE, ignore_errors=True)
        cut_after(b, cut, 'install')
        b.ok('install'); o = m1d.Backup(b.home + STATE + 'original/')
        assert not o.damaged(), cut
        for f in m1d.SOVOL_FILES:
            assert o.data('printer_data/config/' + f) == clean['printer_data/config/' + f], (cut, f)
        b.ok('uninstall'); assert b.all() == clean, cut
        cut += 1 if cut < 20 else 5
def t_power_cut_private():
    # moonraker.conf can hold a password. After a power cut nobody else can read our copy of it,
    # and the next run removes it
    b = Box(); os.makedirs(b.home + '/moonraker/moonraker/components')
    open(b.c + 'moonraker.conf', 'w').write('[server]\npassword: hidden-7391\n\n[authorization]\n'); state = b.home + STATE
    copies = lambda: [f for d, _, fs in os.walk(state) for f in (d + '/' + x for x in fs)
                      if b'hidden-7391' in open(f, 'rb').read()]
    cut = seen = 0
    while True:
        shutil.rmtree(state, ignore_errors=True); done = cut_after(b, cut, 'install')
        if os.path.exists(state):
            assert os.stat(state).st_mode & 0o777 == 0o700, cut
        seen += bool(copies())
        b.ok('install'); assert not copies(), cut
        if done:
            break
        b.ok('uninstall'); assert not copies(), cut
        cut += 4
    assert cut > 40 and seen, (cut, seen)
def t_power_cut_uninstall():
    b = Box(); clean = b.all(); cut = 0
    while True:
        b.ok('install')
        if cut_after(b, cut, 'uninstall'):
            break
        b.ok('uninstall'); assert b.all() == clean, cut
        cut += 4
    assert cut > 30 and b.all() == clean

SERVER = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Moon)
PORT = SERVER.server_address[1]
threading.Thread(target=SERVER.serve_forever, daemon=True).start()
FAILED, MEASURED = [], ('t_lost_measurements', 't_backup', 't_more')
with open(SRC + '/config/printer.cfg') as f:
    CALIBRATED = '#*# [tool T1]' in f.read()
for name, test in list(globals().items()):
    if name.startswith('t_') and (len(sys.argv) < 3 or name in sys.argv[2:]):
        if name in MEASURED and not CALIBRATED:
            print('--  ' + name + ' needs a calibrated printer'); continue
        try:
            test()
        except Exception:
            if PRETEND:
                raise
            # Sovol's files: go on, to see all that is different at once
            FAILED.append(name); print('FAILED ' + name + '\n' + traceback.format_exc()[-700:], flush=True)
            continue
        print('OK  ' + name[2:].replace('_', ' '), flush=True)
if FAILED:
    sys.exit('%d FAILED: %s' % (len(FAILED), ', '.join(FAILED)))
