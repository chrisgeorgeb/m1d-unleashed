# Put back the over-temperature cutoff of the bed and all heads, Sovol M1D.
# Version 1
#
# Klipper gives every control board the highest temperature that a heater may
# reach (max_temp), and the board shuts down above it. Sovol's heaters.py widens
# that limit to 99999 C at startup and never narrows it again. This sets it to
# max_temp plus a margin before the boards are set up. As a second line, it also
# compares the temperatures with the limits once a second in Klipper itself.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# the configuration has a [heater_limits] section (see heater_limits.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging, re

ABSOLUTE_ZERO = -273.15
CHECK_TIME = 1.
CHECK_COUNT = 3           # readings in a row above the limit before a shutdown
TEST_LIMIT = 40.
QUERY = re.compile(r'query_analog_in oid=(\d+) .*min_value=(\d+) max_value=(\d+)')

class HeaterLimits:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.margin = config.getfloat('margin', 10., minval=0., maxval=30.)
        self.test_head = config.getint('test_head', 0, minval=0, maxval=6)
        self.limits = {}      # name: cutoff temperature
        self.not_fitted = []
        self.failed = {}
        self.counts = {}
        self.pheaters = self.printer.load_object(config, 'heaters')
        # The boards are set up in klippy:connect, right after this event
        self.printer.register_event_handler("klippy:mcu_identify",
                                            self._set_limits)
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
        gcode = self.gcode = self.printer.lookup_object('gcode')
        gcode.register_command('HEATER_LIMITS', self.cmd_HEATER_LIMITS,
                               desc=self.cmd_HEATER_LIMITS_help)
    def _test_name(self):
        return 'Nozzle_%d' % (self.test_head,) if self.test_head else None
    def _is_not_fitted(self, heater):
        # The same rule as in Sovol's heaters.py
        index = getattr(heater, 'nozzle_idx', -1)
        sv = self.printer.lookup_object('save_variables', None)
        if index < 0 or sv is None:
            return False
        active = sv.get_status(None).get('variables', {}).get('active_nozzles')
        return bool(active and index < len(active) and not int(active[index]))
    def _set_limits(self):
        for name, heater in self.pheaters.heaters.items():
            try:
                max_temp = getattr(heater, 'orig_max_temp', heater.max_temp)
                limit = max_temp + self.margin
                if name == self._test_name():
                    limit = TEST_LIMIT
                if self._is_not_fitted(heater):
                    # An empty connector may read anything. Leave it as it is.
                    self.not_fitted.append(name)
                else:
                    # No lower limit, as in Sovol's code: a broken or unplugged
                    # sensor reads cold, and Klipper's heater check handles that.
                    heater.sensor.setup_minmax(ABSOLUTE_ZERO, limit)
                self.limits[name] = limit
            except Exception as e:
                # Never keep the printer from starting
                logging.exception("heater_limits: %s", name)
                self.failed[name] = str(e)
    def _board_limit(self, heater):
        # Look up what was really sent to the board, and turn it back into a
        # temperature. Returns None if that can't be told.
        try:
            sensor = heater.sensor
            adc = sensor.mcu_adc
            cmds = adc.get_mcu()._config_helper._init_cmds
            for cmd in cmds:
                m = QUERY.match(cmd)
                if m is None or int(m.group(1)) != adc._oid:
                    continue
                low, high = [int(v) * adc._inv_max_adc for v in m.group(2, 3)]
                if adc._range_check_count < 1:
                    return None
                temps = [sensor.adc_convert.calc_temp(min(max(v, .00001), .99999))
                         for v in (low, high)]
                return max(temps)
        except Exception:
            logging.exception("heater_limits: can't read back a limit")
        return None
    def _handle_ready(self):
        logging.info("heater_limits:\n%s", "\n".join(self._report()))
        reactor = self.printer.get_reactor()
        reactor.register_timer(self._check, reactor.monotonic() + CHECK_TIME)
        if self.test_head or self.failed:
            reactor.register_callback(self._warn, reactor.monotonic() + 5.)
    def _warn(self, eventtime):
        if self.failed:
            self.gcode.respond_info("Heater limits: NOT set for %s. Type"
                                    " HEATER_LIMITS for details."
                                    % (", ".join(sorted(self.failed)),))
        if self.test_head:
            self.gcode.respond_info(
                "Heater limits: TEST MODE, T%d shuts the printer down above"
                " %.0f C. Set test_head back to 0 before printing."
                % (self.test_head, TEST_LIMIT))
    def _check(self, eventtime):
        for name, limit in self.limits.items():
            if name == self._test_name():
                # The test is of the board's own limit
                continue
            heater = self.pheaters.heaters[name]
            temp = heater.get_temp(eventtime)[0]
            if getattr(heater, 'is_disabled_mode', False) or temp <= limit:
                self.counts[name] = 0
                continue
            self.counts[name] = self.counts.get(name, 0) + 1
            if self.counts[name] >= CHECK_COUNT:
                self.printer.invoke_shutdown(
                    "Heater %s is at %.0f C, above its limit of %.0f C"
                    % (name, temp, limit))
                return self.printer.get_reactor().NEVER
        return eventtime + CHECK_TIME
    def _report(self):
        lines = []
        for name in sorted(self.pheaters.heaters):
            if name in self.failed:
                lines.append("%s: NOT SET (%s)" % (name, self.failed[name]))
                continue
            limit = self.limits[name]
            if name in self.not_fitted:
                lines.append("%s: switched off, only checked by Klipper once it is"
                             " switched on again" % (name,))
                continue
            board = self._board_limit(self.pheaters.heaters[name])
            if board is None:
                text = "board NOT CONFIRMED"
            elif abs(board - limit) <= 3.:
                text = "board OK"
            else:
                text = "board has %.0f C, NOT OK" % (board,)
            lines.append("%s: shuts down above %.0f C, %s" % (name, limit, text))
        return lines
    cmd_HEATER_LIMITS_help = "Show at which temperature each heater shuts down"
    def cmd_HEATER_LIMITS(self, gcmd):
        gcmd.respond_info("\n".join(self._report()))
    def get_status(self, eventtime):
        return {'limits': dict(self.limits), 'failed': sorted(self.failed)}

def load_config(config):
    return HeaterLimits(config)
