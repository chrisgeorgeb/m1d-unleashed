#!/usr/bin/env python3
"""M1D Unleashed: installer for the Sovol M1D. Run it on the printer.

    python3 m1d.py check      look only: what is installed, does this printer fit
    python3 m1d.py install    install the upgrades and the touchscreen pages, update them, or
                              put them back after a firmware update
    python3 m1d.py uninstall  take everything out, the touchscreen pages too, and
                              check the result against the backup
    python3 m1d.py save       back up your settings, before a firmware update
    python3 m1d.py reports    show if reports are sent, and those that wait. Add on
                              or off to change it

The first install makes a backup of the files as they were. It is never replaced.

Add to install or uninstall:
    --restart          restart Klipper afterwards and see that it starts. If it
                       doesn't start after an install, the install is reversed.
Add to install:
    --without NAME     leave this add-on out (may be given more than once)
    --with NAME        put an add-on back that you left out. --with all puts all back
    --from FILE        take your settings from this backup (m1d-settings-backup.tar.gz).
                       Without it, the newest one on the printer is used if it is needed
    --shaper           put measured vibration values back that a firmware update removed
    --reports WHICH    send reports, on or off. Without it,
                       your last choice stays. If there is none, you are asked on a
                       terminal, and anywhere else they stay off
    --no-screen        without the touchscreen pages. The update from the touchscreen uses it
Add to uninstall:
    --original         if our changes can't be taken out of Macro.cfg: use the Macro.cfg
                       and the upper part of printer.cfg from the backup

Everything is checked before the first file is written. Nothing is changed during a
print, or if Sovol's own files are a version that this package doesn't know."""
import argparse, collections, glob, hashlib, importlib.util, io, json, os, re, shutil, subprocess, sys
import tarfile, tempfile, time
import urllib.request, urllib.error, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.environ.get('M1D_HOME', '/home/sovol')
MOONRAKER = os.environ.get('M1D_MOONRAKER', 'http://127.0.0.1:7125')
KLIPPY = HOME + '/klipper/klippy/'
CONFIG = HOME + '/printer_data/config/'
OURS = CONFIG + 'm1d-unleashed/'
STATE = HOME + '/m1d-unleashed-state/'
YOURS = STATE + 'yours/'                # the owner's settings, as last seen
PACKAGE = STATE + 'package'             # this package, for an update from the touchscreen
DOWNLOADS = STATE + 'downloads/'        # software of others that a part builds on, as fetched
DOWNLOAD_PAUSE = float(os.environ.get('M1D_DOWNLOAD_PAUSE', 5))     # seconds before another try
KLIPPY_PYTHON = os.environ.get('M1D_PYTHON', HOME + '/klippy-env/bin/python')
FACTORY = HOME + '/patch/config/'      # Sovol's own copies, replaced by each update
VERSION_FILE = os.environ.get('M1D_VERSION_FILE', '/usr/local/etc/sovol_app.ini')
SOVOL_FILES = ['Macro.cfg', 'nozzle_changer.cfg', 'extruder.cfg', 'flexible_extruder.cfg',
               'nozzle_heater.cfg', 'auxiliary_feed.cfg', 'printer.cfg']
INCLUDE = '[include m1d-unleashed/upgrades.cfg]'
# Our parts of Macro.cfg are read by Macro.cfg itself, so that it also works if Sovol's
# check at startup puts the factory printer.cfg back
MACRO_LINE = '[include m1d-unleashed/macro_parts.cfg]\n'
MARKER = '#*# <'
# In the backup next to the files above. We don't change these, except our own values in
# saved_variables.cfg. Files that can hold a password or a token stay out of it
ALSO = ['saved_variables.cfg', 'shell_command.cfg', 'timelapse.cfg', 'user_config.cfg',
        'chamber_hot.cfg']
ROOM = int(os.environ.get('M1D_ROOM', '50'))      # MB, more than an install writes
MOONRAKER_CONF = CONFIG + 'moonraker.conf'
# The touchscreen pages have their own installer. These are what it puts on the printer
ROOT = os.environ.get('M1D_ROOT', '')
SCREEN = [ROOT + '/etc/systemd/system/sovol_ui.service.d/m1d-screen.conf',
          ROOT + '/opt/sovol_ui_m1d', ROOT + '/opt/m1d-screen']
SCREEN_TOOL = HERE + '/touchscreen/install.py'
# The page for the Device tab of the slicer. Its own installer adds a marked block to the web
# server's file, which is not in Sovol's config folder
PAGE_TOOL = HERE + '/device-page/install.py'
PAGE_SITE = ROOT + '/etc/nginx/sites-available/mainsail'
PAGE_MARK = '# m1d-device begin'
SCREEN_DATA = 'm1d_screen'             # its name in Moonraker's database
SCREEN_VARIABLES = (['head_maker_t%d' % n for n in range(7)] + ['head_type_t%d' % n for n in range(7)]
                    + ['head_makers_own'])
# What we put back of those choices. The others are results or a job that was under way
SCREEN_CHOICES = ['colours', 'dark', 'own_colours', 'region', 'quiet', 'flow_by_filament',
                  'home_times', 'job_times', 'my_filaments', 'quiet_hours', 'makes_first', 'own_types',
                  'sovol_updates']
# Our values in Sovol's saved_variables.cfg that are settings. The others say what the
# printer was doing
KEEP_VARIABLES = SCREEN_VARIABLES
# By hand, before there was a package, Macro.cfg had this section
BY_HAND = '[gcode_macro _FILAMENT_CHECK]'
SYSTEMCTL = os.environ.get('M1D_SYSTEMCTL', 'systemctl')
# Sovol's firmware update replaces its settings files, so nothing of ours is loaded after it.
# These units aren't in its package. They start the kept copy of m1d_update.py: when that
# package was installed, and once an hour. It ends at once if there is nothing to put back
UNIT_FOLDER = ROOT + '/etc/systemd/system/'
UNITS = {
    'm1d-firmware.service': """[Unit]
Description=M1D Unleashed: put the upgrades back after a firmware update by Sovol
After=klipper.service moonraker.service sovol_app.service
ConditionPathExists=%(file)s
[Service]
User=sovol
Nice=10
ExecStart=/usr/bin/python3 -I -B %(file)s after
""" % {'file': PACKAGE + '/add-ons/m1d_update/m1d_update.py'},
    'm1d-firmware.path': """[Unit]
Description=M1D Unleashed: notice a firmware update by Sovol
[Path]
PathChanged=/var/lib/dpkg/info/mp5905-client.list
[Install]
WantedBy=multi-user.target
""",
    'm1d-firmware.timer': """[Unit]
Description=M1D Unleashed: look if the upgrades must be put back
[Timer]
OnBootSec=4min
OnUnitInactiveSec=1h
[Install]
WantedBy=timers.target
"""}
STARTERS = ['m1d-firmware.path', 'm1d-firmware.timer']
START_WAIT = float(os.environ.get('M1D_START_WAIT', '120'))

class Stop(Exception):
    pass

class NoDownload(Stop):
    """The software of others didn't arrive. Another try can work"""

def sha(data):
    return hashlib.sha256(data).hexdigest()

# ---- Klipper configuration text ----

def split(text):
    """[[section name or None, [lines]], ...]. Joined again, it is the same text."""
    out = [[None, []]]
    for line in text.splitlines(True):
        m = re.match(r'\[([^\]]+)\]', line)
        if m:
            out.append([m.group(1).strip(), []])
        out[-1][1].append(line)
    return out

def macro_key(name):
    # Klipper ignores capitals in macro names
    if name and re.match(r'(gcode_macro|delayed_gcode|homing_override)\b', name):
        return ' '.join(name.lower().split())

def fingerprint(lines):
    # Comments, empty lines and spaces at line ends don't count
    keep = [l.rstrip() for l in lines if l.strip() and not l.strip().startswith('#')]
    if macro_key(lines[0].strip('[]\r\n ')) == 'gcode_macro _global_var':
        # Owners may change the values in this one. The names have to be there
        keep = [re.split('[:=]', l)[0].strip() for l in keep]
    return sha('\n'.join(keep).encode('utf-8', 'surrogateescape'))[:20]

def options(text):
    """{(section, option): value} of the settings that fit on one line"""
    out = {}
    for name, lines in split(text):
        for line in lines[1:] if name else []:
            m = re.match(r'([A-Za-z_][A-Za-z_0-9]*)\s*[:=]\s*(.*?)\s*$', line)
            if m and m.group(1) in ('gcode', 'command'):
                break
            if m and m.group(2) and m.group(1) not in ('description', 'rename_existing'):
                out[name.lower(), m.group(1)] = m.group(2)
    return out

def set_option(text, section, option, value):
    secs = split(text)
    for name, lines in secs:
        if name and name.lower() == section:
            for i, line in enumerate(lines):
                if re.match(re.escape(option) + r'\s*[:=]', line):
                    end = line[len(line.rstrip('\r\n')):]
                    lines[i] = '%s: %s%s' % (option, value, end)
                    return ''.join(''.join(s[1]) for s in secs)
    return text

# ---- The patch. An ordinary unified diff, except that each part names its section
# and must match that section exactly. There is no guessing where a part belongs. ----

def make_patch(old, new):
    import difflib
    out = ['--- Macro.cfg from Sovol\n', '+++ Macro.cfg with M1D Unleashed\n']
    a_at = b_at = 0
    for (name, a), (_, b) in zip(old, new):
        if a != b:
            for h in difflib.SequenceMatcher(None, a, b, False).get_grouped_opcodes(3):
                a1, a2, b1, b2 = h[0][1], h[-1][2], h[0][3], h[-1][4]
                out.append('@@ -%d,%d +%d,%d @@ [%s] line %d, then %d\n'
                           % (a_at + a1 + 1, a2 - a1, b_at + b1 + 1, b2 - b1, name, a1, b1))
                for tag, i1, i2, j1, j2 in h:
                    if tag == 'equal':
                        out += [' ' + l for l in a[i1:i2]]
                    else:
                        out += ['-' + l for l in a[i1:i2]] + ['+' + l for l in b[j1:j2]]
        a_at += len(a)
        b_at += len(b)
    if not all(l.endswith('\n') for l in out):
        raise ValueError('a patched section has no line end')
    return ''.join(out)

def read_patch(patch):
    hunks = []
    for line in patch.splitlines(True)[2:]:
        m = re.match(r'@@ .* @@ \[(.*)\] line (\d+), then (\d+)$', line)
        if m:
            hunks.append((m.group(1), int(m.group(2)), int(m.group(3)), [], []))
        else:
            if line[0] in ' -':
                hunks[-1][3].append(line[1:])
            if line[0] in ' +':
                hunks[-1][4].append(line[1:])
    return hunks

def apply_patch(text, patch, reverse=False):
    secs = split(text)
    todo = collections.OrderedDict()
    for name, a_at, b_at, a, b in read_patch(patch):
        todo.setdefault(name, []).append((b_at, b, a) if reverse else (a_at, a, b))
    for name, hunks in todo.items():
        found = [s for s in secs if s[0] == name]
        if len(found) != 1:
            raise Stop("Macro.cfg has %d sections [%s], not 1" % (len(found), name))
        lines = found[0][1]
        for at, old, new in reversed(hunks):
            if lines[at:at + len(old)] != old:
                raise Stop("[%s] in Macro.cfg has other lines than expected" % (name,))
            lines[at:at + len(old)] = new
    return ''.join(''.join(s[1]) for s in secs)

def patch_macro(text, patch):
    return MACRO_LINE + apply_patch(text, patch)

def unpatch_macro(text, patch):
    if text.count(MACRO_LINE) != 1:
        raise Stop("Macro.cfg doesn't have our include line exactly once")
    return apply_patch(text.replace(MACRO_LINE, ''), patch, reverse=True)

# ---- Files ----

def read(path):
    with open(path, 'rb') as f:
        return f.read().decode('utf-8', 'surrogateescape')

def private_folder():
    """Only the owner can read our folder: a run can put a copy of moonraker.conf in it"""
    os.makedirs(STATE, exist_ok=True)
    os.chmod(STATE, 0o700)

def remove_moonraker_copies():
    """moonraker.conf can hold a password, so no copy of it stays behind"""
    for f in glob.glob(STATE + 'backups/*' + MOONRAKER_CONF):
        os.remove(f)

def write(path, text):
    # Written next to the file first, so that a failure can't leave half a file
    if path.startswith(STATE):
        private_folder()
    path = os.path.realpath(path)
    data = text if isinstance(text, bytes) else text.encode('utf-8', 'surrogateescape')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path + '.new', 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(path):
            shutil.copystat(path, path + '.new')
        os.replace(path + '.new', path)
    except OSError:
        if os.path.isfile(path + '.new'):
            os.remove(path + '.new')
        raise

def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (IOError, OSError, ValueError):
        return default

def sovol_version():
    try:
        m = re.search(r'^firmware_version\s*=\s*(\S+)', read(VERSION_FILE), re.M)
        return m.group(1) if m else 'unknown'
    except (IOError, OSError):
        return 'unknown'

def sovol_package():
    """Firmware number and time of Sovol's last package. m1d_update.py compares them"""
    try:
        when = int(os.path.getmtime(ROOT + '/var/lib/dpkg/info/mp5905-client.list'))
    except OSError:
        when = 0
    return [sovol_version(), when]

def ask_moonraker(path, post=False, method=None, data=None):
    body = json.dumps(data).encode() if data is not None else b'' if post else None
    req = urllib.request.Request(MOONRAKER + path, data=body, method=method,
                                 headers={'Content-Type': 'application/json'} if data else {})
    with urllib.request.urlopen(req, timeout=10) as reply:
        return json.load(reply)['result']

def klipper_state():
    return ask_moonraker('/server/info').get('klippy_state', 'unknown')

def check_idle():
    try:
        state = klipper_state()
        # After a firmware update Klipper may not start at all. Then nothing prints.
        if state in ('error', 'shutdown', 'disconnected'):
            return
        if state != 'ready':
            raise Stop("Klipper is still starting. Try again in a minute.")
        job = ask_moonraker('/printer/objects/query?print_stats')
        job = job['status']['print_stats']['state']
    except Stop:
        raise
    except Exception as e:
        raise Stop("can't ask the printer whether it is printing (%s)" % (e,))
    if job in ('printing', 'paused'):
        raise Stop("a print is %s" % (job.replace('printing', 'running'),))

def main_config(text, add, old_names):
    # The line goes above the SAVE_CONFIG block. Below it, Sovol's check at startup
    # would put the factory printer.cfg back.
    drop = [INCLUDE] + ['[include %s]' % (f,) for f in old_names.values()]
    cut = text.find(MARKER)
    head, tail = (text, '') if cut < 0 else (text[:cut], text[cut:])
    lines = [l for l in head.split('\n') if l.strip() not in drop]
    if add:
        # Directly after the last include line, so below all of Sovol's
        places = [i for i, l in enumerate(lines) if l.startswith('[include ')]
        if not places:
            raise Stop("printer.cfg has no [include ...] lines")
        lines.insert(places[-1] + 1, INCLUDE)
    return '\n'.join(lines) + tail

# ---- What the package holds and what the printer has ----

def leftovers(pkg, names):
    """What these add-ons remembered. It is out of date once they have been away"""
    return [CONFIG + f for n in names for f in pkg.add_ons[n].get('forget', [])
            if os.path.exists(CONFIG + f)]

class Package:
    def __init__(self):
        self.manifest = load_json(HERE + '/manifest.json', None)
        if self.manifest is None:
            raise Stop("manifest.json is missing. Unpack the whole package again.")
        self.version = self.manifest['version']
        self.add_ons = self.manifest['add_ons']
        self.order = self.manifest['order']
        self.patch = self._get('patches/Macro.cfg.patch', self.manifest['patch_sha256'])
        self.files = {}
        for name in self.order:
            for f, want in self.add_ons[name]['sha256'].items():
                self.files[f] = self._get('add-ons/%s/%s' % (name, f), want)
        self.fetched = {n: Fetched(self, n) for n in self.order if 'fetch' in self.add_ons[n]}
        folder = HERE + '/sovol-versions/'
        self.known = [load_json(folder + f, {}) for f in sorted(os.listdir(folder))]
        if not all(self.known):
            raise Stop("a file in sovol-versions/ is damaged")
    def _get(self, name, want):
        try:
            with open(HERE + '/' + name, 'rb') as f:
                data = f.read()
        except (IOError, OSError):
            data = b''
        if sha(data) != want:
            raise Stop("%s is damaged or missing. Unpack the package again." % (name,))
        return data.decode('utf-8', 'surrogateescape')
    def path(self, f, state=None):
        """Where a file of ours goes. An add-on can name another folder under "to" """
        for a in self.add_ons.values():
            if f in a.get('to', {}):
                return HOME + '/%s/%s' % (a['to'][f], f)
        places = (state or {}).get('places', {})
        if f in places:
            return HOME + '/' + places[f]
        return (OURS if f.endswith('.cfg') else KLIPPY + 'extras/') + f
    def no_place(self, name):
        """Why an add-on for another program than Klipper can't go on this printer"""
        if name in self.fetched and self.fetched[name].no_place():
            return self.fetched[name].no_place()
        for f in self.add_ons[name].get('to', {}):
            if not os.path.isdir(os.path.dirname(self.path(f))):
                return "this printer has no folder " + os.path.dirname(self.path(f))
        for f, want in self.add_ons[name].get('needs', {}).items():
            try:
                with open(HOME + '/' + f, 'rb') as h:
                    found = sha(h.read())
            except (IOError, OSError):
                found = None
            if found != want:
                return "%s wasn't made for the %s on this printer" % (name, os.path.basename(f))
        for f, wanted in self.add_ons[name].get('needs_text', {}).items():
            try:
                text = '\n' + read(HOME + '/' + f)
            except (IOError, OSError):
                text = ''
            if not all(w in text for w in wanted):
                return "%s doesn't fit the %s on this printer" % (name, os.path.basename(f))
    def all_of(self, key, names=None):
        """One list of what the add-ons name under this key"""
        found = [x for n in (self.order if names is None else names)
                 for x in self.add_ons[n].get(key, [])]
        return [x for i, x in enumerate(found) if x not in found[:i]]
    def not_used(self, chosen):
        """Sovol's macros and files that only add-ons build on that aren't in"""
        used = set(u for n in chosen for u in self.add_ons[n].get('uses', []))
        return set(u for n in self.order for u in self.add_ons[n].get('uses', [])) - used
    def choose(self, with_, without):
        for n in with_ + without:
            if n not in self.add_ons:
                raise Stop("there is no add-on called %s" % (n,))
        for n in without:
            if self.add_ons[n]['kind'] not in ('option', 'trial'):
                raise Stop("%s can't be left out: the others build on it" % (n,))
        # Some build on another one. That comes along, or both stay out
        base = lambda n: self.add_ons[n].get('requires', [])
        wanted = set(with_) | set(b for n in with_ for b in base(n))
        chosen = [n for n in self.order if n not in without and
                  not set(base(n)) & set(without) and
                  (self.add_ons[n]['kind'] != 'trial' or n in wanted)]
        return chosen

class Printer:
    def __init__(self, pkg):
        if not os.path.isdir(KLIPPY + 'extras') or not os.path.isfile(CONFIG + 'printer.cfg'):
            raise Stop("this doesn't look like the printer")
        self.pkg = pkg
        self.state = load_json(STATE + 'state.json', {})
        self.config = {}
        for f in SOVOL_FILES:
            if not os.path.isfile(CONFIG + f):
                raise Stop("Sovol's file %s isn't there" % (f,))
            self.config[f] = read(CONFIG + f)
        self.macro_settings = {}
        self.macro_problem = None
        self.macro = self._sovol_macro()
    def _sovol_macro(self):
        """Sovol's own Macro.cfg, with our patch taken out if it is in"""
        now = self.config['Macro.cfg']
        # After a firmware update our settings in it are only in the last copy
        last = read(YOURS + 'Macro.cfg') if os.path.exists(YOURS + 'Macro.cfg') else ''
        source = last if not has_ours(now) and has_ours(last) else now
        for section, option in self.pkg.manifest['macro_settings']:
            value = options(source).get((section.lower(), option))
            if value is not None:
                self.macro_settings[section.lower(), option] = value
        if MACRO_LINE not in now:
            if BY_HAND in now:
                # An early version of these upgrades. Sovol keeps its own file here:
                if os.path.exists(FACTORY + 'Macro.cfg'):
                    return read(FACTORY + 'Macro.cfg')
                self.macro_problem = ("it holds an early version of these upgrades, and"
                                      " Sovol's own copy isn't in " + FACTORY)
            return now
        used = STATE + 'installed/Macro.cfg.patch'
        # Both, because a power cut may have stopped an update between two files
        patches = ([read(used)] if os.path.exists(used) else []) + [self.pkg.patch]
        shipped = {(s.lower(), o): v for s, o, v in self.state.get('macro_defaults', [])}
        for (s, o), v in shipped.items():
            now = set_option(now, s, o, v)
        for patch in patches:
            try:
                return unpatch_macro(now, patch)
            except Stop as e:
                problem = e
        self.macro_problem = ("%s, so our changes can't be taken out cleanly. If you"
                              " edited that part, put it back first" % (problem,))
        return now
    def differences(self, chosen):
        """What Sovol changed compared with every version this package knows, as far as
        these add-ons build on it"""
        skip = self.pkg.not_used(chosen)
        now = {'macros': {}, 'python': {}}
        self.texts = {}
        for f in SOVOL_FILES:
            text = self.macro if f == 'Macro.cfg' else self.config[f]
            for name, lines in split(text):
                key = macro_key(name)
                if key:
                    # The last one counts, as in Klipper
                    now['macros'][key] = fingerprint(lines)
                    self.texts[key] = f, ''.join(lines)
        names = set(n for k in self.pkg.known for n in k['python'])
        for n in names:
            if os.path.exists(KLIPPY + n):
                with open(KLIPPY + n, 'rb') as f:
                    now['python'][n] = sha(f.read())
        out = []
        for part in ('macros', 'python'):
            for n in sorted(set(n for k in self.pkg.known for n in k[part])):
                fits = [k[part].get(n) for k in self.pkg.known]
                if n not in skip and now[part].get(n) not in fits:
                    out.append((part, n, 'changed' if n in now[part] else 'missing'))
        self.now = now
        return out
    def report(self, diffs):
        """A text that can be sent to the makers. Only Sovol's macros, no settings."""
        out = ["M1D Unleashed %s, %s" % (self.pkg.version, time.strftime('%Y-%m-%d %H:%M')),
               "Sovol firmware %s" % (sovol_version(),),
               "Macro.cfg: %s" % (self.macro_problem or 'readable',)]
        out += ["%s %s: %s" % (p, n, w) for p, n, w in diffs]
        out += ['', json.dumps(self.now, indent=1, sort_keys=True)]
        for p, n, w in diffs:
            if n in self.texts:
                out += ['', '=== %s: %s' % self.texts[n]]
        path = STATE + 'report.txt'
        write(path, '\n'.join(out) + '\n')
        return path

def old_files(pkg):
    """Files of these upgrades that were installed by hand, directly in the config
    folder, before there was a package: {add-on: file name}"""
    out = {n: n + '.cfg' for n in pkg.order if os.path.exists(CONFIG + n + '.cfg')
           and pkg.add_ons[n]['kind'] != 'part'}
    for n in pkg.order:
        # Some had another file name then
        other = pkg.add_ons[n].get('old_name')
        if other and os.path.exists(CONFIG + other + '.cfg'):
            out[n] = other + '.cfg'
    return out

def has_ours(macro):
    return MACRO_LINE in macro or BY_HAND in macro

def owner_settings(pkg, printer, old):
    """Settings that the owner changed: {(file, section, option): value}"""
    out = {}
    for name in pkg.order:
        f = name + '.cfg'
        if f not in pkg.files:
            continue
        new = options(pkg.files[f])
        shipped = STATE + 'installed/' + f
        if os.path.exists(OURS + f):
            now = options(read(OURS + f))
            base = options(read(shipped)) if os.path.exists(shipped) else new
        elif name in old:
            now, base = options(read(CONFIG + old[name])), new
        elif os.path.exists(YOURS + f):
            # A firmware update removed them: the copy from the last install or backup
            now = options(read(YOURS + f))
            base = options(read(shipped)) if os.path.exists(shipped) else new
        elif pkg.add_ons[name]['kind'] == 'part':
            now, base = options(printer.config['Macro.cfg']), new
        else:
            continue
        for key, value in now.items():
            if key in new and key in base and value != base[key]:
                out[(f,) + key] = value
    return out

def macro_defaults(pkg):
    want = [(s.lower(), o) for s, o in pkg.manifest['macro_settings']]
    out = []
    for name, _, _, _, b in read_patch(pkg.patch):
        for line in b:
            for s, o in want:
                m = re.match(re.escape(o) + r'\s*:\s*(.*?)\s*$', line)
                if name.lower() == s and m:
                    out.append((s, o, m.group(1)))
    return out

# ---- The backup of the printer as it was ----

def above(text):
    """printer.cfg without the block of measured values at its end"""
    cut = text.find(MARKER)
    return text if cut < 0 else text[:cut]

def python_files():
    out = {}
    for d, _, names in os.walk(KLIPPY):
        for n in names:
            if n.endswith('.py'):
                with open(os.path.join(d, n), 'rb') as f:
                    out[os.path.relpath(os.path.join(d, n), KLIPPY)] = sha(f.read())
    return out

class Backup:
    """A folder with files/ (as under /home/sovol) and info.json. Once made, only read"""
    def __init__(self, folder):
        self.folder = folder
        self.info = load_json(folder + 'info.json', {})
    def data(self, name):
        with open(self.folder + 'files/' + name, 'rb') as f:
            return f.read()
    def text(self, f):
        return self.data(os.path.relpath(CONFIG + f, HOME)).decode('utf-8', 'surrogateescape')
    def damaged(self):
        out = [] if self.info else ['info.json']
        for name, want in self.info.get('files', {}).items():
            try:
                if sha(self.data(name)) != want:
                    out.append(name)
            except (IOError, OSError):
                out.append(name)
        return out
    def about(self):
        return "%s, Sovol firmware %s, in %s" % (
            self.info.get('made', '?'), self.info.get('firmware', '?'), self.folder)
    def same_sovol(self, printer):
        """Are Sovol's files still those of the backup? An owner may have edited some"""
        now, then = python_files(), self.info.get('python', {})
        known = set(n for k in printer.pkg.known for n in k['python'])
        return self.info.get('firmware') == sovol_version() and \
            not [n for n in known if n in then and now.get(n) != then[n]]
    def replaced(self):
        """The owner's files that had the name of one of ours"""
        return {HOME + '/' + n: self.data(n) for n in self.info.get('replaced', [])}

def newest_backup():
    # original/ first, then those with a date
    found = glob.glob(STATE + 'original/') + sorted(glob.glob(STATE + 'original-*/'))
    return Backup(found[-1]) if found else None

def make_backup(pkg, printer, old):
    """Copies the files that an install changes, before it does. The first copy is never
    replaced. Another one is made beside it if Sovol's files or yours are different ones
    when the package goes in again."""
    last = newest_backup()
    out = MACRO_LINE not in printer.config['Macro.cfg'] and not old   # nothing of ours is in
    texts = collections.OrderedDict()
    for f in SOVOL_FILES + ALSO:
        if os.path.isfile(CONFIG + f):
            texts[CONFIG + f] = read(CONFIG + f)
    texts[CONFIG + 'Macro.cfg'] = printer.macro
    texts[CONFIG + 'printer.cfg'] = main_config(printer.config['printer.cfg'], False, old)
    if last is not None and not last.damaged():
        same = above(last.text('printer.cfg')) == above(texts[CONFIG + 'printer.cfg']) and \
            last.text('Macro.cfg') == printer.macro and last.same_sovol(printer)
        if same or not out:
            return last.folder
    ours = set(pkg.path(f) for f in pkg.files)
    ours |= set(p for x in pkg.fetched.values() for p in x.installed())
    shipped = {pkg.path(f): sha(x.encode('utf-8', 'surrogateescape')) for f, x in pkg.files.items()}
    replaced = []
    for p in sorted(ours):
        if out and not printer.state and os.path.isfile(p):
            with open(p, 'rb') as f:
                data = f.read()
            if p in shipped and sha(data) != shipped[p]:
                texts[p] = data
                replaced.append(os.path.relpath(p, HOME))
    files = {os.path.relpath(p, HOME): x if isinstance(x, bytes) else
             x.encode('utf-8', 'surrogateescape') for p, x in texts.items()}
    info = dict(
        made=time.strftime('%Y-%m-%d %H:%M'), firmware=sovol_version(),
        files={n: sha(x) for n, x in files.items()}, replaced=replaced,
        python={n: h for n, h in python_files().items()
                if KLIPPY + n not in ours or os.path.relpath(KLIPPY + n, HOME) in replaced},
        # False: the upgrades were already in when this was made. Their changes were
        # taken out of the copies, so these are not files as they were found
        untouched=out)
    folder = STATE + ('original/' if last is None else
                      'original-%s/' % (time.strftime('%Y%m%d-%H%M%S'),))
    new = STATE + 'new-backup/'
    shutil.rmtree(new, ignore_errors=True)
    for n, x in files.items():
        write(new + 'files/' + n, x)
    write(new + 'README.txt', BACKUP_NOTE % (info['made'],))
    write(new + 'info.json', json.dumps(info, indent=1, sort_keys=True))
    if Backup(new).damaged():
        raise Stop("the backup can't be read back. Is the disk full?")
    os.rename(new, folder)
    return folder

BACKUP_NOTE = """Backup by M1D Unleashed, made on %s before an install.

files/ holds the files as they were, with their place under /home/sovol.
info.json holds their checksums, and those of Klipper's own Python files.

To go back, run "python3 m1d.py uninstall --restart" in the package. That keeps your
calibration of today. Don't copy printer.cfg back by hand: it holds the old calibration.
Don't change this folder. The names of files that you printed can be in it.
"""

class Fetched:
    """A part that is someone else's software with our changes. The package holds only the
    changes. The printer gets the original itself, always the same version of it"""
    def __init__(self, pkg, name):
        self.name, self.about = name, pkg.add_ons[name]['fetch']
        self.folder = HOME + '/' + self.about['to'] + '/'
        self.ours = {f: pkg._get('add-ons/%s/%s' % (name, f), want).encode('utf-8', 'surrogateescape')
                     for f, want in self.about['ours'].items()}
        # Files that go somewhere else: the values that a calibration starts from
        self.beside = {HOME + '/' + p: self.ours[f] for f, p in self.about['beside'].items()}
    def installed(self):
        """All files in its folder, without what Python compiled"""
        return [os.path.join(d, n) for d, _, names in os.walk(self.folder) for n in names
                if os.path.basename(d) != '__pycache__'] if self.is_ours() else []
    def is_ours(self):
        if os.path.islink(self.folder[:-1]):
            return False
        try:
            return self.about['mark'] in read(self.folder + '__init__.py')
        except (IOError, OSError):
            return os.path.isdir(self.folder)
    def results(self):
        """What it measured on this printer"""
        return [os.path.join(d, n) for d, _, names in os.walk(HOME + '/' + self.about['results'])
                for n in names]
    def no_place(self):
        if os.path.lexists(self.folder[:-1]) and not self.is_ours():
            return "%s is there already, and it isn't from this package" % (self.folder[:-1],)
        if not os.path.exists(KLIPPY_PYTHON):
            return "Klipper's own Python isn't at " + KLIPPY_PYTHON
    def wrong(self):
        """Installed files that are gone or changed"""
        out = []
        for f, want in sorted(self.about['sha256'].items()):
            try:
                with open(self.folder + f, 'rb') as h:
                    if sha(h.read()) != want:
                        out.append(f + " was changed")
            except (IOError, OSError):
                out.append(f + " is gone")
        return out
    def _load(self):
        with urllib.request.urlopen(self.about['url'], timeout=30) as reply:
            data, end = b'', time.time() + 300
            while True:
                more = reply.read(1 << 16)
                data += more
                if not more:
                    return data
                if len(data) > self.about['most'] or time.time() > end:
                    raise OSError("too large or too slow")
    def _changed(self, data):
        """Our version, made from this archive of the original. Nothing is unpacked to the
        disk: only the files that the package names are read, and each one is checked"""
        out = {}
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as tar:
            for f in self.about['original']:
                m = tar.getmember(self.about['inside'] + f)
                if not m.isfile() or m.size > self.about['most']:
                    raise ValueError(f)
                out[f] = tar.extractfile(m).read()
        out.update(patch_files(out, self.ours[self.about['patch']].decode()))
        out.update((f, self.ours[f]) for f in self.about['new'])
        if {f: sha(x) for f, x in out.items()} != self.about['sha256']:
            raise ValueError("other files than expected")
        return out
    def get(self):
        """{path: bytes} to install, tried out in Klipper's own Python. Stop says why not"""
        files, self.archive = None, None
        if self.is_ours() and not self.wrong():
            files = {}
            for f in self.about['sha256']:
                with open(self.folder + f, 'rb') as h:
                    files[f] = h.read()
        for place in (HERE + '/downloads/', DOWNLOADS):
            if files is None and os.path.isfile(place + self.about['name']):
                try:
                    with open(place + self.about['name'], 'rb') as h:
                        data = h.read()
                    files, self.archive = self._changed(data), data
                except Exception as e:
                    print("NOTE: %s is not usable (%s)" % (place + self.about['name'], e))
        if files is None:
            print("Downloading %s from %s ..." % (self.about['title'], self.about['url']), flush=True)
            by_hand = ("Run the install again when the printer has internet, or put the file from"
                       " that address, as %s, in %s first" % (self.about['name'], HERE + '/downloads/'))
            for left in (2, 1, 0):
                try:
                    data = self._load()
                    break
                except Exception as e:
                    if not left:
                        raise NoDownload("%s couldn't be downloaded (%s). %s"
                                         % (self.about['title'], e, by_hand))
                    time.sleep(DOWNLOAD_PAUSE)
            try:
                files, self.archive = self._changed(data), data
            except Exception as e:
                raise NoDownload("the download of %s isn't the version that this package was made for"
                           " (%s). Nothing of it was installed" % (self.about['title'], e))
        out = {self.folder + f: x for f, x in files.items()}
        out.update((self.folder + f, x) for f, x in self._try(files).items())
        out.update(self.beside)
        return out
    def _try(self, files):
        """Loads it in Klipper's own Python, away from Klipper. Answers what that built"""
        tmp = tempfile.mkdtemp()
        try:
            to = '%s/%s/' % (tmp, os.path.basename(self.folder[:-1]))
            os.mkdir(to)
            for f, x in files.items():
                with open(to + f, 'wb') as h:
                    h.write(x)
            with open(tmp + '/try_it.py', 'wb') as h:
                h.write(self.ours[self.about['try']])
            try:
                p = subprocess.run([KLIPPY_PYTHON, tmp + '/try_it.py', KLIPPY, tmp],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
            except (OSError, subprocess.TimeoutExpired) as e:
                raise Stop("it couldn't be tried out on this printer (%s)" % (e,))
            if p.returncode != 0:
                said = p.stdout.decode('utf-8', 'replace').strip().split('\n')
                raise Stop("it doesn't run in Klipper's Python: " + said[-1][-300:])
            built = {}
            for n in os.listdir(to):
                if n.endswith('.so'):
                    with open(to + n, 'rb') as h:
                        built[n] = h.read()
            return built
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    def finish(self):
        """After the files are written: keep the original, compile now. At the first start of
        Klipper the boards would have to wait for that"""
        try:
            if self.archive is not None:
                write(DOWNLOADS + self.about['name'], self.archive)
            subprocess.call([KLIPPY_PYTHON, '-m', 'compileall', '-q', self.folder], cwd='/',
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            print("NOTE: " + str(e))
    def tidy(self):
        """Takes its folder away once no file of ours is in it"""
        if self.is_ours() and os.path.isdir(self.folder) and not self.installed():
            shutil.rmtree(self.folder)

def patch_files(files, patch):
    """The files that an ordinary unified diff changes. {name: bytes} in and out"""
    out, name, old, new, at = {}, None, [], [], 0
    def close():
        if name:
            out[name] = ''.join(new + old[at:]).encode()
    for line in patch.splitlines(True):
        m = re.match(r'@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@', line)
        if line.startswith('--- '):
            close()
            name = None
        elif line.startswith('+++ '):
            name = line[4:].split('\t')[0].strip().split('/', 1)[1]
            old, new, at = files[name].decode().splitlines(True), [], 0
        elif m:
            start = int(m.group(1)) - (m.group(2) != '0')
            new += old[at:start]
            at = start
        elif name and line[0] in ' -':
            if old[at:at + 1] != [line[1:]]:
                raise ValueError("%s has other lines than expected" % (name,))
            at += 1
            if line[0] == ' ':
                new.append(line[1:])
        elif name and line[0] == '+':
            new.append(line[1:])
    close()
    return out

def dropped(pkg, state):
    """Files of an earlier version of the package that this one no longer has"""
    return [p for f in state.get('files', {}) if f not in pkg.files
            for p in [pkg.path(f, state)] if os.path.exists(p)]

def keep_package():
    """A copy of the installed package. An update from the touchscreen goes back to it"""
    if os.path.realpath(HERE) == os.path.realpath(PACKAGE):
        return
    try:
        shutil.rmtree(PACKAGE + '.new', ignore_errors=True)
        shutil.copytree(HERE, PACKAGE + '.new', ignore=shutil.ignore_patterns(
            '.git', '.github', 'tests', 'pictures', '__pycache__'))
        shutil.rmtree(PACKAGE, ignore_errors=True)
        os.rename(PACKAGE + '.new', PACKAGE)
    except (OSError, shutil.Error) as e:
        shutil.rmtree(PACKAGE + '.new', ignore_errors=True)
        print("NOTE: no copy of the package was kept (%s). The touchscreen can't update it then"
              % (e,))

def clear_compiled(paths):
    # Python keeps a compiled copy of each file beside it
    for p in paths:
        d, n = os.path.split(p)
        if n.endswith('.py'):
            for f in glob.glob('%s/__pycache__/%s.*.pyc' % (d, n[:-3])):
                os.remove(f)
            if os.path.isdir(d + '/__pycache__') and not os.listdir(d + '/__pycache__'):
                os.rmdir(d + '/__pycache__')

# ---- What an add-on can change outside its own files ----

def moonraker_conf(all_lines, wanted):
    """moonraker.conf with these [sections] of ours, or None if it stays as it is.
    A section that is there already keeps its place and what the owner wrote in it"""
    if not all_lines:
        return None
    if not os.path.isfile(MOONRAKER_CONF):
        if wanted:
            raise Stop("there is no moonraker.conf")
        return None
    text = read(MOONRAKER_CONF)
    new, there, out, blank = '', [], False, False
    for l in text.splitlines(True):
        word = l.strip()
        if word.startswith('['):
            out = blank = word in all_lines and (word not in wanted or word in there)
            there.append(word)
            if out:
                continue
        elif out and word and not word.startswith(('#', ';')):
            continue            # a value in the section that goes out
        elif blank and not word:
            blank = False       # the empty line below it
            continue
        new += l
    new = ''.join(l + '\n\n' for l in wanted if l not in there) + new
    return None if new == text else new

def there_in_moonraker(lines):
    """For each [section]: is it in moonraker.conf"""
    text = read(MOONRAKER_CONF) if os.path.isfile(MOONRAKER_CONF) else ''
    there = [l.strip() for l in text.splitlines()]
    return [l in there for l in lines]

def run_as_root(command):
    return subprocess.call(([] if ROOT or os.geteuid() == 0 else ['sudo']) + command)

def need_root():
    if run_as_root(['true']) != 0:
        raise Stop("this needs sudo")

class Services:
    """Services of the printer that an add-on switches off, and how they were before"""
    def __init__(self, state):
        self.was = dict(state.get('services', {}))
        self.off, self.on = [], []
    def ask(self, what, name):
        return subprocess.call([SYSTEMCTL, what, '--quiet', name],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
    def plan(self, off):
        self.on = [n for n in self.was if n not in off]
        self.before = dict(self.was)
        for n in off:
            if n not in self.was:
                self.was[n] = [self.ask('is-enabled', n), self.ask('is-active', n)]
                self.off.append(n)
        for n in self.on:
            del self.was[n]
        if self.off:
            need_root()
    def _set(self, name, enabled, active):
        run_as_root([SYSTEMCTL, 'enable' if enabled else 'disable', name])
        run_as_root([SYSTEMCTL, 'start' if active else 'stop', name])
    def switch(self):
        for n in self.off:
            self._set(n, False, False)
        for n in self.on:
            self._set(n, *self.before[n])
    def back(self):
        for n in self.off:
            self._set(n, *self.was[n])
        for n in self.on:
            self._set(n, False, False)
    def wrong(self):
        return ["the service %s is not as it was" % (n,) for n in self.on
                if [self.ask('is-enabled', n), self.ask('is-active', n)] != self.before[n]]

def set_units(wanted):
    """The units that bring the upgrades back after a firmware update, in or out"""
    there = {n: read(UNIT_FOLDER + n) for n in UNITS if os.path.exists(UNIT_FOLDER + n)}
    if there == (UNITS if wanted else {}):
        return True
    ok = True
    if there:
        run_as_root([SYSTEMCTL, 'disable', '--now', '--quiet'] + STARTERS)
        ok = run_as_root(['rm', '-f'] + [UNIT_FOLDER + n for n in UNITS]) == 0
    if wanted:
        for n, text in UNITS.items():
            write(STATE + n, text)
            ok = run_as_root(['install', '-D', '-m', '644', STATE + n, UNIT_FOLDER + n]) == 0 and ok
            os.remove(STATE + n)
    ok = run_as_root([SYSTEMCTL, 'daemon-reload']) == 0 and ok
    if wanted and ok:
        ok = run_as_root([SYSTEMCTL, 'enable', '--now', '--quiet'] + STARTERS) == 0
    return ok

def restart_moonraker():
    print("Moonraker is restarting...")
    run_as_root([SYSTEMCTL, 'restart', 'moonraker'])
    end = time.time() + START_WAIT
    while time.time() < end:
        time.sleep(min(2., START_WAIT / 20.))
        try:
            info = ask_moonraker('/server/info')
        except Exception:
            continue
        if info.get('failed_components'):
            print("NOTE: Moonraker couldn't load: %s. See moonraker.log"
                  % (', '.join(info['failed_components']),))
        return
    print("Moonraker doesn't answer yet")

def clean_variables(pkg, base, screen):
    """saved_variables.cfg without our values, or None if there are none in it"""
    path = CONFIG + 'saved_variables.cfg'
    if not os.path.isfile(path):
        return None
    text = read(path)
    value = lambda n: (re.findall(r'^%s\s*=\s*(.*?)\s*$' % (n,), text, re.M) or [None])[0]
    names = pkg.all_of('variables') + (SCREEN_VARIABLES if screen else [])
    if 'backup_spool_active' in names and value('backup_spool_active') == 'True':
        # One head does the work of another. Sovol's macros would keep doing that
        if value('was_interrupted') == 'True':
            raise Stop("a print with a backup spool waits after a power cut. Finish it or"
                       " cancel it first")
        for n, v in (('map_nozzles', "'0123456'"),
                     ('continue_printing_nozzle_enabled', 'False')):
            text = re.sub(r'^%s\s*=.*$' % (n,), '%s = %s' % (n, v), text, flags=re.M)
    before = ''
    if base is not None and base.info.get('untouched') and not base.damaged() and \
       os.path.relpath(path, HOME) in base.info['files']:
        before = base.text('saved_variables.cfg')
    for n in names:
        if not re.search(r'^%s\s*=' % (n,), before, re.M):
            text = re.sub(r'^%s\s*=.*\n' % (n,), '', text, flags=re.M)
    return None if text == read(path) else text

def put_back_values(pkg, text):
    """Measured values in printer.cfg that an add-on replaced at the owner's request. The
    old ones come back, if nobody measured again since"""
    for rule in pkg.all_of('save_config'):
        memory = load_json(CONFIG + rule['file'], {})
        now, before = memory.get(rule['now']) or {}, memory.get(rule['before']) or {}
        head, tail = above(text), text[len(above(text)):]
        lines, section, places = tail.splitlines(True), '', {}
        for i, line in enumerate(lines):
            line = line[4:].strip()
            if line.startswith('['):
                section = line
            elif section == '[%s]' % (rule['section'],) and '=' in line:
                key, value = line.split('=', 1)
                places[key.strip()] = i, value.strip()
        if before and all(places.get(k, (0, None))[1] == str(v) for k, v in now.items()):
            for k, v in before.items():
                if k in places:
                    lines[places[k][0]] = '#*# %s = %s\n' % (k, v)
            print("Put back the values from before: [%s]" % (rule['section'],))
            text = head + ''.join(lines)
    return text

def forget_screen():
    """The touchscreen pages keep a few choices in Moonraker's database"""
    path = '/server/database/item?namespace=' + SCREEN_DATA
    try:
        items = ask_moonraker(path)['value']
        write(YOURS + SCREEN_DATA + '.json', json.dumps(items))
        for key in items:
            ask_moonraker(path + '&key=' + urllib.parse.quote(key), method='DELETE')
    except urllib.error.HTTPError:
        pass                            # it has none
    except Exception as e:
        print("NOTE: the choices of the screen pages stay in Moonraker (%s)" % (e,))

def verify(pkg, printer, base, services):
    """Looks at the printer after an uninstall. Prints what it finds, answers what is wrong"""
    wrong = services.wrong()
    theirs = base.info.get('replaced', []) if base else []
    ours = [pkg.path(f) for f in pkg.files] + dropped(pkg, printer.state)
    ours += [CONFIG + f for f in pkg.all_of('saved') + pkg.all_of('forget')] + [OURS] + SCREEN
    ours += [UNIT_FOLDER + n for n in UNITS]
    ours += [p for x in pkg.fetched.values() for p in x.installed() + x.results()]
    wrong += [p + " is still there" for p in ours
              if os.path.lexists(p) and os.path.relpath(p, HOME) not in theirs]
    for f in SOVOL_FILES:
        if 'm1d-unleashed/' in read(CONFIG + f):
            wrong.append(f + " still names our files")
    if any(there_in_moonraker(pkg.all_of('moonraker') + printer.state.get('moonraker', []))):
        wrong.append("moonraker.conf still names our files")
    if base is None:
        print("There is no backup to compare with.")
        return wrong
    print("Compared with the backup: " + base.about())
    bad = base.damaged()
    if bad:
        print("NOTE: the backup is damaged (%s). Not compared." % (', '.join(bad),))
        return wrong
    updated = not base.same_sovol(printer)
    same, other = 0, []
    for n in sorted(base.info['files']):
        path, then = HOME + '/' + n, base.data(n)
        f = os.path.basename(n)
        if not os.path.exists(path):
            wrong.append(f + " is missing")
            continue
        now = read(path).encode('utf-8', 'surrogateescape')
        if now == then:
            same += 1
        elif n in theirs and now == pkg.files[f].encode('utf-8', 'surrogateescape'):
            wrong.append(f + " isn't the file from the backup")
        elif f == 'printer.cfg' and above(now.decode('utf-8', 'replace')) == \
                above(then.decode('utf-8', 'replace')):
            other.append(f + " (only the calibration)")
        else:
            other.append(f)
    print("  %d files are the same as in the backup." % (same,))
    if updated:
        print("  Sovol's software was updated or changed after the backup. The newer files"
              " stay.")
    if other:
        print("  Changed by you%s after the backup, and left like that: %s"
              % ((', Sovol' if updated else '') + ' or the printer', ', '.join(other)))
    if not base.info.get('untouched'):
        print("  The upgrades were already in when this backup was made. It is Sovol's"
              " files with our changes taken out.")
    if not updated:
        now, then = python_files(), base.info['python']
        wrong += ["Klipper's file %s is missing" % (n,) for n in sorted(set(then) - set(now))]
        changed = [n for n in sorted(now) if n in then and now[n] != then[n]]
        added = sorted(set(now) - set(then))
        print("  Klipper's Python files: %d are the same." % (len(now) - len(changed + added),))
        for what, names in (('changed', changed), ('added', added)):
            if names:
                print("  Not by this package, %s after the backup: %s" % (what, ', '.join(names)))
    return wrong

# ---- Changing files: all of them, or none ----

def change(writes, removes, what):
    keep = STATE + 'backups/%s-%s/' % (time.strftime('%Y%m%d-%H%M%S'), what)
    n = 1
    while os.path.exists(keep):
        n += 1
        keep = keep.rstrip('/').split('--')[0] + '--%d/' % (n,)
    private_folder()
    paths = list(writes) + list(removes)
    had = {p: os.path.exists(p) for p in paths}
    for p in paths:
        if had[p]:
            os.makedirs(keep + os.path.dirname(p), exist_ok=True)
            shutil.copy2(os.path.realpath(p), keep + p)
    os.makedirs(keep, exist_ok=True)
    write(keep + 'had.json', json.dumps(had))
    try:
        for p, data in writes.items():
            write(p, data)
        for p in removes:
            if had[p]:
                os.remove(p)
        for p, data in writes.items():
            if read(p) != (data if isinstance(data, str) else
                           data.decode('utf-8', 'surrogateescape')):
                raise IOError("%s reads back differently" % (p,))
    except BaseException as e:
        put_back(keep)
        raise Stop("writing failed (%s). The old files were put back" % (e,))
    return keep

def put_back(keep):
    had = load_json(keep + 'had.json', {})
    # printer.cfg is written last by an install, so it goes back first
    for p in reversed(list(had)):
        if had[p]:
            with open(keep + p, 'rb') as f:
                data = f.read()
            try:
                write(p, data)
            except OSError:
                # The disk is full. Moving the copy back needs no room
                os.replace(keep + p, os.path.realpath(p))
        elif os.path.exists(p):
            os.remove(p)
    # An empty folder of ours would look like an install that isn't complete
    if os.path.isdir(OURS) and not os.listdir(OURS):
        os.rmdir(OURS)

def start_with(command):
    """Sends a restart command. Answers (state, message) once Klipper runs or failed"""
    try:
        ask_moonraker(command, post=True)
    except Exception as e:
        # Moonraker restarts only the services in its own list, and it may be slow to answer
        if 'service=klipper' not in command or run_as_root([SYSTEMCTL, 'restart', 'klipper']) != 0:
            return 'no answer', "the restart was refused (%s)" % (e,)
    time.sleep(min(5., START_WAIT / 10.))
    end, settled, state = time.time() + START_WAIT, None, 'no answer'
    while time.time() < end:
        try:
            state = klipper_state()
        except Exception:
            state = 'no answer'
        if state in ('error', 'shutdown'):
            break
        if state != 'ready':
            settled = None
        elif settled is None:
            # A fault in an add-on can stop Klipper a few seconds after it was ready
            settled = time.time() + START_WAIT / 8.
        elif time.time() > settled:
            return 'ready', None
        time.sleep(min(2., START_WAIT / 20.))
    try:
        return state, ask_moonraker('/printer/info').get('state_message', state)
    except Exception:
        return state, state

def restart():
    """None if Klipper runs again, else what it says"""
    print("Klipper is restarting...")
    state, message = start_with('/machine/services/restart?service=klipper')
    if state == 'shutdown' or 'FIRMWARE_RESTART' in str(message):
        # After a crash the boards stay stopped until they are restarted as well
        print("The boards are restarting too...")
        state, message = start_with('/printer/firmware_restart')
    return None if state == 'ready' else message

# ---- Reports, if the owner wants to send them (the add-on m1d_report) ----

REPORTS = STATE + 'reports/'
REPORT_CHOICES = {'on': True, 'off': False}
REPO = 'https://github.com/chrisgeorgeb/m1d-unleashed/blob/main/'
REPORT_TEXT = """Help improve by allowing anonymous error reporting. This is optional. Everything works without it.
  Why:    they show which faults happen on other printers, so that they can be corrected.
  What:   errors, with the place in the software and the last messages of the log before it, as
          numbers from a public list. Each install or update, and if it worked.
          Once a week, that it is in use. Always with our version and Sovol's firmware version.
  Never:  file names, pictures, names, passwords, or the text of messages and logs.
          The receiver sees your network address when a message arrives, like every website.
          The reports are stored without it.
  When:   at most once a day, in one message to %s. Never during a print.
          The first one goes out soon after the install, and one after each update.
  Example, a toolhead could not be picked up:
    {"type": "error", "day": "2027-01-15", "version": "0.1.6", "firmware": "186",
     "cause": "pick_up", "count": 1, "step": null, "error": null, "where": [],
     "log": ["27b0c8e3 Nozzle_3 220 219.6"]}
  Every field:  https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports
  Source code:  """ + REPO + """add-ons/m1d_report/m1d_report.py
                """ + REPO + """receiver/worker.js
  Privacy:      https://chrisgbrown.com/m1d-unleashed/privacy
See or change it at any time with: python3 m1d.py reports"""

def report_text(pkg):
    return REPORT_TEXT % (pkg.manifest['reports']['address'].split('/')[2],)

def report_choice(pkg):
    """True or False as the owner chose, or None if this question wasn't answered yet"""
    c = load_json(REPORTS + 'choice.json', {})
    if not isinstance(c, dict) or c.get('text') != pkg.manifest['reports']['text']:
        return None
    return c.get('on') is True

def ask_reports(pkg):
    """Only a person at a terminal is asked. An update from the touchscreen has nobody there"""
    if not pkg.manifest['reports']['address'] or not (sys.stdin and sys.stdin.isatty() and sys.stdout.isatty()):
        return None
    print(report_text(pkg))
    # No answer to begin with: a yes counts only if the owner gives it
    while True:
        try:
            said = input("Allow this? Type yes or no: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            raise Stop("nothing was changed")
        if said in ('y', 'yes', 'n', 'no'):
            print()
            return REPORT_CHOICES['on' if said[0] == 'y' else 'off']

def fitted(about):
    """False for a part that is only for hardware that this printer doesn't have"""
    name = about.get('shown_if')
    path = CONFIG + 'saved_variables.cfg'
    return not name or (os.path.exists(path) and
                        re.search(r'(?mi)^%s\s*[=:]\s*True\s*$' % (name,), read(path)) is not None)

def save_reports(pkg, choice):
    counted = load_json(REPORTS + 'choice.json', {}).get('counted')
    if not choice:
        # An install that wasn't sent yet is deleted here, so nobody knows of it
        if any(r.get('type') == 'install' for f in ('queue.json', 'installs.json')
               for r in load_json(REPORTS + f, []) if isinstance(r, dict)):
            counted = None
    write(REPORTS + 'choice.json', json.dumps(dict(
        on=choice, text=pkg.manifest['reports']['text'],
        day=time.strftime('%Y-%m-%d', time.gmtime()), counted=counted)))
    if not choice:
        for f in ('queue.json', 'installs.json', 'number.json'):
            if os.path.exists(REPORTS + f):
                os.remove(REPORTS + f)

def count_install(pkg, what, again=False):
    """For m1d_report, which sends it soon. The same version again only counts if the owner
    allowed reports after its install"""
    choice = load_json(REPORTS + 'choice.json', {})
    if not report_choice(pkg) or (again and choice.get('counted') == pkg.version):
        return
    try:
        firmware = re.match(r'(\d{1,6})(?:_\d+)*\Z', sovol_version())      # 187 for 187_10_1001
        write(REPORTS + 'installs.json', json.dumps(load_json(REPORTS + 'installs.json', []) + [dict(
            type='install', day=time.strftime('%Y-%m-%d', time.gmtime()), version=pkg.version,
            firmware=firmware.group(1) if firmware else 'unknown',
            what=what)]))
        if what != 'failed':
            write(REPORTS + 'choice.json', json.dumps(dict(choice, counted=pkg.version)))
    except (OSError, TypeError):
        pass                            # never a reason to stop an install

def cmd_reports(pkg, args):
    if not pkg.manifest['reports']['address']:
        print("This version makes no reports.")
        return
    if args.choice:
        save_reports(pkg, REPORT_CHOICES[args.choice])
        state = load_json(STATE + 'state.json', {})
        if state.get('version') == pkg.version:
            count_install(pkg, state.get('how', 'new'), again=True)
    choice = report_choice(pkg)
    print(report_text(pkg))
    print("\nReports are %s%s." % ('on' if choice else 'off',
                                   "" if choice is not None else ", because you haven't chosen yet"))
    waiting = load_json(REPORTS + 'queue.json', []) if choice else []
    number = load_json(REPORTS + 'number.json', {}).get('number') if choice else None
    if number:
        print("The random number of your reports: %s" % (number,))
    print("%d reports wait on the printer%s" % (len(waiting), ":" if waiting else "."))
    for r in waiting:
        print("  " + json.dumps(r, sort_keys=True))

# ---- Commands ----

def stop_if_unfit(printer, chosen):
    diffs = printer.differences(chosen)
    if not printer.macro_problem and not diffs:
        return
    path = printer.report(diffs)
    lines = []
    if printer.macro_problem:
        lines.append("Macro.cfg: %s." % (printer.macro_problem,))
    if diffs:
        lines.append("Sovol's software (firmware %s) differs from the versions this package"
                     " knows:" % (sovol_version(),))
        lines += ["  %s (%s)" % (n, w) for p, n, w in diffs]
        lines.append("Wait for a package made for it. Forcing it could undo a fix by Sovol"
                     " or break head changes.")
    lines.append("Details to pass on are in " + path)
    raise Stop('\n'.join(lines))

def measured(text):
    cut = text.find(MARKER)
    return [] if cut < 0 else re.findall(r'^#\*# \[([^\]]+)\]', text[cut:], re.M)

def lost_measurements(printer):
    """Tells which measured values a firmware update dropped. Keeps the last file that had
    them, because the ordinary copy is about to be replaced."""
    path, kept = YOURS + 'printer.cfg', YOURS + 'printer-with-all-measurements.cfg'
    now = set(measured(printer.config['printer.cfg']))
    if os.path.exists(path) and set(measured(read(path))) - now:
        write(kept, read(path))
    lost = set(measured(read(kept))) - now if os.path.exists(kept) else ()
    if lost:
        print("NOTE: printer.cfg no longer has measured values for: %s."
              % (', '.join(sorted(lost)),))
        if 'input_shaper' in lost:
            print("      The vibration values (input_shaper) can come back: install --shaper")
        if lost - {'input_shaper'}:
            print("      Measure the others again from the screen: new firmware can measure"
                  " them in another way.")
        print("      The old values are in " + kept)

def save_yours(pkg, printer):
    lost_measurements(printer)
    for f in ['printer.cfg', 'Macro.cfg', 'saved_variables.cfg'] + pkg.all_of('saved'):
        # Without our line, Macro.cfg is Sovol's own and holds no setting of ours
        if os.path.exists(CONFIG + f) and (f != 'Macro.cfg' or MACRO_LINE in read(CONFIG + f)):
            write(YOURS + f, read(CONFIG + f))
    for n in pkg.order:
        if os.path.exists(OURS + n + '.cfg'):
            write(YOURS + n + '.cfg', read(OURS + n + '.cfg'))
    write(YOURS + 'when.json', json.dumps(time.time()))

# ---- The backup of the settings, for before a firmware update ----

def backup_tool():
    """The add-on that makes it. It also works without Klipper"""
    path = HERE + '/add-ons/upgrade_backup/upgrade_backup.py'
    spec = importlib.util.spec_from_file_location('upgrade_backup', path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool

def settings_backup(pkg, chosen):
    """(files, info) of the backup to use, or None. Its settings go to yours/, where the
    install looks for what an update removed"""
    tool = backup_tool()
    path = chosen or tool.newest(HOME)
    if path is None and os.path.exists(CONFIG + tool.NAME):
        path = CONFIG + tool.NAME
    if path is None or not chosen and has_ours(read(CONFIG + 'Macro.cfg')):
        return None                     # nothing was removed
    try:
        files, info = tool.load(path)
    except tool.Problem as e:
        if chosen:
            raise Stop(str(e))
        print("NOTE: %s" % (e,))
        return None
    if not chosen and info['time'] < load_json(YOURS + 'when.json', 0):
        return None                     # an uninstall or install kept newer ones
    folder = tool.settings_folder(HOME)
    if os.path.dirname(os.path.realpath(path)) != os.path.realpath(folder):
        with open(path, 'rb') as f:
            write(folder + time.strftime('m1d-settings-%Y%m%d-%H%M%S.tar.gz',
                                         time.localtime(info['time'])), f.read())
    print("Your settings come from the backup of %s, made with Sovol firmware %s."
          % (info['made'], info['firmware']))
    return files, info

def unpack_settings(pkg, files):
    config = 'printer_data/config/'
    text = lambda n: files[n].decode('utf-8', 'surrogateescape')
    for n in pkg.order:
        # Some had another file name before there was a package
        names = [config + 'm1d-unleashed/' + n, config + n]
        names += [config + o for o in [pkg.add_ons[n].get('old_name')] if o]
        source = next((x + '.cfg' for x in names if x + '.cfg' in files), None)
        if source is None:
            continue
        write(YOURS + n + '.cfg', files[source])
        base = 'm1d-unleashed-state/installed/' + n + '.cfg'
        if base in files:
            write(STATE + 'installed/' + n + '.cfg', files[base])
    for f in ['printer.cfg', 'saved_variables.cfg'] + pkg.all_of('saved'):
        if config + f in files:
            write(YOURS + f, files[config + f])
    if config + 'Macro.cfg' in files and has_ours(text(config + 'Macro.cfg')):
        write(YOURS + 'Macro.cfg', files[config + 'Macro.cfg'])
        if BY_HAND in text(config + 'Macro.cfg'):
            # These parts of ours stood in Macro.cfg itself then
            for n in pkg.order:
                if pkg.add_ons[n]['kind'] == 'part':
                    write(YOURS + n + '.cfg', files[config + 'Macro.cfg'])
    if SCREEN_DATA + '.json' in files:
        write(YOURS + SCREEN_DATA + '.json', files[SCREEN_DATA + '.json'])

def kept_choices():
    """The files that an uninstall put aside: the choices made on the touchscreen"""
    names = {'printer_data/config/saved_variables.cfg': 'saved_variables.cfg',
             SCREEN_DATA + '.json': SCREEN_DATA + '.json'}
    return {n: read(YOURS + f).encode('utf-8', 'surrogateescape')
            for n, f in names.items() if os.path.exists(YOURS + f)}

def put_back_variables(files, chosen):
    """saved_variables.cfg with our settings that an update removed, or None"""
    path, name = CONFIG + 'saved_variables.cfg', 'printer_data/config/saved_variables.cfg'
    if name not in files or not os.path.isfile(path):
        return None
    now, then = read(path), files[name].decode('utf-8', 'surrogateescape')
    new = now if now.endswith('\n') else now + '\n'
    for n in KEEP_VARIABLES:
        line = re.search(r'^%s\s*=.*$' % (n,), then, re.M)
        if line and not re.search(r'^%s\s*=' % (n,), now, re.M):
            new = new.rstrip('\n') + '\n' + line.group(0) + '\n'
    return None if new.rstrip('\n') == now.rstrip('\n') else new

def put_back_choices(files):
    """The choices of the touchscreen pages, if Moonraker no longer has them"""
    try:
        then = json.loads(files[SCREEN_DATA + '.json'].decode())
        path = '/server/database/item'
        try:
            now = ask_moonraker(path + '?namespace=' + SCREEN_DATA)['value']
        except urllib.error.HTTPError:
            now = {}                    # it has none
        for key in SCREEN_CHOICES:
            if key in then and key not in now:
                ask_moonraker(path, data=dict(namespace=SCREEN_DATA, key=key, value=then[key]))
        # Once only: a choice that is taken back later must not return
        if os.path.exists(YOURS + SCREEN_DATA + '.json'):
            os.remove(YOURS + SCREEN_DATA + '.json')
    except KeyError:
        pass
    except Exception as e:
        print("NOTE: the choices of the screen pages were not put back (%s)" % (e,))

def block_of(text, section):
    """The lines of one section of the measured values at the end of printer.cfg"""
    out, inside = [], False
    for line in text[len(above(text)):].splitlines(True):
        if line.startswith('#*# ['):
            inside = line.strip() == '#*# [%s]' % (section,)
        if inside and line.strip() != '#*#':
            out.append(line)
    return ''.join(out)

def put_back_shaper(text):
    """Only these: they describe the machine, not how the firmware measures"""
    if 'input_shaper' in measured(text):
        print("printer.cfg has vibration values already. They stay.")
        return text
    for f in ('printer.cfg', 'printer-with-all-measurements.cfg'):
        block = block_of(read(YOURS + f), 'input_shaper') if os.path.exists(YOURS + f) else ''
        if block:
            print("Put back the vibration values.")
            if MARKER not in text:
                text = text.rstrip('\n') + '\n\n' + SAVE_CONFIG
            return text.rstrip('\n') + '\n#*#\n' + block
    raise Stop("there is no copy of the vibration values")

SAVE_CONFIG = """#*# <---------------------- SAVE_CONFIG ---------------------->
#*# DO NOT EDIT THIS BLOCK OR BELOW. The contents are auto-generated.
"""

def changed_in_sovols(files):
    """What the owner had changed in Sovol's own files, which an update resets"""
    out = []
    for f in SOVOL_FILES + ALSO:
        mine, sovols = [files.get(d + f) for d in ('printer_data/config/', 'patch/config/')]
        if mine is None or sovols is None or not os.path.isfile(CONFIG + f):
            continue
        mine, sovols = [options(above(x.decode('utf-8', 'surrogateescape')))
                        for x in (mine, sovols)]
        now = options(above(read(CONFIG + f)))
        out += ["%s [%s] %s: you had %s, now it is %s" % (f, s, o, v, now[s, o])
                for (s, o), v in sorted(mine.items())
                if (s, o) in sovols and v != sovols[s, o] and now.get((s, o), v) != v]
    return out

def cmd_check(pkg, args):
    printer = Printer(pkg)
    st = printer.state
    if not st and not os.path.isdir(OURS):
        print("Not installed. This package is version %s." % (pkg.version,))
    else:
        print("Installed: version %s. This package: %s." % (st.get('version', '?'), pkg.version))
        wrong = []
        for f, want in sorted(st.get('files', {}).items()):
            path = pkg.path(f, st)
            if not os.path.exists(path):
                wrong.append(f + " is gone")
            elif f.endswith('.py') and sha(read(path).encode('utf-8', 'surrogateescape')) != want:
                wrong.append(f + " was changed")
        for n, x in pkg.fetched.items():
            if n in st.get('add_ons', []):
                wrong += [os.path.basename(x.folder[:-1]) + '/' + w for w in x.wrong()]
        if INCLUDE not in [l.strip() for l in printer.config['printer.cfg'].split('\n')]:
            wrong.append("printer.cfg has no line " + INCLUDE)
        if MACRO_LINE not in printer.config['Macro.cfg']:
            wrong.append("Macro.cfg is Sovol's own again")
        if not all(there_in_moonraker(st.get('moonraker', []))):
            wrong.append("moonraker.conf is Sovol's own again")
        if wrong:
            print("Not complete, probably because of a firmware update:")
            print('\n'.join('  ' + w for w in wrong))
            print("Run: python3 m1d.py install --restart")
        else:
            print("All files are in place.")
        for (f, s, o), v in sorted(owner_settings(pkg, printer, {}).items()):
            print("Your setting: %s = %s (%s)" % (o, v, f))
    base = newest_backup()
    if base is not None:
        bad = base.damaged()
        print("Backup: %s, %s" % (base.about(), "all files in it are good" if not bad else
                                  "DAMAGED: " + ', '.join(bad)))
    lost_measurements(printer)
    # A newer package may no longer have one of them
    chosen = [n for n in st.get('add_ons', []) if n in pkg.add_ons] or pkg.choose([], [])
    for n in chosen:
        if pkg.no_place(n):
            print("NOTE: an install leaves this out: " + pkg.no_place(n))
    stop_if_unfit(printer, chosen)
    print("Sovol firmware %s: all the parts we touch are as this package knows them."
          % (sovol_version(),))

RISK = ("M1D Unleashed is an independent project, and Sovol does not support it. You use it at\n"
        "your own risk: it can affect your Sovol warranty, and the author is not responsible for\n"
        "any damage. Automatic updates are enabled by default and can be changed in the settings.\n")

def cmd_install(pkg, args):
    check_idle()
    free = shutil.disk_usage(HOME).free // 1000000
    if free < ROOM:
        raise Stop("only %d MB are free on the disk, and an install needs %d MB. Delete old"
                   " print files or logs first" % (free, ROOM))
    if not args.no_screen:
        problem = screen_fits()
        if problem:
            raise Stop(problem)
        need_root()
    print(RISK)
    saved = settings_backup(pkg, args.from_)
    if saved:
        lost_measurements(Printer(pkg))     # before the copy it looks at is replaced
        unpack_settings(pkg, saved[0])
    printer = Printer(pkg)
    all_back = 'all' in args.with_
    if all_back:
        args.with_ = [n for n in args.with_ if n != 'all']
        for n in pkg.order:
            if pkg.add_ons[n]['kind'] == 'trial' and n not in args.without + args.with_:
                if pkg.no_place(n):
                    print("NOTE: left out %s, because %s" % (n, pkg.no_place(n)))
                else:
                    args.with_.append(n)
    before, how = printer.state.get('version'), printer.state.get('how', 'new')
    asked = printer.state.get('asked', {'with': [], 'without': []})
    if all_back:
        asked = dict(asked, without=[])
    if saved and not printer.state:
        # The disk was cleared as well: what was in then goes in again
        state = saved[0].get('m1d-unleashed-state/state.json', b'{}').decode()
        state = json.loads(state)
        asked, before = state.get('asked', asked), state.get('version')
        asked['with'] = asked['with'] + [n for n in saved[1]['parts'] if n in pkg.add_ons
                                         and pkg.add_ons[n]['kind'] == 'trial']
    if before != pkg.version:
        how = 'update' if before else 'new'
    # Earlier choices stay, unless an add-on no longer exists
    asked = {k: set(v) & set(pkg.add_ons) for k, v in asked.items()}
    with_ = sorted((asked['with'] | set(args.with_)) - set(args.without))
    without = sorted((asked['without'] | set(args.without)) - set(args.with_))
    old = old_files(pkg)
    # A trial add-on that was already installed by hand stays
    by_hand = list(old) + [n for n in pkg.order if pkg.add_ons[n].get('to') and
                           n not in printer.state.get('add_ons', []) and
                           all(os.path.exists(pkg.path(f)) for f in pkg.add_ons[n]['files'])]
    with_ += [n for n in by_hand if pkg.add_ons[n]['kind'] == 'trial' and n not in with_ + without]
    chosen = pkg.choose(with_, without)
    stop_if_unfit(printer, chosen)
    # A part for another program that doesn't fit must not hold up the rest
    for n in list(chosen):
        if pkg.no_place(n):
            if n in args.with_:
                raise Stop(pkg.no_place(n))
            print("NOTE: left out %s, because %s" % (n, pkg.no_place(n)))
            chosen.remove(n)
    fetched = {}
    for n in [n for n in chosen if n in pkg.fetched]:
        try:
            fetched[n] = pkg.fetched[n].get()
        except Stop as e:
            if n in args.with_:
                raise
            # It works on this printer now, so a slow line must not take it away
            if isinstance(e, NoDownload) and n in printer.state.get('add_ons', []) \
                    and pkg.fetched[n].is_ours():
                print("NOTE: %s." % (e.args[0].rstrip('.'),))     # the touchscreen shows the next line
                raise Stop("%s needs a download from GitHub, and it didn't arrive. Nothing was"
                           " changed. Check the internet, then install again"
                           % (pkg.add_ons[n]['title'].split(',')[0],))
            print("NOTE: left out %s, because %s." % (n, e.args[0]))
            chosen.remove(n)
    lines = pkg.all_of('moonraker', chosen)
    conf = moonraker_conf(pkg.all_of('moonraker'), lines)
    services = Services(printer.state)
    services.plan(pkg.all_of('services_off', chosen))
    kept = owner_settings(pkg, printer, old)
    reports = None
    if 'm1d_report' in chosen and pkg.manifest['reports']['address']:
        reports = REPORT_CHOICES[args.reports] if args.reports else report_choice(pkg)
        if reports is None:
            reports = ask_reports(pkg)
    backup = make_backup(pkg, printer, old)
    writes, files = collections.OrderedDict(), {}
    for name in chosen:
        for f in pkg.add_ons[name]['files']:
            text = pkg.files[f]
            for (kf, s, o), v in kept.items():
                if kf == f:
                    text = set_option(text, s, o, v)
            writes[pkg.path(f)] = text
            files[f] = sha(text.encode('utf-8', 'surrogateescape'))
    for n in fetched:
        writes.update(fetched[n])
    note = "# Written by the installer of M1D Unleashed. Don't edit: run m1d.py instead.\n"
    parts = [n for n in chosen if pkg.add_ons[n]['kind'] == 'part']
    writes[OURS + 'macro_parts.cfg'] = note + ''.join('[include %s.cfg]\n' % n for n in parts)
    writes[OURS + 'upgrades.cfg'] = note + ''.join('[include %s.cfg]\n' % n for n in chosen
                                                   if n not in parts and n + '.cfg' in pkg.files)
    macro = patch_macro(printer.macro, pkg.patch)
    defaults = macro_defaults(pkg)
    for s, o, v in defaults:
        mine = printer.macro_settings.get((s, o), v)
        if mine != v:
            macro = set_option(macro, s, o, mine)
            kept['Macro.cfg', s, o] = mine
    writes[CONFIG + 'Macro.cfg'] = macro
    if MACRO_LINE not in printer.config['Macro.cfg']:
        # After an uninstall, or a firmware update that cleared the folder: the records
        # come back too
        for f in pkg.all_of('saved'):
            if os.path.exists(YOURS + f) and not os.path.exists(CONFIG + f):
                writes[CONFIG + f] = read(YOURS + f)
    if before is None and 'test_run' in chosen:
        # The touchscreen offers the First Test once, and never after an update
        writes[CONFIG + 'first_test.saved'] = '{"state": "waiting"}\n'
    for name in chosen:
        f = name + '.cfg'
        if f in pkg.files:
            writes[STATE + 'installed/' + f] = pkg.files[f]
    writes[STATE + 'installed/Macro.cfg.patch'] = pkg.patch
    writes[STATE + 'sovol/Macro.cfg'] = printer.macro
    writes[STATE + 'state.json'] = json.dumps(dict(
        version=pkg.version, how=how, add_ons=chosen, files=files, macro_defaults=defaults,
        places={f: os.path.relpath(pkg.path(f), HOME) for f in files},
        services=services.was, moonraker=lines, sovol=sovol_package(),
        asked={'with': with_, 'without': without},
        installed=time.strftime('%Y-%m-%d %H:%M')), indent=1)
    if conf is not None:
        writes[MOONRAKER_CONF] = conf
    aside = saved[0] if saved else {} if MACRO_LINE in printer.config['Macro.cfg'] \
        else kept_choices()
    variables = put_back_variables(aside, chosen)
    if variables is not None:
        writes[CONFIG + 'saved_variables.cfg'] = variables
    main = printer.config['printer.cfg']
    if args.shaper:
        main = put_back_shaper(main)
    # Last: from here on the printer uses the rest
    writes[CONFIG + 'printer.cfg'] = main_config(main, True, old)
    removes = [CONFIG + f for f in old.values()]
    removes += [p for n in pkg.order if n not in chosen for f in pkg.add_ons[n]['files']
                for p in [pkg.path(f)]
                if os.path.exists(p)]
    was_in = printer.state.get('add_ons', []) + by_hand
    removes += [p for p in leftovers(pkg, [n for n in pkg.order if n not in chosen or n not in was_in])
                if p not in writes]
    removes += dropped(pkg, printer.state)
    removes += [p for x in pkg.fetched.values() for p in x.installed() if p not in writes]
    # Moonraker loads its parts only when it starts, so it must restart for a changed one too
    moon = conf is not None or any(
        '/moonraker/' in p[len(HOME):] and (not os.path.exists(p) or read(p) != writes.get(p))
        for p in list(writes) + removes)
    keep = change(writes, removes, 'install')
    if reports is not None:
        save_reports(pkg, reports)
    clear_compiled(removes)
    for n, x in pkg.fetched.items():
        x.tidy()
        if n in fetched:
            x.finish()
    services.switch()
    changed = changed_in_sovols(saved[0]) if saved else []
    try:
        save_yours(pkg, Printer(pkg) if args.shaper else printer)
    except OSError as e:
        print("NOTE: the upgrades are in, but there was no room for a copy of your settings (%s)."
              " Make room, then run the install again." % (e,))
    for n in chosen:
        if fitted(pkg.add_ons[n]):
            print("OK  %-18s %s" % (n, pkg.add_ons[n]['title']))
    for (f, s, o), v in sorted(kept.items()):
        if f not in files and f != 'Macro.cfg':
            continue
        print("Kept your setting: %s = %s (%s)" % (o, v, f))
    if changed:
        print("You had changed these in Sovol's own files. They are not put back:")
        print('\n'.join('  ' + x for x in changed))
    print("Version %s is in place. The replaced files are in %s" % (pkg.version, keep))
    print("The backup of the files before the first install is in " + backup)
    if 'm1d_report' in chosen and pkg.manifest['reports']['address']:
        print("Reports are %s. Change it: python3 m1d.py reports %s"
              % (('on', 'off') if reports else ('off', 'on')))
    try:
        finish(args, keep, services, moon, pkg.fetched.values())
    except Stop:
        count_install(pkg, 'failed')
        raise
    count_install(pkg, how, again=before == pkg.version)
    keep_package()
    if not set_units('m1d_update' in chosen):
        print("NOTE: after a firmware update by Sovol, the upgrades can't come back by themselves."
              " Then run this install again")
    if aside:
        put_back_choices(aside)
    if 'device_page' in pkg.add_ons:
        device_page('device_page' in chosen)
    if not args.no_screen:
        install_screen(args)

def finish(args, keep=None, services=None, moonraker=False, fetched=()):
    try:
        return finish_(args, keep, services, moonraker, fetched)
    finally:
        remove_moonraker_copies()

def finish_(args, keep, services, moonraker, fetched):
    if moonraker and args.restart:
        restart_moonraker()
    elif moonraker:
        print("Now restart Moonraker: sudo systemctl restart moonraker")
    if not args.restart:
        print("Now restart the Klipper SERVICE: sudo systemctl restart klipper")
        print("If Klipper then says that a board is shut down, also run FIRMWARE_RESTART.")
        return
    problem = restart()
    if problem is None:
        print("Klipper started without errors.")
    elif keep is None:
        raise Stop("Klipper didn't start: %s" % (problem,))
    else:
        put_back(keep)
        for x in fetched:
            x.tidy()
        if moonraker:
            restart_moonraker()
        services.back()
        again = restart()
        raise Stop("Klipper didn't start: %s\nThe install was reversed, and %s" % (
            problem, "Klipper runs again." if again is None else
            "Klipper still doesn't start: %s" % (again,)))

def screen_fits():
    """Why the touchscreen pages can't go on this printer, or None"""
    if not os.path.exists(SCREEN_TOOL):
        return "the folder touchscreen/ is missing here. Unpack the whole package again"
    r = subprocess.run([sys.executable, '-B', SCREEN_TOOL, 'check'], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT)
    if r.returncode:
        return "the touchscreen pages don't fit: " + re.sub(
            r'^STOPPED[^:]*: ', '', r.stdout.decode(errors='replace').strip())
    return None

def install_screen(args):
    """The second half of an install: the touchscreen pages, with their own installer"""
    print("\nTouchscreen pages:", flush=True)
    if run_as_root([sys.executable, '-B', SCREEN_TOOL]) != 0:
        raise Stop("the upgrades are in, but the touchscreen pages are not. Solve what is named"
                   " above, then run the same command again")
    if args.restart:
        run_as_root([SYSTEMCTL, 'restart', 'sovol_ui'])

def page_is_on():
    return os.path.isfile(PAGE_SITE) and PAGE_MARK in read(PAGE_SITE)

def device_page(wanted):
    """Puts the Device page on, or takes it away. Nothing else depends on it, so a problem
    here never undoes an install. Answers if it worked"""
    if not wanted and not page_is_on():
        return True
    if wanted and not os.path.isfile(PAGE_SITE):
        print("NOTE: left out device_page, because the web server's file isn't there: " + PAGE_SITE)
        return False
    if not os.path.exists(PAGE_TOOL):
        print("NOTE: the folder device-page/ is missing here. Unpack the whole package again")
        return False
    print("\nDevice page:", flush=True)
    if run_as_root([sys.executable, '-B', PAGE_TOOL, 'install' if wanted else 'undo']) != 0:
        print("NOTE: the Device page is not %s, see above. The other upgrades are not affected"
              % ('in place' if wanted else 'out',))
        return False
    if not wanted:
        shutil.rmtree(HOME + '/m1d-device-undo', ignore_errors=True)
    return True

def cmd_uninstall(pkg, args):
    check_idle()
    printer = Printer(pkg)
    base = newest_backup()
    main = printer.config['printer.cfg']
    if args.original:
        if base is None or base.damaged():
            raise Stop("there is no good backup to take the files from")
        if not base.same_sovol(printer):
            raise Stop("Sovol updated the printer after the backup. Its old files don't"
                       " fit the new ones")
        printer.macro, printer.macro_problem = base.text('Macro.cfg'), None
        cut = main.find(MARKER)
        main = above(base.text('printer.cfg')) + (main[cut:] if cut >= 0 else '')
    if printer.macro_problem:
        raise Stop("Macro.cfg: %s.\nOr add --original to use the Macro.cfg from the backup."
                   " Your own changes in it are then lost" % (printer.macro_problem,))
    old = old_files(pkg)
    screen = [p for p in SCREEN if os.path.lexists(p)]
    if screen and not os.path.exists(SCREEN_TOOL):
        raise Stop("the touchscreen pages are installed, but the folder touchscreen/ is"
                   " missing here. Unpack the whole package again")
    conf = moonraker_conf(pkg.all_of('moonraker') + printer.state.get('moonraker', []), [])
    services = Services(printer.state)
    services.plan([])
    variables = clean_variables(pkg, base, screen)
    if screen or services.on or page_is_on():
        need_root()
    save_yours(pkg, printer)
    writes, removes = collections.OrderedDict(), []
    # The line first: a line without its files would stop Klipper
    main = put_back_values(pkg, main)
    writes[CONFIG + 'printer.cfg'] = main_config(main, False, old)
    writes[CONFIG + 'Macro.cfg'] = printer.macro
    if variables is not None:
        writes[CONFIG + 'saved_variables.cfg'] = variables
    if conf is not None:
        writes[MOONRAKER_CONF] = conf
    for n in pkg.order:
        for f in pkg.add_ons[n]['files']:
            removes.append(pkg.path(f))
    removes += dropped(pkg, printer.state)
    removes += [OURS + 'macro_parts.cfg', OURS + 'upgrades.cfg', STATE + 'state.json']
    removes += [CONFIG + f for f in old.values()] + leftovers(pkg, pkg.order)
    removes += [CONFIG + f for f in pkg.all_of('saved')]
    removes += [p for x in pkg.fetched.values() for p in x.installed() + x.results()]
    # A file that had the name of one of ours before the first install comes back. If that
    # was done already, it is the owner's again and stays as it is
    theirs = {} if base is None or base.damaged() else base.replaced()
    removes = [p for p in collections.OrderedDict.fromkeys(removes)
               if os.path.exists(p) and p not in theirs]
    writes.update((p, x) for p, x in theirs.items() if printer.state or not
                  os.path.exists(p) or read(p) == pkg.files.get(os.path.basename(p)))
    if not set_units(False):
        raise Stop("the units m1d-firmware.* can't be removed. Nothing else was changed")
    keep = change(writes, removes, 'uninstall')
    clear_compiled(removes)
    for x in pkg.fetched.values():
        x.tidy()
        if not x.results():
            shutil.rmtree(HOME + '/' + x.about['results'], ignore_errors=True)
    for d in [OURS] + [pkg.path(f) for f in pkg.files]:
        d = os.path.dirname(d)
        if d.startswith((OURS[:-1], KLIPPY + 'extras/')) and os.path.isdir(d) \
           and not os.listdir(d):
            os.rmdir(d)
    services.switch()
    shutil.rmtree(REPORTS, ignore_errors=True)
    print("The upgrades are out. Copies of the files they had are in " + keep)
    finish(args, moonraker=conf is not None)
    if screen:
        # After the restart: the installer of the pages needs a Klipper that answers
        if run_as_root([sys.executable, '-B', SCREEN_TOOL, 'undo']) != 0:
            raise Stop("the touchscreen pages are still there, see above. The rest is out."
                       " Run the uninstall again")
        if args.restart:
            run_as_root([SYSTEMCTL, 'restart', 'sovol_ui'])
        forget_screen()
    device_page(False)
    wrong = verify(pkg, printer, base, services)
    if page_is_on():
        wrong.append("the Device page is still there")
    if wrong:
        raise Stop("the uninstall is not complete:\n" + '\n'.join('  ' + w for w in wrong))
    print("The uninstall is complete.")

# The name it had first
cmd_undo = cmd_uninstall

def cmd_save(pkg, args):
    check_idle()
    save_yours(pkg, Printer(pkg))
    tool = backup_tool()
    status = tool.make(HOME)
    if status['state'] != 'done':
        raise Stop(status['text'])
    print("Backup made: %d files, in %s" % (status['files'], tool.newest(HOME)))
    if status['file']:
        print("A copy to download is in the config folder: " + status['file'])
    print({'copied': "It is on the USB stick too.", 'none': "There is no USB stick in the printer.",
           'failed': "NOTE: the copy to the USB stick failed."}[status['usb']])
    if status['note']:
        print("NOTE: %s." % (status['note'],))
    print("The upgrades themselves aren't in it. After the firmware update, run:")
    print("    python3 m1d.py install --restart")

def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('command', choices=['check', 'install', 'uninstall', 'undo', 'save', 'reports'])
    p.add_argument('choice', nargs='?', choices=sorted(REPORT_CHOICES))
    p.add_argument('--restart', action='store_true')
    p.add_argument('--original', action='store_true')
    p.add_argument('--with', dest='with_', action='append', default=[], metavar='NAME')
    p.add_argument('--from', dest='from_', metavar='FILE')
    p.add_argument('--shaper', action='store_true')
    p.add_argument('--without', action='append', default=[], metavar='NAME')
    p.add_argument('--no-screen', action='store_true')
    p.add_argument('--reports', choices=sorted(REPORT_CHOICES), metavar='WHICH')
    args = p.parse_args()
    if args.choice and args.command != 'reports':
        p.error("%s goes with the command reports" % (args.choice,))
    try:
        if args.command not in ('check', 'reports'):
            remove_moonraker_copies()       # of a run that a power cut stopped
        globals()['cmd_' + args.command](Package(), args)
    except Stop as e:
        sys.exit("STOPPED: %s" % (e.args[0],))
    except OSError as e:
        # Not while files were changed: change() takes care of that itself
        sys.exit("STOPPED: a file can't be read or written (%s). Solve that, then run the"
                 " same command again." % (e,))

if __name__ == '__main__':
    main()
