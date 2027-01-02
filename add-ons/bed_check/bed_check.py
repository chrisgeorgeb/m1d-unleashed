# Is the bed clear? Sovol M1D, version 10.
#
# Replaces Sovol's foreign object detection. Before a print it takes one photo with the
# printer's light on. A small network marks the plate and what lies on it. At first it
# asks at each print start and learns from the answer. When it was right often enough,
# it asks only if it sees something or is not sure. No build plate is ever stored.
#
# It never cancels a print by itself. If nobody answers and the bed looks clear, a print
# starts after 2 minutes. If it sees something or is not sure, it waits: nothing moves,
# the bed stays warm and the heads cool to 40 C, as in a paused print.
#
# What it learns is a few hundred numbers for each answer, never a photo. Everything
# runs on the printer. No picture is sent anywhere.
#
# The answer comes in through Klipper's API, because a command would wait in line behind
# the check: POST /printer/bed_check/answer with question=NUMBER and
# answer=clear, object, done or stop. Settings: FOREIGN_OBJECT_DETECTION.
#
# This one file has two parts:
#  - Klipper loads it for the [bed_check] section (settings in bed_check.cfg)
#  - Klipper starts it a second time as a separate program, which takes the photos,
#    looks at them and learns, so that Klipper itself never waits for that
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

CLEAR_HEIGHT = 60.0     # mm. The camera sees the whole bed here
SMALL_HEIGHT = 100.0    # mm. Small things show better here, where the camera sees more
                        # of their top. Without an object a check looks from both
SMALL_RANGE = (80., 110.)   # a look in this range counts as one from there
# From higher up the camera doesn't see the front of the bed. It does see the top of
# things that reach to within about 65 mm of the nozzle, so it is safe to go down this
# far after a look, and then to look again.
STEP_DOWN = 55.0        # mm
LOOKS = 8               # at most, for one check
LIFT_SPEED = 10.0       # mm/s, the same as Sovol
HEADS = ['extruder'] + ['Nozzle_%d' % (i,) for i in range(1, 7)]
NO_PRINT_WAIT = 600.    # s. Outside a print the question ends after this time
HOLD_TEMP = 40.         # what a paused print cools the heads to
CLEAR, OBJECT = .35, .65    # below: it looks clear. above: something is there
UNSURE = .5             # what a photo gets at least if it can't show that the bed is clear
SURE = .9               # an answer against a guess this sure gets a second look
QUICK = 2.              # s. It doesn't learn from an answer that came faster
SAID_HOLDS = 1800.      # s. So long it believes a person who said that the bed is empty
SAID_MOST = 7200.       # s. Each clear look gives it that time again, at most so long
SAID_PRINT = 300.       # s. And for the start of a print, once
NEEDED = 30             # answers before it can stop asking
RIGHT = 20              # and so many guesses in a row must be right
PARTS = 5               # and so many finished parts seen, without a miss
KINDS = {               # for each kind of question: title, text, the two answers
    'clear': ("Is the bed clear?", "Look at the bed.", 'clear', 'object'),
    'again': ("Look again", "The printer sees something here.", 'clear', 'object'),
    'remove': ("Clear the bed", "Take the object off.", 'done', 'stop'),
    'step': ("First training", "", 'done', 'stop')}
LABELS = {'clear': "Bed is clear", 'object': "Something is there", 'done': "Done",
          'stop': "Stop"}
STEPS = [("Clear the bed", "Empty the bed", 0),
         ("Put 3 small items on it", "Use a light, a dark and a coloured item", 1),
         ("Move the items", "Put each item in a new place", 1),
         ("Room light on or off", "Change the light in the room", 1),
         ("Take the items off", "Empty the bed again", 0)]


class BedCheck:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.url = config.get(
            'snapshot_url', "http://localhost:8080/?action=snapshot")
        self.light = config.get('light', 'main_led')
        self.timeout = config.getfloat('timeout', 60., above=5.)
        self.cool_after = config.getfloat('cool_after', 120., minval=0.)
        self.start_alone = config.getfloat('start_alone', 120., minval=0.)
        self.keep_photos = config.getint('keep_photos', 0, minval=0)
        self.photo_dir = os.path.expanduser(
            config.get('photo_dir', "~/printer_data/logs/bed_check"))
        self.data = os.path.expanduser(
            config.get('data', "~/printer_data/bed_check"))
        self.script = os.path.abspath(__file__)
        if self.script.endswith('.pyc'):
            self.script = self.script[:-1]
        self.saved = {'on': False, 'always_ask': False, 'answers': [], 'parts': [],
                      'trained': False}
        try:
            with open(os.path.join(self.data, "state.json")) as f:
                self.saved.update(json.load(f))
        except (OSError, ValueError):
            pass
        self.helper = None      # the program that takes the photos and looks at them
        self.busy = False
        self.training = None    # the step of the first training, 1 to 5
        self.leave = False      # a print start waits for the end of the training
        self.number = 0         # of the last question
        self.question = None    # the open one
        self.late = None        # takes an answer while it looks, with no question open
        self.cancelling = False # Klipper's own cancel or restart is on its way
        self.passed_at = None
        self.said_at = None     # when a person said last that the bed is empty
        self.seen_at = 0.       # when the camera agreed last
        self.said_print = False # that page starts a print now, and it is not used yet
        self.cooled = {}        # head: the temperature it had
        self.trail = []         # the looks of this check, from high to low
        self.error = ""
        self.was = ""           # print_stats state
        self.complete_at = None
        for name, handler, desc in (
                ('BED_CHECK', self.cmd_BED_CHECK,
                 "Look at the bed and ask if it is clear (runs before homing)"),
                ('BED_IS_CLEAR', self.cmd_BED_IS_CLEAR,
                 "A person has just said that the bed is empty"),
                ('BED_CHECK_TEST', self.cmd_BED_CHECK_TEST,
                 "Look at the bed now. Nothing moves, nothing is asked"),
                ('BED_CHECK_TRAIN', self.cmd_BED_CHECK_TRAIN,
                 "First training of the foreign object detection"),
                ('BED_CHECK_SET', self.cmd_BED_CHECK_SET,
                 "ENABLE=0 or 1, ALWAYS_ASK=0 or 1, FORGET=1"),
                ('BED_CHECK_ANSWER', self.cmd_BED_CHECK_ANSWER,
                 "Answer the bed check: ANSWER=clear, object, done or stop")):
            self.gcode.register_command(name, handler, desc=desc)
        self.printer.lookup_object('webhooks').register_endpoint(
            'bed_check/answer', self._handle_answer)
        self.printer.register_event_handler("klippy:connect", self._connect)
        self.printer.register_event_handler("klippy:ready", self._ready)

    # Mainsail's buttons send commands, and Cancel is one too. They would all wait
    # until the check is over, so look at them as they come in.
    def _connect(self):
        endpoints = getattr(
            self.printer.lookup_object('webhooks'), '_endpoints', {})
        for path, script in (('gcode/script', None),
                             ('pause_resume/cancel', 'CANCEL_PRINT'),
                             ('gcode/restart', 'RESTART'),
                             ('gcode/firmware_restart', 'FIRMWARE_RESTART')):
            if path in endpoints:
                endpoints[path] = self._listen(endpoints[path], script)

    def _listen(self, handler, script):
        def listen(web_request):
            if (self.question or self.late) is not None:
                text = script or web_request.get_str('script')
                words = text.upper().split()
                if words and words[0] == 'BED_CHECK_ANSWER':
                    values = dict(w.split('=', 1) for w in words if '=' in w)
                    self._answer(values.get('ANSWER', '').lower(),
                                 values.get('QUESTION'))
                    return
                if words and words[0] in ('CANCEL_PRINT', 'RESTART',
                                          'FIRMWARE_RESTART'):
                    question = self.question or self.late
                    if self._answer('stop', force=True):
                        question['cancelling'] = True
            handler(web_request)
        return listen

    def _ready(self):
        self.reactor.register_timer(self._watch, self.reactor.monotonic() + 5.)

    # --- what it knows --------------------------------------------------------
    def _save(self):
        self.saved['answers'] = self.saved['answers'][-200:]
        self.saved['parts'] = self.saved['parts'][-50:]
        path = os.path.join(self.data, "state.json")
        try:
            os.makedirs(self.data, exist_ok=True)
            with open(path + ".new", 'w') as f:
                json.dump(self.saved, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(path + ".new", path)
        except OSError:
            logging.exception("bed_check: save")

    def _mode(self):
        if not self.saved['on']:
            return 'off'
        answers, parts = self.saved['answers'], self.saved['parts']
        if (len(answers) >= NEEDED and all(answers[-RIGHT:])
                and len(parts) >= PARTS and all(parts[-PARTS:])):
            return 'ready'
        return 'learning'

    def _count(self, guess, answer):
        # One line for each print start that was answered: was the guess right?
        self.saved['answers'].append(int(guess == answer))
        self._save()

    # --- photos, in a separate program ---------------------------------------
    # It stays open during a check, because Python and OpenCV need a second to start.
    def _program(self, *args, timeout=None):
        end = self.reactor.monotonic() + (timeout or self.timeout)
        try:
            if self.helper is None or self.helper.poll() is not None:
                self._start_helper()
            self.helper.stdin.write((json.dumps(list(args))
                                     + "\n").encode())
            text = b""
            while True:
                try:
                    part = os.read(self.helper.stdout.fileno(), 65536)
                    if not part:
                        break           # it has ended
                    text += part
                except BlockingIOError:
                    pass
                for line in text.split(b"\n")[:-1]:
                    if line.startswith(b"BED_CHECK_RESULT "):
                        return json.loads(line.split(b" ", 1)[1].decode())
                now = self.reactor.monotonic()
                if now > end or self.printer.is_shutdown():
                    self._end_helper()
                    return {'error': "it took too long"}
                self.reactor.pause(now + .03)
        except (OSError, ValueError):
            logging.exception("bed_check: helper")
            text = b""
        logging.info("bed_check: no result:\n%s",
                     text[-3000:].decode(errors='replace'))
        self._end_helper()
        return {'error': "the detection program failed, see klippy.log"}

    def _start_helper(self):
        cmd = [sys.executable, self.script, 'serve', self.data, self.photo_dir,
               str(self.keep_photos)]
        if os.path.exists("/usr/bin/taskset"):
            cmd = ["/usr/bin/taskset", "-c", "3"] + cmd
        self.helper = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, bufsize=0)
        os.set_blocking(self.helper.stdout.fileno(), False)

    def _end_helper(self):
        helper, self.helper = self.helper, None
        if helper is not None:
            helper.kill()
            helper.wait()
            helper.stdin.close()
            helper.stdout.close()

    def _look(self, height=-1.):
        # One photo with the light on, and what it shows
        folder = tempfile.mkdtemp(prefix="bed_check_")
        try:
            for i in range(2):
                changed = self._light_now() < .5
                if changed:
                    self._light(1.)
                    self._light_now()
                path = os.path.join(folder, "lit.jpg")
                res = self._program('take', self.url, path, int(changed))
                if res.get('error'):
                    return res
                if self._light_now() >= .5:     # nobody used the light meanwhile
                    break
            res = self._program('look', path, height)
            if changed and self._light_now() < .5 and res.get('plate'):
                res.update(p=max(res['p'], UNSURE), doubt="the light is off")
            return res
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    # --- light ----------------------------------------------------------------
    # SET_PIN only queues a change. The light's reported value follows a moment
    # later, so wait for that before believing it.
    def _light_now(self):
        pin = self.printer.lookup_object('output_pin ' + self.light, None)
        if pin is None:
            return 0.
        self.printer.lookup_object('toolhead').wait_moves()
        queue = getattr(pin, 'gcrq', None)
        end = self.reactor.monotonic() + 3.
        while queue is not None:
            now = self.reactor.monotonic()
            if not queue.rqueue or now > end or self.printer.is_shutdown():
                break
            self.reactor.pause(now + .05)
        return pin.get_status(self.reactor.monotonic()).get('value') or 0.

    def _light(self, value):
        self.gcode.run_script_from_command(
            "SET_PIN PIN=%s VALUE=%.4f" % (self.light, value))

    def _with_light(self, work):
        # Put the light back as it was after, whatever happens
        before = self._light_now()
        try:
            return work()
        finally:
            self._end_helper()
            if not self.printer.is_shutdown() and self._light_now() != before:
                self._light(before)

    # --- height ---------------------------------------------------------------
    def _move(self, height, target, homed):
        toolhead = self.printer.lookup_object('toolhead')
        if not homed:
            # Z isn't homed. Allow this one move, then take the permission back, so
            # that nothing later can believe the measured height. X and Y stay as is.
            pos = toolhead.get_position()
            pos[2] = height
            toolhead.set_position(pos, homing_axes="z")
        try:
            toolhead.manual_move([None, None, target], LIFT_SPEED)
            toolhead.wait_moves()
        finally:
            if not homed:
                toolhead.get_kinematics().clear_homing_state("z")

    def _check(self, clear=False):
        # CLEAR: somebody has just said that nothing is on the bed
        toolhead = self.printer.lookup_object('toolhead')
        toolhead.wait_moves()
        homed = 'z' in toolhead.get_status(
            self.reactor.monotonic())['homed_axes']
        res = self._look(toolhead.get_position()[2] if homed else -1.)
        self.trail = [res]
        if res.get('error'):
            return res
        # If Z isn't homed, the plate in the first photo shows the height
        height = toolhead.get_position()[2] if homed else res['height']
        near, seen = (2. if homed else 12.), set()
        best = res
        while height >= 0. and res['plate']:
            if height >= CLEAR_HEIGHT - near:
                if SMALL_RANGE[0] <= height <= SMALL_RANGE[1]:
                    seen.add(SMALL_HEIGHT)
                elif height <= CLEAR_HEIGHT + near:
                    seen.add(CLEAR_HEIGHT)
                if height > SMALL_RANGE[1] or best['height'] > SMALL_RANGE[1] \
                        or best['height'] < CLEAR_HEIGHT - near or res['p'] >= best['p']:
                    best = res
                if res['p'] > OBJECT and not clear:
                    break
            if (len(self.trail) >= LOOKS or self.late is not None
                    and self.late['answer'] in ('object', 'stop')):
                break
            # Down to 60 mm is always free, and from closer the camera sees the plate too
            # flat to be sure. Up only as far as the photo shows
            if height > SMALL_RANGE[1]:
                target = max(SMALL_HEIGHT, height - STEP_DOWN)
            elif SMALL_HEIGHT not in seen:
                target = SMALL_HEIGHT
            elif CLEAR_HEIGHT not in seen:
                target = max(CLEAR_HEIGHT, height - STEP_DOWN)
            else:
                break
            self._move(height, target, homed)
            height = target
            res = self._look(height if homed else -1.)
            self.trail.append(res)
            if res.get('error') or not res.get('plate'):
                return res
            if not homed and res['height'] < 0.:
                break
        # The look with the most doubt decides
        return best

    def _check_open(self, answers=()):
        # A cancel counts at once, also while it looks. After a question that nobody
        # answered in time its answers count too
        self.late = late = {'number': self.number, 'answers': list(answers),
                            'answer': None, 'cancelling': False}
        try:
            res = self._with_light(self._check)
        finally:
            self.late = None
            if answers:
                self._close()
        self.cancelling = late['cancelling']
        return res, late['answer']

    def _guess(self, res):
        if res.get('error') or not res.get('plate'):
            return 'unsure'
        return ('clear' if res['p'] < CLEAR else
                'object' if res['p'] > OBJECT else 'unsure')

    # --- the question ---------------------------------------------------------
    def _in_print(self):
        sd = self.printer.lookup_object('virtual_sdcard', None)
        return sd is not None and bool(sd.is_cmd_from_sd())

    def _answer(self, answer, number=None, force=False):
        question = self.question or self.late
        if (question is None or question['answer'] is not None
                or (answer not in question['answers'] + ['stop']
                    # a touch on this button can come a moment too late
                    and not (answer == 'clear' and self.late and self.late['answers']))
                or (not force and str(number) != str(question['number']))):
            return False
        question['answer'] = answer
        return True

    def _handle_answer(self, web_request):
        answer = web_request.get_str('answer').lower()
        number = web_request.get('question', None)
        if answer in ('continue', 'again'):     # screens up to 53 send this by themselves
            web_request.send({'accepted': False})
            return
        if not self._answer(answer, number):
            raise web_request.error("The bed check has no open question %s with the "
                                    "answer %s" % (number, answer))
        web_request.send({'accepted': True})

    def cmd_BED_CHECK_ANSWER(self, gcmd):
        # While a question is open, _listen takes the answer before it gets here
        gcmd.respond_info("The bed check has no open question")

    def _tell(self, reason):
        # For the part of Moonraker that passes reasons on to SimplyPrint
        try:
            self.printer.lookup_object('webhooks').call_remote_method(
                'bed_check_question', reason=reason)
        except self.printer.command_error:
            pass

    def _close(self):
        self.gcode.respond_raw("// action:prompt_end")
        self._tell("")

    def _ask(self, kind, res, title=None, text=None, limit=None):
        # LIMIT: after so many seconds the answer is 'nobody'
        self.number += 1
        words = KINDS[kind]
        if kind == 'step':      # it can tell a person to put something on the bed
            self._say(False)
        title, text = title or words[0], text or words[1]
        self.question = question = {
            'number': self.number, 'answer': None, 'kind': kind, 'title': title,
            'text': text, 'answers': list(words[2:]), 'guess': self._guess(res),
            'photo': res.get('photo') or "", 'size': res.get('size') or [0, 0],
            'spots': res.get('spots') or [], 'error': res.get('error') or "",
            'asked_at': time.time(), 'since': self.reactor.monotonic(),
            'limit': limit, 'cancelling': False}
        respond = self.gcode.respond_raw
        respond("// action:prompt_begin " + title)
        respond("// action:prompt_text " + text)
        for answer, look in zip(question['answers'], ('primary', 'info')):
            respond("// action:prompt_footer_button %s|BED_CHECK_ANSWER "
                    "ANSWER=%s QUESTION=%d|%s"
                    % (LABELS[answer], answer, self.number, look))
        respond("// action:prompt_show")
        self._tell("%s %s" % (title, text))
        try:
            while question['answer'] is None:
                if self.printer.is_shutdown():
                    raise self.gcode.error("Bed check: the printer has stopped")
                if kind == 'step' and self._must_leave():
                    question['answer'] = 'stop'
                    break
                now = self.reactor.monotonic()
                if (now > question['since'] + NO_PRINT_WAIT
                        and not self._in_print()):
                    question['answer'] = 'late'
                    break
                if limit is not None and now > question['since'] + limit:
                    question['answer'] = 'nobody'
                    break
                if (kind != 'step'      # other pages may heat a head meanwhile
                        and now > question['since'] + self.cool_after):
                    self._cool_heads(now)
                self.reactor.pause(now + .1)
        finally:
            self.question = None
            if question['answer'] != 'nobody':  # else it still takes an answer
                self._close()
        seconds = self.reactor.monotonic() - question['since']
        logging.info("bed_check: question %d %s, guess %s %.2f: %s after %.1f s",
                     self.number, kind, question['guess'], res.get('p', -1.),
                     question['answer'], seconds)
        self.cancelling = question['cancelling']
        return question['answer'], seconds

    def _cool_heads(self, now):
        heaters = self.printer.lookup_object('heaters')
        for name in HEADS:
            if name in self.cooled or name not in heaters.heaters:
                continue
            target = heaters.lookup_heater(name).get_status(now)['target']
            if target > HOLD_TEMP:
                self.cooled[name] = target
                self.gcode.run_script_from_command(
                    "SET_HEATER_TEMPERATURE HEATER=%s TARGET=%.1f"
                    % (name, HOLD_TEMP))

    def _warm_heads(self):
        cooled, self.cooled = self.cooled, {}
        for name, target in cooled.items():
            self.gcode.run_script_from_command(
                "SET_HEATER_TEMPERATURE HEATER=%s TARGET=%.1f" % (name, target))

    def _stop(self, gcmd):
        # Only after an answer. The error is what ends the macros that are running.
        self.cooled = {}
        if self._in_print():
            self.printer.lookup_object('virtual_sdcard').do_cancel()
            if not self.cancelling:
                self.reactor.register_callback(self._finish_cancel)
        raise gcmd.error("Bed check: stopped, as you asked. Nothing was homed.")

    def _finish_cancel(self, eventtime):
        # The normal clean-up. It waits until the print start has ended.
        try:
            self.gcode.run_script("CANCEL_PRINT")
        except self.printer.command_error:
            logging.exception("bed_check: cancel")

    def _where(self, photo):
        return "%s/%s" % (os.path.basename(self.photo_dir), photo) if photo else None

    def get_status(self, eventtime):
        question = self.question or {}
        starts_in = None
        if question.get('limit') is not None:
            starts_in = max(0, int(question['since'] + question['limit'] - eventtime
                                   + .999))
        status = {
            'version': 2,
            'state': ("asking" if question and self.training is None
                      else "calibrating" if self.training is not None
                      else "looking" if self.busy else "idle"),
            'question': self.number, 'kind': question.get('kind', ""),
            'guess': question.get('guess', ""),
            'title': question.get('title', ""), 'text': question.get('text', ""),
            'photo': self._where(question.get('photo')),
            'photo_size': question.get('size', [0, 0]),
            'spots': question.get('spots', []),
            'error': question.get('error', "") or self.error,
            'asked_at': question.get('asked_at', 0),
            'answers': (question or self.late or {}).get('answers', []),
            'starts_in': starts_in,     # s. None: it waits with no time limit
            'in_print': self._in_print(), 'heads_cooled': bool(self.cooled),
            'said_clear': self._said(eventtime, self._in_print()),
            'learning': {'mode': self._mode(),
                         'answers': len(self.saved['answers']), 'needed': NEEDED,
                         'always_ask': self.saved['always_ask'],
                         'trained': self.saved['trained']},
            'calibration': {'step': self.training or 0, 'steps': len(STEPS),
                            'names': [s[0] for s in STEPS],
                            'text': (STEPS[self.training - 1][1]
                                     if self.training else ""),
                            'waits': bool(question) and self.training is not None}}
        return status

    # --- a person said it already ---------------------------------------------
    # Another page has just asked if the bed is empty. Then the camera still looks before
    # each homing, but it asks only if it sees something or is not sure.
    def _said(self, now, in_print=False):
        if self.said_at is None:
            return False
        if in_print:
            return self.said_print and now < self.said_at + SAID_PRINT
        return now < min(self.seen_at + SAID_HOLDS, self.said_at + SAID_MOST)

    def _say(self, clear, for_print=False):
        self.said_at = self.seen_at = self.reactor.monotonic()
        self.said_print = for_print
        if not clear:
            self.said_at = None

    def cmd_BED_IS_CLEAR(self, gcmd):
        # PRINT=1: that page starts a print now. Without it each print start asks
        for_print = bool(gcmd.get_int('PRINT', 0, minval=0, maxval=1))
        if not self._in_print():
            self._say(True, for_print)

    # --- before a print -------------------------------------------------------
    def _already_done(self, now):
        ps = self.printer.lookup_object('print_stats', None)
        if ps is None:
            return False
        status = ps.get_status(now)
        if status['state'] == 'paused':
            # The unfinished print is on the bed, so it would always be found
            return True
        if status['state'] != 'printing' or self.passed_at is None:
            return False
        return self.passed_at >= now - status['total_duration']

    def cmd_BED_CHECK(self, gcmd):
        if (not self.saved['on']
                or self._already_done(self.reactor.monotonic())):
            return
        while self.busy and not self.printer.is_shutdown():
            self.leave = True       # ends the training, or a test by another part
            self.reactor.pause(self.reactor.monotonic() + .1)
        self.leave = False
        self.busy = True
        try:
            before = None       # the look that showed something, until it is taken off
            while True:
                before = self._one_check(gcmd, before)
                if before is None:
                    break
        finally:
            self.busy = False
            self.cooled = {}
            self._end_helper()

    def _one_check(self, gcmd, before):
        gcmd.respond_info("Bed check: looking at the bed")
        res, answer = self._check_open()
        if answer == 'stop':
            self._say(False)
            self._stop(gcmd)
        guess, self.error = self._guess(res), res.get('error') or ""
        if self.error:
            gcmd.respond_info("Bed check: no photo, because %s" % (self.error,))
        if res.get('doubt'):
            gcmd.respond_info("Bed check: not sure, because %s" % (res['doubt'],))
        in_print = self._in_print()
        said = self._said(self.reactor.monotonic(), in_print)
        self.said_print = False
        always = ((self.saved['always_ask'] or self._mode() != 'ready')
                  and not said)
        if guess == 'clear' and not always and before is None:
            gcmd.respond_info("Bed check: clear")
            if said:
                self.seen_at = self.reactor.monotonic()
        else:
            alone = (self.start_alone > 0. and before is None and guess == 'clear'
                     and in_print)
            answer, seconds = self._ask('clear', res,
                                        limit=self.start_alone if alone else None)
            if answer == 'nobody':
                # Nobody is there. Look once more, because the bed was alone meanwhile
                res, late = self._check_open(('object', 'stop'))
                guess, self.error = self._guess(res), res.get('error') or ""
                if late is not None:
                    answer = late
                elif guess != 'clear':
                    answer, seconds = self._ask('clear', res)
            if (answer == 'clear' and guess == 'object' and res['p'] >= SURE):
                near = self._program('zoom', res['id'], (res['spots'] or [None])[0])
                answer, more = self._ask('again', dict(res, **near)
                                         if not near.get('error') else res)
                seconds = max(seconds, more)
            learns = (not res.get('error') and res['plate'] and not res.get('doubt')
                      and seconds >= QUICK)
            if answer in ('clear', 'object') and learns:
                if before is None:      # the second look at the same print start is no
                    self._count(guess, answer)      # new guess
                if answer == 'clear':
                    self._learn(res, before)
            self._say(answer == 'clear')
            if answer == 'object':
                answer, seconds = self._ask('remove', res)
                if answer == 'done':
                    return res if learns else {'plate': False}
            if answer == 'stop':
                self._stop(gcmd)
            if answer == 'late':
                raise gcmd.error("Bed check: nobody answered, so nothing was "
                                 "homed. Look at the bed and try again.")
            if answer == 'nobody':      # no person looked: nothing to count or to learn
                gcmd.respond_info("Bed check: nobody answered for %.0f s, and the bed "
                                  "looks clear. The print starts" % (self.start_alone,))
            else:
                gcmd.respond_info("Bed check: you said that the bed is clear")
        self.passed_at = self.reactor.monotonic()
        self._warm_heads()

    def _learn(self, res, before=None):
        # A photo from before a thing was taken off, and one from the same height
        # after it, show where the thing was
        full = empty = ""
        for look in self.trail if before else []:
            if (look.get('plate') and before.get('plate')
                    and abs(look['height'] - before['height']) < 3.):
                full, empty = before['id'], look['id']
                break
        done = self._program('learn', res['id'], full, empty)
        if done.get('error'):
            logging.info("bed_check: did not learn: %s", done['error'])

    # --- after a print --------------------------------------------------------
    # The part is on the bed, so a guess can be checked without a question.
    def _watch(self, eventtime):
        ps = self.printer.lookup_object('print_stats', None)
        state = ps.get_status(eventtime)['state'] if ps is not None else ""
        if state == 'complete' and self.was == 'printing' and self.saved['on']:
            self.complete_at = eventtime
        if state != 'complete':
            self.complete_at = None
        if self.was in ('printing', 'paused') and state not in ('printing', 'paused'):
            self._say(False)        # a print leaves something on the bed
        self.was = state
        if self.complete_at is not None and eventtime > self.complete_at + 5.:
            self.complete_at = None
            self.reactor.register_callback(self._finished)
        return eventtime + 1.

    def _finished(self, eventtime):
        with self.gcode.get_mutex():
            if self.busy or self.was != 'complete':
                return
            self.busy = True
            try:
                self.printer.lookup_object('toolhead').wait_moves()
                res = self._with_light(self._look_here)
                if not res.get('error') and res['plate']:
                    self.saved['parts'].append(int(self._guess(res) == 'object'))
                    self._save()
                    logging.info("bed_check: finished part, guess %.2f", res['p'])
            except Exception:
                logging.exception("bed_check: after the print")
            finally:
                self.busy = False
                self._end_helper()

    # --- commands -------------------------------------------------------------
    def _must_be_free(self, gcmd):
        ps = self.printer.lookup_object('print_stats', None)
        if (ps is not None and ps.get_status(self.reactor.monotonic())['state']
                in ('printing', 'paused')):
            raise gcmd.error("Bed check: wait until the print has finished")
        if self.busy:
            raise gcmd.error("Bed check: a check is already running")

    def cmd_BED_CHECK_SET(self, gcmd):
        forget = gcmd.get_int('FORGET', 0)
        if forget:
            self._must_be_free(gcmd)
            self._program('forget')
            self._end_helper()
            self.saved.update(answers=[], parts=[], trained=False)
        on = gcmd.get_int('ENABLE', None, minval=0, maxval=1)
        always = gcmd.get_int('ALWAYS_ASK', None, minval=0, maxval=1)
        if on is not None:
            self.saved['on'] = bool(on)
            if not on:
                self._say(False)
        if always is not None:
            self.saved['always_ask'] = bool(always)
        if forget or on is not None or always is not None:
            self._save()
        gcmd.respond_info("Foreign object detection: %s%s, %d of %d answers" % (
            self._mode(), ", always asks" if self.saved['always_ask'] else "",
            len(self.saved['answers']), NEEDED))

    def cmd_BED_CHECK_TEST(self, gcmd):
        self._must_be_free(gcmd)
        self.busy = True
        try:
            toolhead = self.printer.lookup_object('toolhead')
            homed = 'z' in toolhead.get_status(
                self.reactor.monotonic())['homed_axes']
            real = toolhead.get_position()[2] if homed else -1.
            res = self._with_light(lambda: self._look(real))
        finally:
            self.busy = False
        if res.get('error'):
            raise gcmd.error("Bed check: no result, because " + res['error'])
        gcmd.respond_info(
            "Bed check test: %s (%.2f). Height by the camera %.0f mm, real height %s. "
            "Photo: %s" % (self._guess(res), res['p'], res['height'],
                           "%.0f mm" % (real,) if homed else "not known",
                           res['photo']))
        if 0. <= res['height'] < CLEAR_HEIGHT - 15.:
            gcmd.respond_info(
                "Bed check test: here the camera sees the bed almost flat, so light on "
                "the plate can look like a thing. Move Z to 60 mm for a sure result. A "
                "check before a print does this by itself")

    def cmd_BED_CHECK_TRAIN(self, gcmd):
        # It runs beside the commands, so that other pages keep working meanwhile
        self._must_be_free(gcmd)
        self.busy, self.training, self.leave = True, 1, False
        self.reactor.register_callback(self._train)

    def _must_leave(self):
        # A print always goes first, also with the detection switched off
        if self.leave or self.printer.is_shutdown():
            return True
        ps = self.printer.lookup_object('print_stats', None)
        sd = self.printer.lookup_object('virtual_sdcard', None)
        return ((ps is not None and ps.get_status(self.reactor.monotonic())['state']
                 in ('printing', 'paused'))
                or (sd is not None and sd.is_active()))

    def _train(self, eventtime):
        looks = []
        try:
            for i, (name, text, thing) in enumerate(STEPS):
                self.training = i + 1
                answer, seconds = self._ask('step', looks[-1] if looks else {},
                                            name, text)
                if answer != 'done':
                    self.gcode.respond_info("Bed check: the training was cancelled")
                    return
                # A print start holds this lock until its end, and waits for the end of
                # the training. So never wait for the lock without looking at that.
                mutex = self.gcode.get_mutex()
                while mutex.test() and not self._must_leave():
                    self.reactor.pause(self.reactor.monotonic() + .1)
                if self._must_leave():
                    self.gcode.respond_info("Bed check: the training was cancelled")
                    return
                with mutex:
                    res = self._with_light(
                        self._look_here if i else lambda: self._check(True))
                if res.get('error') or not res['plate']:
                    self.error = res.get('error') or "the camera doesn't see the bed"
                    self.gcode.respond_info("Bed check: the training has stopped, "
                                            "because " + self.error)
                    return
                looks.append(res)
            # Only what was taken off between two photos shows where a thing was
            self.error = ""
            for clear, full in ((0, 1), (4, 2), (4, 3)):
                one, two = looks[clear]['id'], looks[full]['id']
                res = self._program('learn', one, two, one)
                if res.get('error'):
                    self.error = res['error']
            self.saved['trained'] = True
            self._save()
            self.gcode.respond_info("Bed check: the first training is complete")
        except Exception as e:
            logging.exception("bed_check: training")
            self.error = str(e)
        finally:
            self.training = None
            self.busy = False
            self._end_helper()

    def _look_here(self):
        toolhead = self.printer.lookup_object('toolhead')
        homed = 'z' in toolhead.get_status(
            self.reactor.monotonic())['homed_axes']
        return self._look(toolhead.get_position()[2] if homed else -1.)


def load_config(config):
    return BedCheck(config)


# ============================================================================
# The separate program. Klipper starts it as: python3 bed_check.py serve DATA PHOTOS KEEP
# and sends one line for each job:
#   take  URL PATH CHANGED      one photo
#   look  PATH HEIGHT           what is on the bed. HEIGHT is -1 if it isn't known
#   zoom  ID                    the strongest place of that look, larger
#   learn ID FULL EMPTY         the bed was clear in look ID. FULL and EMPTY: two looks
#                               from one height, before and after a thing was taken off
#   forget                      back to the model as it came
# The model is bed_check_model.onnx, next to this file. Its last step is 33 numbers,
# and only these change on this printer (DATA/answers.npz).
# ============================================================================
INPUT = (640, 352)
CELLS = (80, 44)
LOOKS = 8               # kept, without photos, so that an answer can be learned later
SHOWN = 20              # cut photos for the screen
ANSWERS = 200           # kept
LIGHT_TIME = 1.4        # s, at least, after the light changed
LONGEST_WAIT = 2.5      # s, then take the picture as it is
KEEP = 40               # spots of each answer: the ones that look most like a thing
PULL = .1               # holds the 33 numbers near the ones that came with the model
FIRST = 10              # clear answers before it learns from things too
THING = .1              # their weight. One wrong thing must not spoil the model
MISSED = .5             # the weight of a thing that a person put there for a test
DARK, BRIGHT = 40, .15  # of the plate: middle brightness, and part that is pure white
WHOLE = .85             # so much of the plate must be seen
SOME = 3                # clear answers before it learns from such a thing
# Where the plate is in the photo at some heights, in pixels of 960x540. Only used to
# find the height if Z isn't homed. The camera sits in the same place in every M1D.
PLATE = {
    5: [[122, 64], [440, 85], [620, 152], [755, 213], [495, 186], [522, 208],
        [215, 198], [175, 175], [145, 135], [128, 100]],
    15: [[118, 72], [440, 98], [620, 168], [752, 232], [472, 240], [503, 272],
         [212, 304], [168, 270], [130, 205], [115, 140]],
    30: [[112, 86], [460, 120], [615, 204], [750, 258], [443, 316], [466, 370],
         [212, 428], [155, 350], [116, 250], [110, 160]],
    45: [[109, 103], [465, 139], [562, 181], [748, 283], [423, 381], [448, 440],
         [215, 508], [165, 420], [115, 250], [108, 180]],
    60: [[110, 123], [465, 150], [570, 198], [738, 300], [408, 436], [428, 492],
         [195, 537], [168, 445], [116, 280], [109, 200]],
    80: [[105, 147], [458, 165], [575, 223], [720, 325], [390, 505], [380, 539],
         [170, 539], [150, 480], [119, 370], [104, 230]],
    100: [[104, 171], [450, 183], [572, 247], [706, 355], [462, 530], [440, 539],
          [163, 539], [143, 480], [119, 395], [103, 260]],
    150: [[102, 237], [455, 245], [570, 300], [674, 410], [505, 535], [490, 539],
          [155, 539], [136, 470], [112, 350], [102, 290]],
    200: [[102, 284], [440, 278], [575, 362], [650, 437], [560, 535], [550, 539],
          [157, 539], [135, 470], [115, 390], [105, 330]],
    270: [[110, 352], [420, 330], [540, 422], [612, 492], [600, 537], [590, 539],
          [160, 539], [140, 475], [126, 425], [117, 388]],
    350: [[122, 413], [410, 376], [490, 455], [560, 525], [555, 538], [550, 539],
          [148, 539], [141, 505], [134, 472], [128, 442]]}


class Bed:
    def __init__(self, data, photos, keep):
        global cv2, np
        import cv2
        import numpy as np
        cv2.setNumThreads(1)
        self.data, self.photos, self.keep = data, photos, int(keep)
        here = os.path.dirname(os.path.abspath(__file__))
        self.net = cv2.dnn.readNetFromONNX(
            os.path.join(here, "bed_check_model.onnx"))
        with np.load(os.path.join(here, "bed_check_start.npz")) as f:
            self.first = f['last'].astype(np.float64)
            self.things, self.empty = (f['thing'].astype(np.float64),
                                       f['empty'].astype(np.float64))
        self.last, self.examples = self.first, []
        try:
            with np.load(self._file()) as f:
                # Numbers from another model would mean nothing to this one
                if np.array_equal(f['first'], self.first):
                    tested = f['tested'] if 'tested' in f else f['things'] * 0
                    self.examples = [(f['x%d' % i], 2 if tested[i] else int(t))
                                     for i, t in enumerate(f['things'])]
                    self._fit()     # the file can be from an older version
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            pass

    def _file(self):
        return os.path.join(self.data, "answers.npz")

    def _look_file(self, name):
        return os.path.join(self.data, "looks", os.path.basename(name) + ".npz")

    def take(self, url, path, changed=0):
        # Waits until the picture is steady
        import urllib.request
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        start, levels = time.monotonic(), []
        while True:
            now = time.monotonic() - start
            try:
                data = opener.open(url, timeout=5).read()
            except Exception as e:
                raise ValueError("the camera gave no picture (%s)" % (e,))
            image = cv2.imdecode(np.frombuffer(data, np.uint8),
                                 cv2.IMREAD_REDUCED_GRAYSCALE_8)
            if len(data) < 1000 or image is None:
                raise ValueError("the camera sent an empty picture")
            levels.append(float(image.mean()))
            # The first picture may be an old one
            few = levels[-3:] if int(changed) else levels[-2:]
            steady = (len(levels) > len(few)
                      and max(few) - min(few) < .01 * max(few) + .3)
            if ((steady and now >= (LIGHT_TIME if int(changed) else 0.))
                    or now > LONGEST_WAIT):
                break
            time.sleep(.12)
        with open(path, 'wb') as f:
            f.write(data)
        return {}

    def look(self, path, height):
        photo = cv2.imread(path)
        if photo is None:
            raise ValueError("the photo couldn't be read")
        small = cv2.resize(cv2.resize(photo, (960, 540),
                                      interpolation=cv2.INTER_AREA),
                           INPUT, interpolation=cv2.INTER_AREA)
        x = (small.astype(np.float32).transpose(2, 0, 1)[None] - 110.) / 70.
        self.net.setInput(x)
        out, cells = self.net.forward(['o', 'f'])
        plate, cells = self._plate(out[0, 1]), cells[0]
        name = time.strftime("%Y%m%d-%H%M%S-") + "%03d" % (time.time() * 1000 % 1000)
        res = {'id': name, 'plate': plate is not None, 'p': 0., 'spots': [],
               'height': -1., 'size': [0, 0], 'photo': ""}
        if plate is None:       # no bed that it knows: show nothing of the room
            return res
        res['height'] = float(height) if float(height) >= 0. else self._height(plate)
        inner = cv2.erode(plate, np.ones((3, 3), np.uint8), borderValue=1) > 0
        score = np.tensordot(self.last[:-1], cells.astype(np.float64), 1) + self.last[-1]
        score = np.where(inner, 1. / (1. + np.exp(-np.clip(score, -30, 30))), 0.)
        res['p'] = round(float(score.max()), 3)
        res['doubt'] = self._doubt(small, plate, inner, res['height'])
        if res['doubt']:        # this photo can show a thing, but never a clear bed
            res['p'] = max(res['p'], UNSURE)
        os.makedirs(os.path.join(self.data, "looks"), exist_ok=True)
        tiny = np.log2(cv2.resize(small, CELLS, interpolation=cv2.INTER_AREA)
                       .astype(np.float32) + 6.)
        np.savez(self._look_file(name), cells=cells.astype(np.float16), inner=inner,
                 tiny=tiny.astype(np.float16))
        self._show(photo, plate, score, res)
        self._tidy(os.path.join(self.data, "looks"), LOOKS)
        if self.keep:
            raw = os.path.join(self.photos, "raw")
            os.makedirs(raw, exist_ok=True)
            shutil.copy(path, os.path.join(raw, name + "-%02d-%03d.jpg" % (
                min(99, res['p'] * 100), res['height'])))
            self._tidy(raw, self.keep)
        return res

    def _tidy(self, folder, most):
        names = sorted(n for n in os.listdir(folder)
                       if n.endswith((".jpg", ".npz")) and n[0].isdigit())
        for n in names[:-most]:
            os.remove(os.path.join(folder, n))

    def _plate(self, seen):
        # The largest part that looks like the plate, without holes
        area = (seen > 0.).astype(np.uint8)
        found, _ = cv2.findContours(area, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        if not found:
            return None
        big = max(found, key=cv2.contourArea)
        area[:] = 0
        cv2.fillPoly(area, [cv2.convexHull(big)], 1)
        return area if area.sum() >= 250 else None

    def _doubt(self, small, plate, inner, height):
        # Why this photo can't show that the bed is clear. Light that is far from all
        # light that it was tested in counts as unknown
        light = cv2.resize(inner.astype(np.uint8), INPUT,
                           interpolation=cv2.INTER_NEAREST) > 0
        if not light.any() or height < 0.:
            return "the bed is not fully in view"
        light = small.max(2)[light]
        if np.median(light) < DARK:
            return "the photo is too dark"
        if (light > 250).mean() > BRIGHT:
            return "the photo is too bright"
        want = self._area(height)
        if (want * plate).sum() < WHOLE * want.sum():
            return "the bed is not fully in view"
        return ""

    def _area(self, z):
        # How much of each cell the plate fills at this height
        known = sorted(PLATE)
        corners = [[np.interp(z, known, [PLATE[k][i][axis] for k in known])
                    for axis in (0, 1)] for i in range(len(PLATE[known[0]]))]
        area = np.zeros((CELLS[1] * 4, CELLS[0] * 4), np.uint8)
        cv2.fillPoly(area, [np.round(np.array(corners) * (
            CELLS[0] * 4 / 960., CELLS[1] * 4 / 540.)).astype(np.int32)], 1)
        return cv2.resize(area.astype(np.float32), CELLS,
                          interpolation=cv2.INTER_AREA)

    def _height(self, plate):
        # The height at which the plate would look like this, within a few mm
        best = (-1., -1.)
        for z in range(5, 351, 5):
            part = self._area(z)
            same = np.minimum(part, plate).sum() / np.maximum(part, plate).sum()
            best = max(best, (float(same), float(z)))
        return best[1] if best[0] > .8 else -1.

    def _cut(self, photo, plate):
        # Only the bed: everything outside the plate becomes one dark grey
        high, wide = photo.shape[:2]
        area = cv2.resize(plate.astype(np.float32), (wide, high),
                          interpolation=cv2.INTER_LINEAR) > .85
        photo = photo.copy()
        photo[~area] = (33, 28, 24)
        ys, xs = np.nonzero(area)
        return photo, (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)

    def _show(self, photo, plate, score, res):
        photo, (x0, y0, x1, y1) = self._cut(photo, plate)
        kx, ky = photo.shape[1] / CELLS[0], photo.shape[0] / CELLS[1]
        found, _, boxes, _ = cv2.connectedComponentsWithStats(
            (score > OBJECT).astype(np.uint8), connectivity=8)
        spots = []
        for x, y, w, h, size in boxes[1:]:
            top = float(score[y:y + h, x:x + w].max())
            spots.append([top, ((x + w / 2.) * kx - x0) / (x1 - x0),
                          ((y + h / 2.) * ky - y0) / (y1 - y0),
                          (w / 2. + 1.) * kx / (x1 - x0),
                          (h / 2. + 1.) * ky / (y1 - y0)])
        spots.sort(reverse=True)
        res['spots'] = [[round(float(v), 3) for v in s[1:]] for s in spots[:6]]
        self._store(photo[y0:y1, x0:x1], res['id'], res)

    def _store(self, image, name, res):
        os.makedirs(self.photos, exist_ok=True)
        wide = min(1., 960. / image.shape[1])
        image = cv2.resize(image, None, fx=wide, fy=wide, interpolation=cv2.INTER_AREA)
        res['photo'] = name + ".jpg"
        res['size'] = [image.shape[1], image.shape[0]]
        cv2.imwrite(os.path.join(self.photos, res['photo']), image)
        self._tidy(self.photos, SHOWN)

    def zoom(self, name, spot):
        path = os.path.join(self.photos, os.path.basename(name) + ".jpg")
        photo = cv2.imread(path)
        if photo is None or not spot:
            raise ValueError("no photo to look at again")
        high, wide = photo.shape[:2]
        x, y, rx, ry = spot[0] * wide, spot[1] * high, spot[2] * wide, spot[3] * high
        half = min(max(rx * 2., ry * 2.5, 70.), wide / 2., high / 1.6)
        x = min(max(x, half), wide - half)
        y = min(max(y, half * .8), high - half * .8)
        x0, y0 = int(x - half), int(y - half * .8)
        part = photo[y0:y0 + int(1.6 * half), x0:x0 + int(2 * half)]
        res = {'spots': [[round((spot[0] * wide - x0) / part.shape[1], 3),
                          round((spot[1] * high - y0) / part.shape[0], 3),
                          round(rx / part.shape[1], 3), round(ry / part.shape[0], 3)]]}
        part = cv2.resize(part, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
        self._store(part, os.path.basename(name) + "-near", res)
        return res

    # --- learning -------------------------------------------------------------
    def _open(self, name):
        try:
            with np.load(self._look_file(name)) as f:
                return f['cells'].astype(np.float64), f['inner'], f['tiny']
        except (OSError, ValueError, zipfile.BadZipFile):
            raise ValueError("that look is not here any more")

    def _spots(self, cells, area, most):
        spots = cells[:, area].T
        spots = np.hstack([spots, np.ones((len(spots), 1))])
        return spots[np.argsort(-(spots @ self.first))[:most]].astype(np.float16)

    def learn(self, name, full="", empty=""):
        cells, area, tiny = self._open(name)
        self.examples.append((self._spots(cells, area, KEEP), 0))
        if full and empty:
            # A thing alone doesn't say where it is. It counts when it was taken off
            cells, area, tiny = self._open(full)
            _, area2, tiny2 = self._open(empty)
            gone = self._gone(tiny, tiny2, area & area2)
            if gone is not None:
                self.examples.append((self._spots(cells, gone, 3), 1))
        return self._keep()

    def missed(self, full, empty):
        # A test: a person put a thing on the empty bed and the guess was wrong. Only the
        # thing is learned, after SOME clear answers. PLACED is False if the
        # two photos show no clear difference: then nothing is learned
        cells, area, tiny = self._open(full)
        _, area2, tiny2 = self._open(empty)
        gone = self._gone(tiny, tiny2, area & area2)
        if gone is None:
            return {'placed': False, 'examples': len(self.examples)}
        self.examples.append((self._spots(cells, gone, 3), 2))
        res = self._keep()
        clear = sum(1 for x, t in self.examples if not t)
        return dict(res, placed=True, used=clear >= SOME)

    def _keep(self):
        self.examples = self.examples[-ANSWERS:]
        self._fit()
        os.makedirs(self.data, exist_ok=True)
        with open(self._file() + ".new", 'wb') as f:
            np.savez(f, first=self.first, last=self.last,
                     things=np.array([int(t > 0) for x, t in self.examples],
                                     np.int64),
                     tested=np.array([t == 2 for x, t in self.examples]),
                     **{'x%d' % i: x for i, (x, t) in enumerate(self.examples)})
            f.flush()
            os.fsync(f.fileno())
        os.replace(self._file() + ".new", self._file())
        return {'examples': len(self.examples)}

    def _gone(self, full, clear, area):
        # The cells that changed more than the rest of the plate
        change = full.astype(np.float64) - clear
        change = np.abs(change - np.median(change[area], 0)).max(2)
        gone = (change > max(.35, 4. * float(np.median(change[area])))) & area
        return gone if 1 <= gone.sum() <= .4 * area.sum() else None

    def _fit(self):
        # Logistic regression, solved exactly. The numbers that came with the model count
        # as much as all answers, so that it doesn't forget what a thing looks like
        clear = sum(1 for x, t in self.examples if not t)
        examples = [e for e in self.examples if clear >= (0, FIRST, SOME)[e[1]]]
        self.last = self.first
        # A clear bed that the model itself calls clear has nothing to teach. It would only
        # make it see less of small things. It counts as soon as the other answers would
        # make the model see something there
        limit = np.log(CLEAR / (1. - CLEAR))
        used = [t > 0 for x, t in examples]
        for i in range(4):
            more = [u or bool((x @ self.last).max() >= limit)
                    for u, (x, t) in zip(used, examples)]
            if more == used and i:
                break
            used = more
            self._solve([e for e, u in zip(examples, used) if u])

    def _solve(self, examples):
        if not examples:
            return
        scale = 1. / (np.vstack([self.things, self.empty]).std(0) + .05)
        scale[-1] = 1.
        share = min(1., len(examples) / 10.) * 2. / len(examples)
        last = self.first.copy()
        for i in range(8):
            x = [self.things, self.empty]
            y = [np.ones(len(self.things)), np.zeros(len(self.empty))]
            much = [np.full(len(p), 1. / len(p)) for p in x]
            for spots, thing in examples:
                spots = spots.astype(np.float64)
                best = np.argsort(-(spots @ last))[:3 if thing else 12]
                x.append(spots[best])
                y.append(np.full(len(best), float(thing > 0)))
                much.append(np.full(len(best), share * (1., THING, MISSED)[thing]
                                    / len(best)))
            xx = np.vstack(x) * scale
            yy, mm = np.concatenate(y), np.concatenate(much)
            off = (last - self.first) / scale
            p = 1. / (1. + np.exp(-np.clip(xx @ (last / scale), -30, 30)))
            # Without an answer the model stays as it came: take off what its own numbers
            # alone would change
            n0 = len(self.things) + len(self.empty)
            p0 = 1. / (1. + np.exp(-np.clip(xx[:n0] @ (self.first / scale), -30, 30)))
            slope = (xx.T @ (mm * (p - yy)) + PULL * off
                     - xx[:n0].T @ (mm[:n0] * (p0 - yy[:n0])))
            bend = ((xx * (mm * p * (1. - p) + 1e-6)[:, None]).T @ xx
                    + PULL * np.eye(len(last)))
            last = last - np.clip(np.linalg.solve(bend, slope), -2., 2.) * scale
        if np.all(np.isfinite(last)):
            self.last = last

    def forget(self):
        self.last, self.examples = self.first, []
        for path in [self._file()] + [
                os.path.join(self.data, "looks", n) for n in
                (os.listdir(os.path.join(self.data, "looks"))
                 if os.path.isdir(os.path.join(self.data, "looks")) else [])]:
            if os.path.exists(path):
                os.remove(path)
        return {}


def main():
    try:
        # Klipper may run with real-time priority. This program must not have that
        os.sched_setscheduler(0, os.SCHED_OTHER, os.sched_param(0))
        os.nice(5)
    except (AttributeError, OSError):
        pass
    bed = None
    for line in sys.stdin:
        job = json.loads(line)
        try:
            if bed is None:
                bed = Bed(*sys.argv[2:5])
            if job[0] not in ('take', 'look', 'zoom', 'learn', 'missed', 'forget'):
                raise ValueError("unknown job")
            res = getattr(bed, job[0])(*job[1:])
        except (ValueError, OSError) as e:
            res = {'error': str(e)}
        except Exception as e:
            import traceback
            traceback.print_exc()
            res = {'error': "the detection program failed (%s)" % (e,)}
        print("BED_CHECK_RESULT " + json.dumps(res), flush=True)


if __name__ == "__main__":
    main()
