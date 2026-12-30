# Lift and lower the head while it drives to and from the docks, for the Sovol M1D.
# Version 3
#
# Before a head change, the slicer lifts the nozzle 2 mm while it stands still over
# the print, and lowers it again while it stands still over the prime tower. This
# does the lift during the drive to the docks, and most of the lowering during the
# drive along the front of the docks. The nozzle is never lower over the print than
# on the slicer's own travel moves.
#
# This file is an addition. It changes none of Sovol's files and none of ours. It
# needs quick_change.py version 4. It is only loaded if the configuration has a
# [blend_lift] section. Anything it doesn't recognise is done as the file says.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging, re

AHEAD_SIZE = 6000
LIFT = re.compile(rb'G0?1 Z(\d*\.?\d+)( F\d*\.?\d+)?\Z')
TOOL = re.compile(rb'(?:T|_T_INNER T=)([0-6])(?: MAP=[01])?\Z')
MOVE = re.compile(rb'G[0-3] ')
Z_WORD = re.compile(rb' Z(-?\d*\.?\d+)')
E_WORD = re.compile(rb' E(-?\d*\.?\d+)')
XY_WORD = re.compile(rb' [XY]-?[\d.]')

LEAST_Z = 5.5         # mm. Sovol keeps the nozzle at 5 mm or more at the docks
LEAST_CLEAR = 0.3     # mm above the layer that the slicer must have lifted already
TRAVEL_CLEAR = 0.4    # mm above the layer after the lowering, plus the margin
TOOL_MARGIN = 0.2     # mm. The heads differ in height by less than this
LEAST_DRIVE = 20.     # mm. A shorter drive doesn't carry the lift
LEAST_RETURN = 5.     # the same for the lowering
FRONT_Y = 298.        # the lowering only happens in front of the docks
LIFT_SPEED = 30.      # the slicer's value. The printer's own limit is lower
CLEAN_AGE = 1700.     # s. Sovol cleans a head again after 1800 s

# What the file does around a change, read ahead from the first M400 of it
class Plan:
    def __init__(self, name, lift_pos, lift, stops, tool_pos, target, layer_z):
        self.name, self.lift_pos, self.lift = name, lift_pos, lift
        self.stops, self.tool_pos, self.target = stops, tool_pos, target
        self.layer_z = layer_z

def read_plan(data, start, name):
    lift_pos = lift = tool_pos = target = None
    stops, pos, relative = [], start, False
    lines = data.split(b'\n')
    for line in lines[:-1]:
        text = line.split(b';', 1)[0].strip()
        here = pos
        pos += len(line) + 1
        if not text:
            continue
        if tool_pos is None:
            found = TOOL.match(text)
            if found:
                if lift is None or relative:
                    return None
                tool_pos, target = here, int(found.group(1))
            elif text == b'G91':
                relative = True
            elif text == b'G90':
                relative = False
            elif text == b'M400':
                stops.append(here)
            elif MOVE.match(text) and lift is not None:
                return None           # nothing may move after the lift
            elif relative:
                found = LIFT.match(text)
                if not found or not 0.5 <= float(found.group(1)) <= 5.:
                    return None
                lift_pos, lift = here, float(found.group(1))
            elif text.startswith(b'EXCLUDE_OBJECT'):
                return None
            continue
        # After the change: the way to the tower, then down to the layer
        if text in (b'G91', b'G92') or text.startswith(b'EXCLUDE_OBJECT'):
            return None
        if not MOVE.match(text):
            continue
        z, e = Z_WORD.search(text), E_WORD.search(text)
        if z:
            return Plan(name, lift_pos, lift, stops, tool_pos, target,
                        float(z.group(1)))
        if e:
            return None               # plastic before the height is set
    return None

class BlendLift:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.enabled = config.getint('enabled', 1, minval=0, maxval=1)
        self.gcode = self.printer.lookup_object('gcode')
        self.quick = self.printer.load_object(config, 'quick_change')
        self.base_M400 = None
        self.plan = None
        self.pending = 0.             # lift that still has to happen
        self.lower_to = None          # height for the drive back
        self.hooked = False
        self.lifts = self.lowers = self.plain = 0
        self.gcode.register_command('BLEND_LIFT', self.cmd_BLEND_LIFT,
                                    desc=self.cmd_BLEND_LIFT_help)
        handler = self.printer.register_event_handler
        handler("klippy:ready", self._handle_ready)
        handler("klippy:shutdown", self._forget)
        handler("klippy:disconnect", self._forget)
        handler("gcode:command_error", self._handle_error)
        handler("homing:home_rails_begin", self._handle_home)
    def _handle_ready(self):
        lookup = self.printer.lookup_object
        self.toolhead = lookup('toolhead')
        self.gcode_move = lookup('gcode_move')
        self.sd = lookup('virtual_sdcard', None)
        # On top of quick_change's own M400, which recognises the change
        if self.sd is None or self.quick.base_M400 is None:
            self.enabled = 0
            return
        self.base_M400 = self.gcode.register_command('M400', None)
        self.gcode.register_command('M400', self.cmd_M400)
    # Position in the file of the line being run, or None
    def _file_line(self):
        sd = self.sd
        if not sd.is_cmd_from_sd() or sd.current_file is None:
            return None
        return (sd.current_file.name, sd.file_position)
    def cmd_M400(self, gcmd):
        if self.pending:
            plan, line = self.plan, self._file_line()
            if line is None or line[0] != plan.name or line[1] not in plan.stops:
                self._lift_now()
        self.base_M400(gcmd)
        # quick_change has just recognised the start of a change on the tower
        if self.enabled and self.quick.next_stops and not self.pending:
            try:
                self._prepare()
            except Exception:
                logging.exception("blend_lift: can't read the print file")
                self._forget()
    def _prepare(self):
        self._forget()
        line = self._file_line()
        if line is None:
            return
        name, pos = line
        with open(name, 'rb') as f:
            f.seek(pos)
            data = f.read(AHEAD_SIZE)
        self.plan = read_plan(data, pos, name)
        if self.plan is not None:
            self._hook()
    # Klipper's register_command adds a layer around a command each time it is put
    # back. After about 900 times Klipper stops. So this changes the entry itself
    def _swap(self, name, func):
        handlers = self.gcode.ready_gcode_handlers
        old, handlers[name] = handlers[name], func
        return old
    # The moves are only looked at during a head change
    def _hook(self):
        if self.hooked:
            return
        self.old_G1 = self._swap('G1', self._cmd_move)
        self.old_G0 = self._swap('G0', self._cmd_move)
        self.old_save = self._swap('SAVE_GCODE_STATE', self._cmd_save)
        # Moves that don't come from a G1 line
        self.old_attrs = [(o, n, o.__dict__.get(n)) for o, n in
                          ((self.toolhead, 'move'), (self.gcode_move, 'cmd_G1'))]
        self.toolhead_move = self.toolhead.move
        self.toolhead.move = self._guard_move
        self.gcode_move_G1 = self.gcode_move.cmd_G1
        self.gcode_move.cmd_G1 = self._guard_G1
        self.hooked = True
    def _unhook(self):
        if not self.hooked:
            return
        self._swap('G1', self.old_G1)
        self._swap('G0', self.old_G0)
        self._swap('SAVE_GCODE_STATE', self.old_save)
        for obj, name, old in self.old_attrs:
            if old is None:
                obj.__dict__.pop(name, None)
            else:
                setattr(obj, name, old)
        self.hooked = False
    def _forget(self, *args):
        self.plan = self.lower_to = None
        self.pending = 0.
        self._unhook()
    def _is_normal_change(self, plan):
        # A change between two docked heads in a normal print, high enough
        now = self.printer.get_reactor().monotonic()
        status = lambda name: self.printer.lookup_object(name).get_status(now)
        speed = self.printer.lookup_object('head_change_speed', None)
        if speed is not None and speed.level == 'stock':
            return False
        if status('print_stats')['state'] != 'printing':
            return False
        if self.toolhead.get_status(now)['extruder'] != 'flexible_extruder':
            return False
        nc, dc = status('nozzle_changer'), status('dual_carriage')
        if (plan.target < 1 or nc['current_nozzle_id'] not in range(1, 7)
            or nc['current_nozzle_id'] == plan.target
            or nc['lock_status'] != 'LOCKED' or nc['system_state'] == 'FAULT'
            or 'COPY' in dc.values() or 'MIRROR' in dc.values()):
            return False
        exclude = self.printer.lookup_object('exclude_object', None)
        if exclude is not None and exclude.get_status(now)['excluded_objects']:
            return False
        z = self._gcode_z()
        return (self.toolhead.get_position()[2] >= LEAST_Z
                and z >= plan.layer_z + LEAST_CLEAR
                and z - plan.layer_z <= 3.)
    def _gcode_z(self):
        return self.gcode_move.get_status()['gcode_position'][2]
    def _is_clean_due(self, target):
        # A head's first use, or one after a long rest, drives to the brush first
        now = self.printer.get_reactor().monotonic()
        stats = self.printer.lookup_object('print_stats').get_status(now)
        sv = self.printer.lookup_object('save_variables').allVariables
        head = sv.get('nozzle_cleanup_status', {}).get(str(target), {})
        used = float(stats.get('start_time') or 0.) + stats['total_duration']
        return (not head.get('is_cleaned')
                or used - float(head.get('last_used_ts', 0.)) > CLEAN_AGE)
    def _cmd_move(self, gcmd):
        plan, line = self.plan, self._file_line()
        base = self.old_G1
        params = gcmd.get_command_parameters()
        if plan is None or line is None or line[0] != plan.name:
            self._lift_now()
            self._forget()
            base(gcmd)
            return
        if line[1] == plan.lift_pos and not self.pending:
            if not self._is_normal_change(plan):
                self.plain += 1
                self._forget()
                base(gcmd)
                return
            before = self._gcode_z()
            # Only the speed, which stays as the file sets it
            self._send(base, gcmd, {k: v for k, v in params.items() if k == 'F'})
            self.pending = plan.lift
            self.lower_to = max(before, plan.layer_z + TRAVEL_CLEAR) + TOOL_MARGIN
            if self._is_clean_due(plan.target):
                self.lower_to = None
            return
        if line[1] > plan.tool_pos or line[1] < plan.stops[0]:
            # The change is over
            self._lift_now()
            self._forget()
            base(gcmd)
            return
        if self.pending:
            if line[1] == plan.tool_pos and self._is_drive(params):
                z = self._gcode_z() + self.pending
                self.pending = 0.
                self.lifts += 1
                self._send(base, gcmd, dict(params, Z='%.5f' % (z,)))
                return
            self._lift_now()
        elif (self.lower_to is not None and line[1] == plan.tool_pos
              and self._is_drive_back(params)):
            z, self.lower_to = self.lower_to, None
            if z < self._gcode_z():
                self.lowers += 1
                self._send(base, gcmd, dict(params, Z='%.5f' % (z,)))
                return
        base(gcmd)
    def _send(self, base, gcmd, params):
        base(self.gcode.create_gcode_command('G1', gcmd.get_commandline(), params))
    # Sideways only, all the way to the front of the docks
    def _is_drive(self, params):
        move = self.gcode_move
        if (not move.absolute_coord or 'X' not in params or 'Y' not in params
            or 'Z' in params or 'E' in params):
            return False
        here = move.get_status()['gcode_position']
        dx, dy = float(params['X']) - here[0], float(params['Y']) - here[1]
        return (float(params['Y']) >= FRONT_Y
                and (dx * dx + dy * dy)**.5 >= LEAST_DRIVE)
    # The drive that quick_change starts with the new head, along Y300
    def _is_drive_back(self, params):
        if not self.gcode_move.absolute_coord or set(params) - {'G', 'X', 'F'} or (
                'X' not in params):
            return False
        now = self.printer.get_reactor().monotonic()
        lookup = self.printer.lookup_object
        return_x = float(lookup('gcode_macro _QUICK_CHANGE').variables['return_x'])
        if return_x < 0.:
            return False
        origin = lookup('toolchanger').get_status(now)['machine_origin']
        here = self.gcode_move.get_status()['gcode_position']
        x, y = float(params['X']), self.toolhead.get_position()[1]
        return (abs(x - (return_x - origin[0])) < .01
                and FRONT_Y <= y <= 302. and abs(x - here[0]) >= LEAST_RETURN
                and lookup('nozzle_changer').get_status(now)['lock_status']
                == 'LOCKED')
    # The lift on its own, before whatever comes next
    def _lift_now(self):
        lift, self.pending = self.pending, 0.
        if not lift:
            return
        self.plain += 1
        self.lower_to = None
        pos = list(self.toolhead.get_position())
        pos[2] += lift
        self.toolhead_move(pos, LIFT_SPEED)
        self.gcode_move.reset_last_position()
    # A pause between the lift and the T line goes back to the place it saves, so
    # that place must have the lift
    def _cmd_save(self, gcmd):
        base = self.old_save
        if self.pending and self._file_line() is None:
            self._lift_now()
        base(gcmd)
    # A move from anywhere else, while the lift is still owed
    def _guard_G1(self, gcmd):
        if self.pending:
            self._lift_now()
        self.gcode_move_G1(gcmd)
    def _guard_move(self, newpos, speed):
        if self.pending:
            old_z = self.toolhead.get_position()[2]
            lift = self.pending
            self._lift_now()
            if abs(newpos[2] - old_z) < .3:
                newpos = list(newpos)
                newpos[2] += lift
        self.toolhead_move(newpos, speed)
    def _handle_error(self):
        if self.pending and not self.printer.is_shutdown():
            try:
                self._lift_now()
            except Exception:
                logging.exception("blend_lift: lift after an error")
        self._forget()
    def _handle_home(self, *args):
        if self.pending:
            self._lift_now()
    cmd_BLEND_LIFT_help = "Lift and lower during the drive in a head change: ENABLE=0 or 1"
    def cmd_BLEND_LIFT(self, gcmd):
        enable = gcmd.get_int('ENABLE', None, minval=0, maxval=1)
        if enable is not None:
            if enable and self.base_M400 is None:
                raise gcmd.error("BLEND_LIFT needs quick_change with join_stops: 1")
            self.enabled = enable
        gcmd.respond_info("Blended lift: %s. Lifts %d, lowerings %d, left as the"
                          " file says %d" % ("on" if self.enabled else "off",
                                             self.lifts, self.lowers, self.plain))
    def get_status(self, eventtime):
        return {'enabled': bool(self.enabled), 'lifts': self.lifts,
                'lowers': self.lowers, 'plain': self.plain}

def load_config(config):
    return BlendLift(config)
