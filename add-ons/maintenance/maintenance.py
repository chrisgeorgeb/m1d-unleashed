# Maintenance reminders for the Sovol M1D. Version 2
#
# Counts the hours spent printing (pauses left out) and the days gone by, shows how
# much is left before each maintenance job, and says so when a job is due.
# Reminders only come while nothing is printing. It moves and heats nothing.
#
# Hours from before the installation are read once from Moonraker's print history.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# the configuration has a [maintenance] section (see maintenance.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, os, threading, time, urllib.request

CHECK_TIME = 5.
SAVE_TIME = 300.         # while printing, a power cut loses at most this much
QUIET_TIME = 120.        # no reminder until this long after a print or a start
SOON = .1                # "soon" when this part of the interval is left
LATER_HOURS = 10.
LATER_DAYS = 7.
DAY = 86400.
CLOCK_OK = 1796083200.   # 1 December 2026. An earlier date means a clock not set
RETRY_TIMES = [30., 60., 300., 900., 3600.]

class Job:
    def __init__(self, config, name):
        self.name = name
        self.title = config.get('title')
        self.how = config.get('how', '')
        self.source = config.get('source', '')
        self.url = config.get('source_url', '')
        self.for_this_model = config.getboolean('for_this_model', False)
        self.hours = config.getfloat('hours', 0., minval=0.)
        self.days = config.getfloat('days', 0., minval=0.)

class Maintenance:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.popup = config.getboolean('popup', True)
        self.moonraker = config.get('moonraker', 'http://127.0.0.1:7125')
        main_file = self.printer.get_start_args()['config_file']
        self.save_file = os.path.join(os.path.dirname(main_file),
                                      'maintenance.saved')
        self.jobs = {}
        for section in config.get_prefix_sections('maintenance '):
            name = section.get_name().split(None, 1)[1].strip().lower()
            if not name.replace('_', '').isalnum():
                raise config.error("maintenance: use only letters, digits and _"
                                   " in the name '%s'" % (name,))
            self.jobs[name] = Job(section, name)
        self.data = {'counted': 0., 'earlier': None, 'first': None, 'jobs': {}}
        self.printing = False
        self.last_check = self.quiet_since = self.last_save = None
        self.told = set()
        self.popup_open = False
        self.retry = 0
        self.next_fetch = None
        self.write_lock = threading.Lock()
        self.write_number = self.written = 0
        self.status = {}
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
        self.printer.register_event_handler("klippy:disconnect",
                                            self._handle_disconnect)
        for name in ('MAINTENANCE', 'MAINTENANCE_DONE', 'MAINTENANCE_UNDO',
                     'MAINTENANCE_LATER', 'MAINTENANCE_SET'):
            self.gcode.register_command(
                name, getattr(self, 'cmd_' + name),
                desc=getattr(self, 'cmd_%s_help' % (name,)))
        self._load()
        self._update_status()
    # The saved file
    def _load(self):
        try:
            with open(self.save_file) as f:
                saved = json.load(f)
            data = {'counted': max(0., float(saved['counted'])),
                    'earlier': saved.get('earlier'), 'first': saved.get('first'),
                    'jobs': {}}
            for key in ('earlier', 'first'):
                if data[key] is not None:
                    data[key] = float(data[key])
            for name, values in saved['jobs'].items():
                data['jobs'][name] = {
                    k: None if v is None else float(v)
                    for k, v in values.items()}
            self.data = data
        except FileNotFoundError:
            pass
        except Exception:
            # Start again rather than keep the printer from starting
            logging.exception("maintenance: can't read %s", self.save_file)
            try:
                os.replace(self.save_file, self.save_file + '.damaged')
            except OSError:
                pass
    def _write(self, number, text):
        with self.write_lock:
            if number <= self.written:
                return
            try:
                with open(self.save_file + '.new', 'w') as f:
                    f.write(text)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(self.save_file + '.new', self.save_file)
                self.written = number
            except Exception:
                logging.exception("maintenance: can't save")
    def _save(self, wait=False):
        # Writing can take long on a busy card, so it has its own thread
        self.last_save = self.reactor.monotonic()
        self.write_number += 1
        args = (self.write_number, json.dumps(self.data, indent=1))
        if wait:
            self._write(*args)
        else:
            threading.Thread(target=self._write, args=args, daemon=True).start()
    def _handle_disconnect(self):
        if self.last_check is not None:
            self._save(wait=True)
    # Counting
    def _handle_ready(self):
        # Not called "stats": Klipper calls that on every object, once a second
        self.print_state = self.printer.lookup_object('print_stats', None)
        if self.print_state is None:
            logging.warning("maintenance: no print_stats, hours aren't counted")
        now = self.last_check = self.quiet_since = self.reactor.monotonic()
        self.next_fetch = now + RETRY_TIMES[0]
        self.reactor.register_timer(self._check, now + CHECK_TIME)
    def _check(self, eventtime):
        try:
            self._count(eventtime)
            if self.quiet_since is not None:
                if (self.data['earlier'] is None
                    and eventtime >= self.next_fetch
                    and eventtime >= self.quiet_since + QUIET_TIME):
                    self._fetch(eventtime)
                if eventtime >= self.quiet_since + QUIET_TIME:
                    self._remind()
            self._update_status()
        except Exception:
            # An error in a timer would stop the printer
            logging.exception("maintenance: check failed")
        return self.reactor.monotonic() + CHECK_TIME
    def _count(self, eventtime):
        state = 'standby'
        if self.print_state is not None:
            state = self.print_state.get_status(eventtime)['state']
        if self.printing:
            self.data['counted'] += max(0., eventtime - self.last_check)
        self.last_check = eventtime
        was_printing, self.printing = self.printing, state == 'printing'
        if state in ('printing', 'paused'):
            self.quiet_since = None
            self.told.clear()
            self._close_popup()
        elif self.quiet_since is None:
            self.quiet_since = eventtime
        if ((was_printing and not self.printing) or
            (self.printing and eventtime >= (self.last_save or 0.) + SAVE_TIME)):
            self._save()
    # Hours from before the installation
    def _fetch(self, eventtime):
        wait = RETRY_TIMES[min(self.retry, len(RETRY_TIMES) - 1)]
        self.retry += 1
        self.next_fetch = eventtime + wait
        threading.Thread(target=self._ask_moonraker, daemon=True).start()
    def _ask_moonraker(self):
        def get(path):
            with urllib.request.urlopen(self.moonraker + path, timeout=10) as r:
                return json.load(r)['result']
        try:
            totals = get('/server/history/totals')['job_totals']
            hours = float(totals['total_print_time'])
            jobs = get('/server/history/list?limit=1&order=asc')['jobs']
            first = float(jobs[0]['start_time']) if jobs else None
        except Exception as e:
            logging.info("maintenance: no print history yet (%s)", e)
            return
        self.reactor.register_async_callback(
            lambda eventtime: self._got_history(hours, first))
    def _got_history(self, seconds, first):
        if self.data['earlier'] is not None or self.quiet_since is None:
            return
        # Prints that were counted here are in Moonraker's total as well
        self.data['earlier'] = max(0., seconds - self.data['counted'])
        if first is not None and CLOCK_OK - 730 * DAY < first < time.time():
            self.data['first'] = min(first, self.data['first'] or first)
        logging.info("maintenance: %.1f hours printed before this was installed",
                     self.data['earlier'] / 3600.)
        self._save()
        self._update_status()
    # How much is left
    def _saved(self, name):
        return self.data['jobs'].setdefault(name, {})
    def _state(self, job):
        saved = self.data['jobs'].get(job.name, {})
        every_hours = saved.get('hours', job.hours)
        every_days = saved.get('days', job.days)
        counted = self.data['counted']
        done = saved.get('done')
        recorded = done is not None
        used = counted - done if recorded else (
            counted + (self.data['earlier'] or 0.))
        used = max(0., used) / 3600.
        now = time.time()
        since = saved.get('done_at') if recorded else self.data['first']
        days = None
        if now >= CLOCK_OK and since is not None:
            days = max(0., (now - since) / DAY)
        hours_left = every_hours - used if every_hours else None
        days_left = every_days - days if every_days and days is not None else None
        parts = []
        if hours_left is not None:
            parts.append(hours_left / every_hours)
        if days_left is not None:
            parts.append(days_left / every_days)
        left = min(parts) if parts else 1.
        state = 'ok'
        if not every_hours and not every_days:
            state = 'off'
        elif left <= 0.:
            state = 'due'
        elif left <= SOON:
            state = 'soon'
        # Without a number of days: 10 printing hours or 7 days, whichever comes first
        until = ((saved.get('later_at') or 0.)
                 + (saved.get('later_days') or LATER_DAYS) * DAY)
        later = state == 'due' and saved.get('later') is not None and (
            (saved.get('later_days') is not None
             or counted < saved['later'] + LATER_HOURS * 3600.)
            and (saved.get('later_at') is None or now < until))
        def number(value, digits=1):
            return None if value is None else round(value, digits)
        return {
            'title': job.title, 'how': job.how, 'state': state,
            'postponed': bool(later),
            'postponed_until': (round(until) if later and saved.get('later_at')
                                and saved.get('later_days') else None), 'recorded': recorded,
            'every_hours': every_hours, 'every_days': every_days,
            'changed_by_owner': 'hours' in saved or 'days' in saved,
            'hours_used': number(used), 'days_used': number(days, 0),
            'hours_left': number(hours_left), 'days_left': number(days_left, 0),
            'percent_used': int(max(0., min(1., 1. - left)) * 100.),
            'last_done': number(saved.get('done_at') if recorded else None, 0),
            'can_undo': 'before' in saved,
            'source': job.source, 'source_url': job.url,
            'for_this_model': job.for_this_model}
    def _update_status(self):
        # Days count from the first moment that the date is known
        now = time.time()
        if now >= CLOCK_OK:
            if self.data['first'] is None:
                self.data['first'] = now
            for saved in self.data['jobs'].values():
                if saved.get('later') is not None and (
                        saved.get('later_at') is None
                        or saved['later_at'] > now + DAY):
                    saved['later_at'] = now
                if saved.get('done') is not None and (
                        saved.get('done_at') is None
                        or saved['done_at'] > now + DAY):
                    saved['done_at'] = now
        jobs = {name: self._state(job) for name, job in self.jobs.items()}
        order = sorted([n for n in jobs if jobs[n]['state'] != 'off'],
                       key=lambda n: -self._used_part(jobs[n]))
        earlier = self.data['earlier']
        self.status = {
            'jobs': jobs, 'next': order[0] if order else '',
            'due': len([1 for j in jobs.values() if j['state'] == 'due']),
            'hours_printed': round((self.data['counted'] + (earlier or 0.))
                                   / 3600., 1),
            'can_snooze': True,
            'history_read': earlier is not None,
            'clock_ok': now >= CLOCK_OK}
    def _used_part(self, s):
        parts = [0.]
        if s['hours_left'] is not None:
            parts.append(1. - s['hours_left'] / s['every_hours'])
        if s['days_left'] is not None:
            parts.append(1. - s['days_left'] / s['every_days'])
        return max(parts)
    def get_status(self, eventtime):
        return self.status
    # Reminders
    def _remind(self):
        self._update_status()
        # Before the history is read, a job could look less used than it is, never
        # more, so there is no need to wait for it
        due = [n for n, s in self.status['jobs'].items()
               if s['state'] == 'due' and not s['postponed']]
        if not [n for n in due if n not in self.told]:
            return
        self.told.update(due)
        lines = [self._line(n) for n in due]
        self.gcode.respond_info("Maintenance due:\n" + "\n".join(lines))
        if not self.popup:
            return
        out = ["prompt_begin Maintenance due"]
        out += ["prompt_text " + l for l in lines]
        out += ["prompt_button Done: %s|MAINTENANCE_DONE JOB=%s|primary"
                % (self.jobs[n].title, n) for n in due]
        out += ["prompt_footer_button Remind me later|MAINTENANCE_LATER",
                "prompt_show"]
        for line in out:
            self.gcode.respond_info("action:" + line, log=False)
        self.popup_open = True
    def _close_popup(self):
        if self.popup_open:
            self.popup_open = False
            self.gcode.respond_info("action:prompt_end", log=False)
    # Text
    def _line(self, name):
        s = self.status['jobs'][name]
        if s['state'] == 'off':
            return "%s: no reminder" % (s['title'],)
        left = []
        for value, unit in ((s['hours_left'], 'printing hours'),
                            (s['days_left'], 'days')):
            if value is not None:
                left.append("%.0f %s %s" % (
                    abs(value), unit, 'left' if value > 0. else 'over'))
        text = "%s: %s" % (s['title'], ', '.join(left) or "waiting for the date")
        if s['state'] == 'due':
            text += ". DUE" + (", postponed" if s['postponed'] else "")
        if not s['recorded']:
            text += ". Never recorded as done, so counted from the first print"
        return text
    def _job(self, gcmd):
        name = gcmd.get('JOB').strip().lower()
        if name not in self.jobs:
            raise gcmd.error("There is no job '%s'. The jobs are: %s"
                             % (name, ', '.join(self.jobs)))
        return name
    def _changed(self, gcmd, names):
        self._save()
        self._update_status()
        gcmd.respond_info("\n".join([self._line(n) for n in names]))
    # Commands
    cmd_MAINTENANCE_help = "Show what is left before each maintenance job"
    def cmd_MAINTENANCE(self, gcmd):
        self._update_status()
        out = ["Printed so far: %.0f hours%s" % (
            self.status['hours_printed'], "" if self.status['history_read'] else
            ", without the prints from before this was installed")]
        for name, s in self.status['jobs'].items():
            out.append("%s (JOB=%s)" % (self._line(name), name))
            every = ["%g %s" % (v, u) for v, u in (
                (s['every_hours'], 'printing hours'), (s['every_days'], 'days'))
                if v]
            if every:
                out.append("   Every %s. %s" % (' or '.join(every), "Set by you"
                           if s['changed_by_owner'] else s['source']))
        gcmd.respond_info("\n".join(out))
    cmd_MAINTENANCE_DONE_help = "Record that a maintenance job was done"
    def cmd_MAINTENANCE_DONE(self, gcmd):
        name = self._job(gcmd)
        hours = gcmd.get_float('HOURS_AGO', 0., minval=0.)
        days = gcmd.get_float('DAYS_AGO', 0., minval=0.)
        saved = self._saved(name)
        saved.update({'before': saved.get('done'),
                      'before_at': saved.get('done_at')})
        saved['done'] = self.data['counted'] - hours * 3600.
        now = time.time()
        saved['done_at'] = now - days * DAY if now >= CLOCK_OK else None
        saved.pop('later', None)
        self.told.discard(name)
        self._close_popup()
        self._changed(gcmd, [name])
        # The pop-up closed for all jobs, so it comes back for the others
        if [n for n, s in self.status['jobs'].items() if s['state'] == 'due']:
            self.told.clear()
    cmd_MAINTENANCE_UNDO_help = "Take back the last MAINTENANCE_DONE of a job"
    def cmd_MAINTENANCE_UNDO(self, gcmd):
        name = self._job(gcmd)
        saved = self._saved(name)
        if 'before' not in saved:
            raise gcmd.error("There is nothing to take back for '%s'" % (name,))
        saved['done'] = saved.pop('before')
        saved['done_at'] = saved.pop('before_at', None)
        self._changed(gcmd, [name])
    cmd_MAINTENANCE_LATER_help = "Postpone the reminder of one job, or of all due"
    def cmd_MAINTENANCE_LATER(self, gcmd):
        self._update_status()
        names = [n for n, s in self.status['jobs'].items() if s['state'] == 'due']
        if gcmd.get('JOB', None) is not None:
            name = self._job(gcmd)
            if name not in names:
                raise gcmd.error("'%s' isn't due" % (name,))
            names = [name]
        days = gcmd.get_float('DAYS', None, above=0., maxval=365.)
        self._close_popup()
        now = time.time() if time.time() >= CLOCK_OK else None
        for name in names:
            self.told.discard(name)
            self._saved(name).update({'later': self.data['counted'],
                                      'later_at': now, 'later_days': days})
        if not names:
            gcmd.respond_info("No maintenance is due")
            return
        self._changed(gcmd, names)
        gcmd.respond_info("Reminder in %g day%s" % (days, "" if days == 1. else "s")
                          if days is not None else
                          "Reminder in %.0f printing hours or %.0f days"
                          % (LATER_HOURS, LATER_DAYS))
    cmd_MAINTENANCE_SET_help = "Change how often a job is due. 0 switches off"
    def cmd_MAINTENANCE_SET(self, gcmd):
        name = self._job(gcmd)
        saved = self._saved(name)
        hours = gcmd.get_float('HOURS', None, minval=0., maxval=100000.)
        days = gcmd.get_float('DAYS', None, minval=0., maxval=10000.)
        if gcmd.get_int('RESET', 0, minval=0, maxval=1):
            saved.pop('hours', None)
            saved.pop('days', None)
        elif hours is None and days is None:
            raise gcmd.error("Add HOURS=, DAYS= or RESET=1")
        if hours is not None:
            saved['hours'] = hours
        if days is not None:
            saved['days'] = days
        saved.pop('later', None)
        self.told.discard(name)
        self._changed(gcmd, [name])

def load_config(config):
    return Maintenance(config)

class JobSection:
    # Read by [maintenance] itself
    def __init__(self, config):
        self.printer = config.get_printer()
        config.get_printer().load_object(config, 'maintenance')

def load_config_prefix(config):
    return JobSection(config)
