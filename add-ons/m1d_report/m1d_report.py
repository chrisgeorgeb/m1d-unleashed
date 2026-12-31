# Error and install reports of M1D Unleashed. Version 4
#
# A Moonraker component. It does nothing at all until the owner chose Allow, or while ENDPOINT
# below is empty. The installer asks, and "python3 m1d.py reports" shows the choice and the reports,
# and changes it.
#
# The reports wait on the printer. They go in one message to ENDPOINT, at most once a day: soon after
# an install, an update or the first yes, else at a time that is different for each printer. Never in
# a print, and not if there is nothing new. What can't be sent is deleted after 14 days. The program that receives them is in the folder receiver of the package.
#
# There are three kinds of report, and FIELDS below names everything that can be in one:
#   error     what failed: a cause from the list CAUSES, or the kind of a Python fault with our
#             file, function and line. With it go the last messages of the log before it, but
#             not their text: only the number of each message in the list messages.json, and the
#             values that were filled in, if they are figures or names from VALUE. A line that isn't
#             in that list stays here. So nothing that a person wrote can be in a report
#   install   that an install or an update worked or failed
#   active    once a week: that M1D Unleashed is in use. It has only the two versions
# A report is made from these fields. It is never a piece of a log with things taken out. Text from
# a message, a file name, an address or a name can't get in, because no field takes it: a value that
# doesn't fit its field throws the whole report away. There is no number that tells printers apart.
#
#   GET  /server/m1d_report/status    the choice, the reports that wait, and what was sent last
#   POST /server/m1d_report/choose    on=true or false
#
# It reads klippy.log and what Moonraker knows. It sends no command to the printer.
# moonraker.conf needs the line [m1d_report].
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, os, random, re, time, urllib.error, urllib.request

ENDPOINT = os.environ.get('M1D_REPORTS', 'https://reports.chrisgbrown.com/v1')  # empty: nothing is kept or sent
ABOUT = 'https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports'
TEXT = 2                # of the question to the owner. A new question makes an old yes invalid

HOME = os.environ.get('M1D_HOME', '/home/sovol')
STATE = HOME + '/m1d-unleashed-state/'
FOLDER = STATE + 'reports/'
LOG = HOME + '/printer_data/logs/klippy.log'
VERSION_FILE = os.environ.get('M1D_VERSION_FILE', '/usr/local/etc/sovol_app.ini')
LOOK = float(os.environ.get('M1D_REPORT_LOOK', '60'))       # seconds
KEEP_DAYS, MOST = 14, 50                                    # of the reports that wait
LIST = STATE + 'package/add-ons/m1d_report/messages.json'
MOST_LOG = 4000000                                          # bytes of the log in one look
DAY = 86400.

# What a message is about. Klipper's and Sovol's words, or those of plain_messages. The number
# of a toolhead is taken from the first group. None: no fault
CAUSES = [
    (None, r"Shutdown due to (?:webhooks|M112)|Emergency stop"),
    ('timer_too_close', r"Timer too close"),
    ('board_lost', r"Lost communication with MCU|Unable to connect|Serial connection closed"),
    ('temperature_reading', r"ADC out of range|T(\d) thermistor fault|T(\d)'s temperature reading"),
    ('heater', r"not heating at expected rate"),
    ('configuration', r"is not a valid config section|[Oo]ption '.*' in section|Unknown pin|"
                      r"Unable to (?:load module|parse|open config)|Section '.*' (?:is|must)"),
    ('internal', r"Internal error"),
    ('pick_up', r"Failed to grab nozzle T(\d)|GRAB T(\d) failed|T(\d) couldn't be picked up|"
                r"GRAB T(\d): slot already empty|T(\d) can't be picked up"),
    ('put_back', r"Failed to place nozzle T(\d)|PLACE T(\d):|T(\d) couldn't be put back|"
                 r"T(\d) can't be put back"),
    ('heads_out', r"[Mm]ultiple hotends|multiple slots empty|More than one (?:head|dock)|"
                  r"Nozzle state abnormal|No empty slot|can't tell which head"),
    ('heads_locked', r"System in FAULT state|Head changes are locked"),
    ('bumped', r"Collision avoidance (?:done|failed)|bumped into something"),
    ('clog', r"Channel (\d) Filament (?:Suspected )?Clog|Feeder (\d)'s filament (?:is stuck|stopped)"),
    (None, r"FILAMENT RUNOUT on T(\d)|Filament ran out on T(\d)|Channel (\d) Filament Broken|"
               r"run out or snapped at feeder (\d)"),
    ('load', r"AuxFeed Load Failed|Loading failed"),
    ('unload', r"AuxFeed Unload Failed|Unloading failed"),
    ('bed_sensor', r"Eddy (?:probe|calibration) failed|bed sensor (?:gave|calibration failed)"),
    ('zero_height', r"probe more than ten times|height couldn't be measured|touches didn't agree"),
]
CAUSES = [(c, re.compile(r)) for c, r in CAUSES]
STEPS = ('install', 'klipper', 'screen')        # of an update, once it changes something

# Everything that can be in a report, and all that each field takes
VALUE = (r'-?\d{1,7}(?:\.\d{1,6})?|T[0-6]|[XYZxyz]|True|False|None|Nozzle_\d|feed_stepper|heater_bed'
         r'|(?:flexible_)?extruder\d?|(?:main_|extruder_|flexible_extruder_|nozzle_heater_|auxiliary_feed_)?mcu')
LINE = r'[0-9a-f]{8}(?: (?:%s|\?)){0,8}' % (VALUE,)
WHERE = r'(?:[a-z][a-z0-9_]{0,39}\.py:[A-Za-z_]\w{0,59}|other):\d{1,5}'
def text(pattern):
    return lambda v: isinstance(v, str) and re.fullmatch(pattern, v) is not None
def count(v):
    return type(v) is int and 0 <= v <= 1000000
def either(*values):
    return lambda v: isinstance(v, str) and v in values
def none_or(ok):
    return lambda v: v is None or ok(v)
def many(ok, most):
    return lambda v: isinstance(v, list) and len(v) <= most and all(ok(x) for x in v)
VERSION = text(r'\d{1,4}\.\d{1,4}\.\d{1,4}|by hand')
BASE = {'day': text(r'\d{4}-\d\d-\d\d'), 'version': VERSION, 'firmware': text(r'\d{1,6}|unknown')}
FIELDS = {
    'error': dict(BASE, count=count, cause=either('fault', 'update', 'unknown', *[c for c, _ in CAUSES if c]),
                  step=none_or(either(*STEPS)), error=none_or(text(r'[A-Za-z_]\w{0,59}')),
                  where=many(text(WHERE), 8), log=many(text(LINE), 30)),
    'install': dict(BASE, what=either('new', 'update', 'failed')),
    'active': dict(BASE),
}

def fits(report):
    """Is this a report with exactly the fields above, and only values that they take"""
    kind = report.get('type') if isinstance(report, dict) else None
    fields = FIELDS.get(kind) if isinstance(kind, str) else None
    return (fields is not None and set(report) == set(fields) | {'type'}
            and all(ok(report[n]) for n, ok in fields.items()))

def load(name, default):
    try:
        with open(name if name.startswith('/') else FOLDER + name) as f:
            data = json.load(f)
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default

def save(name, data):
    os.makedirs(FOLDER, exist_ok=True)
    os.chmod(STATE, 0o700)
    with open(FOLDER + name + '.new', 'w') as f:
        json.dump(data, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(FOLDER + name + '.new', FOLDER + name)

def forget(*names):
    for n in names:
        if os.path.exists(FOLDER + n):
            os.remove(FOLDER + n)

def chosen():
    """Did the owner choose Allow? Without an answer to this question it is no"""
    c = load('choice.json', {})
    return bool(ENDPOINT) and c.get('text') == TEXT and c.get('on') is True

def today():
    return time.strftime('%Y-%m-%d', time.gmtime())

def base():
    state = load(STATE + 'state.json', {})
    try:
        with open(VERSION_FILE) as f:
            m = re.search(r'^firmware_version\s*=\s*(\d{1,6})(?:_\d+)*\s*$', f.read(), re.M)
    except (OSError, ValueError):
        m = None
    return {'day': today(), 'version': state.get('version') or 'by hand',
            'firmware': m.group(1) if m else 'unknown'}

def our_files():
    out = set()
    for a in load(STATE + 'package/manifest.json', {}).get('add_ons', {}).values():
        out.update(a.get('files', []))
    return out
def known_files():
    """The Python files of Klipper and of ours that a report may name"""
    out, folder = our_files(), STATE + 'package/'
    try:
        for f in os.listdir(folder + 'sovol-versions'):
            out.update(os.path.basename(n) for n in load(folder + 'sovol-versions/' + f, {})
                       .get('python', {}))
    except OSError:
        pass
    return out | {'klippy.py', 'gcode.py', 'reactor.py', 'configfile.py', 'toolhead.py',
                  'gcode_macro.py', 'mcu.py', 'webhooks.py'}

def cause_of(message):
    """(cause, toolhead) of a message. The message itself goes no further than here"""
    for cause, pattern in CAUSES:
        m = pattern.search(message)
        if m:
            head = next((int(g) for g in m.groups() if g is not None), None)
            return cause, head if head is None or head <= 6 else None
    return 'unknown', None

TRACE = re.compile(r'Traceback \(most recent call last\):\n((?:[ \t].*\n|\n)+)(\S.*)\n')
FRAME = re.compile(r'^  File "([^"\n]*)", line (\d+), in (\S+)', re.M)
BEGINS = re.compile(r'^(?:Start printer at|Starting Klippy) ?', re.M)
STATS = re.compile(r'^Stats \d', re.M)      # Klipper writes these from the moment it is ready
def faults(log, known):
    """[(place in the log, kind, [file:function:line, ...]), ...] of the Python faults in a
    piece of the log"""
    out = []
    for m in TRACE.finditer(log):
        where = []
        for path, line, function in FRAME.findall(m.group(1)):
            f = os.path.basename(path)
            ours = path.startswith(HOME + '/klipper/klippy/') and f in known
            function = re.sub(r'\W', '', function)
            where.append('%s:%s:%s' % (f, function, line) if ours else 'other:' + line)
        kind = re.match(r'([A-Za-z_][\w.]*)', m.group(2))
        out.append((m.start(), kind.group(1).split('.')[-1] if kind else None, where[-8:]))
    return out

class Messages:
    """What the software can write in the log. {} is the place of a value"""
    def __init__(self):
        self.all, self.order = load(LIST, {}), None
        self.number = {t: n for n, t in self.all.items()}
    def line(self, text):
        """The number of the message and its values, or None if it isn't in the list"""
        if self.order is None:
            # The most exact one first. Its longest piece is a quick test
            self.order = [(max(t.split('{}'), key=len), n, t) for n, t in sorted(
                self.all.items(), key=lambda x: -len(x[1].replace('{}', '')))]
        text = re.sub(r'^(?://|!!|echo:) ', '', text.strip())
        if len(text) > 300 or not text.isascii():
            return None
        if text in self.number:
            return self.number[text]
        for piece, n, t in self.order:
            if piece in text:
                m = re.fullmatch('(.*?)'.join(re.escape(x) for x in t.split('{}')), text)
                if m:
                    return ' '.join([n] + [v if re.fullmatch(VALUE, v) else '?' for v in m.groups()])
    def words(self, line):
        """The same as a person can read it"""
        n, *values = line.split(' ')
        if n not in self.all:
            return line
        parts = self.all[n].split('{}')
        return parts[0] + ''.join(v + p for v, p in zip(values + ['?'] * 8, parts[1:]))
    def figures(self, stats):
        """Klipper's line of figures, which is long, as a few of these messages"""
        def total(name):
            return sum(int(v) for v in re.findall(r' %s=(\d{1,9})' % name, stats)) % 10000000
        load_, buffer = re.search(r' sysload=([\d.]+)', stats), re.search(r' buffer_time=([\d.]+)', stats)
        out = ['Load %s, motion buffer %s s, repeated messages to the boards %d, damaged messages %d' % (
            load_ and load_.group(1), buffer and buffer.group(1), total('bytes_retransmit'), total('bytes_invalid'))]
        for name, target, temp in dict.fromkeys(re.findall(
                r' (Nozzle_\d|extruder|heater_bed): target=(\d+) temp=(-?[\d.]+)', stats)):
            if target != '0':
                out.append('Heater %s set to %s, measured %s' % (name, target, temp))
        return [self.line(x) for x in out]
    def before(self, log):
        """The last messages of a piece of the log"""
        out, figures = [], None
        for l in reversed(log.split('\n')[-3000:]):
            if l.startswith('Stats '):
                if figures is None:
                    figures = [x for x in self.figures(l) if x]
                continue
            found = self.line(l) if ' ' in l else None
            if found and found not in out:
                out.append(found)
            if len(out) >= 20:
                break
        return (out[::-1] + (figures or []))[-30:]

class Reader:
    """The new part of klippy.log, each time. One byte is one character, so that places fit"""
    def __init__(self):
        self.file, self.at = self._now()
        self.first = self.at            # nothing from before the yes
    def _now(self):
        try:
            s = os.stat(LOG)
            return s.st_ino, s.st_size
        except OSError:
            return None, 0
    def new(self):
        """(its place in the file, the text)"""
        file, size = self._now()
        if file != self.file or size < self.at:
            self.file, self.at, self.first = file, 0, 0         # Klipper began a new log
        begin = max(self.at, size - MOST_LOG)
        if size <= begin:
            return begin, ''
        with open(LOG, 'rb') as f:
            f.seek(begin)
            data = f.read(size - begin)
        # What isn't written to its end yet is for the next time
        end = data.rfind(b'\n') + 1
        last = data.rfind(b'Traceback (most recent', 0, end)
        if last > 0 and end - last < 60000 and not TRACE.match(data[last:end].decode('latin-1')):
            end = last
        self.at = begin + end
        return begin, data[:end].decode('latin-1')
    def before(self, places):
        """The last messages before each of these places"""
        messages, out = Messages(), []
        for place in places:
            begin = max(self.first, place - 300000)
            try:
                with open(LOG, 'rb') as f:
                    f.seek(begin)
                    data = f.read(max(0, place - begin)).decode('latin-1')
            except OSError:
                data = ''
            out.append(messages.before(data[data.find('\n') + 1:] if begin > self.first else data))
        return out

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

def send(reports):
    """To the address, over HTTPS. True if it took them"""
    if not ENDPOINT.startswith(('https://', 'http://127.0.0.1:')):
        return False
    request = urllib.request.Request(
        ENDPOINT, json.dumps({'reports': reports}).encode(), method='POST',
        headers={'Content-Type': 'application/json', 'User-Agent': 'm1d-unleashed'})
    with urllib.request.build_opener(NoRedirect).open(request, timeout=20) as reply:
        return 200 <= reply.status < 300

class M1dReport:
    def __init__(self, config):
        self.server = config.get_server()
        self.loop = self.server.get_event_loop()
        self.reader = None
        self.stopped = False        # Klipper stands still, and that was noted
        self.waits = []             # (cause, message) until the log is read, less than a minute
        self.last = None, 0.        # the last message, because one fault can say it twice
        for name, way in (('status', 'GET'), ('choose', 'POST')):
            self.server.register_endpoint('/server/m1d_report/' + name, [way],
                                          getattr(self, '_' + name))
        for event, handler in (('server:gcode_response', self._on_line),
                               ('server:klippy_shutdown', self._on_stop)):
            self.server.register_event_handler(event, handler)
        self.timer = self.loop.register_timer(self._look)
    def component_init(self):
        self.timer.start(delay=min(30., LOOK))
    def close(self):
        self.timer.stop()
    # ---- What waits ----
    def _add(self, kind, **more):
        report = dict(base(), type=kind, **more)
        if not fits(report):
            logging.info("m1d_report: one report of the kind %s didn't fit", kind)
            return
        queue = self._queue()
        for old in queue:
            # The same fault again on that day only counts up
            if kind == 'error' and dict(old, count=0, log=[]) == dict(report, count=0, log=[]):
                old['count'] = min(1000000, old['count'] + report['count'])
                break
        else:
            queue.append(report)
        save('queue.json', queue[-MOST:])
    def _queue(self):
        """Only what fits, isn't too old, and the owner agreed to"""
        first = time.strftime('%Y-%m-%d', time.gmtime(time.time() - KEEP_DAYS * DAY))
        return [r for r in load('queue.json', [])
                if fits(r) and r['day'] >= first] if chosen() else []
    def _error(self, cause, step=None, error=None, where=(), times=1, log=()):
        if cause and chosen():
            self._add('error', cause=cause, step=step, error=error, where=list(where), count=times,
                      log=list(log))
    # ---- What happens on the printer. A fault in here must not reach Moonraker ----
    def _on_line(self, line):
        try:
            for l in str(line).split('\n'):
                cause, head = cause_of(l)
                if cause != 'unknown':      # else mostly the answer to a command that was typed wrong
                    self._message(cause, head, l)
        except Exception:
            logging.exception("m1d_report")
    def _message(self, cause, head, message):
        before, when = self.last
        self.last = (cause, head), time.monotonic()
        # The log has each late command, so those are counted there
        if cause != 'timer_too_close' and (
                before != (cause, head) or time.monotonic() - when > 10.):
            if cause and chosen():
                message = re.sub(r'^(?://|!!) ', '', message.strip().split('\n')[0])
                self.waits = (self.waits + [(cause, message)])[-MOST:]
    def _on_stop(self):
        try:
            if self.stopped:
                return
            self.stopped = True
            message = str(self.server.lookup_component('klippy_connection').state.message)
            self._message(*cause_of(message), message)
        except Exception:
            logging.exception("m1d_report")
    # ---- Once a minute ----
    async def _look(self, eventtime):
        try:
            if chosen():
                await self._work()
            else:
                self.reader, self.waits = None, []
                forget('queue.json', 'installs.json', 'week.json', 'active.json', 'seen.json')
                # Only the day stays, so that no and yes again don't send twice on one day
                sent = load('sent.json', {})
                if sent and self._sent_day(sent) != today():
                    forget('sent.json')
                elif set(sent) - {'day'}:
                    save('sent.json', {'day': today()})
        except Exception:
            logging.exception("m1d_report")
        return eventtime + LOOK
    async def _work(self):
        state = str(self.server.lookup_component('klippy_connection').state)
        if state == 'ready':
            self.stopped = False
        elif state in ('error', 'shutdown'):
            self._on_stop()             # a start that failed has no event
        await self._read_log(state)
        run = load(STATE + 'update/run.json', {})
        updating = run.get('state') == 'working' and self._is_new(run)
        if not updating:                # an update restarts Moonraker, and can still go back
            self._installs(run)
            self._read_update(run)
        self._active()
        queue = self._queue()
        if queue != load('queue.json', []):
            save('queue.json', queue)
        job = self.server.lookup_component('job_state').get_last_stats()
        if queue and not updating and job.get('state') not in ('printing', 'paused'):
            await self._send(queue)
    async def _read_log(self, state):
        if self.reader is None:
            self.reader = Reader()
            self.was_ready, self.held = state in ('ready', 'shutdown'), []
        begin, log = await self.loop.run_in_thread(self.reader.new)
        found = []                      # (place in the file, what goes in the report)
        # Before Klipper is ready, a button or a slow board gives faults that mean nothing. They
        # wait until this start is ready, and only count if it fails, or if a file of ours is in them
        ours = our_files()
        for at, what, more in sorted(
                [(m.start(), 'begins', None) for m in BEGINS.finditer(log)]
                + [(m.start(), 'ready', None) for m in STATS.finditer(log)]
                + ([(at, 'fault', dict(cause='fault', error=kind, where=w))
                    for at, kind, w in faults(log, known_files())]
                   if 'Traceback' in log else []), key=lambda x: x[0]):
            if what != 'fault':
                self.was_ready, self.held = what == 'ready', []
            elif self.was_ready or any(w.split(':')[0] in ours for w in more['where']):
                found.append((begin + at, more))
            else:
                self.held = (self.held + [(begin + at, more)])[-8:]
        if state in ('error', 'shutdown'):
            found += self.held
            self.held = []
        late = [m.end() for m in re.finditer(r'^.*Timer too close', log, re.M)]
        if late:
            found.append((begin + late[0], dict(cause='timer_too_close', times=len(late))))
        waits, self.waits = self.waits, []
        for cause, message in waits:
            # The log has the message too, a moment earlier or later. Its own line goes with it
            at = log.rfind(message.encode('utf-8', 'replace').decode('latin-1')) if message else -1
            found.append((begin + (len(log) if at < 0 else at + len(message)), dict(cause=cause)))
        if found:
            found = found[-MOST:]
            logs = await self.loop.run_in_thread(self.reader.before, [at for at, _ in found])
            for (_, more), lines in zip(found, logs):
                self._error(log=lines, **more)
    def _is_new(self, run):
        """Began less than an hour ago. A power cut leaves one that nobody works on"""
        try:
            return abs(time.time() - int(run.get('id')) / 1000.) < 3600.
        except (TypeError, ValueError):
            return False
    def _read_update(self, run):
        if run.get('state') == 'failed' and run.get('id') != load('seen.json', {}).get('update'):
            save('seen.json', {'update': run.get('id')})
            if run.get('step') in STEPS:
                self._error('update', step=run['step'])
                self._soon()
    def _installs(self, run):
        """What m1d.py wrote down"""
        new = load('installs.json', [])
        if (run.get('state') == 'failed' and run.get('back')
                and run.get('id') != load('seen.json', {}).get('update')):
            # The update went in and then back again: it failed, and the way back is no update
            new = [dict(r, what='failed') if r.get('version') == run.get('to') else r
                   for r in new if isinstance(r, dict) and r.get('version') != run.get('from')]
        new = [r for r in new if fits(r)]
        if new:
            save('queue.json', (self._queue() + new)[-MOST:])
            self._soon()
        forget('installs.json')
    def _first_yes(self):
        """A yes after the install: this version wasn't reported yet"""
        choice, version = load('choice.json', {}), base()['version']
        if choice.get('counted') != version:
            how = load(STATE + 'state.json', {}).get('how')
            self._add('install', what=how if how in ('new', 'update') else 'new')
            save('choice.json', dict(choice, counted=version))
            self._soon()
    def _active(self):
        if abs(time.time() - load('active.json', {}).get('at', 0)) >= 7 * DAY:
            save('active.json', {'at': time.time()})
            self._add('active')
    def _sent_day(self, sent):
        """The day of the last message"""
        if 'day' not in sent and sent.get('reports') and type(sent.get('next')) in (int, float):
            return time.strftime('%Y-%m-%d', time.gmtime(sent['next'] - DAY))     # from version 3
        return sent.get('day')
    def _soon(self):
        """In the next minute, unless there was a message today: then at the usual time"""
        sent = load('sent.json', {})
        if self._sent_day(sent) != today():
            save('sent.json', dict(sent, next=time.time() + random.uniform(0, 60)))
    async def _send(self, queue):
        sent, now = load('sent.json', {}), time.time()
        after, last, day = sent.get('next'), sent.get('reports', []), self._sent_day(sent)
        if type(after) not in (int, float) or after > now + 2 * DAY:
            # The first time: any moment of the next day, so that not all printers send together
            after = now + random.uniform(0, DAY)
            save('sent.json', {'next': after, 'reports': last, 'day': day})
        if now < after or day == today():
            return
        after = now + DAY + random.uniform(0, 3600)
        save('sent.json', {'next': after, 'reports': last, 'day': today()})
        try:
            took = await self.loop.run_in_thread(send, queue)
        except Exception as e:
            logging.info("m1d_report: not sent (%s)", type(e).__name__)
            if isinstance(e, urllib.error.URLError) and not isinstance(e, urllib.error.HTTPError):
                # No network, so nothing arrived: again in an hour or two
                save('sent.json', {'next': now + random.uniform(3600, 7200), 'reports': last, 'day': day})
            return
        if took:
            # What came in meanwhile stays
            save('queue.json', [r for r in self._queue() if r not in queue])
            save('sent.json', {'next': after, 'reports': queue, 'day': today()})
    # ---- For a page ----
    async def _status(self, request):
        example = [dict(base(), type='error', count=1, cause='pick_up', step=None, error=None, where=[],
                        log=["Heater Nozzle_3 set to 220, measured 219.6", "T3 couldn't be picked up"]),
                   dict(base(), type='install', what='update'), dict(base(), type='active')]
        messages = Messages()
        def readable(reports):
            return [dict(r, log=[messages.words(l) for l in r['log']]) if 'log' in r else r for r in reports]
        return dict(on=chosen(), asked=load('choice.json', {}).get('text') == TEXT,
                    sending=bool(ENDPOINT), about=ABOUT, example=example, waiting=readable(self._queue()),
                    days=KEEP_DAYS, last=readable(load('sent.json', {}).get('reports', [])))
    async def _choose(self, request):
        on, counted = request.get_boolean('on'), load('choice.json', {}).get('counted')
        if not on and any(r.get('type') == 'install' for r in self._queue()):
            counted = None              # it is deleted now, so nobody knows of it
        save('choice.json', dict(on=on, text=TEXT, day=today(), counted=counted))
        save('queue.json', self._queue())
        if chosen():
            self._first_yes()
        return 'ok'

def load_component(config):
    return M1dReport(config)
