# Chamber heater of the M1D Advanced, for M1D Unleashed.
#
# The firmware finds the heater by itself: its board (hot_mcu) is optional, and
# chamber_hot.cfg is skipped when the board doesn't answer at the start. This add-on
# looks at the result. Without a heater it only answers M141 and M191, so a print
# file that asks for a warm chamber goes on.
#
# With a heater it takes the place of the macros M141, M191 and check_chamber:
# - The chamber fan (fan2) runs while the heater is on, and 30 s longer. The
#   macro holds the whole printer for these 30 s. This add-on doesn't
# - M141 S0 does not leave the fan on
# - M191 waits until the chamber is warm enough. It does not wait for a chamber that
#   is too warm, it heats the bed of the file at the same time, and the touchscreen
#   can end the wait (chamber_heat/skip)
# - If the fan is on and does not turn, the heater goes off
#
# SIMULATED ONLY: never used on a printer with a chamber heater.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging, re

HEATER = 'chamber_temp'
# These come before the rest of a print that waits for a warm chamber
ENDS_WAIT = ('CANCEL_PRINT', 'CANCEL', 'TURN_OFF_HEATERS', 'RESTART', 'FIRMWARE_RESTART')
BED_LINE = re.compile(r'^\s*M1[49]0\s+(?:.*\s)?S(\d+(?:\.\d+)?)', re.I)
FIRST_LINES = 65536           # how far to look for the bed temperature in the file

class ChamberHeat:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.fan_name = config.get('fan', 'fan2')
        self.fan_speed = config.getfloat('fan_speed', .8, minval=.3, maxval=1.)
        self.fan_after = config.getfloat('fan_after', 30., minval=0., maxval=600.)
        self.fan_grace = config.getfloat('fan_grace', 25., minval=10., maxval=120.)
        self.max_target = config.getfloat('max_target', 60., minval=30., maxval=65.)
        self.near = config.getfloat('near', 1., minval=.5, maxval=5.)
        self.bed_too = config.getboolean('heat_bed_too', True)
        self.heater = self.fan = None
        self.owns_fan = False       # switched on here, so switched off here
        self.off_at = None          # when the heater went off
        self.still_since = None     # the fan is on and doesn't turn
        self.fault = ''
        self.waiting = self.skip = False
        self.started = 0.
        self.trend = []
        self.printer.register_event_handler('klippy:connect', self._connect)
        self.printer.register_event_handler('klippy:ready', self._ready)
        self.printer.lookup_object('webhooks').register_endpoint(
            'chamber_heat/skip', self._handle_skip)
    # ---- start
    def _connect(self):
        # Mainsail, the Device page and phone apps send Cancel as a command. It would
        # wait until the chamber is warm, so look at the commands as they come in
        points = getattr(self.printer.lookup_object('webhooks'), '_endpoints', {})
        for path, script in (('gcode/script', None),
                             ('pause_resume/cancel', 'CANCEL_PRINT')):
            if path in points:
                points[path] = self._listen(points[path], script)
        heaters = self.printer.lookup_object('heaters', None)
        self.heater = getattr(heaters, 'heaters', {}).get(HEATER)
        fan = self.printer.lookup_object('fan_generic ' + self.fan_name, None)
        self.fan = getattr(fan, 'fan', None)
        for name, func, text in (
                ('M141', self.cmd_M141, 'Set the chamber temperature'),
                ('M191', self.cmd_M191, 'Set the chamber temperature and wait')):
            self.gcode.register_command(name, None)
            self.gcode.register_command(name, func, desc=text)
    def _listen(self, handler, script):
        def listen(web_request):
            try:
                if self.waiting:
                    words = (script or web_request.get_str('script')).upper().split()
                    if words and words[0] in ENDS_WAIT:
                        self.skip = True
            except Exception:
                logging.exception('chamber_heat: listen')
            return handler(web_request)
        return listen
    def _ready(self):
        if self.heater is None:
            return
        now = self.reactor.monotonic()
        self.reactor.register_callback(self._stop_old_check, now + .5)
        self.reactor.register_timer(self._watch, now + 1.)
    def _stop_old_check(self, eventtime):
        # It first runs 3 s after the start
        old = self.printer.lookup_object('delayed_gcode check_chamber', None)
        timer = getattr(old, 'timer_handler', None)
        if timer is not None:
            old.duration = 0.
            old.repeat = False
            self.reactor.update_timer(timer, self.reactor.NEVER)
    # ---- fan and safety, each second
    def _temp(self, eventtime):
        return self.heater.get_temp(eventtime)
    def _fan_now(self):
        return self.fan.last_fan_value
    def _watch(self, eventtime):
        if self.printer.is_shutdown():
            return self.reactor.NEVER
        try:
            self._look(eventtime)
        except Exception:
            logging.exception('chamber_heat: watch')
            self._after_error()
        return eventtime + 1.
    def _after_error(self):
        # Without this check nobody sees a fan that stands still: no heat then
        try:
            if self.heater.target_temp > 0.:
                self._heater_off('The check of the chamber fan failed')
        except Exception:
            logging.exception('chamber_heat: heater off')
    def _look(self, eventtime):
        target = self._temp(eventtime)[1]
        if target > 0.:
            self.off_at = None
            if self.fan is None:
                return self._heater_off('The chamber fan is missing in the configuration')
            if self._fan_now() < self.fan_speed - .01:
                self.fan.set_speed(self.fan_speed)
            self.owns_fan = True
            self._check_turns(eventtime)
        elif self.owns_fan:
            if self.off_at is None:
                self.off_at = eventtime
            if eventtime - self.off_at < self.fan_after:
                if self._fan_now() < .01:       # the end of a print switches all fans off
                    self.fan.set_speed(self.fan_speed)
            else:
                self.fan.set_speed(0.)
                self.owns_fan = False
                self.off_at = self.still_since = None
    def _check_turns(self, eventtime):
        rpm = self.fan.get_status(eventtime).get('rpm')
        if rpm is None or rpm > 0:
            self.still_since = None
            self.fault = ''
        elif self.still_since is None:
            self.still_since = eventtime
        elif eventtime - self.still_since > self.fan_grace:
            self.still_since = None
            self._heater_off('The chamber fan does not turn')
    def _heater_off(self, why):
        self.heater.set_temp(0.)
        self.fault = why
        self.skip = True
        self.gcode.respond_raw('!! %s. The chamber heater is off.' % (why,))
    # ---- commands
    def _set(self, gcmd, temp):
        if temp > self.max_target:
            gcmd.respond_info('The chamber heats to %d C, not to %d C: that is the'
                              ' limit' % (self.max_target, temp))
            temp = self.max_target
        temp = max(0., temp)
        if temp > 0.:
            self.fault = ''
        self.heater.set_temp(temp)
        return temp
    def _wants(self, gcmd):
        temp = gcmd.get_float('S', 0.)
        if self.heater is None and temp > 0.:
            # Nothing on the screen or in the console: an owner without the heater
            # must not see the word chamber. Only klippy.log has the line
            logging.info('chamber_heat: no heater, the print goes on without it')
        return temp
    def cmd_M141(self, gcmd):
        temp = self._wants(gcmd)
        if self.heater is not None:
            self._set(gcmd, temp)
    def cmd_M191(self, gcmd):
        temp = self._wants(gcmd)
        if self.heater is None:
            return
        temp = self._set(gcmd, temp)
        if temp <= 0. or self.printer.get_start_args().get('debugoutput') is not None:
            return
        self._look(self.reactor.monotonic())
        self.skip = False
        self._bed_along()
        # Ask about the bed now, not after the wait. The homing that follows sees that
        # this print has its answer
        if (self._print_begins(self.reactor.monotonic())
            and self.printer.lookup_object('bed_check', None) is not None):
            self.gcode.run_script_from_command('BED_CHECK')
        self.waiting = True
        self.trend = []
        self.started = eventtime = self.reactor.monotonic()
        self.gcode.run_script_from_command('M117 Heating the chamber')
        try:
            while not self.printer.is_shutdown() and not self.skip:
                now, target = self._temp(eventtime)
                if target <= 0. or now >= target - self.near:
                    break
                self.trend = [x for x in self.trend if eventtime - x[0] <= 120.]
                self.trend.append((eventtime, now))
                eventtime = self.reactor.pause(eventtime + 1.)
        finally:
            self.waiting = False
            self.gcode.run_script_from_command('M117')
    def _bed_along(self):
        # The slicer writes M191 before the line that heats the bed. A warm bed also
        # warms the chamber, so heat it now to the temperature that the file wants
        bed = self.printer.lookup_object('heater_bed', None)
        now = self.reactor.monotonic()
        if not self.bed_too or bed is None or bed.get_status(now)['target'] > 0.:
            return
        temp = self._bed_of_file(now)
        if temp:
            self.gcode.run_script_from_command('M140 S%g' % (temp,))
    def _print_begins(self, eventtime):
        card = self.printer.lookup_object('virtual_sdcard', None)
        stats = self.printer.lookup_object('print_stats', None)
        return (card is not None and stats is not None and card.is_cmd_from_sd()
                and stats.get_status(eventtime)['filament_used'] <= 0.)
    def _bed_of_file(self, eventtime):
        if not self._print_begins(eventtime):
            return 0.
        card = self.printer.lookup_object('virtual_sdcard')
        try:
            with open(card.file_path(), 'rb') as f:
                f.seek(card.get_file_position())
                text = f.read(FIRST_LINES).decode('utf-8', 'replace')
        except Exception:
            logging.exception('chamber_heat: bed temperature')
            return 0.
        for line in text.split('\n'):
            m = BED_LINE.match(line.split(';')[0])
            if m:
                return min(float(m.group(1)), 100.)
        return 0.
    def _handle_skip(self, web_request):
        # Comes in beside the commands, so it works while M191 waits
        was = self.waiting
        self.skip = True
        web_request.send({'skipped': was})
    # ---- for the touchscreen
    def _left(self, now, target):
        if not self.waiting or len(self.trend) < 2:
            return None
        (t0, a), (t1, b) = self.trend[0], self.trend[-1]
        if t1 - t0 < 45. or b - a < .3:
            return None
        return max(0, int((target - self.near - now) * (t1 - t0) / (b - a)))
    def get_status(self, eventtime):
        if self.heater is None:
            return {'fitted': False}
        now, target = self._temp(eventtime)
        return {'fitted': True, 'temperature': round(now, 1), 'target': target,
                'max_target': self.max_target, 'waiting': self.waiting,
                'seconds': int(eventtime - self.started) if self.waiting else None,
                'seconds_left': self._left(now, target),
                'fan_speed': self.fan_speed, 'fault': self.fault}

def load_config(config):
    return ChamberHeat(config)
