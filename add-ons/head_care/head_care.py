# Two small fixes for the heads of the Sovol M1D. Version 1
#
# 1. Heat creep: Sovol raises the nozzle by 0.005 mm for every minute it is hot, at
#    most 0.1 mm, on the first layers. The height is measured afresh at print start,
#    but what had built up before that was still added. This clears it then.
# 2. Parked fans (off by default): runs the nozzle fan of a parked head slower while
#    that head is only kept warm.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# the configuration has a [head_care] section (see head_care.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging

WARM_TEMP = 150.          # above this a fan always runs at its normal speed
FULL_SPEED_TIME = 10.     # a fan starts at its normal speed, for this long
MIN_SPEED = 0.35          # Sovol's fan check works from 0.2
CHECK_TIME = 1.
FANS = [('extruder', 'heater_fan extruder_fan')] + [
    ('Nozzle_%d' % (i,), 'heater_fan Nozzle_fan_%d' % (i,)) for i in range(1, 7)]

class HeadCare:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reset_creep = config.getint('reset_creep', 1, minval=0, maxval=1)
        self.factor = config.getfloat('parked_fans', 1., minval=.4, maxval=1.)
        self.fans = []
        self.running_since = {}
        self.base_command = None
        gcode = self.gcode = self.printer.lookup_object('gcode')
        self.printer.register_event_handler("klippy:connect",
                                            self._handle_connect)
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
        gcode.register_command('PARKED_FANS', self.cmd_PARKED_FANS,
                               desc=self.cmd_PARKED_FANS_help)
    # Heat creep
    def _handle_connect(self):
        if not self.reset_creep:
            return
        self.thermal = self.printer.lookup_object('thermal_adjust', None)
        if not hasattr(self.thermal, 'heater_data'):
            logging.warning("head_care: no thermal_adjust, creep fix is off")
            return
        self.base_command = self.gcode.register_command('Z_OFFSET_CALIBRATION',
                                                        None)
        if self.base_command is None:
            logging.warning("head_care: no Z_OFFSET_CALIBRATION,"
                            " creep fix is off")
            return
        self.gcode.register_command('Z_OFFSET_CALIBRATION',
                                    self.cmd_Z_OFFSET_CALIBRATION)
    def cmd_Z_OFFSET_CALIBRATION(self, gcmd):
        self.base_command(gcmd)
        try:
            self._clear_creep()
        except Exception:
            logging.exception("head_care: creep not cleared")
    def _clear_creep(self):
        thermal = self.thermal
        if thermal.adjust_enable:
            # In use, so a change would shift the height of a print
            return
        old = max([d['creep_accumulated_mm']
                   for d in thermal.heater_data.values()])
        for data in thermal.heater_data.values():
            data['creep_accumulated_mm'] = 0.
            data['creep_active'] = False
            data['creep_start_monotonic'] = None
            data['thermal_offset'] = 0.
            data['last_raw_z_adjust_mm'] = 0.
            data['last_z_adjust_mm'] = 0.
        logging.info("head_care: cleared up to %.4f mm of heat creep", old)
    # Parked fans
    def _handle_ready(self):
        pheaters = self.printer.lookup_object('heaters')
        for heater_name, fan_name in FANS:
            fan = self.printer.lookup_object(fan_name, None)
            heater = pheaters.heaters.get(heater_name)
            if heater is None or not hasattr(fan, 'fan_speed'):
                continue
            # The speed from the configuration is kept as the normal speed
            self.fans.append((heater_name, heater, fan, fan.fan_speed))
        reactor = self.printer.get_reactor()
        reactor.register_timer(self._update, reactor.monotonic() + CHECK_TIME)
    def _heads_in_use(self):
        # Returns the heads that must keep their normal speed
        used = []
        toolhead = self.printer.lookup_object('toolhead')
        if toolhead.get_extruder().get_name() == 'extruder':
            used.append('extruder')
        changer = self.printer.lookup_object('nozzle_changer')
        for head in (changer.current_nozzle_id, changer.plan_target_id):
            used.append('Nozzle_%s' % (head,))
        return used
    def _update(self, eventtime):
        used = None
        if self.factor < 1.:
            try:
                used = self._heads_in_use()
            except Exception:
                logging.exception("head_care: parked fans are off")
                self.factor = 1.
        for name, heater, fan, normal in self.fans:
            temp, target = heater.get_temp(eventtime)
            if not fan.last_speed:
                self.running_since.pop(name, None)
            since = self.running_since.get(name)
            if since is None and fan.last_speed:
                since = self.running_since[name] = eventtime
            speed = normal
            if (used is not None and name not in used and since is not None
                and eventtime >= since + FULL_SPEED_TIME
                and temp <= WARM_TEMP and target <= WARM_TEMP):
                speed = min(normal, max(MIN_SPEED, normal * self.factor))
            # Sovol's own code applies this within a second
            fan.fan_speed = speed
        return eventtime + CHECK_TIME
    cmd_PARKED_FANS_help = "Nozzle fan speed of parked heads, until a restart"
    def cmd_PARKED_FANS(self, gcmd):
        self.factor = gcmd.get_float('FACTOR', self.factor, minval=.4, maxval=1.)
        if self.factor < 1.:
            gcmd.respond_info("Parked heads: nozzle fans at %.0f%% of their normal"
                              " speed" % (self.factor * 100.,))
        else:
            gcmd.respond_info("Parked heads: nozzle fans at their normal speed")
    def get_status(self, eventtime):
        return {'parked_fans': self.factor}

def load_config(config):
    return HeadCare(config)
