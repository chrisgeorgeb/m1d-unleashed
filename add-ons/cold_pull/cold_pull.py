# Guided cold pull for the Sovol M1D: cleans a nozzle that is partly blocked.
# Version 2
#
#   COLD_PULL HEAD=5 TYPE=PLA     and if needed HOT=230 (melt) and PULL=95 (pull at)
#
# It is Sovol's own unload with another way to take the filament out of the nozzle:
#   heat   melt the filament and push some through, slowly
#   cool   let it get solid, pushing a little at first, so that it fills the nozzle
#   warm   until it just lets go of the wall
#   pull   the head's motor pulls. T1 to T6: if the feeder's wheel doesn't move, it tries
#          again 10 degrees warmer, twice, and then takes the filament out hot
# After that T1 to T6 wind back to the feeder, where a person takes the end out. T0 has
# no feeder: a person takes the filament out at the top, and the sensors show it.
#
# filament_steps does all the rest: homing, head change, Stop, winding back, and what it
# notes about each head. So Stop is the same as for a load or unload.
#
# The temperatures come from guides of printer makers (PLA: Prusa and Bambu Lab, 70 to
# 100; PETG: Creality and Qidi, 120; ABS: Ultimaker, 140 to 160; nylon: Creality, 140 to
# 160). Those for HIPS, PCTG and PC are estimates.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if the
# configuration has a [cold_pull] section (see cold_pull.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging, math

VERSION = 2
# Melts at, solid below, pull at
FILAMENTS = {'PLA': (220., 45., 90.), 'PETG': (245., 60., 120.),
             'PCTG': (255., 60., 120.), 'ABS': (255., 80., 140.),
             'ASA': (255., 80., 140.), 'HIPS': (240., 75., 130.),
             'PC': (270., 100., 150.), 'PA': (270., 60., 140.)}
NOT_WITH = {'TPU': "TPU stretches. Load PLA first",
            'TPE': "TPE stretches. Load PLA first",
            'PVA': "PVA breaks. Load PLA first", 'BVOH': "BVOH breaks. Load PLA first"}
HOTTEST = 300.
FILL, FILL_SPEED = 30., 3.       # mm, mm/s. Slow, because the nozzle may be blocked
PACK_UNTIL = 50.                 # degrees below melting: push a little while it cools
PACK, PACK_SPEED, PACK_EACH = 1., 2., 3.    # mm, mm/s, seconds
WAY_OUT = 60.                    # mm. Sovol's last pull is 80, the ones before up to 25
LOOSEN, LOOSEN_SPEED = 40., 5.   # mm, mm/s: the first piece, slowly, for more force
PULL_SPEED = 1000. / 60.         # mm/s, as Sovol's unload
WARMER, TRIES = 10., 3           # degrees for each new try
MOVED = 25.                      # mm at the feeder's wheel. Less is play in the tube
COOL_MOST = 900.                 # seconds. A hot room may keep it from getting solid
COOL_ENOUGH = 25.                # degrees below the pull, if it gets no colder
TAKE_OUT = 600.                  # seconds for a person to take out T0's filament
LOOK = .25                       # seconds between looks
SEEN_EMPTY = 4                   # looks, because a sensor can flicker
# For the time left: degrees, seconds, degrees/s
ROOM, COOL_TIME, HEAT_RATE = 25., 75., 4.2
T0_SENSOR = 'filament_switch_sensor nozzle_filament_0'
T0_BUTTON, HEAD_BUTTON = 'gcode_button nozzle_pla', 'gcode_button nozzle_filament_1'
TITLES = {'fetch': "Fetch T%(head)d", 'heat': "Heat to %(hot)d °C",
          'cool': "Cool to %(solid)d °C", 'warm': "Warm to %(pull)d °C",
          'pull': "Pull the filament out", 'back': "Wind the filament back",
          'take_out': "Take the filament out"}
STEPS = ['fetch', 'heat', 'cool', 'warm', 'pull']

class ColdPull:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.fan_speed = config.getfloat('fan_speed', 1., minval=0., maxval=1.)
        self.filaments = dict(FILAMENTS)
        for line in config.get('filaments', '').split('\n'):
            if line.strip():
                self._read_filament(config, line)
        self.steps = None
        self.job = self.last = None
        self.gcode.register_command('COLD_PULL', self.cmd_COLD_PULL,
                                    desc="Clean a partly blocked nozzle: a cold pull")
        self.printer.register_event_handler('klippy:ready', self._handle_ready)
    def _read_filament(self, config, line):
        try:
            name, values = line.split('=')
            hot, solid, pull = [float(v) for v in values.split(',')]
        except ValueError:
            raise config.error("cold_pull: filaments needs NAME = heat, solid, pull")
        if not 30. <= solid < pull < hot <= HOTTEST:
            raise config.error("cold_pull: these temperatures don't fit: %s" % (line,))
        self.filaments[name.strip().upper()] = (hot, solid, pull)
    def _handle_ready(self):
        self.steps = self.printer.lookup_object('filament_steps', None)
        self.print_stats = self.printer.lookup_object('print_stats', None)

    # May it start
    def _find_filament(self, name):
        # PLA+, PLA-CF and "PLA Silk" are pulled like PLA
        name = name.strip().upper()
        known = sorted(list(self.filaments) + list(NOT_WITH), key=len, reverse=True)
        for kind in known:
            rest = name[len(kind):]
            if name.startswith(kind) and not rest[:1].isalpha():
                return kind
        return None
    def _why_not(self, head):
        steps = self.steps
        if steps is None or getattr(steps, 'aux', None) is None:
            return "The add-on filament_steps is not there"
        if self.job is not None:
            return "A cold pull is running"
        if self.print_stats is not None and self.print_stats.get_status(
                self.reactor.monotonic())['state'] in ('printing', 'paused'):
            return "A print is running"
        run = steps.aux.runtime
        if steps.job is not None or run.loading or run.unloading:
            return "Filament is being loaded or unloaded"
        if head and head in steps.aux.nozzle_to_channel and not steps._has_filament(
                steps.aux.nozzle_to_channel[head]):
            return "There is no filament in the feeder. Load T%d first" % (head,)
        # After a restart nobody knows it of a docked head. Then the sensor says it later
        if not steps._sees(head) and (not head or steps._sees(head) is False):
            return "There is no filament in T%d. Load it first" % (head,)
        if steps.at_nozzle.get(head) is False:
            return "The filament isn't at the nozzle of T%d. Load it first" % (head,)
        return None
    def cmd_COLD_PULL(self, gcmd):
        head = gcmd.get_int('HEAD', minval=0, maxval=6)
        name = gcmd.get('TYPE', 'PLA')
        kind = self._find_filament(name)
        if kind in NOT_WITH:
            raise gcmd.error(NOT_WITH[kind])
        if kind is None:
            raise gcmd.error("No temperatures for a cold pull with %s. Load PLA first"
                             % (name,))
        hot, solid, pull = self.filaments[kind]
        hot = gcmd.get_float('HOT', hot, minval=150., maxval=HOTTEST)
        pull = gcmd.get_float('PULL', pull, above=solid, below=hot - 20.)
        why = self._why_not(head)
        if why is not None:
            raise gcmd.error("No cold pull: %s" % (why,))
        self.job = job = {
            'head': head, 'type': kind, 'hot': hot, 'solid': solid, 'pull': pull,
            'stage': None, 'filled': False, 'came': False, 'try': 1, 'result': None,
            'problem': None, 'began': None, 'from': None, 'rate': COOL_TIME,
            'fill': FILL, 'left': None, 'total': None,
            'started': self.reactor.monotonic(),
            'fans': {}, 'needs': None, 'taken': False}
        steps = self.steps
        # Stop has to end the long waits, and a person wants to look at the end. The file
        # keeps the person's own choices all the time, in case the power goes off
        mine = {'stop': 'quick', 'end': 'out'}
        kept = {name: steps.values[name] for name in mine}
        write = steps._write_saved
        def write_kept():
            steps.values.update(kept)
            try:
                write()
            finally:
                steps.values.update(mine)
        steps._write_saved = write_kept
        steps.values.update(mine)
        try:
            self._run(job)
        except Exception as e:
            job['result'], job['problem'] = 'failed', str(e)
            self._after_fault(job)
            raise
        finally:
            del steps._write_saved
            steps.values.update(kept)
            steps._write_saved()
            self._fan_back(job)
            self._note_result(job)
            self.job = None
    def _run(self, job):
        head, hot = job['head'], job['hot']
        run = self.gcode.run_script_from_command
        # What the screen sends for an unload
        run("_MEMORY_NOZZLE")
        run("_T_INNER T=%d MAP=0" % (head,))
        if head and self.steps._pressed(HEAD_BUTTON) is False:
            raise self.gcode.error("No cold pull: There is no filament in T%d. Load it"
                                   " first" % (head,))
        if head:
            run("_AUX_PREHEAT T=%d N=%d" % (hot, head))
            unload = "_FLEXIBL_UNLOAD_FILAMENT"
        else:
            run("_HEATING_NOZZLE T=%d" % (hot,))
            unload = "_EXTRUDERF_UNLOAD"
        self._with_my_tip(job, lambda: run(unload))
        if head:
            run("_CLEAR_EXTRUDER_FILAMENT_COOLING N=%d" % (head,))
        else:
            run("_CLEAR_EXTRUDER_COOLING")
        run("TURN_OFF_HEATERS")
    def _after_fault(self, job):
        try:
            self._set_heat(0.)
            self.gcode.run_script_from_command("G90")
        except Exception:
            logging.exception("cold_pull: can't switch the heat off")
    def _note_result(self, job):
        last = self.steps.last
        if last is None or last['head'] != job['head'] or not job['came']:
            last = {}
        if job['result'] is None:
            problem = last.get('problem')
            job['problem'] = job['problem'] or problem
            if not job['came'] or last.get('stopped'):
                job['result'] = 'stopped'
            elif problem:
                job['result'] = 'stuck'
            elif job['head'] == 0 and not job['taken']:
                job['result'] = 'not_taken'
            else:
                job['result'] = 'out'
        elif job['result'] == 'hot' and last.get('problem'):
            job['result'], job['problem'] = 'stuck', last['problem']
        self.last = {'head': job['head'], 'type': job['type'], 'result': job['result'],
                     'problem': job['problem'], 'tries': job['try'],
                     'seconds': round(self.reactor.monotonic() - job['started'])}
        logging.info("cold_pull: %s", self.last)

    # Sovol's unload, with my own commands for the tip
    def _with_my_tip(self, job, run):
        # Only for this one macro, and put back in place: nothing piles up
        handlers, mine = self.gcode.ready_gcode_handlers, {}
        for name, func in (('G1', self._g1), ('G4', self._skip), ('M109', self._skip)):
            old = handlers.get(name)
            if old is None:
                raise self.gcode.error("cold_pull: no %s here" % (name,))
            def mine_run(gcmd, func=func, old=old):
                return func(job, gcmd, old)
            handlers[name] = mine_run
            mine[name] = (mine_run, old)
        try:
            run()
        finally:
            for name, (mine_run, old) in mine.items():
                if handlers.get(name) is mine_run:
                    handlers[name] = old
    def _skip(self, job, gcmd, base):
        # Sovol cools to 160 and waits. This has its own way, until the filament is out
        if not job['filled'] or job['came']:
            base(gcmd)
    def _g1(self, job, gcmd, base):
        params = gcmd.get_command_parameters()
        if job['came'] or 'E' not in params or set(params) - {'G', 'E', 'F'}:
            return base(gcmd)
        length = float(params['E'])
        def move(mm, speed):
            line = "G1 E%.3f F%.0f" % (mm, speed * 60.)
            base(self.gcode.create_gcode_command('G1', line, {
                'G': '1', 'E': "%.3f" % (mm,), 'F': "%.0f" % (speed * 60.,)}))
        if not job['filled']:
            # The first push. The rest of Sovol's tip is left out
            job['filled'] = True
            return self._make_plug(job, move)
        if length <= -WAY_OUT:
            job['came'] = True
            self._pull(job, move, length)
    def _finish_moves(self):
        self.printer.lookup_object('toolhead').wait_moves()
    def _is_stopped(self):
        job = self.steps.job
        return job is not None and job['stopping']
    def _heater(self):
        return self.steps._heater(self.job['head'])
    def _temp(self):
        return self._heater().get_temp(self.reactor.monotonic())[0]
    def _set_heat(self, temp):
        self._heater().set_temp(temp)
    def _enter(self, stage):
        job = self.job
        job['stage'], job['left'] = stage, None
        job['began'], job['from'] = self.reactor.monotonic(), self._temp()
    def _wait(self, is_there, most=None):
        # True if it is there, False after Stop or too long
        began = now = self.reactor.monotonic()
        while not self.printer.is_shutdown():
            if is_there():
                return True
            if self._is_stopped() or most is not None and now - began > most:
                return False
            now = self.reactor.pause(now + LOOK)
        return False
    def _make_plug(self, job, move):
        done = 0.
        while done < FILL and not self._is_stopped():
            move(5., FILL_SPEED)
            done += 5.
            self._finish_moves()
            job['fill'] = FILL - done
        if self._is_stopped():
            return
        self._enter('cool')
        self._set_heat(0.)
        self._fan_on(job)
        next_push = [self.reactor.monotonic() + PACK_EACH]
        def is_solid():
            temp, now = self._temp(), self.reactor.monotonic()
            if temp > job['hot'] - PACK_UNTIL and now >= next_push[0]:
                move(PACK, PACK_SPEED)
                next_push[0] = now + PACK_EACH
            return temp <= job['solid']
        if not self._wait(is_solid, COOL_MOST) and not self._is_stopped():
            if self._temp() > job['pull'] - COOL_ENOUGH:
                raise self.gcode.error("T%d doesn't cool down. It is still at %.0f °C"
                                       % (job['head'], self._temp()))
        self._fan_back(job)
        if not self._is_stopped():
            self._warm(job, job['pull'])
    def _warm(self, job, temp):
        self._enter('warm')
        self._set_heat(temp)
        self._wait(lambda: self._temp() >= temp - 1.)
    # From here on filament_steps takes the filament for pulled. A Stop doesn't end it in
    # the middle of the head, it only leaves out the tries that would follow
    def _pull(self, job, move, length):
        self._enter('pull')
        self._reset_wheel(job)
        move(-LOOSEN, LOOSEN_SPEED)
        self._finish_moves()
        while job['result'] is None and self._is_stuck(job):
            is_last = job['try'] >= TRIES or self._is_stopped()
            if is_last:
                # Better hot than a head that keeps its filament
                job['result'] = 'hot'
                self.gcode.respond_info("T%d: the cold pull didn't work, so the filament"
                                        " comes out hot" % (job['head'],))
                self._warm_after_stop(job['hot'])
            else:
                job['try'] += 1
                temp = min(job['pull'] + WARMER * (job['try'] - 1), job['hot'] - 20.)
                self.gcode.respond_info("T%d: the filament didn't move. Once more at %d"
                                        " °C" % (job['head'], temp))
                self._warm_after_stop(temp)
            self._enter('pull')
            self._reset_wheel(job)
            move(-LOOSEN, LOOSEN_SPEED)
            self._finish_moves()
        move(length, PULL_SPEED)
        self._finish_moves()
        if job['head']:
            self._set_heat(0.)
            job['stage'] = 'back'
        else:
            self._take_out(job)
    def _warm_after_stop(self, temp):
        self._enter('warm')
        self._set_heat(temp)
        end = self.reactor.monotonic() + 180.
        while self._temp() < temp - 1. and self.reactor.monotonic() < end:
            self.reactor.pause(self.reactor.monotonic() + LOOK)
    def _take_out(self, job):
        # The heat stays on: if the motor slipped, a person can still pull it out
        self._enter('take_out')
        job['needs'], empty = 'take_out', [0]
        def is_out():
            empty[0] = 0 if self._sees_t0() else empty[0] + 1
            return empty[0] >= SEEN_EMPTY
        self.gcode.respond_info("T0: take the filament out at the top now")
        job['taken'] = self._wait(is_out, TAKE_OUT)
        job['needs'] = None
        self._set_heat(0.)
    def _sees_t0(self):
        inlet = self.printer.lookup_object(T0_SENSOR, None)
        return (self.steps._pressed(T0_BUTTON) or inlet is not None
                and inlet.get_status(self.reactor.monotonic())['filament_detected'])
    def _channel(self, job):
        return self.steps.aux.nozzle_to_channel.get(job['head'])
    def _reset_wheel(self, job):
        channel = self._channel(job) if job['head'] else None
        if channel is not None:
            self.steps._reset_wheel(channel)
    def _is_stuck(self, job):
        # T0 has no wheel. A person notices it there
        if not job['head']:
            return False
        if self.steps._pressed(HEAD_BUTTON) is False:
            return False
        self.reactor.pause(self.reactor.monotonic() + .3)
        aux, channel = self.steps.aux, self._channel(job)
        pulses = aux._get_channel_pulse_count(channel, self.reactor.monotonic())
        return (pulses is not None
                and pulses * aux._get_motion_mm_per_pulse(channel) < MOVED)

    # The part cooling fan of the head
    def _fan_on(self, job):
        name = 'fan1' if job['head'] else 'fan0'
        fan = self.printer.lookup_object('fan_generic ' + name, None)
        if fan is None or self.fan_speed <= 0.:
            return
        job['fans'][name] = fan.get_status(self.reactor.monotonic())['speed']
        self.gcode.run_script_from_command("SET_FAN_SPEED FAN=%s SPEED=%.2f"
                                           % (name, self.fan_speed))
    def _fan_back(self, job):
        while job['fans']:
            name, speed = job['fans'].popitem()
            try:
                self.gcode.run_script_from_command(
                    "SET_FAN_SPEED FAN=%s SPEED=%.2f" % (name, speed))
            except Exception:
                logging.exception("cold_pull: the fan")

    # For the screen
    def _stage_now(self):
        job, theirs = self.job, self.steps.job
        if job['stage'] is not None:
            return job['stage']
        stage = None if theirs is None else self.steps._stage_now(theirs)
        return 'fetch' if stage in (None, 'home', 'change') else 'heat'
    def _left(self, stage, temp):
        # Seconds, None if nobody can know
        job, now = self.job, self.reactor.monotonic()
        def cool(start):
            return job['rate'] * math.log(max(1., start - ROOM) / max(
                1., job['solid'] - ROOM)) if start > job['solid'] else 0.
        if stage == 'cool' and now - job['began'] > 10. and (
                job['from'] - temp > 10. and temp > ROOM + 5.):
            # How fast it really cools
            job['rate'] = (now - job['began']) / math.log(
                (job['from'] - ROOM) / (temp - ROOM))
        times = {'heat': max(0., job['hot'] - temp) / HEAT_RATE + (
                     job['fill'] / FILL_SPEED),
                 'cool': cool(temp if stage == 'cool' else job['hot']),
                 'warm': max(0., job['pull'] - (temp if stage == 'warm'
                                                else job['solid'])) / HEAT_RATE,
                 'pull': LOOSEN / LOOSEN_SPEED + 80. / PULL_SPEED, 'back': 45.}
        if stage == 'pull':
            times['pull'] = max(0., times['pull'] - (now - job['began']))
        if stage in ('fetch', 'back', 'take_out'):
            step = None
        else:
            step = times[stage]
        order = STEPS + (['back'] if job['head'] else [])
        rest = order[order.index(stage) + 1:] if stage in order else []
        total = None if stage in ('fetch', 'back', 'take_out') else (
            step + sum([times[s] for s in rest]))
        return step, total
    def get_status(self, eventtime):
        res = {'version': VERSION, 'active': False, 'head': None, 'type': None,
               'stage': None, 'text': "", 'needs': None, 'temperature': None,
               'target': None, 'seconds_left': None, 'total_left': None,
               'stopping': False, 'try': None, 'steps': [], 'last': self.last,
               'filaments': {n: {'hot': h, 'solid': s, 'pull': p}
                             for n, (h, s, p) in self.filaments.items()},
               'not_with': NOT_WITH, 'can': []}
        for head in range(7):
            try:
                why = self._why_not(head)
            except Exception:
                why = "Not known yet"
            res['can'].append({'ok': why is None, 'why': why})
        job = self.job
        if job is None:
            return res
        stage, heater = self._stage_now(), self._heater()
        temp = heater.get_temp(eventtime)[0]
        order = STEPS + ['back' if job['head'] else 'take_out']
        at = order.index(stage)
        left, total = self._left(stage, temp)
        # Neither goes up, except for a new try
        for name, value in (('left', left), ('total', total)):
            if value is not None and job[name] is not None and job['try'] == 1:
                value = min(value, job[name])
            job[name] = value
        target = {'heat': job['hot'], 'cool': job['solid'], 'fetch': job['hot'],
                  'back': 0., 'take_out': heater.target_temp}.get(
                      stage, heater.target_temp)
        text = TITLES[stage] % job
        if stage == 'warm' and heater.target_temp > 0.:
            text = "Warm to %d °C" % (heater.target_temp,)
        res.update(active=True, head=job['head'], type=job['type'], stage=stage,
                   text=text, needs=job['needs'], temperature=round(temp),
                   target=round(target),
                   seconds_left=None if left is None else round(job['left']),
                   total_left=None if total is None else round(job['total']),
                   stopping=self._is_stopped(),
                   steps=[{'id': n, 'title': TITLES[n] % job,
                           'state': 'done' if i < at else 'now' if i == at else 'next'}
                          for i, n in enumerate(order)])
        res['try'] = job['try']
        return res

def load_config(config):
    return ColdPull(config)
