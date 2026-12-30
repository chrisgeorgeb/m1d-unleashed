# Quicker homing, and a choice of how long the motors stay on, for the Sovol M1D.
# Version 3: status field "homing" tells which axis is homing now
#
# While the motors stay on, the steps sent since the last homing tell where the
# printer is. Sovol's homing forgets that, and lowers from any height at 5 mm/s.
# This covers most of the known distance at travel speed first, then lets Sovol's
# own homing do the rest: the same switches, sensor, speeds and result as before.
# If the position isn't known (after a restart or motors off), it does nothing.
#
# MOTOR_TIME TIME=NEVER, 30, 60, 120 or ALWAYS chooses how long the movement motors
# stay on after the last movement. A paused print always keeps them on.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# the configuration has a [quick_home] section (see quick_home.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging, os

AXES = {'Y': (1, 'stepper_y'), 'Z': (2, 'stepper_z')}
SELECTOR = 'manual_stepper tool_changer_stepper'
T0_LIFT = 'manual_stepper extruder_z_stepper'
MAX_Y = 306.             # further back a head may be in its dock: go slowly

# Minutes after the last movement. "never" is one minute, or nothing would work
# after homing. A cancelled print then switches them off at once, as Sovol does.
TIMES = {'never': 1., '30': 30., '60': 60., '120': 120., 'always': None}
TIME_LIST = ['never', '30', '60', '120', 'always']
ABOUT = {'never': "off 1 minute after the last movement",
         '30': "on for 30 minutes after the last movement",
         '60': "on for 1 hour after the last movement",
         '120': "on for 2 hours after the last movement",
         'always': "always on, until a restart or until you switch them off"}
CHECK_TIME = 5.
OLD_TIMER = 'delayed_gcode _IDLE_MOTORS_OFF'

class QuickHome:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.enabled = config.getint('enabled', 1, minval=0, maxval=1)
        self.z_clearance = config.getfloat('z_clearance', 10., minval=8.)
        self.y_clearance = config.getfloat('y_clearance', 20., minval=10.)
        self.y_speed = config.getfloat('y_speed', 150., above=0., maxval=300.)
        self.default_time = config.getchoice(
            'motor_time', {t: t for t in TIME_LIST}, '30')
        main_file = self.printer.get_start_args()['config_file']
        self.save_file = os.path.join(os.path.dirname(main_file),
                                      'motor_time.saved')
        self.motor_time = self.default_time
        self.is_saved = True
        self.quiet_since = None
        self.timer = None
        self.home_after_cancel = config.getint('home_after_cancel', 1,
                                               minval=0, maxval=1)
        self.known = {}      # axis: (position, [(stepper, steps)])
        self.base = {}
        self.in_cancel = False
        self.homing_step = None     # y, x, z, or next (between two axes)
        self.steppers = {}
        self.gcode = self.printer.lookup_object('gcode')
        self.gcode.register_command('MOTOR_TIME', self.cmd_MOTOR_TIME,
                                    desc=self.cmd_MOTOR_TIME_help)
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
    def _handle_ready(self):
        if self.enabled:
            # After all other start-up work, so that these are the outer commands
            self.printer.get_reactor().register_callback(self._install)
    def _install(self, eventtime):
        try:
            self.toolhead = self.printer.lookup_object('toolhead')
            self.enable = self.printer.lookup_object('stepper_enable')
            self.override = self.printer.lookup_object('homing_override')
            self.override.in_script
            self.idle = self.printer.lookup_object('idle_timeout')
            self.old_timer = self.printer.lookup_object(OLD_TIMER, None)
            for axis, (index, prefix) in AXES.items():
                found = [s for s in
                         self.toolhead.get_kinematics().get_steppers()
                         if s.get_name().startswith(prefix)]
                if not found:
                    raise ValueError("no motors for " + axis)
                self.steppers[axis] = found
                for s in found:
                    line = self.enable.lookup_enable(s.get_name())
                    line.register_state_callback(
                        lambda t, on, axis=axis: self._motor(axis, on))
        except Exception:
            # Never keep the printer from starting
            logging.exception("quick_home: doesn't fit this Klipper, is off")
            return
        self._wrap('M9928', self.cmd_home)
        for name in ('M84', 'M18'):
            self._wrap(name, lambda g, n=name: self.cmd_motors_off(g, n))
        self._wrap('CANCEL_PRINT', self.cmd_cancel)
        self.motor_time = self._read_saved()
        self.printer.register_event_handler("idle_timeout:printing",
                                            self._handle_busy)
        self.printer.register_event_handler("idle_timeout:ready",
                                            self._handle_quiet)
        self.printer.register_event_handler("idle_timeout:idle",
                                            self._handle_idle)
        reactor = self.printer.get_reactor()
        self.timer = reactor.register_timer(self._check_time,
                                            reactor.monotonic() + CHECK_TIME)
    def _wrap(self, name, func):
        base = self.gcode.register_command(name, None)
        if base is None:
            logging.warning("quick_home: no %s", name)
            return
        self.base[name] = base
        self.gcode.register_command(name, func,
                                    desc=self.gcode.gcode_help.get(name))
    # Where the printer is
    def _motor(self, axis, on):
        if not on:
            self.known.pop(axis, None)
    def _remember(self, axis):
        self.toolhead.flush_step_generation()
        self.known[axis] = (self.toolhead.get_position()[AXES[axis][0]],
                            [(s, s.get_mcu_position())
                             for s in self.steppers[axis]])
    def _position(self, axis):
        # From the steps really sent, whatever the position was set to since
        if axis not in self.known:
            return None
        self.toolhead.flush_step_generation()
        if axis not in self.known:
            return None
        for s in self.steppers[axis]:
            if not self.enable.lookup_enable(s.get_name()).is_motor_enabled():
                return None
        home, start = self.known[axis]
        # Levelling moves the Z motors apart: the lowest one counts
        return home + min((s.get_mcu_position() - steps) * s.get_step_dist()
                          for s, steps in start)
    # Homing
    def _approach(self, axis):
        index = AXES[axis][0]
        clearance = self.z_clearance if axis == 'Z' else self.y_clearance
        real = self._position(axis)
        if real is None or real < clearance + 5.:
            return
        kin = self.toolhead.get_kinematics()
        now = self.printer.get_reactor().monotonic()
        if axis.lower() not in kin.get_status(now)['homed_axes']:
            return
        if axis == 'Y' and real > MAX_Y:
            return
        speed = self.y_speed
        if axis == 'Z':
            speed = kin.max_z_velocity
        logging.info("quick_home: %s is at %.1f, going to %.1f first",
                     axis, real, clearance)
        pos = self.toolhead.get_position()
        pos[index] = real
        self.toolhead.set_position(pos)
        target = [None, None, None]
        target[index] = clearance
        self.toolhead.manual_move(target, speed)
    def cmd_home(self, gcmd):
        params = gcmd.get_command_parameters()
        axes = [a for a in 'XYZ' if a in params]
        # Only the single-axis steps inside Sovol's own homing
        axis = axes[0] if len(axes) == 1 and axes[0] in AXES else None
        if axis is None or not self.override.in_script:
            self._home_axis(gcmd, axes)
            return
        self.homing_step = axis.lower()
        self._approach(axis)
        self.known.pop(axis, None)
        self._home_axis(gcmd, axes)
        self._remember(axis)
    def _home_axis(self, gcmd, axes):
        # Only for the screen. Outside Sovol's own homing it stays None
        self.homing_step = (''.join(axes).lower() or 'xyz')
        try:
            self.base['M9928'](gcmd)
        finally:
            self.homing_step = 'next'
    def _homing_now(self):
        if not getattr(getattr(self, 'override', None), 'in_script', False):
            self.homing_step = None
            return None
        return self.homing_step or 'start'
    # Cancelling
    def cmd_cancel(self, gcmd):
        outer, self.in_cancel = self.in_cancel, True
        try:
            self.base['CANCEL_PRINT'](gcmd)
        finally:
            self.in_cancel = outer
    def cmd_motors_off(self, gcmd, name):
        if (not self.in_cancel or self.motor_time == 'never'
            or 'Y' not in self.known or 'Z' not in self.known):
            self.base[name](gcmd)
            return
        # The movement motors stay on for the chosen time. The feeding motors
        # and the filament selector go off, as before.
        keep = [s.get_name() for s in
                self.toolhead.get_kinematics().get_steppers()]
        keep += [n for n in self.enable.get_steppers()
                 if n.startswith(('stepper_', 'dual_carriage')) or n == T0_LIFT]
        self.toolhead.wait_moves()
        self.enable.set_motors_enable(
            [n for n in self.enable.get_steppers() if n not in keep], False)
        selector = self.printer.lookup_object(SELECTOR, None)
        if selector is not None:
            selector.home_state = False
        if self.home_after_cancel:
            # A print is often cancelled because something slipped, so home once
            self.toolhead.get_kinematics().clear_homing_state("xyz")
    # How long the motors stay on
    def _handle_busy(self, print_time):
        self.quiet_since = None
    def _handle_quiet(self, print_time):
        self.quiet_since = self.printer.get_reactor().monotonic()
    def _handle_idle(self, print_time):
        # Sovol's idle macro has just switched the heaters off. It also starts its
        # own timer for the motors, which this replaces.
        timer = getattr(self.old_timer, 'timer_handler', None)
        if timer is not None:
            reactor = self.printer.get_reactor()
            reactor.update_timer(timer, reactor.NEVER)
    def _time_left(self, eventtime):
        # Seconds until the motors go off, or None if they aren't going to
        minutes = TIMES[self.motor_time]
        if self.timer is None or minutes is None or self.quiet_since is None:
            return None
        stats = self.printer.lookup_object('print_stats', None)
        if (stats is not None and
            stats.get_status(eventtime)['state'] in ('printing', 'paused')):
            return None
        probe = self.printer.lookup_object('manual_probe', None)
        if probe is not None and probe.get_status(eventtime).get('is_active'):
            return None
        if not any(self.enable.lookup_enable(s.get_name()).is_motor_enabled()
                   for s in self.toolhead.get_kinematics().get_steppers()):
            return None
        return max(0., self.quiet_since + minutes * 60. - eventtime)
    def _check_time(self, eventtime):
        try:
            if self.printer.is_shutdown():
                return self.printer.get_reactor().NEVER
            left = self._time_left(eventtime)
            if left is None or left > 0. or self.gcode.get_mutex().test():
                return eventtime + CHECK_TIME
            # Switching the motors off restarts Klipper's 30 minute wait. So let
            # that switch the heaters off first, or they would stay on longer.
            if (TIMES[self.motor_time] * 60. >= self.idle.idle_timeout
                and self.idle.get_status(eventtime)['state'] != 'Idle'):
                return eventtime + CHECK_TIME
            logging.info("quick_home: motors off (%s)", ABOUT[self.motor_time])
            self.gcode.run_script("M84")
        except Exception:
            logging.exception("quick_home: motor time")
        return self.printer.get_reactor().monotonic() + CHECK_TIME
    def _read_saved(self):
        # The choice outlives a restart, in a small file of its own
        try:
            with open(self.save_file, 'r') as f:
                saved = f.read(100).strip()
        except FileNotFoundError:
            return self.default_time
        except Exception:
            logging.exception("quick_home: can't read the saved motor time")
            saved = ''
        if saved not in TIMES:
            logging.warning("quick_home: saved motor time not understood")
            return self.default_time
        return saved
    def _write_saved(self, value):
        # Written next to the file first, so that a power cut can't empty it
        try:
            with open(self.save_file + '.new', 'w') as f:
                f.write(value + '\n')
                f.flush()
                os.fsync(f.fileno())
            os.replace(self.save_file + '.new', self.save_file)
        except Exception:
            logging.exception("quick_home: can't save the motor time")
            return False
        return True
    cmd_MOTOR_TIME_help = ("Show or choose how long the motors stay on:"
                           " TIME=NEVER, 30, 60, 120 (minutes) or ALWAYS")
    def cmd_MOTOR_TIME(self, gcmd):
        if self.timer is None:
            raise gcmd.error("The motor time isn't available: quick_home is off")
        value = gcmd.get('TIME', None)
        if value is not None:
            value = value.strip().lower()
            if value not in TIMES:
                raise gcmd.error("MOTOR_TIME needs TIME=NEVER, 30, 60, 120 or"
                                 " ALWAYS")
            self.motor_time = value
            self.is_saved = self._write_saved(value)
        msg = "Motors: " + ABOUT[self.motor_time]
        if not self.is_saved:
            msg += ". It couldn't be saved, so a restart undoes this choice"
        gcmd.respond_info(msg)
    def get_status(self, eventtime):
        left = self._time_left(eventtime) if self.timer is not None else None
        return {'known': ''.join(sorted(self.known)).lower(),
                'motor_time': self.motor_time, 'motor_times': TIME_LIST,
                'motors_off_in': None if left is None else int(left),
                'motor_time_saved': self.is_saved,
                'homing': self._homing_now(),
                'active': self.timer is not None}

def load_config(config):
    return QuickHome(config)
