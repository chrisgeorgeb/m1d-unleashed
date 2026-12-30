# Backup of the settings, for before a firmware update. Version 2
# (2: the last backup can go to a USB stick later, see COPY and stick)
#
# A firmware update of the Sovol M1D puts Sovol's own files over the ones on the
# printer. The added upgrades are then no longer loaded, and settings in Sovol's files
# are gone. This keeps a copy, so that they can come back with the next install:
#
#   UPGRADE_BACKUP          makes the backup. Not during a print. Takes a few seconds
#   UPGRADE_BACKUP COPY=1   copies the last backup to the USB stick. It makes no new one
#
# printer.upgrade_backup:
#   state      'idle' (none was made), 'working', 'done' or 'failed'
#   time       seconds since 1970 of the last GOOD backup, or None. It stays after a
#              failure and after a restart
#   text       one short line if it failed, 55 characters at most, else empty
#   note       what isn't in the last good one, mostly empty
#   firmware   Sovol's version number at that moment, for example '186', or None
#   files      how many files are in it
#   file       its name in the config folder, where Mainsail can download it, or None
#   usb        'copied', 'failed', or 'none' if there was no USB stick. It is about the
#              last good backup. A stick that is put in later starts at 'none' again
#   stick      true while a USB stick is in the printer
#
# In it: the settings of the added upgrades, Sovol's settings files, the measured values,
# the choices of our touchscreen pages (nothing else from Moonraker's database), and a
# list of what is installed. Never in it: moonraker.conf (only the names of its
# sections), account files, and any file that seems to hold a password or a token.
#
# It is one file, <home>/m1d-unleashed-state/settings/m1d-settings-DATE.tar.gz. The last
# three stay. A copy goes to the config folder and to a USB stick, if there is one.
# The installer of M1D Unleashed reads it. The work is done by a program of its own, so
# Klipper doesn't wait for it. It also runs without Klipper:
#   python3 upgrade_backup.py [HOME]
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if the
# configuration has a [upgrade_backup] section.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import glob, hashlib, io, json, logging, os, re, subprocess, sys, tarfile, time
import urllib.error, urllib.request

NAME = 'm1d-settings-backup.tar.gz'
KEEP = 3
TIMEOUT = 90.
BIGGEST = 2000000            # bytes of one file. All of ours are far smaller
MOONRAKER = os.environ.get('M1D_MOONRAKER', 'http://127.0.0.1:7125')
VERSION_FILE = os.environ.get('M1D_VERSION_FILE', '/usr/local/etc/sovol_app.ini')
ROOT = os.environ.get('M1D_ROOT', '')
MOUNTS = os.environ.get('M1D_MOUNTS', '/proc/self/mounts')
LOOK = 2.                    # seconds between two looks for a USB stick
SCREEN_DATA = 'm1d_screen'
MARKER = '#*# <'
SOVOL = ['Macro.cfg', 'nozzle_changer.cfg', 'extruder.cfg', 'flexible_extruder.cfg',
         'nozzle_heater.cfg', 'auxiliary_feed.cfg', 'printer.cfg', 'saved_variables.cfg',
         'shell_command.cfg', 'timelapse.cfg', 'user_config.cfg', 'chamber_hot.cfg']
RECORDS = ['*.saved', 'print_start_map.json', 'backup_match.json']
SECRET = re.compile(r'^[\s"\']*\w*(password|passwd|token|secret|api_?key)\w*["\']?\s*[:=]'
                    r'\s*[^\s,}]', re.I | re.M)

class Problem(Exception):
    pass

def sha(data):
    return hashlib.sha256(data).hexdigest()

def text_of(data):
    return data.decode('utf-8', 'surrogateescape')

def settings_folder(home):
    return home + '/m1d-unleashed-state/settings/'

def look(path):
    """The bytes of an ordinary file, or None"""
    if not os.path.isfile(path) or os.path.getsize(path) > BIGGEST:
        return None
    with open(path, 'rb') as f:
        return f.read()

def put(path, data):
    # Written next to the file first, so that a failure can't leave half a file
    try:
        with open(path + '.new', 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(path + '.new', path)
    except BaseException:
        if os.path.exists(path + '.new'):
            os.remove(path + '.new')
        raise

def included(config, name, found):
    """The files in the config folder that this one loads, as Klipper does"""
    data = look(config + name)
    if data is None or name in found:
        return found
    found.append(name)
    for word in re.findall(r'^\[include\s+([^\]]+)\]', text_of(data), re.M):
        there = os.path.join(config, os.path.dirname(name), word.strip())
        for path in sorted(glob.glob(there)):
            # Links lead to files of someone else, such as mainsail.cfg
            inside = os.path.relpath(os.path.realpath(path), os.path.realpath(config))
            if not os.path.islink(path) and not inside.startswith('..'):
                included(config, inside, found)
    return found

def version_of(data):
    m = re.search(r'\bversion (\d+)\b', '\n'.join(text_of(data).split('\n')[:6]), re.I)
    return int(m.group(1)) if m else None

def screen_choices():
    """What our touchscreen pages keep in Moonraker. No other part of its database"""
    url = '%s/server/database/item?namespace=%s' % (MOONRAKER, SCREEN_DATA)
    try:
        with urllib.request.urlopen(url, timeout=10) as reply:
            return json.loads(reply.read().decode())['result']['value']
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {}                   # it has none
        raise

def firmware():
    m = re.search(r'^firmware_version\s*=\s*(\S+)', text_of(look(VERSION_FILE) or b''), re.M)
    return m.group(1) if m else 'unknown'

def collect(home):
    """({name under home: bytes}, info)"""
    config, klippy = 'printer_data/config/', 'klipper/klippy/'
    names = [config + n for n in SOVOL]
    loaded = included(home + '/' + config, 'printer.cfg', [])
    loaded = included(home + '/' + config, 'Macro.cfg', loaded)
    names += [config + n for n in loaded]
    for n in RECORDS:
        names += [config + os.path.basename(p) for p in glob.glob(home + '/' + config + n)]
    # Sovol's own copies show which values in its files were changed by the owner
    names += ['patch/config/' + n for n in SOVOL if n not in ('Macro.cfg', 'saved_variables.cfg')]
    state = 'm1d-unleashed-state/'
    names += [state + 'state.json'] + [os.path.relpath(p, home) for p in
                                      glob.glob(home + '/' + state + 'installed/*.cfg')]
    names += ['klipper/chess_imgs/homography_cam%d.json' % n for n in (1, 2)]
    files, left_out = {}, []
    for n in names:
        data = look(home + '/' + n)
        if data is None or n in files:
            continue
        if SECRET.search(text_of(data)):
            left_out.append(n)
        else:
            files[n] = data
    if config + 'printer.cfg' not in files:
        raise Problem("printer.cfg can't be read")
    parts = {}
    for n in sorted(files):
        name = os.path.basename(n)[:-4]
        if n.startswith(config) and n.endswith('.cfg') and os.path.basename(n) not in SOVOL:
            code = look(home + '/%sextras/%s.py' % (klippy, name))
            parts[name] = dict(version=version_of(code or files[n]),
                               sha256=sha(code or files[n]))
    note = []
    try:
        choices = screen_choices()
        files['m1d_screen.json'] = json.dumps(choices, sort_keys=True).encode()
    except Exception:
        note.append("The choices of the touchscreen pages are not in it")
    if left_out:
        note.append("Not in it, because of a possible password: "
                    + ', '.join(os.path.basename(n) for n in left_out))
    printer = text_of(files[config + 'printer.cfg'])
    cut = printer.find(MARKER)
    pages = look(ROOT + '/opt/m1d-screen/files.json')
    info = dict(
        format=1, made=time.strftime('%Y-%m-%d %H:%M'), time=time.time(),
        firmware=firmware(), parts=parts,
        package=json.loads(text_of(files.get(state + 'state.json', b'{}'))).get('version'),
        screen=pages and sha(pages),
        measured=[] if cut < 0 else re.findall(r'^#\*# \[([^\]]+)\]', printer[cut:], re.M),
        # moonraker.conf can hold a password. Its section names say what an update removes
        moonraker=re.findall(r'^\[([^\]]+)\]',
                             text_of(look(home + '/' + config + 'moonraker.conf') or b''), re.M),
        note=note, files={n: sha(d) for n, d in files.items()})
    return files, info

def pack(files, info):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode='w:gz') as tar:
        for n, data in [('info.json', json.dumps(info, indent=1, sort_keys=True).encode())] \
                + sorted(files.items()):
            m = tarfile.TarInfo('m1d-settings/' + n)
            m.size, m.mtime, m.mode = len(data), int(info['time']), 0o600
            tar.addfile(m, io.BytesIO(data))
    return out.getvalue()

def load(path):
    """(files, info) of a backup. Nothing is unpacked to the disk. Raises Problem"""
    try:
        files = {}
        with tarfile.open(path, 'r:gz') as tar:
            for m in tar:
                top, _, n = m.name.partition('/')
                if top == 'm1d-settings' and m.isfile() and m.size <= BIGGEST:
                    files[n] = tar.extractfile(m).read()
        info = json.loads(files.pop('info.json').decode())
        good = {n: sha(d) for n, d in files.items()} == info['files'] and info['format'] == 1
    except Exception as e:
        raise Problem("%s can't be read (%s)" % (path, e))
    if not good:
        raise Problem("%s is damaged" % (path,))
    return files, info

def newest(home):
    found = sorted(glob.glob(settings_folder(home) + 'm1d-settings-*.tar.gz'))
    return found[-1] if found else None

def stick_folder(home):
    # Sovol's screen program finds a stick here
    return home + '/printer_data/gcodes/sda1'

def has_stick(folder):
    # The list of the system, not the stick itself: a bad stick can't hold Klipper up
    try:
        with open(MOUNTS) as f:
            return any(line.split(' ')[1:2] == [folder] for line in f)
    except (IOError, OSError):
        return False

def copy_to_usb(home, data):
    stick = stick_folder(home)
    if not os.path.ismount(stick):
        return 'none'
    try:
        put(stick + '/' + NAME, data)
        return 'copied' if look(stick + '/' + NAME) == data else 'failed'
    except (IOError, OSError):
        return 'failed'

def make(home):
    """Makes a backup and answers the status. A failure is in the status too"""
    folder = settings_folder(home)
    before = last(home)
    try:
        os.makedirs(folder, exist_ok=True)
        os.chmod(os.path.dirname(folder[:-1]), 0o700)
        files, info = collect(home)
        data = pack(files, info)
        path = folder + time.strftime('m1d-settings-%Y%m%d-%H%M%S.tar.gz')
        put(path, data)
        if load(path) != (files, info):
            os.remove(path)
            raise Problem("the backup can't be read back")
        for old in sorted(glob.glob(folder + 'm1d-settings-*.tar.gz'))[:-KEEP]:
            os.remove(old)
        note = list(info['note'])
        out = dict(NOTHING, state='done', time=int(info['time']),
                   firmware=info['firmware'], files=len(files), file=NAME,
                   usb=copy_to_usb(home, data))
        try:
            put(home + '/printer_data/config/' + NAME, data)
        except (IOError, OSError):
            out['file'] = None
            note.append("The copy for a download could not be written")
        out['note'] = '. '.join(note)
    except Exception as e:
        if not isinstance(e, (Problem, IOError, OSError)):
            logging.exception("upgrade_backup")
        why = getattr(e, 'strerror', None) or str(e)
        out = dict(before, state='failed', text=("Backup failed: %s" % (why,))[:55])
    try:
        put(folder + 'last.json', json.dumps(out).encode())
    except (IOError, OSError):
        pass
    return out

def copy_last(home):
    """Copies the last good backup to the USB stick. The backup itself stays as it is"""
    out = last(home)
    path = newest(home)
    data = look(path) if path else None
    out['usb'] = copy_to_usb(home, data) if data else 'failed'
    if out['usb'] == 'none':
        out['usb'] = 'failed'           # the stick was taken out
    try:
        put(settings_folder(home) + 'last.json', json.dumps(out).encode())
    except (IOError, OSError):
        pass
    return out

NOTHING = dict(state='idle', time=None, firmware=None, files=0, file=None, usb='none',
               text='', note='')

def last(home):
    try:
        saved = json.loads(text_of(look(settings_folder(home) + 'last.json') or b'{}'))
        return dict(NOTHING, **{k: v for k, v in saved.items() if k in NOTHING})
    except (ValueError, AttributeError, IOError, OSError):
        return dict(NOTHING)

class UpgradeBackup:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        where = os.path.abspath(self.printer.get_start_args()['config_file'])
        self.home = os.path.dirname(os.path.dirname(os.path.dirname(where)))
        self.status = last(self.home)
        self.process, self.until, self.copying = None, 0., False
        self.folder = os.path.realpath(stick_folder(self.home))
        self.stick = has_stick(self.folder)
        self.timer = self.reactor.register_timer(self._look)
        self.gcode.register_command('UPGRADE_BACKUP', self.cmd_UPGRADE_BACKUP,
                                    desc="Copy the settings, for before a firmware update")
        self.sticks = self.reactor.register_timer(self._look_stick)
        self.printer.register_event_handler(
            'klippy:ready', lambda: self.reactor.update_timer(self.sticks, self.reactor.NOW))
    def _look_stick(self, eventtime):
        now = has_stick(self.folder)
        if now and not self.stick and self.process is None:
            self.status = dict(self.status, usb='none')
        self.stick = now
        return eventtime + LOOK
    def _printing(self):
        now = self.reactor.monotonic()
        job = self.printer.lookup_object('print_stats', None)
        card = self.printer.lookup_object('virtual_sdcard', None)
        return (job is not None and job.get_status(now)['state'] in ('printing', 'paused')
                or card is not None and card.is_active())
    def cmd_UPGRADE_BACKUP(self, gcmd):
        if self.process is not None:
            raise gcmd.error("The backup of the settings is already running")
        if self._printing():
            raise gcmd.error("No backup of the settings during a print")
        copy = bool(gcmd.get_int('COPY', 0, minval=0, maxval=1))
        if copy and not self.status['time']:
            raise gcmd.error("There is no backup of the settings yet")
        if copy and not has_stick(self.folder):
            raise gcmd.error("There is no USB stick in the printer")
        self.copying = copy
        try:
            self.process = subprocess.Popen(
                [sys.executable, '-B', os.path.abspath(__file__), self.home, 'copy' if copy else 'checked'],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, close_fds=True)
        except (IOError, OSError) as e:
            if copy:
                self._ended(dict(self.status, usb='failed'))
                return
            self._ended(dict(self.status, state='failed',
                             text="Backup failed: %s" % (e.strerror,)))
            return
        self.before = self.status
        self.status = dict(self.status, state='working', text='')
        self.until = self.reactor.monotonic() + TIMEOUT
        self.reactor.update_timer(self.timer, self.reactor.monotonic() + .25)
    def _look(self, eventtime):
        if self.process is None:
            return self.reactor.NEVER
        code = self.process.poll()
        if code is None and eventtime < self.until:
            return eventtime + .25
        if code is None:
            self.process.kill()
            self.process.wait()
        self.process = None
        after = last(self.home)
        if self.copying:
            # Only the answer about the stick is new. The backup and its state stay
            self._ended(dict(self.before, usb=after['usb'] if code == 0 else 'failed'))
            return self.reactor.NEVER
        if code not in (0, 1) or after['state'] not in ('done', 'failed'):
            after = dict(self.status, state='failed',
                         text="Backup failed: the program stopped")
        self._ended(after)
        return self.reactor.NEVER
    def _ended(self, status):
        self.status = status
        if self.copying:
            self.copying = False
            self.gcode.respond_info(
                "The backup of the settings is on the USB stick" if status['usb'] == 'copied'
                else "The copy to the USB stick failed. Try another stick")
            return
        if status['state'] == 'done':
            pending = self.printer.lookup_object('configfile').get_status(
                self.reactor.monotonic()).get('save_config_pending')
            if pending:
                status['note'] = '. '.join(
                    [n for n in [status['note']] if n]
                    + ["New measured values are not saved yet, so they are not in it"])
            words = "Settings backup made: %s" % (status['file'] or 'on the printer',)
            words += {'copied': ", also on the USB stick",
                      'failed': ". The copy to the USB stick failed"}.get(status['usb'], '')
            self.gcode.respond_info(words + (". " + status['note'] if status['note'] else ''))
        else:
            self.gcode.respond_info(status['text'])
    def get_status(self, eventtime):
        return dict(self.status, stick=self.stick)

def load_config(config):
    return UpgradeBackup(config)

def main():
    # Klipper starts this with its own real-time priority. Give that back first
    try:
        os.sched_setscheduler(0, os.SCHED_OTHER, os.sched_param(0))
        os.sched_setaffinity(0, range(os.cpu_count() or 1))
        os.nice(10)
    except (AttributeError, OSError):
        pass
    home = sys.argv[1] if len(sys.argv) > 1 else '/home/sovol'
    if sys.argv[2:] == ['copy']:
        return 0 if copy_last(home)['usb'] == 'copied' else 1
    if sys.argv[2:] != ['checked']:
        try:
            with urllib.request.urlopen(MOONRAKER + '/printer/objects/query?print_stats',
                                        timeout=10) as reply:
                job = json.loads(reply.read().decode())['result']['status']['print_stats']
        except Exception:
            job = {}                    # Klipper isn't running, so nothing prints
        if job.get('state') in ('printing', 'paused'):
            sys.exit("STOPPED: a print is %s" % (job['state'],))
    status = make(home)
    print(json.dumps(status, indent=1))
    return 0 if status['state'] == 'done' else 1

if __name__ == '__main__':
    sys.exit(main())
