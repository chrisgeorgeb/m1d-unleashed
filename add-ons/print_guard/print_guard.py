# Keeps pause, resume and cancel safe after an error. For the Sovol M1D.
# Version 5
#
# Handles these cases:
#  1. A pause mark that stayed on made every pause in the next print do nothing.
#     A new print clears it. A pause without a print does nothing. The marks of a
#     failed change to a backup spool are cleared too.
#  2. An error just after a pause switched the bed heater off, and Resume printed on
#     with a cold bed. The bed stays on now, and Resume checks it.
#  3. If Resume failed, or a head was heated by hand in a pause, the heads stayed hot
#     without a limit. They cool to 40 C, and Resume heats them again.
#  4. After a knock in a T0 print the printer could not home and printed 5 mm too
#     high. It can home now. If it still fails, the print is paused or stops.
#  5. Cancel after an error in a dock moved sideways at the docks. It moves out first.
#  6. After a failed print start, a bed scan by hand skipped the height of T0.
#  7. The part fans stayed on after a print error.
#  8. After a knock the head was slightly too low until the next height command, and it
#     went down at a front corner. It goes back above the print first, then down. A
#     print with T1 to T6 went on with the position and height of T0. A knock at the
#     start of a head change selected the head from before the change. A knock
#     while COPY_PRINT or MIRROR_PRINT ran ended that mode. The filament counter went
#     to 0, which is wrong with absolute extrusion (M82).
#  9. A spool that ran out during a head change, or while another head printed, was
#     forgotten: the print went on without filament. The print pauses now as soon as
#     that head prints.
# 10. Resume only looked at the two sensors of T0, which sit before the nozzle. With
#     filament there that was not loaded, the print went on without plastic. If the
#     print still needs T0, Resume waits now until T0 is loaded. If nobody knows
#     whether it is, there is only a line in the console.
#     PRINT_WITHOUT_FILAMENT_CHECK goes on anyway, for the rest of the print.
# 11. A pause and Resume can leave a string over the print. The filament is pulled back
#     before the drives from and to the print, and goes in again at the print. The
#     purge and the wipes stay as they are.
#
# It wraps commands while Klipper runs and changes none of Sovol's files. It is only
# loaded if the configuration has a [print_guard] section. If something of it doesn't
# fit this Klipper, that correction is left out and the printer works as before.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging, os

HOLD_TEMP = 40.     # as in Sovol's NOZZLE_HEATER_SAVE
KNOCK_STATE = '_print_guard_knock'
T0_SENSOR = 'filament_switch_sensor nozzle_filament_0'
HEADS = ['extruder'] + ['Nozzle_%d' % n for n in range(1, 7)]

DRIVE_SPEED = 30.   # mm/s for the filament, as in Sovol's slicer profiles
WARM = 170.         # below this Sovol's macros don't count a head as heated
LOOK_BACK = 8192    # bytes of the file before the pause
RUN_UP = 12.        # after so much filament in one go the nozzle is full
MOST_BACK = 8.      # further back than this is an unload, not a retraction

class ErrorScript:
    # Takes the place of virtual_sdcard's on_error_gcode
    def __init__(self, guard, base):
        self.guard, self.base = guard, base
    def __getattr__(self, name):
        return getattr(self.base, name)
    def render(self, context=None):
        self.guard.clear_height_mark()
        if self.guard.is_safely_paused():
            return "_PRINT_GUARD_COOL"
        return self.base.render(context) + "\n_ALL_FAN_OFF\nM400"

class WatchedGCode:
    # Notices if the homing after a knock fails. nozzle_changer only reports that
    def __init__(self, guard, base):
        self.guard, self.base = guard, base
    def __getattr__(self, name):
        return getattr(self.base, name)
    def run_script(self, script):
        if self.guard.in_knock and 'SAFE_XY_HOME' in script:
            # In one script, so no line of the print can come in between
            script += "\n_PRINT_GUARD_BACK\n"
        try:
            self.base.run_script(script)
        except Exception:
            if self.guard.in_knock and 'SAFE_XY_HOME' in script:
                self.guard.knock_failed = True
            raise

class FilamentWatch:
    # Follows how far one extruder's filament is back in the nozzle during a pause
    def __init__(self, extruder, back):
        self.extruder = extruder
        self.place, self.front, self.lowest = -back, 0., -back
        self.is_own = 'check_move' in vars(extruder)
        self.base = extruder.check_move
        extruder.check_move = self._check_move
    def _check_move(self, move, ea_index):
        self.base(move, ea_index)
        self.place += move.axes_d[ea_index]
        self.lowest = min(self.lowest, self.place)
        self.front = max(self.front, self.place)
        if self.place - self.lowest >= RUN_UP:
            self.front = self.lowest = self.place
    def back(self):
        return self.front - self.place
    def end(self):
        if self.is_own:
            self.extruder.check_move = self.base
        else:
            del self.extruder.check_move

def pulled_back(lines, is_absolute):
    # How far the file itself has the filament back after these lines
    place = front = last = 0.
    is_known = not is_absolute
    for line in lines:
        words = line.split(';', 1)[0].upper().split()
        if not words:
            continue
        name = words[0]
        if name in ('M82', 'M83'):
            is_absolute, is_known = name == 'M82', name == 'M83'
        elif name == '_T_INNER' or name[:1] == 'T' and name[1:].isdigit():
            place = front = 0.
        elif name in ('G0', 'G1', 'G2', 'G3', 'G92'):
            value = [w[1:] for w in words[1:] if w[0] == 'E']
            if not value:
                continue
            try:
                value = float(value[0])
            except ValueError:
                continue
            if name != 'G92':
                if not is_absolute:
                    place += value
                elif is_known:
                    place += value - last
                front = max(front, place)
            last, is_known = value, True
    return front - place

class PrintGuard:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.rest_time = config.getfloat('head_rest_time', 600., minval=0.)
        self.pause_pull = config.getfloat('pause_pull_back', 1.5, minval=0.,
                                          maxval=5.)
        self.in_pause = False
        self.watches = {}           # {extruder name: FilamentWatch} in a pause
        self.file_back = 0.
        self.base = {}
        self.active = []
        self.bed_target = 0.
        self.in_knock = self.knock_failed = False
        self.knock = None
        self.ran_out = set()        # heads (0) and feeder channels (1 to 6)
        self.fan_check = 0
        self.is_t0_free = False     # Resume doesn't look at T0 in this print
        self.rest_state = None
        self.rest_since = 0.
        self.gcode.register_command(
            '_PRINT_GUARD_COOL', self.cmd_COOL,
            desc="Cool the heads of a paused print, Resume heats them again")
        self.gcode.register_command(
            '_PRINT_GUARD_NOTE', self.cmd_NOTE,
            desc="Note where the print is, before the homing after a knock")
        self.gcode.register_command(
            '_PRINT_GUARD_BACK', self.cmd_BACK,
            desc="Go back to the print after a knock")
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
    def _handle_ready(self):
        # After all other start-up work
        self.reactor.register_callback(self._install)
    def _install(self, eventtime):
        try:
            find = self.printer.lookup_object
            self.pause = find('gcode_macro PAUSE')
            self.shared = find('gcode_macro _global_var')
            self.pause_resume = find('pause_resume')
            self.sdcard = find('virtual_sdcard')
            self.job = find('print_stats')
            self.toolhead = find('toolhead')
            self.gcode_move = find('gcode_move')
            self.heaters = find('heaters')
            self.pause.variables['is_paused']
            self.pause.variables['saved_heater_temps']
            self.shared.variables['has_z_offset_calibrated']
            self.pause_resume.is_paused
            self.heaters.lookup_heater('heater_bed')
            self.sdcard.on_error_gcode.render
            self.job.note_error, self.job.note_pause
        except Exception:
            # Never keep the printer from starting
            logging.exception("print_guard: doesn't fit this Klipper, is off")
            return
        for name, func in (
                ('SDCARD_PRINT_FILE', self.cmd_PRINT_FILE),
                ('PAUSE', self.cmd_PAUSE), ('RESUME', self.cmd_RESUME),
                ('PAUSE_BASE', self.cmd_PAUSE_BASE),
                ('RESUME_BASE', self.cmd_RESUME_BASE),
                ('CANCEL_PRINT', self.cmd_CANCEL),
                ('_PARK_CANCEL_TOOLHEADS', self.cmd_PARK),
                ('SAFE_XY_HOME', self.cmd_SAFE_HOME),
                ('PRINT_WITHOUT_FILAMENT_CHECK', self.cmd_NO_CHECK)):
            self._wrap(name, func)
        self.sdcard.on_error_gcode = ErrorScript(self,
                                                 self.sdcard.on_error_gcode)
        self.base_note_error = self.job.note_error
        self.job.note_error = self._note_error
        self.active.append('errors')
        self._install_knock()
        self._install_runout()
        self.reactor.register_timer(self._watch, eventtime + 1.)
    def _wrap(self, name, func):
        base = self.gcode.register_command(name, None)
        if base is None:
            logging.warning("print_guard: no %s", name)
            return
        self.base[name] = base
        self.gcode.register_command(name, func,
                                    desc=self.gcode.gcode_help.get(name))
        self.active.append(name)
    def _install_knock(self):
        changer = self.printer.lookup_object('nozzle_changer', None)
        if not all(hasattr(changer, n) for n in (
                '_collision_event_handler', '_build_collision_lift', 'gcode')):
            logging.warning("print_guard: no knock handling to correct")
            return
        self.base_knock = changer._collision_event_handler
        self.base_lift = changer._build_collision_lift
        changer._collision_event_handler = self._handle_knock
        changer._build_collision_lift = self._build_lift
        changer.gcode = WatchedGCode(self, changer.gcode)
        self.active.append('knock')
    # Fault 9
    def _install_runout(self):
        try:
            feeder = self.printer.lookup_object('auxiliary_feed', None)
            inlet = self.printer.lookup_object(T0_SENSOR, None)
            self.feeder = self.t0_inlet = None
            if feeder is not None:
                for channel in feeder.channels.values():
                    channel.switch_obj, channel.switch_debounce_confirmed
                    channel.switch_last_state
                feeder.runtime.channel_change_in_progress
                feeder.runtime.current_channel
                feeder._get_fed_channel(), feeder._is_flexible_feed_active()
                self.base_light = feeder.update_channel_led_state_machine
                feeder.update_channel_led_state_machine = self._look_at_channel
                self.feeder = feeder
            if inlet is not None:
                helper = inlet.runout_helper
                helper.filament_present, helper.sensor_enabled
                helper.min_event_systime
                self.base_t0_out = helper._runout_event_handler
                helper._runout_event_handler = self._t0_out
                self.t0_inlet = helper
            self.active.append('runout')
        except Exception:
            logging.exception("print_guard: can't watch for empty spools")
    def _look_at_channel(self, channel):
        # Sovol's feeder calls this twice a second for each channel, just before it
        # stores what it saw. It only pauses for the change from full to empty, and
        # drops it if the feeder is at another channel or on its way
        try:
            self._remember(channel)
        except Exception:
            logging.exception("print_guard: feeder check failed, is off")
            self.feeder.update_channel_led_state_machine = self.base_light
        self.base_light(channel)
    def _remember(self, channel):
        this = self.feeder.channels.get(channel)
        if this is None or not this.switch_obj:
            return
        full = this.switch_debounce_confirmed
        if full is None:
            full = this.switch_obj.runout_helper.filament_present
        if full:
            self.ran_out.discard(channel)
            return
        if self._state() != 'printing':
            return
        if this.switch_last_state:
            self.ran_out.add(channel)
        run = self.feeder.runtime
        if (channel in self.ran_out and channel == run.current_channel
            and not (run.channel_change_in_progress or run.prefeeding
                     or run.is_homing)
            and self.feeder._is_flexible_feed_active()
            and channel == self.feeder._get_fed_channel()):
            # As if it was seen just now: Sovol's feeder pauses the print
            self.ran_out.discard(channel)
            this.switch_last_state, this.pause_triggered = True, False
    def _t0_in_use(self):
        return (self.toolhead.get_extruder().get_name() == 'extruder'
                or bool(self._mode()))
    def _t0_out(self, eventtime):
        # Sovol's macro for this says "Ignored" when another head is in use
        if not self._t0_in_use():
            self.ran_out.add(0)
        self.base_t0_out(eventtime)
    def _check_t0(self):
        helper = self.t0_inlet
        if helper is None or 0 not in self.ran_out:
            return
        if helper.filament_present:
            self.ran_out.discard(0)
        elif self._t0_in_use() and helper.sensor_enabled:
            self.ran_out.discard(0)
            helper.min_event_systime = self.reactor.NEVER
            self.reactor.register_callback(self.base_t0_out)
    # State of the printer
    def _set(self, macro, **values):
        macro.variables = dict(macro.variables, **values)
    def _run(self, script):
        self.gcode.run_script_from_command(script)
    def _targets(self):
        targets = {}
        for name in HEADS:
            heater = self.heaters.heaters.get(name)
            if heater is not None:
                targets[name] = heater.target_temp
        return targets
    def _bed(self):
        return self.heaters.lookup_heater('heater_bed').target_temp
    def _state(self):
        return self.job.get_status(self.reactor.monotonic())['state']
    def is_safely_paused(self):
        return bool(self.pause.variables['is_paused']
                    and self.pause_resume.is_paused)
    def clear_height_mark(self):
        self._set(self.shared, has_z_offset_calibrated=False)
    # Fault 1
    def _clear_marks(self):
        self.ran_out.clear()
        self._set(self.pause, is_paused=False, aux_feed_runout=False,
                  runout_nozzle=-1, aux_feed_clog_check_status=False)
        # Left on by a change to a backup spool that failed
        self._set(self.shared, continuation_shooting=False,
                  printing_materials_shortage=False)
    def cmd_PRINT_FILE(self, gcmd):
        if not self.sdcard.is_active():
            self._end_watches()
            self._clear_marks()
            self._set(self.pause, saved_heater_temps={})
            self.clear_height_mark()
            self.bed_target = 0.
            self.is_t0_free = False
            self._run("CLEAR_PAUSE")
        self.base['SDCARD_PRINT_FILE'](gcmd)
    def cmd_PAUSE(self, gcmd):
        if self._state() not in ('printing', 'paused'):
            self._clear_marks()
            gcmd.respond_info("Nothing is printing, so there is nothing to"
                              " pause")
            return
        before, self.in_pause = self.in_pause, True
        try:
            self.base['PAUSE'](gcmd)
        except Exception:
            if self.is_safely_paused():
                self._cool()
            raise
        finally:
            self.in_pause = before
        if self.is_safely_paused():
            self.fan_check = 2
    def cmd_CANCEL(self, gcmd):
        self.clear_height_mark()
        self.bed_target = 0.
        self._end_watches()
        self.base['CANCEL_PRINT'](gcmd)
    # Faults 2 and 3
    def cmd_RESUME(self, gcmd):
        if self._waits_for_t0(gcmd):
            return
        self.fan_check = 0
        if self.is_safely_paused() and self._bed() <= 0. < self.bed_target:
            gcmd.respond_info("The bed heater was off. Heating the bed to %.0f C"
                              " before the print goes on" % (self.bed_target,))
            self._run("SET_HEATER_TEMPERATURE HEATER=heater_bed TARGET=%.1f\n"
                      "TEMPERATURE_WAIT SENSOR=heater_bed MINIMUM=%.1f"
                      % (self.bed_target, self.bed_target - 2.))
        park = self.shared.variables.get('pause_park_extruder')
        is_pulling = bool(self.watches) and isinstance(park, dict)
        if is_pulling:
            # Sovol's push at the parking place. cmd_RESUME_BASE does it at the print
            self._set(self.shared, pause_park_extruder=dict(park, e=0))
        try:
            self.base['RESUME'](gcmd)
        except Exception:
            if self.pause_resume.is_paused:
                # Still paused, also if only the last move back failed
                self._set(self.pause, is_paused=True)
                self._cool()
                self.fan_check = 2
            raise
        finally:
            if is_pulling:
                self._set(self.shared, pause_park_extruder=park)
    # Fault 11
    def _end_watches(self):
        for watch in self.watches.values():
            watch.end()
        self.watches = {}
    def _drive(self, length):
        # Not from the file, so its own count of the filament stays
        if abs(length) < .001:
            return
        move = self.gcode_move
        move.base_position[3] += length
        move.last_position[3] += length
        move.move_with_transform(move.last_position, DRIVE_SPEED)
    def _can_drive(self):
        extruder = self.toolhead.get_extruder()
        if extruder.get_name() == 'flexible_extruder':
            changer = self.printer.lookup_object('nozzle_changer', None)
            if (getattr(changer, 'current_nozzle_id', 0) or 0) <= 0:
                return False
        return extruder.get_heater().smoothed_temp >= WARM
    def _back_in_file(self):
        path = self.sdcard.file_path()
        if path is None:
            return 0.
        end = self.sdcard.get_status(self.reactor.monotonic())['file_position']
        with open(path, 'rb') as f:
            f.seek(max(0, end - LOOK_BACK))
            text = f.read(end - f.tell()).decode('utf-8', 'replace')
        lines = text.split('\n')
        if end > LOOK_BACK:
            del lines[0]
        back = pulled_back(lines, self.gcode_move.absolute_extrude)
        back *= self.gcode_move.extrude_factor
        return back if back <= MOST_BACK else 0.
    def cmd_PAUSE_BASE(self, gcmd):
        was_paused = self.pause_resume.is_paused
        self.base['PAUSE_BASE'](gcmd)
        # timelapse.cfg uses this command too, and pulls back by itself
        if not self.in_pause or was_paused or not self.pause_pull:
            return
        try:
            self._end_watches()
            self.file_back = self._back_in_file()
            active = self.toolhead.get_extruder().get_name()
            for name in ('extruder', 'flexible_extruder'):
                extruder = self.printer.lookup_object(name, None)
                if extruder is not None:
                    self.watches[name] = FilamentWatch(
                        extruder, self.file_back if name == active else 0.)
            if self._can_drive():
                self._drive(min(0., self.file_back - self.pause_pull))
        except Exception:
            logging.exception("print_guard: can't pull the filament back")
    def _still_kept(self):
        # purge_place puts this in by itself, at the next push of the print
        place = self.printer.lookup_object('purge_place', None)
        kept = getattr(place, 'kept', None)
        return kept.get(place._head(), 0.) if kept else 0.
    def cmd_RESUME_BASE(self, gcmd):
        watch = self.watches.get(self.toolhead.get_extruder().get_name())
        if watch is None or not self.pause_resume.is_paused:
            self.base['RESUME_BASE'](gcmd)
            return
        is_ready = False
        try:
            if watch.back() > MOST_BACK:
                logging.info("print_guard: filament %.1f mm back, left alone",
                             watch.back())
            elif self._can_drive():
                self._drive(min(0., watch.back() - max(self.pause_pull,
                                                       self.file_back)))
                is_ready = True
        except Exception:
            logging.exception("print_guard: can't pull the filament back")
        # If this fails the print is still paused, and the next Resume purges again
        self.base['RESUME_BASE'](gcmd)
        self._end_watches()
        if is_ready:
            # As far in as it was when the print was paused
            self._drive(watch.back() - self.file_back - self._still_kept())
    def _cool(self):
        try:
            hot = {n: t for n, t in self._targets().items() if t > HOLD_TEMP}
            if not hot:
                return
            # What the print needs counts, not what was heated by hand since
            saved = dict(self.pause.variables['saved_heater_temps'] or hot)
            self._run("NOZZLE_HEATER_SAVE")
            self._set(self.pause, saved_heater_temps=saved)
        except Exception:
            logging.exception("print_guard: can't cool the heads")
    def cmd_COOL(self, gcmd):
        if self.is_safely_paused():
            self._cool()
            self.fan_check = 2
    def _note_error(self, message):
        # The print was paused before the error, so it can go on: it stays a pause
        if self.is_safely_paused() and self.sdcard.file_path() is not None:
            self.job.note_pause()
        else:
            self.base_note_error(message)
    def _watch(self, eventtime):
        try:
            self._check(eventtime)
        except Exception:
            logging.exception("print_guard: check failed, is off")
            return self.reactor.NEVER
        return eventtime + 1.
    def _check(self, eventtime):
        paused = self.is_safely_paused()
        if not paused:
            self.fan_check = 0
            self.rest_state = None
            if self._state() == 'printing':
                # START_PRINT raises the target for a short time to heat faster
                power = self.printer.lookup_object(
                    'gcode_macro _BED_FULL_POWER', None)
                real = power and power.variables.get('real_target', 0)
                self.bed_target = float(real or 0) or self._bed()
                self._check_t0()
            return
        busy = self.gcode.get_mutex().test()
        targets = self._targets()
        state = (self.toolhead.print_time, sorted(targets.items()))
        if busy or state != self.rest_state:
            self.rest_state = state
            self.rest_since = eventtime
        if busy:
            return
        # Fault 7: a head change that ends after the pause starts the fan again
        if self.fan_check:
            self.fan_check -= 1
            if not self.fan_check:
                self.gcode.run_script("SET_FAN_SPEED FAN=fan0 SPEED=0 MAP=0\n"
                                      "SET_FAN_SPEED FAN=fan1 SPEED=0 MAP=0\nM400")
        if (self.rest_time and eventtime - self.rest_since >= self.rest_time
            and max(targets.values()) > HOLD_TEMP):
            self.gcode.respond_info("The print is paused and nothing happened for"
                                    " %d minutes. The heads cool to %d C. Resume"
                                    " heats them again"
                                    % (self.rest_time / 60., HOLD_TEMP))
            self.gcode.run_script("_PRINT_GUARD_COOL")
    # Faults 4 and 8
    def cmd_SAFE_HOME(self, gcmd):
        # Sovol homes with the motor of T1 to T6. It has no heater before the
        # first head change, and then it can't be selected
        flexible = self.printer.lookup_object('flexible_extruder', None)
        if flexible is not None and getattr(flexible, 'heater', True) is None:
            changer = self.printer.lookup_object('nozzle_changer', None)
            head = getattr(changer, 'current_nozzle_id', 0) or 0
            self._run("BIND_EXTRUDER_HEATER EXTRUDER=flexible_extruder"
                      " HEATER=Nozzle_%d" % (head if 1 <= head <= 6 else 1,))
        if self.in_knock and self._mode():
            # The running line switched copy or mirror on after Sovol looked
            self._run("PRIMARY_PRINT\nM400")
        self.base['SAFE_XY_HOME'](gcmd)
    def _mode(self):
        # 1 = copy, 2 = mirror, as in Sovol's print_mode
        status = self.printer.lookup_object('dual_carriage').get_status(0.)
        modes = [status.get(n) for n in ('mode', 'carriage_0', 'carriage_1')]
        return 1 if 'COPY' in modes else 2 if 'MIRROR' in modes else 0
    def _build_lift(self):
        script, height = self.base_lift()
        # Without a height, nozzle_changer stays up. _PRINT_GUARD_BACK goes down
        return "_PRINT_GUARD_NOTE\n" + script, None
    def cmd_NOTE(self, gcmd):
        # Where the print was when the knock stopped it
        self._run("SAVE_GCODE_STATE NAME=" + KNOCK_STATE)
        changer = self.printer.lookup_object('nozzle_changer')
        extruder = self.toolhead.get_extruder().get_name()
        head = getattr(changer, 'current_nozzle_id', 0) or 0
        tools = self.printer.lookup_object('toolchanger', None)
        self.knock = {
            'mode': self._mode(),
            'tool': getattr(tools, 'active_tool', None),
            'state': dict(self.gcode_move.saved_states[KNOCK_STATE]),
            'homed': 'z' in self.toolhead.get_status(
                self.reactor.monotonic())['homed_axes'],
            'extruder': extruder,
            'head': head if extruder == 'flexible_extruder' else 0}
        # Sovol's homing primes 3.5 mm, and that only works with relative extrusion
        self._run("M83")
    def cmd_BACK(self, gcmd):
        # Sovol goes down at a front corner, before the copy or mirror mode is on,
        # and the next line of the print then starts there. Go back above the print
        # first, with the height correction from before
        if self.knock is None:
            return
        state, tool = self.knock['state'], self.knock['tool']
        # The homing selects T0. Without this, a print with T1 to T6 goes on with
        # the position of T0
        tools = self.printer.lookup_object('toolchanger', None)
        if tool is not None and tools.active_tool is not tool:
            tools._configure_toolhead_for_tool(tool)
            tools.set_tool_offset_transform(tool)
        # Sovol selects the mode and the head from before the running line. If that
        # line was a head change or COPY_PRINT, they are the wrong ones
        mode, extruder = self.knock['mode'], self.knock['extruder']
        if mode != self._mode():
            self._run(('PRIMARY_PRINT', 'COPY_PRINT', 'MIRROR_PRINT')[mode]
                      + "\nM400")
        active = self.printer.lookup_object('dual_carriage').get_status(0.).get(
            'carriage_%d' % (extruder == 'flexible_extruder',))
        if not mode and (self.toolhead.get_extruder().get_name() != extruder
                         or active != 'PRIMARY'):
            self._select(extruder)
        x, y, z = [state['last_position'][i] - state['base_position'][i]
                   for i in range(3)]
        self._run(self._offset(state) + "G90\nG1 X%.3f Y%.3f F9000\n"
                  "G1 Z%.3f F600\nM400\n%s%s\nG1 F%d"
                  % (x, y, z, '' if state['absolute_coord'] else 'G91\n',
                     self._extrusion(state),
                     max(1, int(state['speed'] / state['speed_factor'] + .5))))
    def _select(self, extruder):
        flexible = extruder == 'flexible_extruder'
        self._run("%sACTIVATE_EXTRUDER EXTRUDER=%s\nSET_DUAL_CARRIAGE CARRIAGE=%d"
                  % ("SET_STEPPER_ENABLE STEPPER=dual_carriage ENABLE=1\n"
                     if flexible else "", extruder, flexible))
    def _extrusion(self, state):
        return ("%sG92 E%.5f"
                % ('M82\n' if state['absolute_extrude'] else '',
                   (state['last_position'][3] - state['base_position'][3])
                   / state['extrude_factor']))
    def _offset(self, state):
        return ("SET_GCODE_OFFSET X=%.6f Y=%.6f Z=%.6f\n"
                % tuple(state['homing_position'][:3]))
    def _handle_knock(self, eventtime):
        mode = self.shared.variables.get('print_mode', 0)
        self.in_knock, self.knock_failed = True, False
        self.knock = None
        try:
            result = self.base_knock(eventtime)
        finally:
            self.in_knock = False
        if self.knock_failed and self._state() == 'printing':
            try:
                self._pause_after_knock(mode)
            except Exception:
                logging.exception("print_guard: can't pause after a knock")
                if self._state() == 'printing':
                    self.gcode.respond_info("The print can't pause after the"
                                            " knock, so it stops")
                    self.gcode.run_script("CANCEL_PRINT")
        return result
    def _pause_after_knock(self, mode):
        homed = self.toolhead.get_status(self.reactor.monotonic())['homed_axes']
        if 'z' not in homed and self.knock and not self.knock['homed']:
            self.gcode.respond_info("The printer was not homed yet. The print start"
                                    " homes it")
            self.gcode.run_script(self._extrusion(self.knock['state']))
            return
        if 'z' not in homed:
            # Klipper let go of all axes. Nothing can go on without the height, and
            # the next move of the file ends the print with an error
            self.gcode.respond_info("The printer could not home after the knock and"
                                    " lost its position. The print stops")
            return
        self.gcode.respond_info("The printer could not home after the knock. The"
                                " print is paused")
        # Resume has to go on in the same mode, with the same head and height
        knock = self.knock
        if knock is not None:
            mode = knock['mode']
        self._set(self.shared, print_mode=mode)
        if knock is not None and not mode and knock['head'] > 0:
            try:
                self.gcode.run_script(
                    "SET_STEPPER_ENABLE STEPPER=dual_carriage ENABLE=1\n"
                    "ACTIVATE_EXTRUDER EXTRUDER=flexible_extruder\n"
                    "SET_DUAL_CARRIAGE CARRIAGE=1")
            except Exception:
                logging.exception("print_guard: can't select the head again")
        self.gcode.run_script("PAUSE")
        if knock is not None and self.is_safely_paused():
            self.gcode_move.saved_states['PAUSE_STATE'] = dict(knock['state'])
            self._set(self.pause, active_extruder=knock['extruder'],
                      saved_flexible_nozzle=0 if mode else knock['head'])
    # Fault 10
    def _needs_t0(self):
        # Does the rest of the print use T0?
        pause = self.pause.variables
        if int(pause.get('print_mode') or 0) in (1, 2):
            return True
        tool = self.printer.lookup_object('gcode_macro _T_INNER', None)
        head = int(pause.get('saved_flexible_nozzle') or 0)
        is_moved = (pause.get('aux_feed_runout') and head > 0 and tool is not None
                    and int(tool.variables.get('runout_redirect') or 0) == 1)
        if not is_moved and (head == 0 or pause.get('active_extruder') == 'extruder'):
            return True
        # Another head goes on now. T0 can come later in the file
        ahead = self.printer.lookup_object('print_ahead', None)
        changes = (getattr(ahead, 'file', None) or {}).get('changes', [])
        place = self.sdcard.get_status(self.reactor.monotonic())['file_position']
        return any(ahead._physical(number, direct) == 0
                   for where, number, direct in changes if where >= place)
    def _waits_for_t0(self, gcmd):
        try:
            check = self.printer.lookup_object('gcode_macro _FILAMENT_CHECK', None)
            steps = self.printer.lookup_object('filament_steps', None)
            if (steps is None or check is None or self.is_t0_free
                or not self.is_safely_paused() or self._state() != 'paused'
                or int(check.variables.get('waiting') or 0)
                or not int(check.variables.get('enabled', 1))
                or gcmd.get_int('CLOG_OK', 0) or gcmd.get_int('RUNOUT_OK', 0)):
                return False
            loaded = steps.get_status(self.reactor.monotonic()).get('at_nozzle')
            if loaded is None or loaded[0] or not self._needs_t0():
                return False
        except Exception:
            # Then Resume does what it did before
            logging.exception("print_guard: is T0 loaded?")
            return False
        if loaded[0] is None:
            gcmd.respond_info("It is not known if T0 is loaded. The print goes on")
            return False
        self.gcode.respond_raw("## The print still waits: T0 is not loaded."
                               " Load T0. If the screen asks for it, open the levers"
                               " and push the filament in. Then press Resume.")
        return True
    def cmd_NO_CHECK(self, gcmd):
        self.is_t0_free = True
        check = self.printer.lookup_object('gcode_macro _FILAMENT_CHECK', None)
        is_waiting = check is not None and int(check.variables.get('waiting') or 0)
        if self.is_safely_paused() and not is_waiting:
            self._run("RESUME")
        else:
            self.base['PRINT_WITHOUT_FILAMENT_CHECK'](gcmd)
    # Fault 5
    def cmd_PARK(self, gcmd):
        position = self.toolhead.get_position()
        homed = self.toolhead.get_status(self.reactor.monotonic())['homed_axes']
        if 'y' in homed and position[1] > 300.5:
            self._run("G90\nMOVE_TO_MACHINE_POSITION Y=300 F=6000\nM400")
        self.base['_PARK_CANCEL_TOOLHEADS'](gcmd)
    def get_status(self, eventtime):
        return {'active': list(self.active)}

def load_config(config):
    return PrintGuard(config)
