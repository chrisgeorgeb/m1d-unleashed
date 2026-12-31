# Error reports and usage counts of M1D Unleashed. Version 2
#
# NOTHING IS SENT. ENDPOINT below is empty. The reports
# wait on the printer, where you can read them, and are deleted after 14 days.
#
# A Moonraker component. It does nothing at all until the owner's choice is on the printer. The
# installer asks for it, and "python3 m1d.py reports" shows it, the reports, and changes it.
#
# There are three kinds of report, and FIELDS below names everything that can be in one:
#   error     what failed: a cause from the list CAUSES, or the kind of a Python fault with our
#             file, function and line
#   install   that a version was installed, and which one was there before
#   usage     once a week: which parts are on, and how many prints and tool changes
# A report is made from these fields. It is never a piece of a log with things taken out. Text from
# a message, a file name, an address or a name can't get in, because no field takes it: a value that
# doesn't fit its field throws the whole report away. There is no number that tells printers apart.
#
#   GET  /server/m1d_report/status    the choice, and the reports that wait
#   POST /server/m1d_report/choose    errors=true or false, usage=true or false
#
# It reads klippy.log and what Moonraker knows. It sends no command to the printer.
# moonraker.conf needs the line [m1d_report].
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, os, re, time, urllib.request

ENDPOINT = os.environ.get('M1D_REPORTS', '')    # an https address. Empty: nothing is sent
TEXT = 1                # of the question to the owner. A new question makes an old yes invalid

HOME = os.environ.get('M1D_HOME', '/home/sovol')
STATE = HOME + '/m1d-unleashed-state/'
FOLDER = STATE + 'reports/'
LOG = HOME + '/printer_data/logs/klippy.log'
VERSION_FILE = os.environ.get('M1D_VERSION_FILE', '/usr/local/etc/sovol_app.ini')
SCREEN = os.environ.get('M1D_ROOT', '') + '/opt/m1d-screen/start.sh'
LOOK = float(os.environ.get('M1D_REPORT_LOOK', '60'))       # seconds
KEEP_DAYS, MOST = 14, 50                                    # of the reports that wait
MOST_LOG = 4000000                                          # bytes of the log in one look
DAY = 86400.

# What a message is about. Klipper's and Sovol's words, or those of plain_messages. The number
# of a toolhead is taken from the first group. None: somebody stopped the printer, no fault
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
    ('runout', r"FILAMENT RUNOUT on T(\d)|Filament ran out on T(\d)|Channel (\d) Filament Broken|"
               r"run out or snapped at feeder (\d)"),
    ('load', r"AuxFeed Load Failed|Loading failed"),
    ('unload', r"AuxFeed Unload Failed|Unloading failed"),
    ('bed_sensor', r"Eddy (?:probe|calibration) failed|bed sensor (?:gave|calibration failed)"),
    ('zero_height', r"probe more than ten times|height couldn't be measured|touches didn't agree"),
]
CAUSES = [(c, re.compile(r)) for c, r in CAUSES]
# These are answers to a command that can't run now, not faults
ANSWERS = re.compile(r"Must home|Home the printer first|Extrude below|too cold to move|Move out of"
                     r" range|leave the printer's range|SD busy|already running|not ready|still"
                     r" starting|Unknown command|Error on '|is(?:n't| not) paused|already paused")
STEPS = ('install', 'klipper', 'screen')        # of an update, once it changes something

# Everything that can be in a report, and all that each field takes
NAME, WHERE = r'[a-z][a-z0-9_]{0,39}', r'(?:[a-z][a-z0-9_]{0,39}\.py:[A-Za-z_]\w{0,59}|other):\d{1,5}'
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
    'error': dict(BASE, count=count, printing=lambda v: type(v) is bool,
                  cause=either('fault', 'update', 'unknown', *[c for c, _ in CAUSES if c]),
                  head=none_or(lambda v: count(v) and v <= 6), step=none_or(either(*STEPS)),
                  error=none_or(text(r'[A-Za-z_]\w{0,59}')), where=many(text(WHERE), 8)),
    'install': dict(BASE, what=either('new', 'update', 'again', 'failed'), before=none_or(VERSION)),
    'usage': dict(BASE, parts=many(text(NAME), 100), screen=lambda v: type(v) is bool,
                  speed=none_or(either('fast', 'middle', 'steady', 'gentle', 'stock', 'tuned')),
                  complete=count, cancelled=count, failed=count, changes=none_or(count),
                  retries=none_or(count), hours=either('0', '1-9', '10-49', '50 or more')),
}

# Until version 0.1.3 a command that was typed wrong counted as an error
def typed_wrong(r):
    return (r['type'] == 'error' and r['cause'] == 'unknown' and not r['printing']
            and r['version'] in ('0.1.0', '0.1.1', '0.1.2', '0.1.3'))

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
    """{'errors': yes or no, 'usage': yes or no}. Without an answer to this question it is no"""
    c = load('choice.json', {})
    good = c.get('text') == TEXT
    return {n: good and c.get(n) is True for n in ('errors', 'usage')}

def today():
    return time.strftime('%Y-%m-%d', time.gmtime())

def base():
    state = load(STATE + 'state.json', {})
    try:
        with open(VERSION_FILE) as f:
            m = re.search(r'^firmware_version\s*=\s*(\d+)\s*$', f.read(), re.M)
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

class Reader:
    """The new part of klippy.log, each time"""
    def __init__(self):
        self.file, self.at = self._now()
    def _now(self):
        try:
            s = os.stat(LOG)
            return s.st_ino, s.st_size
        except OSError:
            return None, 0
    def new(self):
        file, size = self._now()
        if file != self.file or size < self.at:
            self.file, self.at = file, 0        # Klipper began a new log
        begin = max(self.at, size - MOST_LOG)
        if size <= begin:
            return ''
        with open(LOG, 'rb') as f:
            f.seek(begin)
            data = f.read(size - begin)
        # What isn't written to its end yet is for the next time
        end = data.rfind(b'\n') + 1
        last = data.rfind(b'Traceback (most recent', 0, end)
        if last > 0 and end - last < 60000 and not TRACE.match(
                data[last:end].decode('utf-8', 'replace')):
            end = last
        self.at = begin + end
        return data[:end].decode('utf-8', 'replace')

def hours(seconds):
    h = seconds / 3600.
    return '0' if h < 1 else '1-9' if h < 10 else '10-49' if h < 50 else '50 or more'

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
        self.printing = False       # a print began, and its end was not counted yet
        self.last = None, 0.        # the last message, because one fault can say it twice
        for name, way in (('status', 'GET'), ('choose', 'POST')):
            self.server.register_endpoint('/server/m1d_report/' + name, [way],
                                          getattr(self, '_' + name))
        for event, handler in (('server:gcode_response', self._on_line),
                               ('server:klippy_shutdown', self._on_stop),
                               ('job_state:state_changed', self._on_job)):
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
            if kind == 'error' and dict(old, count=0) == dict(report, count=0):
                old['count'] = min(1000000, old['count'] + report['count'])
                break
        else:
            queue.append(report)
        save('queue.json', queue[-MOST:])
    def _queue(self):
        """Only what fits, isn't too old, and the owner agreed to"""
        yes = chosen()
        first = time.strftime('%Y-%m-%d', time.gmtime(time.time() - KEEP_DAYS * DAY))
        return [r for r in load('queue.json', [])
                if fits(r) and not typed_wrong(r) and r['day'] >= first
                and yes['errors' if r['type'] == 'error' else 'usage']]
    def _error(self, cause, head=None, step=None, error=None, where=(), times=1):
        if cause and chosen()['errors']:
            self._add('error', cause=cause, head=head, step=step, error=error,
                      where=list(where), count=times, printing=self.printing)
    # ---- What happens on the printer. A fault in here must not reach Moonraker ----
    def _on_line(self, line):
        try:
            for l in str(line).split('\n'):
                cause, head = cause_of(l)
                # Without a print, a message that fits no cause is the answer to a command that
                # somebody typed wrong
                if cause != 'unknown' or (self.printing and l.startswith('!!')
                                          and not ANSWERS.search(l)):
                    self._message(cause, head)
        except Exception:
            logging.exception("m1d_report")
    def _message(self, cause, head):
        before, when = self.last
        self.last = (cause, head), time.monotonic()
        # The log has each late command, so those are counted there
        if cause != 'timer_too_close' and (
                before != (cause, head) or time.monotonic() - when > 10.):
            self._error(cause, head)
    def _on_stop(self):
        try:
            if self.stopped:
                return
            self.stopped = True
            message = str(self.server.lookup_component('klippy_connection').state.message)
            self._message(*cause_of(message))
            self._end('failed')
        except Exception:
            logging.exception("m1d_report")
    def _on_job(self, event, before, after):
        try:
            event = str(event)
            if event == 'started':
                self.printing = True
            elif event in ('complete', 'cancelled', 'error'):
                self._end('failed' if event == 'error' else event, after)
        except Exception:
            logging.exception("m1d_report")
    def _end(self, how, job=None):
        if not self.printing:
            return
        self.printing = False
        if chosen()['usage']:
            week = self._week()
            week[how] = week.get(how, 0) + 1
            week['seconds'] = week.get('seconds', 0) + int((job or {}).get('total_duration') or 0)
            save('week.json', week)
    # ---- Once a minute ----
    async def _look(self, eventtime):
        try:
            yes = chosen()
            if yes['errors'] or yes['usage']:
                await self._work(yes)
            else:
                self.reader = None
                forget('queue.json', 'installs.json', 'week.json', 'seen.json', 'sent.json')
        except Exception:
            logging.exception("m1d_report")
        return eventtime + LOOK
    async def _work(self, yes):
        state = str(self.server.lookup_component('klippy_connection').state)
        if state == 'ready':
            self.stopped = False
        elif state in ('error', 'shutdown'):
            self._on_stop()             # a start that failed has no event
        # A restart of Klipper or Moonraker in a print has no event either
        job = self.server.lookup_component('job_state').get_last_stats()
        if job.get('state') in ('printing', 'paused'):
            self.printing = True
        elif state == 'ready':
            how = job.get('state')
            self._end(how if how in ('complete', 'cancelled') else 'failed', job)
        if yes['errors']:
            await self._read_log(state)
            self._read_update()
        else:
            self.reader = None
        if yes['usage']:
            self._installs()
            await self._usage(state)
        else:
            forget('installs.json', 'week.json')
        queue = self._queue()
        if queue != load('queue.json', []):
            save('queue.json', queue)
        if ENDPOINT and queue and not self.printing:
            await self._send(queue)
    async def _read_log(self, state):
        if self.reader is None:
            self.reader = Reader()      # nothing from before the yes
            self.was_ready, self.held = state in ('ready', 'shutdown'), []
            return
        log = await self.loop.run_in_thread(self.reader.new)
        # Before Klipper is ready, a button or a slow board gives faults that mean nothing. They
        # wait until this start is ready, and only count if it fails, or if a file of ours is in them
        ours = our_files()
        for at, what, where in sorted(
                [(m.start(), 'begins', None) for m in BEGINS.finditer(log)]
                + [(m.start(), 'ready', None) for m in STATS.finditer(log)]
                + ([(at, 'fault', (kind, w)) for at, kind, w in faults(log, known_files())]
                   if 'Traceback' in log else []), key=lambda x: x[0]):
            if what != 'fault':
                self.was_ready, self.held = what == 'ready', []
            elif self.was_ready or any(w.split(':')[0] in ours for w in where[1]):
                self._error('fault', error=where[0], where=where[1])
            else:
                self.held = (self.held + [where])[-8:]
        if state in ('error', 'shutdown'):
            for kind, w in self.held:
                self._error('fault', error=kind, where=w)
            self.held = []
        late = len(re.findall(r'^.*Timer too close', log, re.M))
        if late:
            self._error('timer_too_close', times=late)
    def _read_update(self):
        run, seen = load(STATE + 'update/run.json', {}), load('seen.json', {})
        if run.get('state') == 'failed' and run.get('id') != seen.get('update'):
            save('seen.json', {'update': run.get('id')})
            if run.get('step') in STEPS:
                self._error('update', step=run['step'])
    def _installs(self):
        """What m1d.py wrote down"""
        new = load('installs.json', [])
        for r in new:
            if fits(r):
                save('queue.json', (self._queue() + [r])[-MOST:])
        forget('installs.json')
    def _week(self):
        week, now = load('week.json', {}), time.strftime('%G-%V', time.gmtime())
        return week if week.get('week') else {'week': now}
    async def _usage(self, state):
        week = self._week()
        if week['week'] == time.strftime('%G-%V', time.gmtime()):
            if not os.path.exists(FOLDER + 'week.json'):
                save('week.json', week)
        elif state == 'ready':
            seen = await self.server.lookup_component('klippy_apis').query_objects(
                {'head_change_speed': ['level'], 'head_change_stats': None}, {})
            since = time.time() - 7 * DAY
            prints = [p for p in (seen.get('head_change_stats') or {}).get('prints') or []
                      if (p.get('finished') or 0) > since]
            has = bool(seen.get('head_change_stats'))
            total = lambda n: sum(int(p.get(n) or 0) for p in prints) if has else None
            self._add('usage', parts=load(STATE + 'state.json', {}).get('add_ons', []),
                      screen=os.path.exists(SCREEN),
                      speed=(seen.get('head_change_speed') or {}).get('level'),
                      changes=total('changes'), retries=total('retries'),
                      hours=hours(week.get('seconds', 0)),
                      **{n: week.get(n, 0) for n in ('complete', 'cancelled', 'failed')})
            save('week.json', {'week': time.strftime('%G-%V', time.gmtime())})
    async def _send(self, queue):
        if time.time() - load('sent.json', {}).get('tried', 0) < DAY:
            return
        last = load('sent.json', {}).get('reports', [])
        save('sent.json', {'tried': time.time(), 'reports': last})
        try:
            took = await self.loop.run_in_thread(send, queue)
        except Exception as e:
            logging.info("m1d_report: not sent (%s)", type(e).__name__)
            return
        if took:
            # What came in meanwhile stays
            save('queue.json', [r for r in self._queue() if r not in queue])
            save('sent.json', {'tried': time.time(), 'reports': queue})
    # ---- For a page ----
    async def _status(self, request):
        return dict(chosen(), asked=load('choice.json', {}).get('text') == TEXT,
                    sending=bool(ENDPOINT), waiting=self._queue(), days=KEEP_DAYS,
                    last=load('sent.json', {}).get('reports', []))
    async def _choose(self, request):
        yes = {n: request.get_boolean(n) for n in ('errors', 'usage')}
        save('choice.json', dict(yes, text=TEXT, day=today(), ticked=False))
        save('queue.json', self._queue())
        return 'ok'

def load_component(config):
    return M1dReport(config)
