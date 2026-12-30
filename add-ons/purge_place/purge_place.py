# The purge and wipe beside the wipers: Sovol's own, or the optimised one. Sovol M1D.
# Version 7
#
# PURGE_PLACE_SET ROUTINE=ORIGINAL (the default) or ROUTINE=OPTIMISED. The choice is kept
# over a restart. During a print it waits until that print has ended.
#
# ORIGINAL: Sovol's macros do all of it. This file passes every command on unchanged. It only
# puts the wipe back to Sovol's 30 mm/s, because faster_swap.cfg has 60.
#
# OPTIMISED, in the clean of a toolhead (_TIMEOUT_CLEAN_NOZZLE_MOVE and _CLOG_RETRY_NOZZLE):
#  - The filament goes out in five short pushes over the box, with the fan on. After each
#    one the filament goes back a bit, waits, and the wiper cuts the strand off.
#  - Then a shake over the box, the strokes at an angle, and the way out to the side. The
#    filament stays back all this time, so that nothing new comes out. It goes in again in
#    the dock, right before the dock pulls it back anyway, or before the toolhead's next push.
#    All values are in ROUTINE below, and nowhere else.
#  - print_start 15 holds waiting toolheads at 140 C and heats the next one during the purge
#    before it (heat_next).
# OPTIMISED, everywhere else that filament goes out beside a wiper (a load, an unload, the
# short push at the first use of a toolhead that was purged at the start): as version 3. The
# macro pushes and wipes, the fan cools the plastic for some seconds before the wipe, and T6
# purges 10 mm beside its wiper, not 8.5.
#
# It changes none of Sovol's files. It is only loaded if the configuration has a
# [purge_place] section (see purge_place.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, os

# All values of the optimised routine. mm, mm/s, mm/s^2, s
ROUTINE = {
    'side': 10.,             # beside the wiper's middle. T6 to the left, the others to the right
    'y': 337.,
    'pushes': (6., 10., 10., 10., 10.),
    'push_speed': 5.,
    'back': 4.,              # after each push
    'back_speed': 40.,
    'wait': 1.5,
    'fan': .8,
    'front': 334.1,          # Y. It goes to the wiper from here at an angle,
    'wiper_y': 337.,         # and gets to the wiper here
    'step_speed': 10.,       # to there. At 30 a strand swung to the front and flew off
    'cut_speed': 30.,        # onto the wiper
    'return_speed': 10.,
    'later_in': 3.5,         # of the last 'back'. The rest stays, as Sovol's 0.5 mm
    'first_stroke': 10.25,   # to the back, then these to the front and back again
    'strokes': (20., 15., 15., 15., 15.),
    'slant': .25,            # mm sideways, away from the wiper, for each mm of a stroke
    'last_stroke': 10.25,    # to the front, and it ends there
    'last_slant': 0.,
    'stroke_speed': 30.,
    'out': 10.,              # from the wiper to the side, over the box
    'out_speed': 10.,
    'shake_first': True,     # before the last move to the wiper. False: after the way out
    'shake': -3.,            # mm to the side and back, minus is toward the wiper
    'shakes': 3,
    'shake_speed': 200.,
    'shake_accel': 10000.,
    'front_speed': 50.,
    'heat_next_after': 3,    # pushes. Then the next toolhead gets its full heat
}
# T0 has its own fan and a shorter wiper
ROUTINE_T0 = dict(ROUTINE, y=336., first_stroke=6., strokes=(13., 13., 8., 8.),
                  last_stroke=8., last_slant=.25, out=8.)

ROUTINES = 'original', 'optimised'
CLEANS = '_TIMEOUT_CLEAN_NOZZLE_MOVE', '_CLOG_RETRY_NOZZLE'
SHORTEST = 12.           # mm. A shorter push of a clean is only the push at a first use
T0_WIPER = 12.5          # mm, X of T0's wiper. The others are at their dock's X
SOVOL_WIPE = 1800.       # mm/min
FREE_Y = 300.            # up to here a head can go sideways past all docks
WATCH_Y = 325., 342.     # where Sovol's macros purge
LEAST_Y = 334.           # the edge of the box is at about 327 to 332
DOCK_Y = 350.
IN_SPEED = 25.           # mm/s, for filament that goes in again
HOT = 180.               # C
NEAR = 3.                # mm between a macro's place and the expected one
ENOUGH = 3.              # mm of filament that make a drop worth cooling
SIDE_SPEED = 50.         # mm/s
COOL_SHAKE = 2.          # mm to the front and back, so that the hard drop falls off
COOL_SHAKE_SPEED = 200.  # mm/s, in a print
# The feeder's wheel counts what goes back and out again too. Measured on the printer: 20 mm of
# that gave 2.6 pulses more (7.4 in one push, 10 in five pieces, 30 mm each)
PULSES_PER_MM = .13

class PurgePlace:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.cool = config.getfloat('cool', 3., minval=0., maxval=10.)
        self.fan = config.getfloat('fan', 1., minval=0., maxval=1.)
        # 0 leaves the wipes as they are
        self.wipe_speed = config.getfloat('wipe_speed', 60., minval=0., maxval=200.)
        self.wipe_accel = config.getfloat('wipe_accel', 2000., minval=500.)
        self.routine = self.routine_now = ROUTINES[0]
        self.chosen_in = None    # the print in which a waiting choice was made
        self.timer = None
        self.is_saved = True
        self.save_file = os.path.join(os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file'])), 'purge_place.saved')
        self.cleaning = False    # while a clean macro runs
        self.ghost = None        # where the macro thinks the head is, after the routine
        self.next_heat = None    # (toolhead, temperature)
        self.kept = {}           # {head: mm} that are still back after the routine
        self.looked = None       # the extruder that has nothing back
        self.to_and_fro = 0.     # mm back and out again since the flow check began
        self.wiping = False      # from the end of a purge until the head drives out
        self.home = None         # the macro's own place while a head is away from it
        self.pushed = 0.         # mm of filament since the last drop
        self.busy = False
        self.base = {}
        self.ready = False
        self.gcode.register_command('PURGE_PLACE_SET', self.cmd_PURGE_PLACE_SET,
                                    desc=self.cmd_PURGE_PLACE_SET_help)
        self.printer.register_event_handler('klippy:ready', self._handle_ready)
    def _handle_ready(self):
        try:
            find = self.printer.lookup_object
            self.toolhead = find('toolhead')
            self.move = find('gcode_move')
            self.changer = find('nozzle_changer')
            self.carriages = find('dual_carriage')
            self.job = find('print_stats')
            self.docks = {
                int(n): float(p['x']) for n, p in find(
                    'gcode_macro _change_nozzle_var').variables[
                        'nozzle_park_pos'].items() if int(n)}
            self.fans = [find('fan_generic fan%d' % n) for n in (0, 1)]
            self.move.last_position, self.move.move_with_transform
            self.toolhead.max_velocity, self.toolhead.max_accel
            self.toolhead.set_max_velocities
            self.job.print_start_time
            [f._last_cmd_speed for f in self.fans]
            if len(self.docks) != 6:
                raise Exception("six docks expected")
        except Exception:
            # Never keep the printer from starting
            logging.exception("purge_place: doesn't fit this Klipper, is off")
            return
        self._load()
        self._sovol_wipe()
        # Only here, at start-up. A command wrapped again and again stops Klipper
        for name, func in [('G0', self._watch), ('G1', self._watch)] + [
                (n, self._clean) for n in CLEANS] + [
                ('_FLOW_CHECK_BEFORE', lambda n: self._flow_before),
                ('_FLOW_CHECK_AFTER', lambda n: self._flow_after)]:
            base = self.gcode.register_command(name, None)
            if base is not None:
                self.base[name] = base
                self.gcode.register_command(name, func(name))
        self.timer = self.reactor.register_timer(self._look_for_end)
        self.ready = True
    def _sovol_wipe(self):
        # At 60 mm/s the wiper threw filament onto the plate
        macro = self.printer.lookup_object('gcode_macro _FASTER_SWAP', None)
        if macro is not None and 'wipe_speed' in macro.variables:
            macro.variables = dict(macro.variables, wipe_speed=SOVOL_WIPE)
        # head_change_speed noted the file's speeds before this, and puts them back at each
        # change of its level and after its tests
        speeds = getattr(self.printer.lookup_object('head_change_speed', None),
                         'fast_speeds', None)
        if isinstance(speeds, dict) and 'wipe_speed' in speeds:
            speeds['wipe_speed'] = SOVOL_WIPE
    # The choice
    def _load(self):
        try:
            with open(self.save_file) as f:
                routine = json.load(f).get('routine')
        except FileNotFoundError:
            return
        except Exception:
            logging.exception("purge_place: can't read the saved choice")
            return
        # Before version 7 the file had no routine in it
        if routine in ROUTINES:
            self.routine = self.routine_now = routine
    def _save(self):
        try:
            with open(self.save_file + '.new', 'w') as f:
                json.dump({'routine': self.routine}, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(self.save_file + '.new', self.save_file)
            self.is_saved = True
        except Exception:
            logging.exception("purge_place: can't save the choice")
            self.is_saved = False
    def _print(self):
        # The print that runs or is paused, or None
        state = self.job.get_status(self.reactor.monotonic())['state']
        return self.job.print_start_time if state in ('printing', 'paused') else None
    def use_choice(self):
        # print_start calls it too, when a print begins
        if self.routine_now != self.routine:
            job = self._print()
            if job is not None and job == self.chosen_in or self.cleaning:
                return False
            self.routine_now = self.routine
            logging.info("purge_place: routine %s", self.routine)
        return True
    def _look_for_end(self, eventtime):
        return self.reactor.NEVER if self.use_choice() else eventtime + 1.
    def is_optimised(self):
        return self.ready and self.routine_now == ROUTINES[1]
    def net_length(self):
        # mm that have gone out when the flow check looks at the feeder wheel
        return sum(p - ROUTINE['back'] for p in ROUTINE['pushes'])
    cmd_PURGE_PLACE_SET_help = ("Show or choose the purge and wipe: ROUTINE=ORIGINAL"
                                " (Sovol's) or ROUTINE=OPTIMISED")
    def cmd_PURGE_PLACE_SET(self, gcmd):
        routine = gcmd.get('ROUTINE', self.routine).lower()
        if routine not in ROUTINES:
            raise gcmd.error("ROUTINE is ORIGINAL or OPTIMISED")
        if not self.ready:
            raise gcmd.error("purge_place is off, see klippy.log")
        if routine != self.routine:
            self.routine, self.chosen_in = routine, self._print()
            self._save()
            if not self.use_choice():
                self.reactor.update_timer(self.timer, self.reactor.NOW)
        gcmd.respond_info("Purge and wipe: %s%s.%s" % (
            {'original': "Original (Sovol)", 'optimised': "Optimised"}[routine],
            "" if self.routine_now == routine else ", from the next print",
            "" if self.is_saved else " This could not be saved."))
    # The flow check may only count the filament that went out
    def _flow_before(self, gcmd):
        self.to_and_fro = 0.
        self.base['_FLOW_CHECK_BEFORE'](gcmd)
    def extra_pulses(self):
        # print_start asks for it too
        return int(self.to_and_fro * PULSES_PER_MM + .5)
    def _flow_after(self, gcmd):
        extra, self.to_and_fro = self.extra_pulses(), 0.
        if extra and gcmd.get_int('N', 0) > 0:
            # T0 has no feeder wheel
            try:
                find, now = self.printer.lookup_object, self.reactor.monotonic()
                before = int(find('gcode_macro _FLOW_CHECK').variables['before'])
                channel = find('auxiliary_feed').get_status(now)[
                    'nozzle_to_channel'][gcmd.get_int('N')]
                count = int(find('filament_motion_sensor fil_motion_t%d' % (channel,))
                            .get_status(now)['pulse_count'])
                if before >= 0:
                    self.gcode.run_script_from_command(
                        "SET_GCODE_VARIABLE MACRO=_FLOW_CHECK VARIABLE=before VALUE=%d"
                        % (max(before, min(before + extra, count)),))
            except Exception:
                # Then it counts a bit too much, as without this
                logging.exception("purge_place: can't correct the flow check")
        self.base['_FLOW_CHECK_AFTER'](gcmd)
    # Where is what
    def _head(self):
        # The head in use, or None
        if self.toolhead.get_extruder().get_name() == 'extruder':
            return 0
        now = self.reactor.monotonic()
        head = self.changer.get_status(now).get('current_nozzle_id')
        return head if head in self.docks else None
    def _place(self, head):
        side = ROUTINE['side']
        wiper = self.docks.get(head, T0_WIPER)
        return wiper - side if head == 6 else wiper + side
    def _modes(self):
        status = self.carriages.get_status(self.reactor.monotonic())
        return [str(v) for v in status.values()]
    def _is_heating(self):
        heater = self.toolhead.get_extruder().get_heater()
        return heater.get_status(self.reactor.monotonic())['target'] > 0.
    # Watching the macros
    def _clean(self, name):
        base = self.base[name]
        def clean(gcmd):
            if not self.is_optimised():
                return base(gcmd)
            self.cleaning = True
            try:
                base(gcmd)
                self._catch_up()
            finally:
                self.cleaning, self.ghost, self.next_heat = False, None, None
        return clean
    def _watch(self, name):
        move, base = self.move, self.base[name]
        def watch(gcmd):
            # In a print nearly every move ends at this comparison
            if move.last_position[1] < 315. and self.ghost is None or self.busy:
                if not self.busy:
                    if self.home or self.wiping:
                        self._forget()
                    if self.kept and self.toolhead.get_extruder() is not self.looked:
                        self._put_in(gcmd.get_command_parameters())
                return base(gcmd)
            if self.routine_now == ROUTINES[0] and not self.kept:
                return base(gcmd)
            params = gcmd.get_command_parameters()
            if self.ghost is not None:
                return self._follow(base, gcmd, params)
            # A toolhead change comes past here, and T1 to T6 are one extruder object
            self.looked = None
            if self.kept:
                self._put_in(params)
            if self.routine_now == ROUTINES[0]:
                return base(gcmd)
            if 'X' in params or 'Y' in params:
                if self.home or self.pushed:
                    self._before_travel('X' in params)
                if self.wiping:
                    if 'Y' not in params and 'Z' not in params:
                        return self._softly(base, gcmd)
                    self.wiping = False
            elif 'E' in params:
                if self.cleaning and self._is_purge(params):
                    return self._do_routine(params)
                self._before_feed(params)
            return base(gcmd)
        return watch
    def _put_in(self, params):
        # Before the toolhead's next push, or in the dock before the dock's own pull
        try:
            length = float(params['E']) * self.move.extrude_factor
        except (KeyError, ValueError):
            return
        move, head = self.move, self._head()
        if move.absolute_coord and move.absolute_extrude:
            length -= move.last_position[3] - move.base_position[3]
        if head not in self.kept:
            self.looked = self.toolhead.get_extruder()
            return
        heater = self.toolhead.get_extruder().get_heater()
        if (length > 0. or self.toolhead.get_position()[1] > DOCK_Y) and (
                heater.smoothed_temp >= HOT):
            back = self.kept.pop(head)
            # Not from the macro or the file, so their count of the filament stays
            move.base_position[3] += back
            move.last_position[3] += back
            move.move_with_transform(move.last_position, IN_SPEED)
    def _forget(self):
        self.home, self.pushed, self.wiping = None, 0., False
    # The optimised routine. It does the whole purge, wipe and way out in place of the
    # macro's push. The macro's own wipe after it only moves the ghost
    def _is_purge(self, params):
        try:
            length = float(params['E'])
        except ValueError:
            return False
        move = self.move
        if (length < SHORTEST or move.absolute_coord and move.absolute_extrude
            or 'COPY' in self._modes() or 'MIRROR' in self._modes()
            or not self._is_heating()):
            return False
        head = self._head()
        x, y = self.toolhead.get_position()[:2]
        return (head is not None and WATCH_Y[0] <= y <= WATCH_Y[1]
                and abs(x - self._place(head)) <= NEAR)
    def _do_routine(self, params):
        head, move = self._head(), self.move
        r = ROUTINE if head else ROUTINE_T0
        ghost = list(move.last_position)
        self.busy = True
        try:
            if 'F' in params:
                # As Klipper does it, for the next G1 without F
                move.speed = float(params['F']) * move.speed_factor
            self._routine(head, r)
        finally:
            self.busy = False
        self._forget()
        # The filament counts as the macro thinks after its own 0.5 mm back
        self.ghost = ghost[:3] + [move.last_position[3]]
    def _routine(self, head, r):
        wiper, y = self.docks.get(head, T0_WIPER), r['y']
        away = -1. if head == 6 else 1.
        place = wiper + away * r['side']
        fan, name = self.fans[1 if head else 0], 'fan1' if head else 'fan0'
        before = fan._last_cmd_speed
        self._go(place, y, SIDE_SPEED)
        self._set_fan(name, r['fan'])
        try:
            count = 0
            for push in r['pushes']:
                if not self._is_heating():
                    # Someone stopped it
                    break
                self._feed(push, r['push_speed'])
                self._feed(-r['back'], r['back_speed'])
                self.to_and_fro += 2. * r['back']
                count += 1
                if count == r['heat_next_after']:
                    self.heat_now()
                self.toolhead.dwell(r['wait'])
                self._go(place, r['front'], r['step_speed'])
                self._go(wiper, r['wiper_y'], r['cut_speed'])
                self._go(place, r['front'], r['return_speed'])
                self._go(place, y, r['cut_speed'])
            if count:
                self._keep_back(head, r['later_in'])
            if r['shake_first']:
                self._shake(away, r)
            self._go(place, r['front'], r['step_speed'])
            self._go(wiper, r['wiper_y'], r['cut_speed'])
        finally:
            self._set_fan(name, before)
        back, speed = r['wiper_y'] + r['first_stroke'], r['stroke_speed']
        self._go(wiper, back, speed)
        for stroke in r['strokes']:
            self._go(wiper + away * stroke * r['slant'], back - stroke, speed)
            self._go(wiper, back, speed)
        x = wiper + away * r['last_stroke'] * r['last_slant']
        y = back - r['last_stroke']
        self._go(x, y, speed)
        self._go(x + away * r['out'], y, r['out_speed'])
        if not r['shake_first']:
            self._shake(away, r)
        self._go(x + away * r['out'], FREE_Y, r['front_speed'])
    def _keep_back(self, head, length):
        length *= self.move.extrude_factor
        self.kept[head] = length
        self.looked = None
        self.move.base_position[3] -= length
    def _shake(self, away, r):
        x, y = self.toolhead.get_position()[:2]
        limit = self.toolhead.max_accel
        self.toolhead.set_max_velocities(None, r['shake_accel'], None, None)
        try:
            for i in range(r['shakes']):
                self._go(x + away * r['shake'], y, r['shake_speed'])
                self._go(x, y, r['shake_speed'])
        finally:
            self.toolhead.set_max_velocities(None, limit, None, None)
    def heat_now(self):
        # print_start sets next_heat: the toolhead that purges after this one
        if self.next_heat is not None:
            (head, temp), self.next_heat = self.next_heat, None
            self._run("M104 S%d T%d MAP=0" % (temp, head))
    def _run(self, script):
        self.gcode.run_script_from_command(script)
    def _set_fan(self, name, speed):
        self._run("_SET_FAN_SPEED_BASE FAN=%s SPEED=%.3f" % (name, speed))
    def _feed(self, length, speed):
        # M221 counts, as for the macro's own push
        move = self.move
        move.last_position[3] += length * move.extrude_factor
        move.move_with_transform(move.last_position, speed)
    def _go(self, x, y, speed):
        # Machine positions. Only the difference counts, so head offsets don't matter
        now, move = self.toolhead.get_position(), self.move
        move.last_position[0] += x - now[0]
        move.last_position[1] += y - now[1]
        move.move_with_transform(move.last_position, speed)
    # The rest of the macro after the routine
    def _follow(self, base, gcmd, params):
        # Reads the line as Klipper does, but moves only the ghost, until the macro drives
        # out to the front. There the head goes to where the macro wants it
        ghost, move = self.ghost, self.move
        try:
            if 'E' in params and float(params['E']) > 0.:
                # A second push, which no clean has today
                self._catch_up()
                return base(gcmd)
            for i, axis in enumerate('XYZ'):
                if axis in params:
                    ghost[i] = float(params[axis]) + (
                        move.base_position[i] if move.absolute_coord else ghost[i])
            if 'F' in params and float(params['F']) > 0.:
                move.speed = float(params['F']) * move.speed_factor
        except ValueError:
            raise gcmd.error("Unable to parse move '%s'" % (gcmd.get_commandline(),))
        machine_y = (ghost[1] - move.last_position[1]
                     + self.toolhead.get_position()[1])
        if machine_y <= FREE_Y + .01:
            self._catch_up()
    def _catch_up(self):
        # The head stands at Y 300, where it can go sideways past all docks
        ghost, self.ghost = self.ghost, None
        if ghost is None:
            return
        move = self.move
        for axes in ((0,), (1, 2)):
            for i in axes:
                move.last_position[i] = ghost[i]
            move.move_with_transform(move.last_position, SIDE_SPEED)
    # Every other push beside a wiper, as version 3
    def _softly(self, func, *args):
        # The limits count only for the moves that func gives. They are the normal ones
        # again right after it, also after an error or a stop
        limits = self.toolhead.max_velocity, self.toolhead.max_accel
        self.toolhead.set_max_velocities(min(self.wipe_speed, limits[0]),
                                         min(self.wipe_accel, limits[1]), None, None)
        try:
            return func(*args)
        finally:
            self.toolhead.set_max_velocities(limits[0], limits[1], None, None)
    def _is_soft(self):
        return self.wipe_speed > 0. and self.job.get_status(
            self.reactor.monotonic())['state'] != 'printing'
    def _before_feed(self, params):
        try:
            length = float(params['E'])
        except ValueError:
            return
        if self.move.absolute_coord and self.move.absolute_extrude:
            return
        if self.home is None:
            if length < ENOUGH or 'COPY' in self._modes() or 'MIRROR' in self._modes():
                return
            head = self._head()
            x, y = self.toolhead.get_position()[:2]
            if head is None or not WATCH_Y[0] <= y <= WATCH_Y[1] or (
                    abs(x - self._place(head)) > NEAR):
                return
            self.home = x, y
            if head == 6 and abs(self._place(head) - x) > .1:
                self._go(self._place(head), y, SIDE_SPEED)
        self.pushed += length
    def _before_travel(self, sideways):
        home, pushed = self.home, self.pushed
        self._forget()
        if home is None or not sideways:
            # Straight to the front is free from here
            return
        head = self._head()
        x, y = self.toolhead.get_position()[:2]
        self.busy = True
        try:
            if pushed >= ENOUGH and self.cool and head is not None:
                self._cool(head)
            if (x, y) != home:
                self._go(home[0], home[1], SIDE_SPEED)
            self.wiping = self._is_soft()
        finally:
            self.busy = False
    def _cool(self, head):
        if not self._is_heating():
            # After a stop there is nothing to wait for
            return
        # The speed that was asked last. The status is some seconds behind the commands,
        # shows 100% while a fan starts and has the fan's speed factor in it
        before = self.fans[1 if head else 0]._last_cmd_speed
        name = 'fan1' if head else 'fan0'
        self._set_fan(name, max(self.fan, before))
        try:
            self._run("G4 P%d" % (self.cool * 1000.,))
        finally:
            self._set_fan(name, before)
        # Two short shakes, still over the box
        x, y = self.toolhead.get_position()[:2]
        front = max(y - COOL_SHAKE, min(y, LEAST_Y))
        for to in (front, y, front, y):
            if self._is_soft():
                self._softly(self._go, x, to, COOL_SHAKE_SPEED)
            else:
                self._go(x, to, COOL_SHAKE_SPEED)
    def get_status(self, eventtime):
        return {'on': self.ready, 'routine': self.routine,
                'routine_now': self.routine_now,
                'waiting': self.routine != self.routine_now, 'saved': self.is_saved}

def load_config(config):
    return PurgePlace(config)
