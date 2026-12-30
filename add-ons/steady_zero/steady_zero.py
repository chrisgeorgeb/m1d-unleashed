# Check that T0's nozzle touch at print start can be trusted, for the Sovol M1D.
# Version 2
#
# The touch sets the zero height for every head. Sovol's code accepts it as soon as
# two touches in a row agree, so a slow drift, or something hard under the nozzle,
# passes. This looks at all touches, and at the bed sensor's reading at zero height,
# after Sovol's own measurement. It adds no moves and no time if they are fine.
#
# If the measurement is bad, a guide on the touchscreen and in Mainsail helps to clean
# the tip and the plate. Then it measures again, and the same print continues. The guide
# runs inside the Z_OFFSET_CALIBRATION command, so the print start waits for it.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# the configuration has a [steady_zero] section (see steady_zero.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging
import math

SPOT_SHIFT = 7.          # mm. The second measurement uses another spot
MAX_BED_TEMP = 75.       # the sensor's normal range is only known up to here
RAISE = 100.             # mm. Room for a hand and a brush below T0
HIGHEST = 340.           # mm
SOFTER = 20.             # C below the lowest temperature that the filament prints at:
                         # it is soft, but it does not drip
BRUSH_TEMP = 180.        # C, if that temperature is not known
HOLD_TEMP = 40.          # what a paused print cools the heads to
COOL_AFTER = 120.        # s, for the heads while they wait
TIP_WAIT = 600.          # s, for T0 while it is hot for the brush
NO_PRINT_WAIT = 600.     # s. Outside a print the guide ends after this time, because
                         # Klipper can't switch the heaters off while it is open
MEASURE_TIME = 40        # s, from logs
HEADS = ['extruder'] + ['Nozzle_%d' % (i,) for i in range(1, 7)]
TITLE = "Clean the tip of T0"
STEPS = ["Get the wire brush", "Heat T0", "Brush the T0 tip", "Wipe the plate",
         "Measure again"]
TOO_MANY = "probe more than ten times"    # Sovol's error if no two touches agree

class SteadyZero:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.enabled = config.getint('enabled', 1, minval=0, maxval=1)
        self.max_spread = config.getfloat('max_spread', 0.080, minval=0.03)
        self.min_frequency = config.getfloat('min_frequency', 5864000.,
                                             minval=0.)
        self.touches = []
        self.message = ''
        self.guide = None       # what the touchscreen shows
        self.last_guide = None
        self.answer = None
        self.cancelling = False # Klipper's own cancel or restart is on its way
        self.cooled = {}        # head: the temperature it had
        self.number = 0
        self.tries = 0
        self.guide_start = 0.
        self.ends_at = None
        self.pretend = 0        # test: call this many measurements bad
        self.measured = False
        self.zcal = self.probe = None
        self.base_cycle = self.base_touch = self.base_command = None
        self.gcode = self.printer.lookup_object('gcode')
        self.printer.register_event_handler("klippy:connect",
                                            self._handle_connect)
    def _handle_connect(self):
        if not self.enabled:
            return
        try:
            zcal = self.printer.lookup_object('z_offset_calibration')
            probe = self.printer.lookup_object(zcal.contact_probe_name)
            self.base_cycle = zcal._run_contact_probe_cycle
            self.base_touch = probe.run_contact_probe
            self.reference = (zcal.zconfig.getfloat('position_max')
                              - zcal.z_hop)
            zcal.endstop_x_pos + zcal.endstop_y_pos
        except Exception:
            # Never keep the printer from starting
            logging.exception("steady_zero: doesn't fit this Klipper, is off")
            return
        base = self.gcode.register_command('Z_OFFSET_CALIBRATION', None)
        if base is None:
            logging.warning("steady_zero: no Z_OFFSET_CALIBRATION, is off")
            return
        self.zcal, self.probe, self.base_command = zcal, probe, base
        zcal._run_contact_probe_cycle = self._cycle
        probe.run_contact_probe = self._touch
        self.gcode.register_command(
            'Z_OFFSET_CALIBRATION', self.cmd_Z_OFFSET_CALIBRATION,
            desc=getattr(zcal, 'cmd_Z_OFFSET_CALIBRATION_help', None))
        self.gcode.register_command(
            'STEADY_ZERO_ANSWER', self.cmd_STEADY_ZERO_ANSWER,
            desc="Answer the T0 cleaning guide: ANSWER=next or cancel")
        self.gcode.register_command(
            'STEADY_ZERO_TEST', self.cmd_STEADY_ZERO_TEST,
            desc="Try the T0 cleaning guide: FAIL=2 calls the next two height"
                 " measurements bad, FAIL=0 stops the test")
        webhooks = self.printer.lookup_object('webhooks')
        webhooks.register_endpoint('steady_zero/answer', self._handle_answer)
        # Commands wait until the guide is over, so look at them as they come in
        endpoints = getattr(webhooks, '_endpoints', {})
        for path, script in (('gcode/script', None),
                             ('pause_resume/cancel', 'CANCEL_PRINT'),
                             ('gcode/restart', 'RESTART'),
                             ('gcode/firmware_restart', 'FIRMWARE_RESTART')):
            if path in endpoints:
                endpoints[path] = self._listen(endpoints[path], script)
    # Answers
    def _listen(self, handler, script):
        def listen(web_request):
            if self.guide is not None:
                words = (script or web_request.get_str('script')).upper().split()
                if words and words[0] == 'STEADY_ZERO_ANSWER':
                    values = dict(w.split('=', 1) for w in words if '=' in w)
                    self._take(values.get('ANSWER', '').lower(),
                               values.get('QUESTION'))
                    return
                if words and words[0] in ('CANCEL_PRINT', 'RESTART',
                                          'FIRMWARE_RESTART'):
                    self._take('cancel')
                    self.cancelling = True
            handler(web_request)
        return listen
    def _take(self, answer, number=None):
        guide = self.guide
        if (guide is None or self.answer == 'cancel'
            or str(number or self.number) != str(self.number)):
            return False
        if answer != 'cancel' and (
                self.answer is not None
                or answer not in [b[0] for b in guide['buttons']]):
            return False
        self.answer = answer
        return True
    def _handle_answer(self, web_request):
        web_request.send({'accepted': self._take(
            web_request.get_str('answer').lower(),
            web_request.get('question', None))})
    def cmd_STEADY_ZERO_ANSWER(self, gcmd):
        # While the guide is open, _listen takes the answer before it gets here
        gcmd.respond_info("The T0 cleaning guide is not open")
    def cmd_STEADY_ZERO_TEST(self, gcmd):
        self.pretend = gcmd.get_int('FAIL', 2, minval=0, maxval=5)
        gcmd.respond_info(
            "Test: the next %d height measurements count as bad"
            % (self.pretend,) if self.pretend else "Test: off")
    # Listening in on Sovol's measurement
    def _cycle(self, *args, **kwargs):
        self.touches = []
        return self.base_cycle(*args, **kwargs)
    def _touch(self, *args, **kwargs):
        pos = self.base_touch(*args, **kwargs)
        self.touches.append(pos[2])
        return pos
    def _spread(self):
        # The height of the first touch becomes the reference for the others
        heights = self.touches[1:]
        if heights and abs(heights[0] - self.reference) < 1.:
            heights.append(self.reference)
        return max(heights) - min(heights) if len(heights) > 1 else 0.
    def _judge(self, gcmd):
        # Returns what is wrong, or an empty text
        if not self.touches:
            return ''
        spread = self._spread()
        try:
            frequency = float(self.probe.calibration.cal_freqs[-1])
        except Exception:
            logging.exception("steady_zero: no sensor reading")
            frequency = None
        logging.info("steady_zero: touches %s spread %.3f frequency %s",
                     ["%.3f" % (t,) for t in self.touches], spread, frequency)
        if spread > self.max_spread:
            return "the touches differ by %.2f mm" % (spread,)
        if (self.min_frequency and frequency is not None
            and gcmd.get_float('BED_TEMP', 65.) <= MAX_BED_TEMP
            and frequency < self.min_frequency):
            return ("the bed is too far away at zero height (sensor %.0f,"
                    " should be over %.0f)" % (frequency, self.min_frequency))
        gcmd.respond_info("T0 touch check: OK, %d touches within %.3f mm"
                          % (len(self.touches), spread))
        return ''
    def _printing(self):
        stats = self.printer.lookup_object('print_stats', None)
        if stats is None:
            return False
        now = self.printer.get_reactor().monotonic()
        return stats.get_status(now)['state'] == 'printing'
    def _other_spot(self):
        # Sovol picks a spot within 10 mm of a fixed point at each restart. Go to
        # the other side of that point, in case the plate is what's dirty.
        zcal = self.zcal
        x, y = zcal.config.getfloatlist("endstop_xy_position", count=2)
        zcal.endstop_x_pos = x + (-SPOT_SHIFT if zcal.endstop_x_pos > x
                                  else SPOT_SHIFT)
        zcal.endstop_y_pos = y + (-SPOT_SHIFT if zcal.endstop_y_pos > y
                                  else SPOT_SHIFT)
    def _measure(self, gcmd):
        # Returns what is wrong, or an empty text
        self.touches = []
        self.measured = False
        try:
            self.base_command(gcmd)
        except self.printer.command_error as e:
            if TOO_MANY not in str(e) or self.printer.is_shutdown():
                raise
            return "no two touches agree"
        self.measured = True
        problem = self._judge(gcmd)
        if self.pretend and self.touches:
            self.pretend -= 1
            problem = problem or "this is a test"
        return problem
    def cmd_Z_OFFSET_CALIBRATION(self, gcmd):
        self.message = ''
        problem = self._measure(gcmd)
        if not problem:
            return
        if self._printing():
            gcmd.respond_info("T0 touch check: %s. Cleaning T0 and measuring"
                              " again at another spot, about 2 minutes."
                              % (problem,))
            self._run("_STEADY_ZERO_CLEAN TEMP=%.0f"
                      % (gcmd.get_float('EXTRUDER_TEMP', 130.),))
            self._other_spot()
            problem = self._measure(gcmd)
            if not problem:
                return
        gcmd.respond_info("T0 touch check: NOT RELIABLE, %s. Follow the steps"
                          " to clean T0." % (problem,))
        self._clean_with_guide(gcmd, problem)
    # The guide
    def _run(self, script):
        self.gcode.run_script_from_command(script)
    def _in_print(self):
        sd = self.printer.lookup_object('virtual_sdcard', None)
        return sd is not None and bool(sd.is_cmd_from_sd())
    def _set_heater(self, name, target):
        self._run("SET_HEATER_TEMPERATURE HEATER=%s TARGET=%.1f"
                  % (name, target))
    def _heater(self, name):
        heaters = self.printer.lookup_object('heaters')
        if name not in heaters.heaters:
            return {'temperature': 0., 'target': 0.}
        return heaters.lookup_heater(name).get_status(self.reactor.monotonic())
    def _cool_heads(self, names):
        for name in names:
            target = self._heater(name)['target']
            if target > HOLD_TEMP:
                self.cooled.setdefault(name, target)
                self._set_heater(name, HOLD_TEMP)
    def _warm_heads(self):
        cooled, self.cooled = self.cooled, {}
        for name, target in cooled.items():
            self._set_heater(name, target)
    def _brush_temp(self):
        config = self.printer.lookup_object('user_config', None)
        try:
            lowest = config.get_status(self.reactor.monotonic())[
                'head_min_temp'].get(0)
        except Exception:
            lowest = None
        if not lowest:
            return BRUSH_TEMP
        return min(max(lowest - SOFTER, 160.), 230.)
    def _tell(self, reason):
        # For the part of Moonraker that passes reasons on to SimplyPrint
        try:
            self.printer.lookup_object('webhooks').call_remote_method(
                'bed_check_question', reason=reason)
        except self.printer.command_error:
            pass
    def _show(self, step, picture, text, buttons=()):
        self.number += 1
        self.ends_at = None
        if self.answer != 'cancel':
            self.answer = None
        self.guide = {
            'title': TITLE, 'step': step, 'steps': STEPS, 'text': text,
            'picture': picture, 'buttons': [list(b) for b in buttons],
            'in_print': self._in_print(), 'tries': self.tries,
            'question': self.number}
        respond = self.gcode.respond_raw
        respond("// action:prompt_begin %s. Step %d of %d: %s"
                % (TITLE, step, len(STEPS), STEPS[step - 1]))
        respond("// action:prompt_text " + text)
        cancel = "Cancel the print" if self._in_print() else "Stop"
        for i, (answer, label) in enumerate(
                self.guide['buttons'] + [['cancel', cancel]]):
            look = ('error' if answer in ('cancel', 'use_sure')
                    else 'primary' if not i else 'info')
            respond("// action:prompt_footer_button %s|STEADY_ZERO_ANSWER"
                    " ANSWER=%s QUESTION=%d|%s"
                    % (label, answer, self.number, look))
        respond("// action:prompt_show")
    def _check_stop(self):
        if self.printer.is_shutdown():
            raise self.gcode.error("T0 touch check: the printer has stopped")
        if self.answer == 'cancel':
            self._stop("stopped, as you asked")
    def _stop(self, why):
        # The error is what ends the macros that are running
        self.cooled = {}
        if self._in_print():
            self.printer.lookup_object('virtual_sdcard').do_cancel()
            if not self.cancelling:
                self.reactor.register_callback(self._finish_cancel)
        else:
            for name in HEADS:
                if self._heater(name)['target']:
                    self._set_heater(name, 0.)
        self._close(False, "The measurement stopped.")
        raise self.gcode.error("T0 touch check: %s. The height of T0 is not"
                               " measured." % (why,))
    def _finish_cancel(self, eventtime):
        # The normal clean-up. It waits until the print start has ended.
        try:
            self.gcode.run_script("CANCEL_PRINT")
        except self.printer.command_error:
            logging.exception("steady_zero: cancel")
    def _close(self, ok, text):
        if self.guide is None:
            return
        self.guide = None
        self.last_guide = {'time': self.reactor.monotonic(), 'ok': ok,
                           'text': text}
        self.gcode.respond_raw("// action:prompt_end")
        self._tell("")
        logging.info("steady_zero: guide ended, %s", text)
    def _wait(self, hot=False):
        # Waits for an answer. Returns None if T0 was hot and nobody came
        start = self.reactor.monotonic()
        while self.answer is None:
            now = self.reactor.monotonic()
            self._check_stop()
            if now > start + NO_PRINT_WAIT and not self._in_print():
                self._stop("nobody answered")
            if now > self.guide_start + COOL_AFTER:
                self._cool_heads(HEADS[1:] if hot else HEADS)
            if hot and now > start + TIP_WAIT:
                return None
            self.reactor.pause(now + .1)
        self._check_stop()
        return self.answer
    def _wait_temp(self, target, after=0):
        # Waits until T0 is hot or cool enough. "after" is for the step's own end
        first = temp = self._heater('extruder')['temperature']
        up = target > first
        start = self.reactor.monotonic()
        while temp < target - 3. if up else temp > target + 1.:
            now = self.reactor.monotonic()
            self._check_stop()
            took = now - start
            left = None
            if took > 4. and up and temp > first + 1.:
                left = (target - temp) * took / (temp - first)
            elif took > 4. and not up and 35. < temp < first - 1.:
                left = (took / math.log((first - 30.) / (temp - 30.))
                        * math.log((temp - 30.) / (target - 29.)))
            self.ends_at = None if left is None else now + left + after
            self.reactor.pause(now + .25)
            temp = self._heater('extruder')['temperature']
        self._check_stop()
    def _clean_with_guide(self, gcmd, problem):
        self.answer = None
        self.cancelling = False
        self.cooled = {}
        self.tries = 0
        self.guide_start = self.reactor.monotonic()
        try:
            toolhead = self.printer.lookup_object('toolhead')
            low = toolhead.get_position()[2]
            self._show(1, 'get', "The printer could not measure the height of T0."
                       " Old filament on the tip can cause this.",
                       [('next', "I have it")])
            if self._in_print():
                self._tell("T0 needs a clean tip. Get the wire brush. The print"
                           " start waits for you.")
            self._run("_STEADY_ZERO_REACH Z=%.3f"
                      % (max(low, min(low + RAISE, HIGHEST)),))
            while True:
                if self._get_brush(problem) == 'use':
                    text = "You use the height as it is."
                    break
                if not self._brush():
                    # T0 got cold. Start with the brush again
                    problem = None
                    continue
                self._show(5, 'bed', "T0 cools to %.0f C. Then the printer"
                           " measures the height again."
                           % (gcmd.get_float('EXTRUDER_TEMP', 130.),))
                self.cooled.pop('extruder', None)
                self._warm_heads()
                self._set_heater('extruder',
                                 gcmd.get_float('EXTRUDER_TEMP', 130.))
                self._wait_temp(gcmd.get_float('EXTRUDER_TEMP', 130.),
                                MEASURE_TIME)
                self._other_spot()
                self._run("_STEADY_ZERO_BACK X=%.3f Y=%.3f Z=%.3f"
                          % (self.zcal.endstop_x_pos, self.zcal.endstop_y_pos,
                             max(low, 10.)))
                self.ends_at = self.reactor.monotonic() + MEASURE_TIME
                self.tries += 1
                problem = self._measure(gcmd)
                self._check_stop()
                if not problem:
                    text = "T0 is measured."
                    break
                gcmd.respond_info("T0 touch check: still NOT RELIABLE, %s."
                                  % (problem,))
                low = toolhead.get_position()[2]
                self._run("_STEADY_ZERO_REACH Z=%.3f"
                          % (max(low, min(low + RAISE, HIGHEST)),))
            self.cooled.pop('extruder', None)
            self._warm_heads()
            self._leave_out_wait(self.guide_start)
            if self._in_print():
                text += " The print continues."
            gcmd.respond_info("T0 touch check: " + text)
            self._close(True, text)
        finally:
            # An error, for example of the sensor, ends the guide too
            self._close(False, "The measurement stopped.")
            self.cooled = {}
            self.ends_at = None
    def _get_brush(self, problem):
        if problem is None:
            self._show(1, 'get', "T0 is cool again, because nobody pressed Next."
                       " Get the wire brush.", [('next', "I have it")])
        elif self.tries:
            text = "The height of T0 is still not correct: %s." % (problem,)
            buttons = [('next', "Clean again")]
            if self.measured:
                buttons.append(('use', "Use this height"))
            while True:
                self._show(1, 'get', text + " Clean the tip and the plate again.",
                           buttons)
                if self._wait() == 'next':
                    return 'next'
                self._show(1, 'get', text + " The first layer can be bad. The tip"
                           " can scratch the plate.",
                           [('back', "Go back"), ('use_sure', "Use this height")])
                if self._wait() == 'use_sure':
                    return 'use'
        return self._wait()
    def _brush(self):
        # Returns False if T0 went cold because nobody came
        temp = self._brush_temp()
        self._show(2, 'heat', "T0 heats to %.0f C. Then old filament is soft."
                   % (temp,))
        self._set_heater('extruder', temp)
        self._wait_temp(temp)
        self._show(3, 'brush', "Brush the T0 tip until it is clean.",
                   [('next', "Next")])
        if self._wait(hot=True) is None:
            self._set_heater('extruder', HOLD_TEMP)
            return False
        # It can cool while you wipe
        self._show(4, 'wipe', "Wipe the middle of the plate. Remove all things"
                   " from the plate.", [('next', "Measure again")])
        self._set_heater('extruder', 130.)
        self._wait()
        return True
    def _leave_out_wait(self, began):
        # Sovol raises each head by 0.005 mm for every minute it has been hot,
        # also before the height is measured. The time of the guide must not
        # count, or it would raise the first layer.
        now = self.reactor.monotonic()
        adjust = self.printer.lookup_object('thermal_adjust', None)
        for data in getattr(adjust, 'heater_data', {}).values():
            start = data.get('creep_start_monotonic')
            if start is not None:
                data['creep_start_monotonic'] = min(
                    now, start + now - max(began, start))
    def get_status(self, eventtime):
        guide = self.guide
        if guide is not None:
            left = None
            if self.ends_at is not None:
                left = int(max(0., self.ends_at - eventtime))
            guide = dict(guide, seconds_left=left)
        return {'message': self.message, 'guide': guide,
                'last_guide': self.last_guide}

def load_config(config):
    return SteadyZero(config)
