# Cold nozzle check for all heads of the Sovol M1D. Version 1
#
# Klipper normally refuses to feed filament through a cold nozzle. Sovol switched that
# off (min_extrude_temp: 0), because the motor of T1 to T6 also turns the head's lock,
# often cold. This adds a check that leaves the lock alone:
# - A feed typed in by hand is refused.
# - A filament load that would start with a cold head is refused before it moves.
# - A print that feeds through a cold head is paused once the current step is done.
# Everything else, such as retracts, short feeds and feeds in macros, works as before.
# Nothing is ever stopped halfway.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# the configuration has a [cold_check] section (see cold_check.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging

SHORT_FEED = 5.       # mm. Head changes and homing turn the lock by up to 3.5
PAUSE_AFTER = 10.     # mm fed through a cold head in a print
LOAD_T0 = '_EXTRUDERF_LOAD'
LOAD_OTHERS = '_FLEXIBL_LOAD_FILAMENT'

# Nozzle_3 is T3, and the heater of T0 is called extruder
def head_name(heater_name):
    return heater_name.replace('Nozzle_', 'T').replace('extruder', 'T0')

# Watches one of the two motors that feed filament
class FeedWatch:
    def __init__(self, extruder, on_cold_move):
        self.extruder = extruder
        self.on_cold_move = on_cold_move
        self.cold_feed = 0.
        self.base_check = extruder.check_move
        extruder.check_move = self._check_move
    # Called by Klipper for every move that turns this motor
    def _check_move(self, move, ea_index):
        feed = move.axes_d[ea_index]
        if feed > 0.:
            self.on_cold_move(self, feed, move.axes_d[0] or move.axes_d[1])
        self.base_check(move, ea_index)

class ColdCheck:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.min_temp = config.getfloat('min_temp', 150., minval=100., maxval=200.)
        self.pause_print = config.getint('pause_print', 1, minval=0, maxval=1)
        self.print_stats = None
        self.macros = []
        self.base_loads = {}
        self.pausing = False
        self.gcode = self.printer.lookup_object('gcode')
        self.printer.register_event_handler("klippy:connect",
                                            self._handle_connect)
    def _handle_connect(self):
        self.print_stats = self.printer.lookup_object('print_stats', None)
        self.macros = [o for n, o in self.printer.lookup_objects('gcode_macro')
                       if hasattr(o, 'in_script')]
        for name in ('extruder', 'flexible_extruder'):
            extruder = self.printer.lookup_object(name, None)
            if hasattr(extruder, 'check_move'):
                FeedWatch(extruder, self._check_feed)
            else:
                # Never keep the printer from starting
                logging.warning("cold_check: no %s to check", name)
        for command in (LOAD_T0, LOAD_OTHERS):
            base_load = self.gcode.register_command(command, None)
            if base_load is not None:
                self.base_loads[command] = base_load
                self.gcode.register_command(command, self.cmd_LOAD)
    def _is_cold(self, heater):
        return heater is not None and heater.smoothed_temp < self.min_temp
    def _is_printing(self):
        return (self.print_stats is not None
                and self.print_stats.state == 'printing')
    def _check_feed(self, watch, feed, with_travel):
        heater = watch.extruder.heater
        if not self._is_cold(heater):
            watch.cold_feed = 0.
            return
        if feed <= SHORT_FEED and not with_travel:
            return
        if self._is_printing():
            watch.cold_feed += feed
            if (watch.cold_feed > PAUSE_AFTER and self.pause_print
                and not self.pausing):
                self.pausing = True
                self.printer.get_reactor().register_callback(
                    lambda eventtime: self._pause(watch))
            return
        if feed > SHORT_FEED and not any([m.in_script for m in self.macros]):
            raise self.printer.command_error(
                "Extrude below minimum temp: %s is at %.0f C, needs %.0f C"
                % (head_name(heater.short_name), heater.smoothed_temp,
                   self.min_temp))
    def _pause(self, watch):
        # PAUSE waits for the command that is running, such as a head change
        try:
            with self.gcode.get_mutex():
                heater = watch.extruder.heater
                if self._is_printing() and self._is_cold(heater):
                    self._popup("Print paused: %s is only at %.0f C, so its"
                                " filament can't melt. Heat it, then resume."
                                % (head_name(heater.short_name),
                                   heater.smoothed_temp))
                    self.gcode.run_script_from_command("PAUSE")
        except Exception:
            logging.exception("cold_check: pause failed")
        watch.cold_feed = 0.
        self.pausing = False
    def cmd_LOAD(self, gcmd):
        command = gcmd.get_command()
        name = temp = None
        try:
            name = 'extruder'
            if command == LOAD_OTHERS:
                preheat = self.printer.lookup_object('gcode_macro _AUX_PREHEAT')
                name = 'Nozzle_%d' % (int(preheat.variables['aux_nozzle']),)
            heater = self.printer.lookup_object('heaters').heaters[name]
            if self._is_cold(heater):
                temp = heater.smoothed_temp
        except Exception:
            # Not known, so load as before
            logging.exception("cold_check: can't check this load")
        if temp is None:
            return self.base_loads[command](gcmd)
        reason = "%s is only at %.0f C" % (head_name(name), temp)
        self._popup("Not loaded: %s. Heat it, then load again." % (reason,))
        # What Sovol's code reports at the end of a load that failed
        self.gcode.respond_info("AuxFeed: Load End (FAILED) reason=%s"
                                % (reason,))
    def _popup(self, text):
        self.gcode.respond_raw("## " + text)

def load_config(config):
    return ColdCheck(config)
