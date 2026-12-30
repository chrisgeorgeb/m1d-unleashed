# Notices a head that is not in its dock, for the Sovol M1D. Version 1
#
#  * a live state for each head: fixed (T0), docked, carriage, missing, off, unknown
#  * a print that needs a missing head asks before anything heats or homes, and again
#    before a head change if a head was taken out during the print. The question goes
#    away by itself when the head is back
#  * a missing head that the print doesn't need only gives a message, and the head
#    changer leaves it out. Without that, Sovol's code stops at every head change with
#    "multiple slots empty", or drives to the empty dock
#  * outside a print, a change to a missing head is refused before anything moves
#
# T0 is fixed and has no dock sensor. The sensors see a head in its dock, not a head on
# the carriage: that one is remembered from the head changes, also over a restart.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if there
# is a [head_dock_check] section.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, os, re, subprocess, sys, tempfile, threading

HEADS = range(1, 7)
HEATERS = ['extruder'] + ['Nozzle_%d' % n for n in HEADS]
HOLD_TEMP = 40.
TICK = .1
START_WAIT = 3.         # the sensors report shortly after a start of Klipper
STEADY = .5             # a dock sensor counts after this time
LOCK_STEADY = 2.
SETTLE = 1.5            # after a head change, the sensors may still follow
SAVE_WAIT = 5.
READ_TIME = 60.
LIFT, CLEAR_Y = 5., 300.
# The first command of a print that heats, homes or changes a head
FIRST = ('M140', 'M190', 'M104', 'M109', 'G28', 'START_PRINT', 'PRINT_START',
         '_T_INNER')
# Everything that puts a head away or fetches one
CHANGES = ('_T_INNER', '_TOOL_CHANGE', 'NOZZLE_GRAB', 'NOZZLE_PLACE',
           '_GRAB_NOZZLE', '_PLACE_NOZZLE', 'GRAB_NOZZLE', 'PLACE_NOZZLE',
           'NOZZLE_TOGGLE_SWITCH')
HEAD_LINE = re.compile(rb'^(?:_T_INNER [^\n;]*?\bT=|T)([0-6])\b([^\n;]*)', re.M)

def names(heads):
    heads = ['T%d' % n for n in sorted(heads)]
    return " and ".join(filter(None, [", ".join(heads[:-1]), heads[-1]]))

def heads_in_file(name):
    # [head, 1 if the head map applies to it]
    import mmap
    with open(name, 'rb') as f:
        data = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        return sorted({(int(m[1]), 0 if b'MAP=0' in m[0] else 1)
                       for m in HEAD_LINE.finditer(data)})

class HeadDockCheck:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.cool_after = config.getfloat('cool_after', 120., minval=0.)
        self.go_after = config.getfloat('go_after', 5., minval=0.)
        self.save_file = os.path.join(os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file'])),
            'head_dock_check.saved')
        self.enabled = True
        self.carried = -1       # head on the carriage, 0 = none, -1 = not known
        self._read_saved()
        self.saved = self.wanted = (self.enabled, self.carried)
        self.wanted_at = 0.
        self.saving = None
        self.checked = False    # what was saved, against the sensors
        self.changer = None
        self.ready_at = None
        self.depth = 0          # inside a head change
        self.target = -1        # of that change
        self.before = set()     # docks that were empty when it began
        self.settle_until = 0.
        self.settling = False   # until the first look after that time
        self.seen = {}          # key: (value, since, the steady value before)
        self.heard = False      # a dock sensor has reported a head
        self.left_out = set()   # the user said: print without it
        self.told = set()
        self.armed = False      # a print has begun and was not looked at yet
        self.number = 0
        self.question = None
        self.cooled = {}
        self.cancelling = False
        register = self.gcode.register_command
        register('HEAD_DOCK_CHECK', self.cmd_HEAD_DOCK_CHECK,
                 desc="Heads not in their docks. ENABLE=0 or 1 to switch it")
        register('HEAD_DOCK_ANSWER', self.cmd_HEAD_DOCK_ANSWER,
                 desc="Answer the question about a head: ANSWER=continue,"
                 " carriage, without or cancel")
        self.printer.lookup_object('webhooks').register_endpoint(
            'head_dock_check/answer', self._handle_answer)
        handler = self.printer.register_event_handler
        handler("klippy:connect", self._connect)
        handler("klippy:ready", self._handle_ready)
        handler("virtual_sdcard:reset_file", self._new_file)

    # --- start ----------------------------------------------------------------
    def _connect(self):
        # Buttons in Mainsail send commands, and Cancel is one too. They would wait
        # until the print start is over, so look at them as they come in
        points = getattr(self.printer.lookup_object('webhooks'), '_endpoints', {})
        for path, script in (('gcode/script', None),
                             ('pause_resume/cancel', 'CANCEL_PRINT'),
                             ('gcode/restart', 'RESTART'),
                             ('gcode/firmware_restart', 'FIRMWARE_RESTART')):
            if path in points:
                points[path] = self._listen(points[path], script)
    def _handle_ready(self):
        changer = self.printer.lookup_object('nozzle_changer', None)
        if not (hasattr(changer, 'sensor_states')
                and hasattr(changer, '_get_all_states')):
            logging.warning("head_dock_check: this nozzle_changer is not known")
            return
        self.changer = changer
        self.base_states = changer._get_all_states
        changer._get_all_states = self._states_for_changer
        self.base_status = changer.get_status
        changer.get_status = self._status_of_changer
        handlers = self.gcode.ready_gcode_handlers
        for name in set(FIRST + CHANGES):
            if name in handlers:
                handlers[name] = self._wrap(name, handlers[name])
        for name in ('NOZZLE_CHECK_THERMISTOR', 'NOZZLE_PLAN'):
            if name in handlers:
                handlers[name] = self._wrap_target(handlers[name])
        self.ready_at = self.reactor.monotonic() + START_WAIT
        self.reactor.register_timer(self._tick, self.ready_at)
    def _wrap(self, name, base):
        first, change = name in FIRST, name in CHANGES
        def run(gcmd):
            if first and self.armed:
                self._print_starts(gcmd)
            if not change:
                return base(gcmd)
            if not self.depth:
                if name == '_T_INNER':
                    self._change_starts(gcmd)
                self.before = self._empty()
                self.target = -1
            if self.target < 0 and 'GRAB' in name:
                m = re.search(r'\b(?:TARGET_ID|NOZZLE_N|N|T)=([1-6])\b',
                              gcmd.get_commandline().upper())
                self.target = int(m.group(1)) if m else -1
            self.depth += 1
            try:
                base(gcmd)
            finally:
                self.depth -= 1
                if not self.depth:
                    self.settle_until = self.reactor.monotonic() + SETTLE
                    self.settling = True
                    self._follow_change()
        return run
    def _wrap_target(self, base):
        def run(gcmd):
            m = re.search(r'\bTARGET=([1-6])\b', gcmd.get_commandline().upper())
            if self.depth and m:
                self.target = int(m.group(1))
            base(gcmd)
        return run
    def _new_file(self):
        self.armed = True
        self.left_out, self.told = set(), set()

    # --- where each head is -----------------------------------------------------
    def _fitted(self):
        active = self.changer._get_active_nozzles()
        return [n for n in HEADS if active[n]]
    def _empty(self):
        # Docks without a head, as the sensors say it at this moment
        states = self.changer.sensor_states
        return {n for n in self._fitted() if not states.get(n, 0)}
    def _locked(self):
        return bool(self.changer.sensor_states.get('lock', 0))
    def _is_changing(self, now):
        return bool(self.depth) or self.settling or now < self.settle_until
    def _steady(self, now):
        # The same, without a sensor that only just changed. A change by the printer
        # itself counts at once: the next one may come within a second
        if self._is_changing(now):
            return self._empty(), self._locked()
        empty = {n for n in self._fitted() if self._old('%d' % n, now) == 0}
        return empty, self._old('lock', now) != 0
    def _old(self, key, now):
        value, since, last = self.seen.get(key, (None, 0., None))
        wait = LOCK_STEADY if key == 'lock' else STEADY
        return value if now >= since + wait else last
    def _look(self, now):
        states = self.changer.sensor_states
        self.heard = self.heard or any(states.get(n, 0) for n in HEADS)
        for key in list(HEADS) + ['lock']:
            value, name = int(bool(states.get(key, 0))), str(key)
            old = self.seen.get(name)
            if old is None or self._is_changing(now):
                self.seen[name] = (value, now - 10., value)
            elif old[0] != value:
                self.seen[name] = (value, now, self._old(name, now))
    def _follow_change(self):
        # Which head is on the carriage after a change, or what is seen of it so far
        empty, locked = self._empty(), self._locked()
        new, target = empty - self.before, self.target
        if locked and target in new:
            self.carried = target
        elif self.carried > 0 and self.carried not in empty:
            self.carried = 0
        elif self.carried < 0 and not empty:
            self.carried = 0
    def _tick(self, now):
        self._look(now)
        if self.depth:
            return now + TICK
        if now < self.settle_until or not self.heard:
            self._follow_change()
            return now + TICK
        self.settling = False
        empty, locked = self._steady(now)
        if not self.checked:
            # Klipper stopped in the seconds after a change, so this is out of date
            self.checked = True
            if self.carried > 0 and self.carried not in empty:
                self.carried = -1
        if self.carried > 0 and self.carried not in empty:
            self.carried = 0                # put in its dock by hand
        elif self.carried < 0:
            if not empty or not locked:
                self.carried = 0
            elif len(empty) == 1:
                self.carried = min(empty)   # as Sovol's code sees it
        self._save_later(now)
        self._tell_missing(self._missing(now))
        return now + TICK
    def _missing(self, now):
        if not self.heard:
            return set()        # six empty docks: the sensors don't report
        empty, locked = self._steady(now)
        return empty - {self.carried} if locked else empty
    def _is_sure(self, now):
        # Can none of the missing heads be on the carriage?
        empty, locked = self._steady(now)
        return not locked or self.carried in empty
    def _tell_missing(self, missing):
        if not self.enabled:
            return
        for n in sorted(missing - self.told):
            if self._print_state() in ('printing', 'paused'):
                self.gcode.respond_info("T%d is not in its dock. Put it back" % n)
        self.told = set(missing)

    # --- what the head changer gets to see ----------------------------------------
    def _ignored(self):
        if not self.enabled or self.changer is None or self.ready_at is None:
            return set()
        now = self.reactor.monotonic()
        if now < self.ready_at or not self.heard:
            return set()
        if self.depth:
            # A change only touches the old head and the new one
            if self.carried < 0:
                return set(self.left_out)
            if self.target > 0:
                return self._empty() - {self.carried, self.target}
        if self._is_sure(now):
            return self._missing(now)
        return self._missing(now) & self.left_out
    def _states_for_changer(self):
        states = self.base_states()
        for n in self._ignored():
            states[n] = 1
        return states
    def _status_of_changer(self, eventtime):
        status = self.base_status(eventtime)
        if not self.depth:
            # The macros that look for a head to use must see that it is missing
            for n in self._ignored():
                status['nozzle_%d_state' % n] = 0
        return status

    # --- which heads are needed -----------------------------------------------------
    def _status(self, name):
        obj = self.printer.lookup_object(name, None)
        return {} if obj is None else obj.get_status(self.reactor.monotonic())
    def _print_state(self):
        return self._status('print_stats').get('state', '')
    def _from_file(self):
        sd = self.printer.lookup_object('virtual_sdcard', None)
        return sd is not None and bool(sd.is_cmd_from_sd())
    def _physical(self, tool, mapped):
        # The same steps as Sovol's _T_INNER
        if not mapped:
            return tool
        sv = self._status('save_variables').get('variables', {})
        off = ('false', '0', 'none', '')
        mode = str(self._status('gcode_macro _global_var').get('print_mode', 0))
        least = 1 if mode in ('1', '2') else 0
        order = str(sv.get('map_nozzles', '0123456'))
        if (str(sv.get('map_nozzles_enabled', True)).lower() not in off
                and tool >= least and sorted(order) == list('0123456')
                and int(order[tool]) >= least):
            tool = int(order[tool])
        if (int(self._status('gcode_macro _T_INNER').get('runout_redirect', 0))
                and str(sv.get('continue_printing_nozzle_enabled', False)).lower()
                not in off + ('off',)
                and tool == int(sv.get('continue_printing_nozzle_src', 0))
                and least <= int(sv.get('continue_printing_nozzle_tgt', 0)) <= 6):
            tool = int(sv.get('continue_printing_nozzle_tgt', 0))
        return tool
    def _heads_of_print(self):
        # Read by a separate process: Klipper must not wait for a big file
        name = self._status('virtual_sdcard').get('file_path')
        script = os.path.abspath(__file__)
        try:
            with tempfile.TemporaryFile() as out:
                proc = subprocess.Popen(
                    ['nice', sys.executable, '-I', script, name], stdout=out,
                    stderr=subprocess.DEVNULL)
                end = self.reactor.monotonic() + READ_TIME
                while proc.poll() is None:
                    if (self.reactor.monotonic() > end
                            or self.printer.is_shutdown()):
                        proc.kill()
                    self.reactor.pause(self.reactor.monotonic() + .05)
                out.seek(0)
                found = json.loads(out.read().decode())
        except Exception:
            logging.exception("head_dock_check: can't read the print file")
            return None
        return {self._physical(tool, mapped) for tool, mapped in found} or {0}

    # --- the two moments to look ------------------------------------------------------
    def _print_starts(self, gcmd):
        if not self._from_file():
            return
        self.armed = False
        now = self.reactor.monotonic()
        if not self.enabled or self.changer is None:
            return
        while now < self.ready_at + TICK:
            now = self.reactor.pause(now + .1)
        missing = self._missing(now)
        if not missing:
            return
        needed = self._heads_of_print()
        if needed is None:
            needed = {0} | set(HEADS)
        self._settle(gcmd, needed, True)
    def _change_starts(self, gcmd):
        now = self.reactor.monotonic()
        if not self.enabled or self.changer is None or now < self.ready_at:
            return
        if self.settling:
            self._follow_change()
        text = gcmd.get_commandline().upper().split(';')[0]
        m = re.search(r'\bT=([0-6])\b', text)
        if m is None or not self._missing(now):
            return
        target = self._physical(int(m.group(1)), not re.search(r'\bMAP=0', text))
        if not target or not self._wrong({target}, now):
            return
        if self._from_file() and self._print_state() == 'printing':
            back = self._step_aside()
            self._settle(gcmd, {target}, False)
            back()
        elif target in self._missing(now) and self._is_sure(now):
            raise gcmd.error("T%d is not in its dock. Put it back, then try again."
                             % target)
    def _wrong(self, needed, now):
        # Heads that have to come back before the print can go on
        missing = self._missing(now) - self.left_out
        if not self._is_sure(now) and needed - {0}:
            return missing | (needed & self._missing(now))
        return missing & needed
    def _step_aside(self):
        toolhead = self.printer.lookup_object('toolhead')
        homed = toolhead.get_status(self.reactor.monotonic())
        if not {'x', 'y', 'z'} <= set(homed['homed_axes']):
            return lambda: None
        # A lift that blend_lift still owes is done first, so it is part of "here"
        toolhead.manual_move(toolhead.get_position()[:3], 10.)
        here = toolhead.get_position()[:3]
        up = max(here[2], min(here[2] + LIFT, homed['axis_maximum'][2] - 1.))
        toolhead.manual_move([None, None, up], 10.)
        if here[1] < CLEAR_Y:
            toolhead.manual_move([None, CLEAR_Y, None], 150.)
        toolhead.wait_moves()
        def back():
            toolhead.manual_move([here[0], here[1], None], 150.)
            toolhead.manual_move([None, None, here[2]], 10.)
        return back
    def _settle(self, gcmd, needed, at_start):
        # Comes back when the print can go on. Raises an error after Cancel
        try:
            again = False
            while 1:
                now = self.reactor.monotonic()
                wrong = self._wrong(needed, now)
                if not wrong:
                    break
                answer = self._ask(wrong, needed, at_start, again)
                again = answer == 'continue'
                if answer == 'cancel':
                    self._stop(gcmd)
                if answer == 'carriage':
                    self.carried = min(wrong)
                if answer == 'without':
                    self.left_out |= wrong
            spare = self._missing(now)
            if spare and at_start:
                gcmd.respond_info(
                    "%s %s not in %s. This print doesn't need %s, so it goes on" % (
                        names(spare), "is" if len(spare) == 1 else "are",
                        "its dock" if len(spare) == 1 else "their docks",
                        "it" if len(spare) == 1 else "them"))
            self._warm_heads(at_start)
        finally:
            self.cooled = {}
            if self.question is not None:
                self.question = None
                self.gcode.respond_raw("// action:prompt_end")
                self._tell_simplyprint("")

    # --- the question -------------------------------------------------------------------
    def _words(self, wrong, needed, at_start, again):
        one, now = len(wrong) == 1, self.reactor.monotonic()
        who, its = names(wrong), "its dock" if one else "their docks"
        title = "%s %s not in %s" % (who, "is" if one else "are", its)
        text = "Put %s back, then touch Continue." % ("it" if one else "them")
        if again:
            text = "Continue doesn't work yet: the dock sensor doesn't see %s. %s" % (
                "it" if one else "them", text)
        answers = [['continue', "Continue"]]
        if one and not self._is_sure(now):
            answers.append(['carriage', "%s is on the carriage" % who])
        if not wrong & needed:
            answers.append(['without', "Print without %s" % who])
        answers.append(['cancel', "Cancel the print"])
        return title, text, answers
    def _show(self, question):
        respond = self.gcode.respond_raw
        respond("// action:prompt_begin " + question['title'])
        respond("// action:prompt_text " + question['text'])
        for answer, label in question['answers']:
            respond("// action:prompt_footer_button %s|HEAD_DOCK_ANSWER ANSWER=%s"
                    " QUESTION=%d|%s" % (
                        label, answer, question['number'],
                        {'continue': 'primary', 'cancel': 'error'}.get(
                            answer, 'info')))
        respond("// action:prompt_show")
    def _ask(self, wrong, needed, at_start, again):
        self.number += 1
        title, text, answers = self._words(wrong, needed, at_start, again)
        now = self.reactor.monotonic()
        old = self.question
        self.question = question = {
            'number': self.number, 'answer': None, 'title': title, 'text': text,
            'answers': answers, 'heads': sorted(wrong), 'at_start': at_start,
            'since': old['since'] if old else now, 'back_at': None,
            'cancelling': False}
        self._show(question)
        self._tell_simplyprint("%s. %s" % (title, text))
        while question['answer'] is None:
            if self.printer.is_shutdown():
                raise self.gcode.error("The printer has stopped")
            now = self.reactor.monotonic()
            still = self._wrong(needed, now)
            if still and still != wrong:
                return 'changed'
            if still:
                if question['back_at'] is not None:
                    question['back_at'] = None
                    question['title'], question['text'] = title, text
                    self._show(question)
            elif question['back_at'] is None:
                question['back_at'] = now
                question['title'] = "%s %s back" % (
                    names(wrong), "is" if len(wrong) == 1 else "are")
                question['text'] = "The print goes on in %.0f seconds." % (
                    self.go_after)
                self._show(question)
            elif now >= question['back_at'] + self.go_after:
                question['answer'] = 'back'
                break
            if now > question['since'] + self.cool_after:
                self._cool_heads(now)
            self.reactor.pause(now + TICK)
        if question['answer'] == 'continue':
            # The head may have clicked in at the same moment
            end = self.reactor.monotonic() + STEADY + 2 * TICK
            while self._wrong(needed, self.reactor.monotonic()):
                now = self.reactor.monotonic()
                if now > end:
                    break
                self.reactor.pause(now + TICK)
        logging.info("head_dock_check: %s: %s after %.0f s", title,
                     question['answer'],
                     self.reactor.monotonic() - question['since'])
        self.cancelling = question['cancelling']
        return question['answer']
    def _tell_simplyprint(self, reason):
        # simplyprint_reason version 2 passes on any text that comes this way
        try:
            self.printer.lookup_object('webhooks').call_remote_method(
                'bed_check_question', reason=reason)
        except self.printer.command_error:
            pass
    def _answer(self, answer, number=None):
        question = self.question
        if (question is None or question['answer'] is not None
                or answer not in [a for a, label in question['answers']]
                or str(number or question['number']) != str(question['number'])):
            return False
        question['answer'] = answer
        return True
    def _handle_answer(self, web_request):
        web_request.send({'accepted': self._answer(
            web_request.get_str('answer').lower(),
            web_request.get('question', None))})
    def _listen(self, handler, script):
        def listen(web_request):
            if self.question is not None:
                text = script or web_request.get_str('script')
                words = text.upper().split()
                if words and words[0] == 'HEAD_DOCK_ANSWER':
                    values = dict(w.split('=', 1) for w in words if '=' in w)
                    self._answer(values.get('ANSWER', '').lower(),
                                 values.get('QUESTION'))
                    return
                if words and words[0] in ('CANCEL_PRINT', 'RESTART',
                                          'FIRMWARE_RESTART'):
                    if self._answer('cancel'):
                        self.question['cancelling'] = True
            handler(web_request)
        return listen
    def cmd_HEAD_DOCK_ANSWER(self, gcmd):
        # While a question is open, _listen takes the answer before it gets here
        gcmd.respond_info("There is no open question about a head")
    def _cool_heads(self, now):
        heaters = self.printer.lookup_object('heaters').heaters
        for name in HEATERS:
            if name in self.cooled or name not in heaters:
                continue
            target = heaters[name].get_status(now)['target']
            if target > HOLD_TEMP:
                self.cooled[name] = target
                self._run("SET_HEATER_TEMPERATURE HEATER=%s TARGET=%.1f"
                          % (name, HOLD_TEMP))
    def _warm_heads(self, at_start):
        for name, target in self.cooled.items():
            self._run("SET_HEATER_TEMPERATURE HEATER=%s TARGET=%.1f"
                      % (name, target))
        for name, target in self.cooled.items():
            if not at_start:
                self._run('TEMPERATURE_WAIT SENSOR="%s" MINIMUM=%.1f' % (
                    name if name == 'extruder' else 'heater_generic ' + name,
                    target - 5.))
    def _run(self, script):
        self.gcode.run_script_from_command(script)
    def _stop(self, gcmd):
        self.printer.lookup_object('virtual_sdcard').do_cancel()
        if not self.cancelling:
            self.reactor.register_callback(self._finish_cancel)
        raise gcmd.error("The print is cancelled, as you asked.")
    def _finish_cancel(self, eventtime):
        # The normal clean-up. It waits until the running command has ended
        try:
            self.gcode.run_script("CANCEL_PRINT")
        except self.printer.command_error:
            logging.exception("head_dock_check: cancel")

    # --- the option, and what is remembered ----------------------------------------------
    def cmd_HEAD_DOCK_CHECK(self, gcmd):
        enable = gcmd.get_int('ENABLE', None, minval=0, maxval=1)
        if enable is not None:
            self.enabled = bool(enable)
            self._save_later(self.reactor.monotonic())
        status = self.get_status(self.reactor.monotonic())
        gcmd.respond_info("Dock check: %s\n%s" % (
            "on" if self.enabled else "off", "\n".join(
                "T%d: %s" % (n, {
                    'fixed': "fixed, it has no dock", 'docked': "in its dock",
                    'carriage': "on the carriage", 'missing': "not in its dock",
                    'off': "switched off in the settings"}.get(s, "not known yet"))
                for n, s in enumerate(status['heads']))))
    def _read_saved(self):
        try:
            with open(self.save_file) as f:
                saved = json.load(f)
            carried = int(saved.get('carried', -1))
            self.enabled = bool(saved.get('enabled', True))
            self.carried = carried if -1 <= carried <= 6 else -1
        except FileNotFoundError:
            pass
        except Exception:
            logging.exception("head_dock_check: can't read what was saved")
    def _save_later(self, now):
        # Not at every head change of a print, and never while Klipper waits for it
        value = (self.enabled, self.carried)
        if value != self.wanted:
            self.wanted, self.wanted_at = value, now
        if (self.wanted == self.saved or now < self.wanted_at + SAVE_WAIT
                and self.wanted[0] == self.saved[0]
                or self.saving is not None and self.saving.is_alive()):
            return
        self.saved = value
        self.saving = threading.Thread(target=self._write, args=value, daemon=True)
        self.saving.start()
    def _write(self, enabled, carried):
        try:
            with open(self.save_file + '.new', 'w') as f:
                json.dump({'enabled': enabled, 'carried': carried}, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(self.save_file + '.new', self.save_file)
        except OSError:
            logging.exception("head_dock_check: can't save")
    def get_status(self, eventtime):
        now = self.reactor.monotonic()
        known = self.heard and now >= self.ready_at
        busy = self._is_changing(now)
        heads, missing = ['fixed'] + ['unknown'] * 6, set()
        if known:
            fitted = self._fitted()
            if busy:
                empty = self._empty()
                held = {self.target} if self.target in empty else {self.carried}
                missing = empty - {self.carried, self.target}
            else:
                empty, locked = self._steady(now)
                missing = self._missing(now)
                held = {self.carried}
            for n in HEADS:
                heads[n] = ('off' if n not in fitted else
                            'missing' if n in missing else
                            'carriage' if n in empty and n in held else 'docked')
        question = self.question or {}
        back_at = question.get('back_at')
        return {
            'enabled': self.enabled, 'heads': heads, 'missing': sorted(missing),
            'carried': self.carried, 'changing': busy,
            'state': 'asking' if question else 'idle',
            'question': self.number, 'title': question.get('title', ""),
            'text': question.get('text', ""),
            'answers': question.get('answers', []),
            'asked_for': question.get('heads', []),
            'at_start': question.get('at_start', False),
            'waiting': int(now - question['since']) if question else 0,
            'goes_on_in': -1 if back_at is None else max(
                0, int(back_at + self.go_after - now + .99)),
            'heads_cooled': bool(self.cooled)}

def load_config(config):
    return HeadDockCheck(config)

if __name__ == '__main__':
    print(json.dumps(heads_in_file(sys.argv[1])))
