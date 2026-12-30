# Skip one failed object and print the rest, for the Sovol M1D. Version 3
#
# Klipper can already skip an object, and Mainsail has a button for it. But it keeps
# one record of how much filament was pushed, while T0 and T1 to T6 have a motor
# each. After an object was skipped, a change between T0 and another head could make
# it push or pull over 20 mm of filament at once. This keeps a record per motor.
#
# Version 2 also repairs a stop. Homing adds T0's height motor as a fifth axis, but
# exclude_object keeps room for four. Skipping an object, also with Mainsail's
# button, stopped Klipper with "list assignment index out of range".
#
# Version 3 repairs Pause, Resume and Cancel. Klipper leaves out every move while the
# file is in a skipped object, also the moves of macros. A Pause there did not park
# the toolhead, and a Resume left out its own moves, so the print did not go on. The
# usual case: pause, skip the failed object, resume. Now only the moves that the file
# itself has for the object are left out.
#
# It also adds SKIP_OBJECT for the touchscreen and the console:
#   SKIP_OBJECT               list the objects in this print
#   SKIP_OBJECT CURRENT=1     skip the one being printed now
#   SKIP_OBJECT NAME=...      skip one by its name in the list
#
# The slicer must label the objects ("Exclude objects" on). It changes none of
# Sovol's files. It is only loaded if there is a [skip_object] section.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging

# exclude_object's record of one motor
RECORD = ('max_position_extruded', 'max_position_excluded', 'extruder_adj')

class SkipObject:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.gcode = self.printer.lookup_object('gcode')
        self.exclude = self.printer.load_object(config, 'exclude_object')
        self.motor = None
        self.transform = None
        self.records = {}
        self.fits = True
        self.sdcard = None
        self.nested = 0               # inside a macro or another command's script
        self.gcode.register_command('SKIP_OBJECT', self.cmd_SKIP_OBJECT,
                                    desc=self.cmd_SKIP_OBJECT_help)
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
        self.printer.register_event_handler("extruder:activate_extruder",
                                            self._handle_motor)
    def _handle_ready(self):
        self.motor = self._get_motor()
        for name in ('next_transform', 'last_position_extruded',
                     'last_position_excluded', '_exclude_object',
                     'get_position', '_get_extrusion_offsets',
                     '_test_in_excluded_region'):
            if not hasattr(self.exclude, name):
                self.fits = False
        if not self.fits:
            logging.warning("skip_object: doesn't fit this Klipper, is off")
            return
        # gcode_move asks for this when the first object is skipped
        self.exclude.get_position = self._get_position
        self.sdcard = self.printer.lookup_object('virtual_sdcard', None)
        self.base_test = self.exclude._test_in_excluded_region
        self.exclude._test_in_excluded_region = self._is_left_out
        # All macros, and all moves that Python parts send as text, come this way
        self.base_script = self.gcode.run_script_from_command
        self.gcode.run_script_from_command = self._run_nested
    def _run_nested(self, script):
        self.nested += 1
        try:
            return self.base_script(script)
        finally:
            self.nested -= 1
    # True for a move that is a line of the print file, inside a skipped object
    def _is_left_out(self):
        return (self.base_test() and not self.nested
                and (self.sdcard is None or self.sdcard.is_cmd_from_sd()))
    # As in exclude_object, for any number of axes. gcode_move also calls it
    # each time an axis is added or removed, so the records always fit.
    def _get_position(self):
        ex = self.exclude
        pos = ex.next_transform.get_position()
        count = len(pos)
        for offset in ex.extrusion_offsets.values():
            offset[count:] = [0.] * (count - len(offset))
        for last in (ex.last_position_extruded, ex.last_position_excluded):
            last[count:] = pos[len(last):]
        offset = ex._get_extrusion_offsets(count)
        ex.last_position[:] = [p + o for p, o in zip(pos, offset)]
        return list(ex.last_position)
    def _get_motor(self):
        return self.printer.lookup_object('toolhead').get_extruder().get_name()
    # gcode_move has already read the new motor's position by now
    def _handle_motor(self):
        old, self.motor = self.motor, self._get_motor()
        ex = self.exclude
        if not self.fits or old == self.motor:
            return
        if ex.next_transform is None:
            self.records = {}
            self.transform = None
            return
        if self.transform is not ex.extrusion_offsets:
            # A new print, or the first skip in this one
            self.transform, self.records = ex.extrusion_offsets, {}
        self.records[old] = ([getattr(ex, n) for n in RECORD],
                             ex.last_position_extruded[3],
                             ex.last_position_excluded[3])
        here = ex.last_position[3]
        values, extruded, excluded = self.records.get(
            self.motor, ([here, here, 0.], here, here))
        for name, value in zip(RECORD, values):
            setattr(ex, name, value)
        ex.last_position_extruded[3] = extruded
        ex.last_position_excluded[3] = excluded
    # Choosing an object
    def _names(self):
        return [o['name'] for o in self.exclude.objects]
    def _left(self):
        return [n for n in self._names()
                if n not in self.exclude.excluded_objects]
    cmd_SKIP_OBJECT_help = ("Skip one object and print the rest: CURRENT=1 or"
                            " NAME=. Without either it lists them")
    def cmd_SKIP_OBJECT(self, gcmd):
        names, left = self._names(), self._left()
        now = self.exclude.current_object
        name = gcmd.get('NAME', '').strip().upper()
        if not name and gcmd.get_int('CURRENT', 0):
            if now is None:
                raise gcmd.error("No object is being printed at this moment."
                                 " Try again, or choose one by name")
            name = now
        if not name:
            if not names:
                gcmd.respond_info("This file has no object labels. Switch on"
                                  " \"Exclude objects\" in the slicer")
                return
            for n in names:
                gcmd.respond_info("%s: %s" % (n, "skipped" if n not in left else
                                              "printing now" if n == now else
                                              "in this print"))
            return
        now_time = self.printer.get_reactor().monotonic()
        stats = self.printer.lookup_object('print_stats').get_status(now_time)
        if stats['state'] not in ('printing', 'paused'):
            raise gcmd.error("Nothing is printing")
        if name not in names:
            raise gcmd.error("This print has no object called %s" % (name,))
        if name not in left:
            gcmd.respond_info("%s is already skipped" % (name,))
            return
        if len(left) == 1:
            raise gcmd.error("%s is the last object. Cancel the print instead"
                             % (name,))
        self.exclude._exclude_object(name)
    def get_status(self, eventtime):
        left = self._left()
        return {'labelled': bool(self.exclude.objects), 'left': len(left),
                'skipped': len(self.exclude.excluded_objects),
                'can_skip': len(left) > 1, 'fits': self.fits}

def load_config(config):
    return SkipObject(config)
