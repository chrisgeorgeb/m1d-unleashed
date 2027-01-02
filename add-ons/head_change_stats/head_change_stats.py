# Head change times of the last prints, for the Sovol M1D.
# Version 3
#
# Times each head change of a print, and keeps the figures of the last 20 prints over a
# restart. It reads what Klipper already knows, sends no command and moves nothing.
#
# New in version 3: with Sovol's seat push at fast (HEAD_CHANGE_SPEED SEAT=SOVOL), the
# times don't count for the average of the level fast.
#
# New in version 2: more totals of all prints, the filament of each head, and "real":
# the figures of the changes that put one of T1 to T6 back and fetch another one. T0 is
# fixed, so a change to T0, and one from T0 to the head that is still on the carriage,
# fetch nothing and take about 1 s.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# the configuration has a [head_change_stats] section (see head_change_stats.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, os, re, threading, time

KEEP = 20                 # prints
CHECK_TIME = 2.
SAVE_TIME = 300.          # during a print, so that a power cut loses little
LEVELS = ('fast', 'middle', 'steady', 'stock')
LEVEL_KEEP = 500          # the average of a level follows about this many changes
LEVEL_MIN = 30            # changes before the average of a level is shown
UNLOADED = 30.            # mm. More than this backwards is an unload, not a retraction
HEAT_WAIT = 1.            # a longer wait for a hot nozzle isn't head change time
ENDED = {'complete': 'complete', 'cancelled': 'cancelled', 'error': 'error'}

class LateCommands(logging.Handler):
    # Sovol's boards only log a command that came too late, they don't stop
    def __init__(self):
        logging.Handler.__init__(self)
        self.count = 0
    def emit(self, record):
        try:
            # Not the advice of the noise cancelling, "... instead of a
            # 'Timer too close' shutdown"
            if re.search("Timer too close(?!' shutdown)", record.getMessage()):
                self.count += 1
        except Exception:
            pass

# Of the changes that fetch one of T1 to T6. "from" is the head that was put back
def new_real():
    return {'changes': 0, 'per_head': {}, 'timed': 0, 'average': None, 'fastest': None,
            'fastest_from': None, 'fastest_to': None, 'slowest': None,
            'slowest_from': None, 'slowest_to': None, 'retries': 0,
            'seconds_by_head': {}}

def new_print(name):
    return {'file': name, 'finished': None, 'state': 'printing', 'level': None,
            'changes': 0, 'timed': 0, 'average': None, 'fastest': None,
            'slowest': None, 'slowest_from': None, 'slowest_to': None,
            'change_seconds': 0., 'cleans': 0, 'heat_waits': 0,
            'heat_seconds': 0., 'retries': 0, 'late_commands': 0, 'pauses': 0,
            'print_seconds': 0, 'filament_mm': 0, 'per_head': {},
            'seconds_by_head': {}, 'filament_by_head': {}, 'real': new_real()}

# The figures of all prints. "since" is the time from which prints and changes count,
# "heads_since" the time for the others. "real_since" is for the last four, which are of
# the changes that fetch one of T1 to T6
def new_total(since):
    return {'changes': 0, 'prints': 0, 'since': since, 'heads_since': since,
            'per_head': {}, 'retries': 0, 'pauses': 0, 'print_seconds': 0,
            'real_since': since, 'real_changes': 0, 'real_per_head': {},
            'fastest': None, 'most': None}

def add_heads(old, more):
    return {h: old.get(h, 0) + more.get(h, 0) for h in sorted(set(old) | set(more))}

# From the file. A print from before version 2 doesn't have the two new figures
def saved_print(p):
    return dict(new_print(''), **dict({'filament_by_head': None, 'real': None}, **p))

# A new one, so that nobody sees it half changed
def add_print(total, p):
    res = dict(total, prints=total['prints'] + 1,
               per_head=add_heads(total['per_head'], p['per_head']))
    for name in ('changes', 'retries', 'pauses', 'print_seconds'):
        res[name] += p[name]
    real = p['real']
    if real is None:
        return res
    res['real_changes'] += real['changes']
    res['real_per_head'] = add_heads(total['real_per_head'], real['per_head'])
    if real['fastest'] is not None and (
        not total['fastest'] or real['fastest'] < total['fastest']['seconds']):
        res['fastest'] = {'seconds': real['fastest'], 'from': real['fastest_from'],
                          'to': real['fastest_to']}
    if real['changes'] > (total['most'] or {'changes': 0})['changes']:
        res['most'] = {'changes': real['changes'], 'file': p['file']}
    return res

# From the file of version 1, which has only the numbers of prints and changes
def first_total(changes, count, prints):
    now = int(time.time())
    total = new_total(now)
    if count <= len(prints):
        # Every print that counts is still in the list, so nothing is missing
        for p in reversed(prints):
            total = add_print(total, p)
        if prints:
            total['since'] = total['heads_since'] = min(
                [p['finished'] - p['print_seconds'] for p in prints
                 if p['finished']] or [now])
    else:
        total['since'] = None
    total.update(changes=changes, prints=count)
    return total

# One more time in the figures of a print, or in its "real"
def add_time(into, seconds, old, new):
    n = into['timed'] = into['timed'] + 1
    into['average'] = mean(into['average'], seconds, n)
    if into['fastest'] is None or seconds < into['fastest']:
        into['fastest'] = round(seconds, 2)
        if 'fastest_to' in into:
            into['fastest_from'], into['fastest_to'] = old, new
    if into['slowest'] is None or seconds > into['slowest']:
        into['slowest'] = round(seconds, 2)
        into['slowest_from'], into['slowest_to'] = old, new
    key = "T%d" % (new,)
    count, average = into['seconds_by_head'].get(key, (0, None))
    into['seconds_by_head'][key] = (count + 1, mean(average, seconds, count + 1))

def mean(old, seconds, count):
    return round(seconds if old is None else old + (seconds - old) / count, 3)

class HeadChangeStats:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        folder = os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file']))
        self.save_file = os.path.join(folder, 'head_change_stats.saved')
        self.save_lock = threading.Lock()
        self.save_number = self.saved_number = 0
        self.prints, self.total, self.levels, self.levels_real = self._read_saved()
        self._show_levels()
        self.now = None             # figures of the print that runs
        self.tally = {}             # changes of this print at each level
        self.last_duration = 0.
        self.was_paused = False
        self.next_save = 0.
        self.change = None          # what happened in the change that runs
        self.toolhead = self.check_timer = None
        self.extruders = []         # of T0, and the one of T1 to T6
        self.marks = None           # how far each has pushed, while it prints
        self.last_head = None       # the last one of T1 to T6
        self.late = LateCommands()
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
        self.printer.register_event_handler("klippy:disconnect", self._handle_end)
        self.gcode.register_command('HEAD_CHANGE_STATS', self.cmd_HEAD_CHANGE_STATS,
                                    desc=self.cmd_HEAD_CHANGE_STATS_help)
    def _handle_ready(self):
        self.toolhead = self.printer.lookup_object('toolhead')
        self.extruders = [self.printer.lookup_object(n, None)
                          for n in ('extruder', 'flexible_extruder')]
        # Only once per start: Klipper puts a layer around a command each time
        for name, handler in (('_T_INNER', self._handle_change),
                              ('_TIMEOUT_CLEAN_NOZZLE', self._handle_clean),
                              ('TEMPERATURE_WAIT', self._handle_wait),
                              ('NOZZLE_GRAB', self._handle_step),
                              ('NOZZLE_PLACE', self._handle_step)):
            old = self.gcode.register_command(name, None)
            if old is not None:
                self.gcode.register_command(
                    name, lambda g, h=handler, n=name, f=old: h(g, n, f))
        logging.getLogger().addHandler(self.late)
        self.check_timer = self.reactor.register_timer(
            self._check, self.reactor.monotonic() + CHECK_TIME)
    def _handle_end(self):
        logging.getLogger().removeHandler(self.late)
        if self.now is not None:
            self.now['state'] = 'interrupted'
            self._finish()
    def _status(self, name):
        obj = self.printer.lookup_object(name, None)
        return {} if obj is None else obj.get_status(self.reactor.monotonic())
    # Which print runs
    def _check(self, eventtime):
        try:
            self._follow()
            if self.change is None:
                self._note_filament()
            if self.now is not None and eventtime >= self.next_save:
                self.next_save = eventtime + SAVE_TIME
                self._save()
        except Exception:
            logging.exception("head_change_stats")
        return eventtime + CHECK_TIME
    def _follow(self):
        job = self._status('print_stats')
        state = job.get('state')
        running = state in ('printing', 'paused')
        duration = job.get('total_duration', 0.)
        if self.now is not None and (
            not running or job.get('filename') != self.now['file']
            or duration < self.last_duration):
            if not running:
                self._note_job(job)
                if self.change is None:
                    self._note_filament()
            self.now['state'] = ENDED.get(state, 'cancelled')
            self._finish()
        if not running:
            return False
        if self.now is None:
            self.marks = None
            self.now = new_print(job.get('filename'))
            self.tally = {}
            self.late.count = 0
            self.was_paused = False
            self.next_save = self.reactor.monotonic() + SAVE_TIME
        paused = state == 'paused'
        if paused and not self.was_paused:
            self.now['pauses'] += 1
        self.was_paused = paused
        self.last_duration = duration
        self._note_job(job)
        return state == 'printing'
    def _note_job(self, job):
        self.now['print_seconds'] = int(max(self.now['print_seconds'],
                                            job.get('total_duration', 0.)))
        self.now['filament_mm'] = int(max(self.now['filament_mm'],
                                          job.get('filament_used', 0.)))
        self.now['late_commands'] = self.late.count
    # The filament of each head, from the position of its own motor. print_stats has one
    # number for all, and misses what is pushed just before the other motor takes over.
    # What is pulled back and pushed again counts once
    def _positions(self):
        active = self.toolhead.get_extruder()
        # The one in use has moves that Klipper still plans
        return [None if e is None else self.toolhead.get_position()[3]
                if e is active else e.last_position for e in self.extruders]
    def _note_filament(self):
        # A fault here must not touch the times, and not the change that runs
        try:
            self._count_filament()
        except Exception:
            logging.exception("head_change_stats: filament")
            self.extruders = [None, None]
            self.marks = None
    def _count_filament(self):
        if self.now is None:
            self.marks = None
            return
        head = self._head_in_use()
        if head:
            self.last_head = head
        at = self._positions()
        if self.marks is None:
            self.marks = at
        for i, owner in enumerate((0, self.last_head)):
            if at[i] is None or owner is None:
                continue
            more = at[i] - self.marks[i]
            if more > 0.:
                key = "T%d" % (owner,)
                fed = self.now['filament_by_head']
                fed[key] = fed.get(key, 0.) + more
            if more > 0. or more < -UNLOADED:
                self.marks[i] = at[i]
        if self.was_paused:
            # Loading in a pause is not printing
            self.marks = None
    def _finish(self):
        done, self.now = self.now, None
        done['finished'] = int(time.time())
        self.last_duration = 0.
        # A new list, so that nobody sees it half changed
        self.prints = [done] + self.prints[:KEEP - 1]
        self.total = add_print(self.total, done)
        self.marks = None
        self._save()
    # The head changes
    def _head_in_use(self):
        extruder = self._status('toolhead').get('extruder')
        if extruder == 'extruder':
            return 0
        return self._carriage()
    def _carriage(self):
        # The one of T1 to T6 that is attached. It stays there while T0 prints
        changer = self._status('nozzle_changer')
        if changer.get('has_nozzle_attached'):
            return changer.get('current_nozzle_id')
        return None
    def _moves_end(self):
        # When the moves up to here are done, without waiting for them: what the
        # motors already have, and the moves that Klipper still plans
        eventtime = self.reactor.monotonic()
        print_time, est_print_time, empty = self.toolhead.check_busy(eventtime)
        queue = getattr(getattr(self.toolhead, 'lookahead', None), 'queue', ())
        return max(print_time, est_print_time) + sum([m.min_move_t for m in queue])
    def _handle_change(self, gcmd, name, func):
        before = None
        if self.change is None:
            try:
                if self._follow():
                    self._note_filament()
                    before = (self._head_in_use(), self._moves_end(),
                              self._carriage())
            except Exception:
                logging.exception("head_change_stats")
        if before is None:
            func(gcmd)
            return
        change = self.change = {'clean': False, 'heat': 0., 'marks': set()}
        try:
            func(gcmd)
        finally:
            self.change = None
        try:
            self._note_filament()
            self._note_change(change, before, self._head_in_use(),
                              self._moves_end())
        except Exception:
            logging.exception("head_change_stats")
    def _note_change(self, change, before, head, end):
        now = self.now
        if now is None:
            return
        now['retries'] += len(change['marks'])
        real = now['real'] if head != 0 else None
        if real is not None:
            real['retries'] += len(change['marks'])
        now['cleans'] += change['clean']
        waited = change['heat'] > HEAT_WAIT
        if waited:
            now['heat_waits'] += 1
            now['heat_seconds'] = round(now['heat_seconds'] + change['heat'], 1)
        if head is None or before[0] is None or head == before[0]:
            return
        now['changes'] += 1
        key = "T%d" % (head,)
        fetched = real is not None and head != before[2]
        if fetched:
            real['changes'] += 1
            real['per_head'][key] = real['per_head'].get(key, 0) + 1
        now['per_head'][key] = now['per_head'].get(key, 0) + 1
        level = self._status('head_change_speed').get('level')
        self.tally[level] = self.tally.get(level, 0) + 1
        now['level'] = max(self.tally, key=self.tally.get)
        seconds = end - before[1]
        now['change_seconds'] = round(now['change_seconds'] + seconds, 1)
        if (change['clean'] or waited or
            self._status('print_stats').get('state') != 'printing'):
            # The times are those of changes between hot heads
            return
        add_time(now, seconds, before[0], head)
        # With nothing to put back it isn't a whole change
        whole = fetched and before[2] is not None
        if whole:
            add_time(real, seconds, before[2], head)
        slow_seat = self._status('head_change_speed').get('seat') == 'sovol'
        if level in LEVELS and not change['marks'] and not (
                slow_seat and level == 'fast'):
            for levels in (self.levels, self.levels_real)[:2 if whole else 1]:
                count, old = levels.get(level, (0, None))
                count = min(count + 1, LEVEL_KEEP)
                levels[level] = (count, mean(old, seconds, count))
            self._show_levels()
    def _handle_clean(self, gcmd, name, func):
        if self.change is not None:
            self.change['clean'] = True
        func(gcmd)
    def _handle_wait(self, gcmd, name, func):
        begun = self.reactor.monotonic()
        try:
            func(gcmd)
        finally:
            if self.change is not None:
                self.change['heat'] += self.reactor.monotonic() - begun
    def _handle_step(self, gcmd, name, func):
        # Sovol's code tries again by calling its two commands with a number
        if self.change is not None:
            phase = gcmd.get_int('PHASE', 0)
            retry = gcmd.get_int('RETRY_NUM', 0)
            purge = gcmd.get_int('PURGE_STEP', 0)
            if retry or (purge and phase == 1) or (
                name == 'NOZZLE_GRAB' and phase in (2, 3)):
                self.change['marks'].add((name, retry, purge, phase in (2, 3)))
        func(gcmd)
    def _show_levels(self):
        self.level_seconds, self.level_seconds_real = [
            {l: round(s, 1) for l, (n, s) in levels.items() if n >= LEVEL_MIN}
            for levels in (self.levels, self.levels_real)]
    # The file
    def _read_saved(self):
        nothing = [], new_total(int(time.time())), {}, {}
        try:
            with open(self.save_file, 'r') as f:
                saved = json.load(f)
            prints = [saved_print(p) for p in saved['prints']][:KEEP]
            total = saved['total']
            if 'heads_since' in total:
                total = self._checked(total)
            else:
                total = first_total(int(total['changes']), int(total['prints']),
                                    prints)
            levels, levels_real = [
                {l: (int(n), float(s)) for l, (n, s) in saved.get(k, {}).items()
                 if l in LEVELS and 1. <= s <= 60.}
                for k in ('levels', 'levels_real')]
        except FileNotFoundError:
            return nothing
        except Exception:
            logging.exception("head_change_stats: can't read the saved times")
            return nothing
        running = saved.get('now')
        if isinstance(running, dict):
            # Klipper or the power stopped in the middle of that print
            running = saved_print(running)
            running['state'] = 'interrupted'
            prints = [running] + prints[:KEEP - 1]
            total = add_print(total, running)
        return prints, total, levels, levels_real
    def _checked(self, saved):
        total = new_total(0)
        total.update({k: saved[k] for k in total})
        for name in ('changes', 'prints', 'retries', 'pauses', 'print_seconds',
                     'heads_since', 'real_since', 'real_changes'):
            total[name] = int(total[name])
        for name in ('per_head', 'real_per_head'):
            total[name] = {str(h): int(n) for h, n in total[name].items()}
        if total['fastest'] is not None:
            total['fastest'] = {'seconds': float(total['fastest']['seconds']),
                                'from': total['fastest']['from'],
                                'to': total['fastest']['to']}
        if total['most'] is not None:
            total['most'] = {'changes': int(total['most']['changes']),
                             'file': total['most']['file']}
        return total
    def _save(self):
        now = self.now
        if now is not None:
            now = dict(now, finished=int(time.time()))
        text = json.dumps({'prints': self.prints, 'total': self.total,
                           'levels': self.levels, 'levels_real': self.levels_real,
                           'now': now})
        self.save_number += 1
        # Writing waits for the disk, so it isn't done in Klipper's own thread
        threading.Thread(target=self._write, args=(text, self.save_number)).start()
    def _write(self, text, number):
        with self.save_lock:
            if number < self.saved_number:
                return
            self.saved_number = number
            try:
                with open(self.save_file + '.new', 'w') as f:
                    f.write(text)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(self.save_file + '.new', self.save_file)
            except Exception:
                logging.exception("head_change_stats: can't save")
    cmd_HEAD_CHANGE_STATS_help = "Show the head change times of the last print"
    def cmd_HEAD_CHANGE_STATS(self, gcmd):
        if gcmd.get_int('RESET', 0, minval=0, maxval=1):
            if self.now is not None:
                raise gcmd.error("The head change times can't be reset during a"
                                 " print")
            self.prints, self.total = [], new_total(int(time.time()))
            self.levels, self.levels_real = {}, {}
            self._show_levels()
            self._save()
            gcmd.respond_info("The head change times are reset")
            return
        shown = self.now or (self.prints[0] if self.prints else None)
        if shown is None:
            gcmd.respond_info("No print has been timed yet")
            return
        msg = ["%s: %d head changes" % (shown['file'], shown['changes'])]
        if shown['timed']:
            msg.append("Average %.1f s, fastest %.1f s, slowest %.1f s (T%d to T%d)"
                       % (shown['average'], shown['fastest'], shown['slowest'],
                          shown['slowest_from'], shown['slowest_to']))
        msg.append("Extra tries: %d. Late commands: %d" % (
            shown['retries'], shown['late_commands']))
        gcmd.respond_info('\n'.join(msg))
    def _shown(self, one):
        # Copies: Moonraker compares each status with the one before
        res = dict(one, per_head=dict(one['per_head']),
                   seconds_by_head={h: round(s, 2) for h, (n, s)
                                    in one['seconds_by_head'].items()})
        if res['average'] is not None:
            res['average'] = round(res['average'], 2)
        if one.get('filament_by_head') is not None:
            res['filament_by_head'] = {h: int(mm) for h, mm
                                       in one['filament_by_head'].items()}
        if one.get('real') is not None:
            res['real'] = self._shown(one['real'])
        return res
    def get_status(self, eventtime):
        if self.shown_of is not self.prints:
            self.shown_prints = [self._shown(p) for p in self.prints]
            self.shown_of = self.prints
        return {'prints': self.shown_prints, 'total': self.total,
                'now': None if self.now is None else self._shown(self.now),
                'level_seconds': self.level_seconds,
                'level_seconds_real': self.level_seconds_real}
    shown_of, shown_prints = None, []

def load_config(config):
    return HeadChangeStats(config)
