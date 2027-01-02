# The timelapse parks each toolhead where it can go, for the Sovol M1D.
# Version 1. Tested in simulation only.
#
# With parking on, the timelapse moves the toolhead to one place for each picture. It
# takes that place from the ends of T0's axes (X -13 to 304, Y -1 to 305). T1 to T6 only
# go down to X 54, so a place on the left stops their print with "X [flexible_extruder]
# out of range". The ends also leave no room for the offset of a toolhead.
#
# This looks at each picture which ends the toolhead in use has at that moment, and moves
# the chosen place inside them. A place that the toolhead can reach stays as it is. The
# settings of the timelapse don't change.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if the
# configuration has a [timelapse_park] section (see timelapse_park.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging

COMMAND = 'TIMELAPSE_TAKE_FRAME'

class TimelapsePark:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.gcode = self.printer.lookup_object('gcode')
        # Room to the ends, in mm
        self.room = config.getfloat('room', 2., minval=0., maxval=20.)
        # Further back are the docks. Sovol parks at Y 298 in a pause
        self.back = config.getfloat('back', 298., minval=100., maxval=300.)
        self.take = self.macro = None
        self.moved = None
        self.printer.register_event_handler("klippy:connect", self._connect)
    def _connect(self):
        self.macro = self.printer.lookup_object('gcode_macro ' + COMMAND, None)
        if self.macro is None or 'park' not in self.macro.variables:
            self.macro = None
            logging.info("timelapse_park: no timelapse here")
            return
        self.take = self.gcode.register_command(COMMAND, None)
        if self.take is None:
            self.macro = None
            return
        self.gcode.register_command(COMMAND, self.cmd_TAKE,
                                    desc="Take a picture for the timelapse")
    def _ends(self):
        # Where the G-code position of the toolhead in use may be now. Its offset comes
        # on top of it. SET_GCODE_OFFSET is not in there: the timelapse sets it to 0
        kin = self.printer.lookup_object('toolhead').get_kinematics()
        changer = self.printer.lookup_object('toolchanger', None)
        transform = getattr(changer, 'gcode_transform', None)
        offsets = transform._offsets() if transform is not None else (0., 0.)
        res = []
        for axis in (0, 1):
            low, high = kin.limits[axis]
            if low > high:
                return None     # not homed: the timelapse doesn't move then
            if axis == 1:
                high = min(high, self.back + self.room)
            low, high = low + self.room, high - self.room
            if low > high:
                low = high = (low + high) / 2.
            res.append((low - offsets[axis], high - offsets[axis]))
        return res
    def _inside(self, park):
        # A copy of the settings with a place that fits, or None if it fits already
        ends = self._ends()
        if ends is None:
            return None
        coord = dict(park['coord'])
        for name, (low, high) in zip('xy', ends):
            if isinstance(coord.get(name), (int, float)):
                coord[name] = round(min(max(coord[name], low), high), 3)
        if coord == park['coord']:
            return None
        return dict(park, coord=coord)
    def cmd_TAKE(self, gcmd):
        old, new = self.macro.variables.get('park'), None
        try:
            if self.macro.variables.get('enable') and old.get('enable'):
                new = self._inside(old)
        except Exception:
            # The picture is taken as without this
            logging.exception("timelapse_park")
        if new is None:
            self.take(gcmd)
            return
        place = (new['coord'].get('x'), new['coord'].get('y'))
        if place != self.moved:
            self.moved = place
            logging.info("timelapse_park: parks at %s, not at %s",
                         new['coord'], old['coord'])
        self.macro.variables = dict(self.macro.variables, park=new)
        try:
            self.take(gcmd)
        finally:
            self.macro.variables = dict(self.macro.variables, park=old)
    def get_status(self, eventtime):
        return {'active': self.macro is not None}

def load_config(config):
    return TimelapsePark(config)
