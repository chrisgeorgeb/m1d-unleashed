# Updates M1D Unleashed from the touchscreen. Version 3
#
# A Moonraker component. The touchscreen can ask for a few things, and none of them takes an
# address, a file or a command:
#   GET  /server/m1d_update/status    what is installed, what is new, how far an update is
#   POST /server/m1d_update/check     look on GitHub now
#   POST /server/m1d_update/install   version=0.2.0: install the version that was found
#   POST /server/m1d_update/clear     the result was read
#   POST /server/m1d_update/shown     the new pages are on the screen (they say so themselves)
#   POST /server/m1d_update/auto      on=true or false: the switch Automatic Updates
#   POST /server/m1d_update/later     not now: the automatic update waits a day
#   POST /server/m1d_update/firmware  to=187: make ready for an update of Sovol's firmware
#
# It installs only a published release of the repository below, over HTTPS, if the size and the
# checksum are right, and only a newer version. Without the request above it installs only if the
# switch Automatic Updates is on, and then only a version that is public for 2 days, on a printer
# that did nothing for 30 minutes, after a notice of one minute on the screen. The switch is on at
# first if the pages with that switch and notice are on the printer, and "daily: False" is not set.
#
# The work is done by this same file as a program of its own (a systemd unit), because Klipper,
# Moonraker and the touchscreen all restart during it. It uses the package's own installer.
# If the printer or the screen doesn't start with the new version, the old one comes back.
#
# It works only where m1d.py installed the upgrades. If they were put there by hand, it asks
# GitHub nothing, installs nothing, writes nothing, and says so.
#
# A firmware update by Sovol puts its own settings files back, so nothing of ours is loaded after
# it. This file then runs as a program from the kept copy of the package (m1d-firmware.service,
# written by m1d.py). It installs a version that was tested with the new firmware, if the owner
# started the update from our page or Automatic Updates was on. It never starts an update by Sovol.
#
# moonraker.conf needs the line [m1d_update]. "daily: False" below it stops the daily look.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import asyncio, calendar, hashlib, json, logging, os, re, shutil, stat, subprocess, sys, tarfile, time
import urllib.error, urllib.parse, urllib.request

# The repository must have its final name before the first release: an installed version only
# trusts this one
REPOSITORY = 'chrisgeorgeb/m1d-unleashed'
API = 'https://api.github.com/repos/' + REPOSITORY + '/releases/latest'
FILES = 'https://github.com/' + REPOSITORY + '/releases/download/'
HOSTS = ('github.com', 'api.github.com', 'objects.githubusercontent.com',
         'release-assets.githubusercontent.com')
NAME = 'm1d-unleashed-'

HOME = os.environ.get('M1D_HOME', '/home/sovol')
MOONRAKER = os.environ.get('M1D_MOONRAKER', 'http://127.0.0.1:7125')
ROOT = os.environ.get('M1D_ROOT', '')           # for the tests
STATE = HOME + '/m1d-unleashed-state/'
WORK = STATE + 'update/'
PACKAGE = STATE + 'package'                     # the installed version, kept by m1d.py
UNIT = 'm1d-update'
SCREEN = ['opt/m1d-screen', 'opt/sovol_ui_m1d',
          'etc/systemd/system/sovol_ui.service.d/m1d-screen.conf']
SCREEN_WAIT = float(os.environ.get('M1D_SCREEN_WAIT', '150'))
BIGGEST, UNPACKED, MOST_FILES = 60000000, 300000000, 5000       # bytes, bytes, files
ROOM = 400000000
STEPS = [['download', 'Download'], ['check', 'Check the file'], ['save', 'Save the old version'],
         ['install', 'Install'], ['klipper', 'Restart the printer software'],
         ['screen', 'Restart the screen']]
# Automatic updates, in seconds
IDLE = 1800             # the printer did nothing for so long
IDLE_RESULT = 43200     # the same after a print: a restart removes its result from the screen
AGE = 172800            # the version is public for so long: a bad one can be withdrawn
NOTICE = 60             # the screen says it before
LATER = 86400           # after "Not Now", and before a second try
TRIES = 3
BUSY = "Unavailable while printer is operating"
MOMENT = 3.             # so long Klipper may say Printing without a job. Then it is one

# After a firmware update by Sovol
FIRMWARE_STEPS = [['save', 'Back up the settings'], ['download', 'Get M1D Unleashed'],
                  ['firmware', 'Install the firmware'], ['install', 'Put M1D Unleashed back'],
                  ['klipper', 'Restart the printer software'], ['screen', 'Restart the screen']]
SERVICE = 'm1d-firmware'                        # written by m1d.py
CONFIG = HOME + '/printer_data/config/'
VERSION_FILE = os.environ.get('M1D_VERSION_FILE', '/usr/local/etc/sovol_app.ini')
SOVOL_LIST = ROOT + '/var/lib/dpkg/info/mp5905-client.list'
AT_ONCE = 7200          # so long after Sovol's update the return doesn't wait until the printer is idle
PATIENCE = float(os.environ.get('M1D_PATIENCE', '1200'))        # for the end of Sovol's update

BY_HAND = "The upgrades on this printer were not installed with the M1D Unleashed installer"

class Problem(Exception):
    pass

class Nothing(Problem):
    """No published version: not a fault"""

def number(text):
    """(0, 2, 0) for 0.2.0 or v0.2.0, else None"""
    m = re.match(r'v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})\Z', str(text))
    return tuple(int(x) for x in m.groups()) if m else None

def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default

def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.new', 'w') as f:
        json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + '.new', path)

def installed():
    return load(STATE + 'state.json', {}).get('version', '')

def by_hand():
    """m1d.py didn't install the upgrades here, so it must not replace or reverse them"""
    return number(installed()) is None or not os.path.isfile(PACKAGE + '/m1d.py')

# ---- Sovol's firmware ----

def text_of(path):
    try:
        with open(path, errors='replace') as f:
            return f.read()
    except OSError:
        return ''

def firmware():
    m = re.search(r'^firmware_version\s*=\s*(\d+)', text_of(VERSION_FILE), re.M)
    return m.group(1) if m else ''

def firmware_code(text):
    """187 for 187_10_1001, as Sovol's screen names it"""
    m = re.match(r'(\d{1,6})(_\d+)*\Z', str(text))
    return m.group(1) if m else ''

def knows(folder):
    """The Sovol firmware that this version of the package was tested with"""
    try:
        names = os.listdir(folder + '/sovol-versions')
    except OSError:
        return []
    return sorted(m.group(1) for m in (re.match(r'firmware-(\d+)\.json\Z', n) for n in names) if m)

def replaced():
    """Sovol's package was installed after our last install, and Klipper no longer loads ours.
    After an uninstall there is no state.json: then this is never true"""
    was = load(STATE + 'state.json', {}).get('sovol')
    try:
        when = int(os.path.getmtime(SOVOL_LIST))
    except OSError:
        when = 0
    return bool(was) and was != [firmware(), when] and '[include m1d-unleashed/upgrades.cfg]' not in [
        l.strip() for l in text_of(CONFIG + 'printer.cfg').splitlines()]

def moonraker_sections():
    """Only the names: a section can hold a password"""
    return re.findall(r'^\[(\w[\w ]*)\]', text_of(CONFIG + 'moonraker.conf'), re.M)

# ---- GitHub ----

def allowed(url):
    u = urllib.parse.urlsplit(url)
    return u.scheme == 'https' and u.hostname in HOSTS and u.port in (None, 443)

class Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl):
            raise Problem("GitHub sent the printer to another place. Nothing was downloaded")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def fetch(url, most, to=None, share=None, size=0):
    """The answer as bytes, or written to the file `to`"""
    if not allowed(url):
        raise Problem("This address is not allowed")
    req = urllib.request.Request(url, headers={'User-Agent': 'm1d-unleashed'})
    opener = urllib.request.build_opener(Redirects)
    try:
        with opener.open(req, timeout=20) as reply:
            data, got = [], 0
            while True:
                part = reply.read(65536)
                if not part:
                    break
                got += len(part)
                if got > most:
                    raise Problem("The file is larger than it should be")
                if to is None:
                    data.append(part)
                else:
                    to.write(part)
                if share and size:
                    share(min(1., got / float(size)))
            return b''.join(data)
    except urllib.error.HTTPError as e:
        if e.code == 404 and url == API:
            raise Nothing("There is no published version yet")
        if e.code == 404:
            raise Problem("The newest version on GitHub is not complete. Try again later")
        if e.code in (403, 429):
            raise Problem("GitHub is busy. Try again in one hour")
        raise Problem("GitHub does not answer correctly (%d). Try again later" % (e.code,))
    except urllib.error.URLError as e:
        if 'CERTIFICATE' in str(e.reason):
            raise Problem("The connection is not safe. Check the date and time of the printer")
        raise Problem("The printer cannot reach GitHub. Check the network")
    except OSError:
        raise Problem("The connection to GitHub stopped. Try again")

def plain(text):
    """The changes in the notes of a release: the bold start of its list lines. Without
    any bold ones, the whole list lines"""
    out, lines = [], str(text or '').splitlines()
    short = [m.group(1) for m in (re.match(r'\s*[-*+]\s+\*\*(.+?)\*\*', x) for x in lines) if m]
    if short:
        lines = ['- ' + x.rstrip('.') for x in short]
    for line in lines:
        m = re.match(r'\s*[-*+]\s+(.*)', line)
        if m:
            t = re.sub(r'!?\[([^\]]*)\]\([^)]*\)', r'\1', m.group(1))
            t = re.sub(r'<[^>]*>|[*`]', '', t).strip()
            if t:
                out.append(t[:300])
    return out[:40]

def moment(text):
    try:
        return calendar.timegm(time.strptime(str(text), '%Y-%m-%dT%H:%M:%SZ'))
    except ValueError:
        return 0

def newest():
    try:
        r = json.loads(fetch(API, 2000000).decode())
        tag, version = r['tag_name'], number(r['tag_name'])
        assets = {a['name']: a for a in r['assets']}
        if version is None or r.get('draft') or r.get('prerelease'):
            raise Nothing("There is no published version yet")
        text = '%d.%d.%d' % version
        a = assets[NAME + text + '.tar.gz']
        assets['SHA256SUMS']
        digest = str(a.get('digest') or '')
        # For which firmware it was tested. Only a hint: the package itself is checked again
        sovol = []
        if 'firmware.json' in assets:
            said = json.loads(fetch(FILES + urllib.parse.quote(tag, safe='') + '/firmware.json',
                                    10000).decode())
            sovol = [str(int(n)) for n in said['sovol']]
        return {'version': text, 'tag': tag, 'size': int(a['size']), 'digest': digest,
                'changes': plain(r.get('body')), 'published': moment(r.get('published_at')),
                'sovol': sovol}
    except (KeyError, TypeError, ValueError, AttributeError):
        raise Problem("The newest version on GitHub is not complete. Try again later")

def download(new, folder, share):
    """The checked file. Its checksum must be in SHA256SUMS, and be the one GitHub names"""
    name = NAME + new['version'] + '.tar.gz'
    base = FILES + urllib.parse.quote(new['tag'], safe='') + '/'
    if not 0 < new['size'] <= BIGGEST:
        raise Problem("The file has a wrong size")
    sums = fetch(base + 'SHA256SUMS', 100000).decode('ascii', 'replace')
    want = [m.group(1) for m in re.finditer(r'^([0-9a-f]{64}) [ *](\S+)$', sums, re.M)
            if m.group(2) == name]
    if len(want) != 1:
        raise Problem("The checksum of the new version is missing")
    path = folder + '/' + name
    with open(path, 'wb') as f:
        fetch(base + name, new['size'], f, share, new['size'])
        f.flush()
        os.fsync(f.fileno())
    return path, want[0]

def verify(path, want, new):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for part in iter(lambda: f.read(1 << 20), b''):
            h.update(part)
    named = new['digest']
    if (os.path.getsize(path) != new['size'] or h.hexdigest() != want
            or named and named != 'sha256:' + want):
        raise Problem("The downloaded file is damaged. Try again")

def unpack(path, folder, version):
    """Only plain files and folders, all below the one folder of the package"""
    top, total, count = NAME + version, 0, 0
    with tarfile.open(path, 'r:gz') as t:
        for m in t:
            count += 1
            total += m.size
            parts = m.name.split('/')
            if (parts[0] != top or '..' in parts or '' in parts[:-1] or m.name.startswith('/')
                    or not (m.isreg() or m.isdir()) or total > UNPACKED or count > MOST_FILES):
                raise Problem("The new version holds something that is not allowed")
            to = os.path.join(folder, *parts)
            if m.isdir():
                os.makedirs(to, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(to), exist_ok=True)
            with t.extractfile(m) as f, open(to, 'xb') as out:
                shutil.copyfileobj(f, out)
            os.chmod(to, 0o755 if m.mode & stat.S_IXUSR else 0o644)
    if load(folder + '/' + top + '/manifest.json', {}).get('version') != version:
        raise Problem("The new version is not complete")
    return folder + '/' + top

# ---- May it start now ----

def heaters_in(status):
    return [str(h) for h in (status.get('heaters') or {}).get('available_heaters') or []]

def why_not(klipper, first, heat):
    """Why an update can't start, or ''. The two answers come from Klipper"""
    if klipper in ('error', 'shutdown', 'disconnected'):
        return ''       # nothing prints then, and the update may be the cure
    if klipper != 'ready' or not first:
        return "The printer software is still starting"
    if ((first.get('print_stats') or {}).get('state') in ('printing', 'paused')
            or (first.get('idle_timeout') or {}).get('state') == 'Printing'):
        return BUSY
    if any((heat.get(h) or {}).get('target') for h in heaters_in(first)):
        return "Switch the heaters off first"
    if (first.get('configfile') or {}).get('save_config_pending'):
        return "Save the last calibration first"
    return ''

def only_a_moment(first):
    """Klipper also says Printing for a moment after a change of the light or a fan"""
    return ((first.get('print_stats') or {}).get('state') not in ('printing', 'paused')
            and (first.get('idle_timeout') or {}).get('printing_time', MOMENT) < MOMENT)

def allowed_from(auto, new):
    """From when a version may be installed without a touch, or None for never"""
    if (not auto.get('on') or not new or not new.get('published')
            or auto.get('version') == new['version'] and auto.get('tries', 0) >= TRIES):
        return None
    return max(new['published'] + AGE, auto.get('after', 0))

def pages_tell():
    """The pages on this printer have the switch, and the notice before an automatic update"""
    try:
        with open(ROOT + '/' + SCREEN[0] + '/screen/ModUpdates.qml') as f:
            return '/server/m1d_update/auto' in f.read()
    except (OSError, ValueError):
        return False

def tried(version, tries, **more):
    """Notes a try. TRIES or more: this version is never again installed without a touch"""
    auto = load(WORK + 'auto.json', {})
    auto.update(more, version=version, tries=tries)
    save(WORK + 'auto.json', auto)

FIRST = {'print_stats': ['state'], 'idle_timeout': ['state', 'printing_time'], 'heaters': ['available_heaters'],
         'configfile': ['save_config_pending']}

# ---- The work, as a program of its own ----

class Work:
    def __init__(self, run):
        self.run = run
        self.new = run['new']
        self.log = open(WORK + 'log.txt', 'w')
        self.told = 0.
    def tell(self, step=None, share=None, **more):
        if share is not None and time.time() - self.told < .5 and share < 1.:
            return
        self.told = time.time()
        if step:
            self.run['step'] = step
        self.run.update(more, share=share or 0., time=time.time())
        save(WORK + 'run.json', self.run)
    def call(self, command, watch=None):
        """(ended well, what it said)"""
        self.log.write('\n$ %s\n' % (' '.join(command),))
        p = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, cwd=HOME)
        out = []
        for line in p.stdout:
            line = line.decode('utf-8', 'replace')
            out.append(line)
            self.log.write(line)
            self.log.flush()
            if watch:
                watch(line)
        return p.wait() == 0, ''.join(out)
    def root(self, *command):
        return self.call(([] if ROOT else ['sudo', '-n']) + list(command))
    def python(self, file, *args, **more):
        root = more.pop('root', False)
        return self.call((['sudo', '-n'] if root and not ROOT else [])
                         + ['/usr/bin/python3' if not ROOT else sys.executable, '-I', '-B', '-u',
                            file] + list(args), **more)
    def ask(self, path):
        with urllib.request.urlopen(MOONRAKER + path, timeout=10) as reply:
            return json.load(reply)['result']
    def must_be_free(self):
        for i in range(8):              # up to 4 s: a change of the light looks like a job
            why = self.not_free()
            if why != BUSY:
                break
            time.sleep(.5)
        if why:
            raise Problem(("The printer started to operate" if why == BUSY else why)
                          + ". Nothing changed")
    def not_free(self):
        try:
            state = self.ask('/server/info').get('klippy_state')
            first = heat = {}
            if state == 'ready':
                q = '&'.join(k + '=' + ','.join(v) for k, v in FIRST.items())
                first = self.ask('/printer/objects/query?' + q)['status']
                names = heaters_in(first)
                if names:
                    q = '&'.join(urllib.parse.quote(n) + '=target' for n in names)
                    heat = self.ask('/printer/objects/query?' + q)['status']
        except (OSError, ValueError, KeyError):
            raise Problem("The printer does not answer. Nothing changed")
        if self.run.get('auto') and state != 'ready':
            raise Problem("The printer software is not ready. Nothing changed")
        return why_not(state, first, heat)

    def go(self):
        try:
            text = self.update()
            self.tell(state='done', text=text)
        except Problem as e:
            self.failed(str(e))
        except Exception as e:
            logging.exception("m1d_update")
            self.log.write(repr(e))
            text = "The update stopped because of a fault. Nothing changed"
            if self.run['step'] in ('install', 'klipper', 'screen'):
                try:
                    self.back(os.path.exists(WORK + 'screen.tar'), "The update stopped")
                except Exception as e2:
                    text = str(e2)
            self.failed(text)
        for n in ('new', 'old', 'download'):
            shutil.rmtree(WORK + n, ignore_errors=True)
        if os.path.exists(WORK + 'screen.tar'):
            self.root('rm', '-f', WORK + 'screen.tar')

    def failed(self, text):
        # Nobody asked for an automatic one: if nothing changed, it covers no page of the screen
        self.tell(state='failed', text=text, quiet=bool(self.run.get('auto'))
                  and self.run['step'] in ('download', 'check', 'save'))

    def update(self):
        version, again = self.new['version'], self.run.get('again')
        # After an interrupted update the saved old version is enough
        if by_hand() and not (again and os.path.isfile(WORK + 'old/m1d.py')):
            raise Problem(BY_HAND + ". Nothing changed")
        for n in ('new', 'download') + (() if again else ('old',)):
            shutil.rmtree(WORK + n, ignore_errors=True)
        if shutil.disk_usage(HOME).free < ROOM:
            raise Problem("There is not enough free space. Remove old print files first")
        os.makedirs(WORK + 'download')
        self.tell('download')
        path, want = download(self.new, WORK + 'download', lambda s: self.tell(share=s))
        self.tell('check')
        verify(path, want, self.new)
        folder = unpack(path, WORK + 'new', version)
        self.must_be_free()
        ok, said = self.python(folder + '/m1d.py', 'check')
        if not ok:
            raise Problem(self.plainly(said) + ". Nothing changed")
        pages = os.path.exists(ROOT + '/' + SCREEN[2])
        if pages:
            ok, said = self.python(folder + '/touchscreen/install.py', 'check')
            if not ok:
                raise Problem("The new pages do not fit this printer. Nothing changed")
        self.tell('save')
        self.keep_old(pages, again)
        self.must_be_free()
        # From here on a failure means that this version doesn't fit: a person must decide
        tried(version, TRIES)
        self.tell('install')
        def watch(line):
            if line.startswith('Klipper is restarting') and self.run['step'] == 'install':
                self.tell('klipper')
        ok, said = self.python(folder + '/m1d.py', 'install', '--no-screen', '--restart', watch=watch)
        if not ok:
            if 'STOPPED:' in said and "still doesn't start" not in said:
                # The installer put everything back itself, or never began
                raise Problem("The printer software did not start with version %s. The old version"
                              " is back" % (version,) if 'was reversed' in said
                              else self.plainly(said) + ". The old version stays")
            self.back(False, "The installation of version %s failed" % (version,))
        if not self.answers():
            self.back(False, "A part of version %s did not start" % (version,))
        if pages:
            self.pages(folder)
        return ''

    def plainly(self, said):
        if 'differs from the versions' in said or 'Macro.cfg:' in said:
            return "This version does not fit the firmware of this printer"
        m = re.search(r'STOPPED: (.*)', said)
        return m.group(1).rstrip('.') if m else "The new version cannot be installed"

    def keep_old(self, pages, again):
        if not os.path.isdir(WORK + 'old'):
            if not os.path.isfile(PACKAGE + '/m1d.py'):
                raise Problem("The old version is not on the printer. Do this update with a "
                              "computer")
            shutil.rmtree(WORK + 'old.part', ignore_errors=True)
            shutil.copytree(PACKAGE, WORK + 'old.part')
            os.rename(WORK + 'old.part', WORK + 'old')
        if self.python(WORK + 'old/m1d.py', 'check')[1].find('damaged') >= 0:
            raise Problem("The copy of the old version is damaged. Do this update with a computer")
        if pages and not (again and os.path.exists(WORK + 'screen.tar')):
            there = [p for p in SCREEN if os.path.exists(ROOT + '/' + p)]
            ok, _ = self.root('tar', '-C', ROOT or '/', '-cf', WORK + 'screen.part', *there)
            if not ok or not self.root('mv', WORK + 'screen.part', WORK + 'screen.tar')[0]:
                raise Problem("The old version could not be saved. Nothing changed")
        self.root('sync')

    def answers(self):
        """This component itself still works in the new version"""
        end = time.time() + 60
        while time.time() < end:
            try:
                return 'installed' in self.ask('/server/m1d_update/status')
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return False
            except (OSError, ValueError, KeyError):
                pass
            time.sleep(1)
        return False

    def restart_screen(self):
        # Three starts in five minutes would bring the original screen. These don't count
        self.root('rm', '-f', ROOT + '/run/m1d-screen-starts')
        return self.root('systemctl', 'restart', 'sovol_ui')[0]

    def pages(self, folder):
        version = self.new['version']
        ok, _ = self.python(folder + '/touchscreen/install.py', root=True)
        if not ok:
            self.back(True, "The new pages could not be installed")
        if os.path.exists(WORK + 'shown'):
            os.remove(WORK + 'shown')
        ok = self.restart_screen()
        # Told only now. What says "shown" from here on is the new program, not the old one
        self.tell('screen')
        end = time.time() + SCREEN_WAIT
        while ok and time.time() < end:
            if load(WORK + 'shown', None) == self.run['id']:
                return
            time.sleep(.5)
        self.back(True, "The screen did not start with version %s" % (version,))

    def back(self, pages, why):
        self.tell(back=True)
        ok = True
        if pages:
            there = [ROOT + '/' + p for p in SCREEN]
            ok = self.root('rm', '-rf', *there)[0] and self.root(
                'tar', '-C', ROOT or '/', '-xpf', WORK + 'screen.tar')[0]
            ok = self.root('systemctl', 'daemon-reload')[0] and ok
        ok = self.python(WORK + 'old/m1d.py', 'install', '--no-screen', '--restart')[0] and ok
        if pages:
            ok = self.restart_screen() and ok
        raise Problem(why + (". The old version is back" if ok else ". The old version did not"
                      " come back correctly. Run the installer on a computer"))

class Ready(Work):
    """Before an update of Sovol's firmware: a backup, and the version that comes back after it"""
    def update(self):
        if by_hand():
            raise Problem(BY_HAND + ". Nothing changed")
        self.tell('save')
        self.must_be_free()
        if not self.python(PACKAGE + '/m1d.py', 'save')[0]:
            raise Problem("The backup failed. Nothing changed")
        shutil.rmtree(WORK + 'next', ignore_errors=True)
        if self.new:
            self.fetch_next()
        self.must_be_free()
        save(WORK + 'plan.json', {'to': self.run['to'], 'time': time.time()})
        self.tell('firmware')
        return ''
    def fetch_next(self):
        if shutil.disk_usage(HOME).free < ROOM:
            raise Problem("There is not enough free space. Remove old print files first")
        for n in ('new', 'download'):
            shutil.rmtree(WORK + n, ignore_errors=True)
        os.makedirs(WORK + 'download')
        self.tell('download')
        path, want = download(self.new, WORK + 'download', lambda s: self.tell(share=s))
        verify(path, want, self.new)
        os.rename(unpack(path, WORK + 'new', self.new['version']), WORK + 'next')

class Return(Ready):
    """After it: the upgrades go in again. If they don't start, m1d.py takes them out, and the
    printer stays as Sovol's update left it"""
    def update(self):
        folder, pages = self.run['folder'], os.path.exists(ROOT + '/' + SCREEN[2])
        had = load(WORK + 'back.json', {}).get('moonraker', [])
        self.tell('install')
        def watch(line):
            if line.startswith('Klipper is restarting') and self.run['step'] == 'install':
                self.tell('klipper')
        ok, said = self.python(folder + '/m1d.py', 'install', '--no-screen', '--restart', watch=watch)
        if not ok:
            raise Problem(self.plainly(said) + ". The printer works with the original software")
        m = re.search(r'no longer has measured values for: (.*)\.', said)
        self.run['measure'] = m.group(1).split(', ') if m else []
        self.run['sections'] = [n for n in had if n not in moonraker_sections()]
        if not self.answers():
            raise Problem("The upgrades are back, but Moonraker did not start one of them")
        if pages:
            if not self.python(folder + '/touchscreen/install.py', 'check')[0]:
                raise Problem("The upgrades are back. The new screen pages do not fit this firmware")
            self.pages(folder)
        return ''
    def back(self, pages, why):
        if pages:
            folder = PACKAGE if os.path.isdir(PACKAGE + '/touchscreen') else self.run['folder']
            self.python(folder + '/touchscreen/install.py', 'undo', root=True)
            self.restart_screen()
            why = "The upgrades are back. The new screen pages do not start with this firmware"
        raise Problem(why)

def settled():
    """Sovol's updater has ended, and its restarts too"""
    end = time.time() + PATIENCE
    while time.time() < end:
        if subprocess.call(['pgrep', '-x', 'install_deb'], stdout=subprocess.DEVNULL) != 0:
            try:
                with urllib.request.urlopen(MOONRAKER + '/server/info', timeout=10) as reply:
                    if json.load(reply)['result'].get('klippy_state') in ('ready', 'error', 'shutdown'):
                        return True
            except (OSError, ValueError, KeyError):
                pass
        time.sleep(2)
    return False

def after():
    """Started by m1d-firmware.path and .timer. Puts the upgrades back if Sovol's update removed them"""
    if by_hand() or not replaced():
        return "nothing to do"
    plan = load(WORK + 'plan.json', None)
    if not plan and not load(WORK + 'back.json', {}).get('on'):
        return "the owner did not ask for it, and Automatic Updates is off"
    if not settled():
        return "Sovol's update has not ended"
    now, notes = firmware(), load(WORK + 'after.json', {})
    if notes.get('firmware') != now:
        notes = {'firmware': now, 'failed': [], 'looked': 0}
    run = {'id': '%d' % (time.time() * 1000,), 'kind': 'return', 'unit': SERVICE, 'state': 'working',
           'step': 'install', 'share': 0., 'text': '', 'from': '', 'to': '', 'new': None,
           'back': False, 'auto': True, 'firmware': now, 'time': time.time()}
    worker = Return(run)
    def fits(folder):
        version = load(folder + '/manifest.json', {}).get('version', '')
        return (number(version) and version not in notes['failed'] and now in knows(folder)
                and worker.python(folder + '/m1d.py', 'check')[0])
    folder = next((f for f in (WORK + 'next', PACKAGE) if fits(f)), None)
    if not folder and time.time() - notes['looked'] > 80000:
        notes['looked'] = time.time()
        save(WORK + 'after.json', notes)
        try:
            new = newest()
            if (now in new['sovol'] and new['version'] not in notes['failed']
                    and 0 < new['published'] < time.time() - AGE):
                shutil.rmtree(WORK + 'next', ignore_errors=True)
                worker.new = new
                worker.tell = lambda *a, **k: None      # no screen of ours to tell it to
                worker.fetch_next()
                del worker.tell
                folder = WORK + 'next' if fits(WORK + 'next') else None
        except Problem as e:
            return str(e)
    if not folder:
        return "no version for firmware %s yet" % (now,)
    try:
        worker.must_be_free()
        if time.time() - os.path.getmtime(SOVOL_LIST) > AT_ONCE and worker.ask(
                '/printer/objects/query?idle_timeout=state')['status']['idle_timeout']['state'] != 'Idle':
            return "the printer is not idle"
    except (Problem, OSError, ValueError, KeyError) as e:
        return str(e) or "the printer does not answer"
    run.update(folder=folder, to=load(folder + '/manifest.json', {})['version'])
    worker.new = {'version': run['to']}
    # Before the start: one that fails, or that a power cut stops, is not tried for ever
    tries = notes['tries'] = notes.get('tries', 0) + 1
    if tries >= TRIES:
        notes['failed'].append(run['to'])
        notes['tries'] = 0
    save(WORK + 'after.json', notes)
    worker.go()
    if not replaced():
        for n in ('plan.json', 'after.json'):
            if os.path.exists(WORK + n):
                os.remove(WORK + n)
        shutil.rmtree(WORK + 'next', ignore_errors=True)
    elif run['state'] == 'failed' and run['to'] not in notes['failed']:
        notes['failed'].append(run['to'])
        notes['tries'] = 0
        save(WORK + 'after.json', notes)
    return "%s: %s" % (run['state'], run['text'])

def work():
    if sys.argv[1:] == ['after']:
        print(after())
        return
    run = load(WORK + 'run.json', {})
    if run.get('state') != 'working' or len(sys.argv) != 2 or sys.argv[1] != run.get('id'):
        sys.exit("There is nothing to do")
    (Ready if run.get('kind') == 'ready' else Work)(run).go()

# ---- In Moonraker ----

class M1dUpdate:
    def __init__(self, config):
        self.server = config.get_server()
        self.daily = config.getboolean('daily', True)
        self.found = load(WORK + 'found.json', {})
        self.checking, self.asked, self.looked = False, 0., 0.
        self.starting = False
        self.auto = self._switch(load(WORK + 'auto.json', {}))
        self.quiet = self.soon = None       # since when the printer does nothing, when it starts
        self.loop = self.server.get_event_loop()
        for name, way in (('status', 'GET'), ('check', 'POST'), ('install', 'POST'),
                          ('clear', 'POST'), ('shown', 'POST'), ('auto', 'POST'),
                          ('later', 'POST'), ('firmware', 'POST')):
            self.server.register_endpoint('/server/m1d_update/' + name, [way],
                                          getattr(self, '_' + name))
        self.timer = self.loop.register_timer(self._daily)
        self.timer2 = self.loop.register_timer(self._automatic)
    def component_init(self):
        self.timer.start(delay=600.)
        self.timer2.start(delay=60.)
        self._remember()
    def close(self):
        self.timer.stop()
        self.timer2.stop()
    def _remember(self):
        """For after a firmware update by Sovol: it takes this part out of moonraker.conf"""
        now = {'on': bool(self.auto.get('on')), 'moonraker': moonraker_sections()}
        if not by_hand() and load(WORK + 'back.json', None) != now:
            save(WORK + 'back.json', now)
    async def _daily(self, eventtime):
        if ((self.daily or self.auto.get('on')) and not by_hand()
                and time.time() - self.found.get('time', 0) > 86000):
            await self._look()
        return eventtime + 3600.

    async def _automatic(self, eventtime):
        try:
            if not await self._wait_for_quiet():
                self.quiet = self.soon = None
        except Exception:
            logging.exception("m1d_update")
            self.quiet = self.soon = None
        return eventtime + (2. if self.soon else 20.)
    async def _wait_for_quiet(self):
        """True while everything is as an automatic update needs it"""
        # The update itself writes there too
        self.auto = self._switch(load(WORK + 'auto.json', {}))
        if not self.auto.get('on') or self.starting or by_hand():
            return False
        run = await self.loop.run_in_thread(self._run)
        new = self._can(run)
        start = allowed_from(self.auto, new)
        # One that was cut off is never finished without a person
        if start is None or time.time() < start or run.get('cut'):
            return False
        state, first, heat = await self._printer()
        if state != 'ready' or why_not(state, first, heat):
            return False
        now = time.monotonic()
        if self.quiet is None:
            self.quiet = now
        result = (first.get('print_stats') or {}).get('state') != 'standby'
        if now - self.quiet < (IDLE_RESULT if result else IDLE):
            return True
        if self.soon is None:
            # Is it still there? A bad version may have been withdrawn since the last look
            await self._look()
            if self.found.get('problem') or self.found.get('new') != new:
                return False
            self.soon = time.monotonic() + NOTICE
        elif now >= self.soon:
            await self._start(new['version'], True)
            return False
        return True
    async def _look(self):
        if self.checking:
            return
        self.checking = True
        try:
            new, problem, none = await self.loop.run_in_thread(self._newest)
            old = None if none else self.found.get('new')
            self.found = {'new': new or old, 'problem': problem, 'none': none,
                          'time': time.time()}
            await self.loop.run_in_thread(save, WORK + 'found.json', self.found)
        except Exception:
            logging.exception("m1d_update")
        finally:
            self.checking = False
    def _newest(self):
        try:
            return newest(), '', False
        except Nothing:
            return None, '', True
        except Problem as e:
            return None, str(e), False
    async def _printer(self):
        state = str(self.server.lookup_component('klippy_connection').state)
        first = heat = {}
        if state == 'ready':
            apis = self.server.lookup_component('klippy_apis')
            first = await apis.query_objects(FIRST, {})
            names = heaters_in(first)
            if names:
                heat = await apis.query_objects({n: ['target'] for n in names}, {})
        return state, first, heat
    async def _why(self):
        """What the page shows. A light that was switched on is no reason"""
        state, first, heat = await self._printer()
        why = why_not(state, first, heat)
        return '' if why == BUSY and only_a_moment(first) else why
    async def _why_not_start(self):
        """The same before an update. This one waits, because a job can have begun just now"""
        for i in range(8):
            why = why_not(*await self._printer())
            if why != BUSY:
                break
            await asyncio.sleep(.5)
        return why
    def _run(self, now=False):
        """The running or last update. A power cut leaves one that nobody works on"""
        run = load(WORK + 'run.json', {})
        if run.get('state') == 'working' and (now or not self.starting
                                              and time.time() - self.looked > 3.):
            self.looked = time.time()
            if subprocess.call(['systemctl', 'is-active', '--quiet', run.get('unit', UNIT)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) != 0:
                run = load(WORK + 'run.json', {})       # it may have ended just now
                if run.get('state') == 'working':
                    cut = not run.get('kind') and (
                        run['step'] in ('install', 'klipper', 'screen')
                        or bool(run.get('back')))
                    run.update(state='failed', cut=cut, quiet=bool(run.get('auto')) and not cut,
                               text="The update was interrupted. "
                               + ("Start it again" if run.get('kind') else "Install it again"))
                    save(WORK + 'run.json', run)
        return run
    def _can(self, run):
        """The version that may be installed now, or None"""
        new, now = self.found.get('new') or {}, number(installed())
        if not new or not now or run.get('state') == 'working':
            return None
        v = number(new['version'])
        if new.get('sovol') and firmware() and firmware() not in new['sovol']:
            return None         # for another firmware by Sovol. See _fits
        return new if v > now or v == now and run.get('cut') else None
    def _fits(self):
        """{firmware by Sovol: the version of ours for it}"""
        out = {n: installed() for n in knows(PACKAGE)}
        new, now = self.found.get('new') or {}, number(installed())
        if new and now and number(new['version']) > now:
            out.update((n, new['version']) for n in new.get('sovol', []) if n not in out)
        return out
    async def _status(self, request):
        run = await self.loop.run_in_thread(self._run)
        new, can = self.found.get('new') or {}, self._can(run)
        hand = by_hand() and not (run.get('state') or run.get('cut'))
        if hand:
            return {'installed': '', 'newest': '', 'fresh': False, 'byHand': True, 'none': False,
                    'changes': [], 'size': 0, 'checked': 0, 'checking': False, 'problem': '',
                    'why': '', 'steps': STEPS, 'run': None, 'auto': False, 'autoFrom': 0,
                    'autoNote': '', 'soon': 0, 'firmware': None}
        quiet = run.get('state') == 'failed' and bool(run.get('quiet'))
        start = allowed_from(self.auto, can)
        note = run.get('text', '') if quiet and can else ''
        if can and start is None and self.auto.get('on') and not note:
            note = "The last try failed. Touch Update"      # never again without a person
        start = start or 0
        return {
            'byHand': False, 'none': self.found.get('none', False),
            'installed': installed(), 'newest': new.get('version', ''), 'fresh': can is not None,
            'changes': new.get('changes', []), 'size': new.get('size', 0),
            'checked': self.found.get('time', 0), 'checking': self.checking,
            'problem': self.found.get('problem', ''), 'why': await self._why(),
            'steps': FIRMWARE_STEPS if run.get('kind') else STEPS,
            'firmware': {'now': firmware(), 'fits': self._fits(),
                         'plan': os.path.exists(WORK + 'plan.json')},
            'run': {k: run.get(k) for k in ('id', 'state', 'step', 'share', 'text', 'from', 'to',
                                            'back', 'auto', 'kind', 'firmware', 'measure',
                                            'sections', 'time')}
            if run.get('state') and not quiet else None,
            'auto': bool(self.auto.get('on')), 'autoFrom': start if start > time.time() else 0,
            'autoNote': note,
            'soon': max(1, round(self.soon - time.monotonic())) if self.soon else 0}
    async def _check(self, request):
        if by_hand():
            raise self.server.error(BY_HAND)
        if not self.checking and time.time() - self.asked > 5.:
            self.asked = time.time()
            self.loop.register_callback(self._look)
        return 'ok'
    async def _auto(self, request):
        on = request.get_boolean('on')
        if by_hand():
            raise self.server.error(BY_HAND)
        self.soon = None
        await self._keep(on=on)
        return 'ok'
    async def _later(self, request):
        self.quiet = self.soon = None
        await self._keep(after=time.time() + LATER)
        return 'ok'
    async def _keep(self, **more):
        kept = dict(load(WORK + 'auto.json', {}), **more)
        self.auto = self._switch(kept)
        await self.loop.run_in_thread(save, WORK + 'auto.json', kept)
        await self.loop.run_in_thread(self._remember)
    def _switch(self, kept):
        """Until the owner chose, it is on where the owner can see it and switch it off"""
        return kept if 'on' in kept else dict(kept, on=self.daily and pages_tell())
    async def _install(self, request):
        await self._start(request.get_str('version'), False)
        return 'ok'
    async def _firmware(self, request):
        """Makes the printer ready for an update by Sovol. The screen starts that one itself"""
        to = firmware_code(request.get_str('to'))
        if not to:
            raise self.server.error("This is not a firmware version")
        if by_hand():
            raise self.server.error(BY_HAND)
        if self.starting:
            raise self.server.error("An update runs already")
        self.starting = True
        try:
            run = await self.loop.run_in_thread(self._run, True)
            why = await self._why_not_start()
            if run.get('state') == 'working':
                why = "An update runs already"
            elif run.get('cut'):
                why = "Finish the interrupted update first"
            if why:
                raise self.server.error(why)
            new = self.found.get('new')
            get = self._fits().get(to) not in (None, installed())
            self.quiet = self.soon = None
            await self.loop.run_in_thread(self._begin, new if get else None, False, False,
                                          dict(kind='ready', step='save', to=to, firmware=to))
        finally:
            self.starting = False
        return 'ok'
    async def _start(self, version, auto):
        if self.starting:
            raise self.server.error("An update runs already")
        self.starting = True
        try:
            run = await self.loop.run_in_thread(self._run, True)
            if run.get('state') == 'working':
                raise self.server.error("An update runs already")
            if by_hand() and not run.get('cut'):
                raise self.server.error(BY_HAND)
            new, why = self._can(run), await self._why_not_start()
            if new is None or new['version'] != version:
                raise self.server.error("This is not the newest version. Check again")
            if why:
                raise self.server.error(why)
            if auto:
                before = self.auto.get('tries', 0) if self.auto.get('version') == version else 0
                await self._keep(version=version, tries=before + 1, after=time.time() + LATER)
            self.quiet = self.soon = None
            await self.loop.run_in_thread(self._begin, new, bool(run.get('cut')), auto)
        finally:
            self.starting = False
    def _begin(self, new, again, auto, more=None):
        # A copy, because the update replaces this file
        os.makedirs(WORK, exist_ok=True)
        shutil.copyfile(os.path.abspath(__file__), WORK + 'worker.py')
        run = {'id': '%d' % (time.time() * 1000,), 'state': 'working', 'step': 'download',
               'share': 0., 'text': '', 'from': installed(), 'to': (new or {}).get('version'),
               'new': new, 'again': again, 'back': False, 'auto': auto, 'time': time.time()}
        run.update(more or {})
        save(WORK + 'run.json', run)
        # Outside of Moonraker's own unit, or it would end when Moonraker restarts
        p = subprocess.run(['sudo', '-n', 'systemd-run', '--quiet', '--collect', '--unit=' + UNIT,
                            '--uid=%d' % os.getuid(), '--gid=%d' % os.getgid(),
                            '/usr/bin/python3', '-I', '-B', WORK + 'worker.py', run['id']],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if p.returncode != 0:
            logging.info("m1d_update: %s", p.stdout.decode('utf-8', 'replace'))
            run.update(state='failed', cut=again, quiet=auto,
                       text="The update could not start. Nothing changed")
            save(WORK + 'run.json', run)
    async def _clear(self, request):
        run = load(WORK + 'run.json', {})
        if run.get('state') in ('done', 'failed'):
            # An interrupted one can still be installed again
            save(WORK + 'run.json', {'cut': True} if run.get('cut') else {})
        return 'ok'
    async def _shown(self, request):
        run = load(WORK + 'run.json', {})
        if run.get('state') == 'working' and run.get('step') == 'screen' and not run.get('back'):
            save(WORK + 'shown', run['id'])
        return 'ok'

def load_component(config):
    return M1dUpdate(config)

if __name__ == '__main__':
    work()
