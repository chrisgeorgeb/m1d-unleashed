# A spaghetti watch that stays on from print to print, for the Sovol M1D.
# Version 4
#
# Sovol's camera watch switches itself off at every start-up, print end and cancel.
# This remembers one choice and starts the same watch in each print:
#
#   SPAGHETTI_WATCH MODE=OFF      as Sovol does: only when you switch it on
#   SPAGHETTI_WATCH MODE=RECORD   it watches and saves pictures, but never pauses
#   SPAGHETTI_WATCH MODE=PAUSE    it pauses the print
#
# It starts when the print has reached start_height (10 mm). Lower down the camera
# sees the bed only from the side. The steps before layer 1 don't count: cleaning and
# purging can happen with the bed low. Above pause_below (185 mm) it shows a notice and
# doesn't pause: there Sovol's model also sees spaghetti on an empty bed.
#
# Sovol's watch also pauses the print when it can't find the bed in 4 pictures in a
# row. That is no sign of spaghetti, so it doesn't happen here: Sovol's program runs
# in its "collection" mode, in which it never pauses, and this file reads its log.
# Only its real result pauses the print: spaghetti in 3 of 5 pictures. If the bed
# can't be found for minutes, there is a notice and the print carries on.
# Nothing here waits, so the print doesn't stand still for it.
#
# This file is an addition. It changes none of Sovol's files and uses Sovol's own
# camera check, watch and pictures. It is only loaded if there is a
# [spaghetti_watch] section.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging, os, subprocess, threading

MODES = ['off', 'record', 'pause']
ABOUT = {'off': "off. It only runs when you switch it on yourself",
         'record': "record. It watches every print and saves pictures, and"
                   " never pauses",
         'pause': "pause. It watches every print and pauses when it sees"
                  " spaghetti"}
PROBLEMS = {1: "no camera found", 2: "the camera couldn't be set up",
            4: "no picture from the camera", 5: "the picture can't be read",
            8: "the camera cover is still on", 11: "wrong picture size"}
CHECK_TIME = 1.
CAMERA_TIME = 40.      # seconds for the camera check
RETRY_TIME = 60.
TRIES = 3
TIDY_TIME = 600.
SHELL = 'gcode_shell_command '
STEADY_TIME = 10.      # seconds at the start height, while it prints
START_MAX = 3600.      # after this long the steps before layer 1 are over
NO_BED_TIME = 300.     # seconds without the bed before the notice
SILENT_TIME = 90.      # seconds without a line in the log
AGAIN_TIME = 600.      # you said "carry on": no second pause for this long
READ_MAX = 65536
# What Sovol's program writes in its log
SPAGHETTI = '[AI][DEFECT_CONFIRMED] classification window='
BED_FOUND = '[SEG] conf='
NEEDED = ('[AI][DEFECT_CONFIRMED] ', 'classification window=', '[SEG] conf=',
          '[SEG][WARN] ', 'if collect_mode:', 'if collection_mode_enabled():')
NO_BED_NOTICE = ("The camera can't find the bed, so it can't see spaghetti. Switch"
                 " the printer's light on. The print carries on")
LOOK_NOTICE = ("This looks like spaghetti. At this height the camera is often"
               " wrong, so the print carries on. Look at the print")
SILENT_NOTICE = ("The camera watch gives no results, so it can't see spaghetti."
                 " The print carries on")

class SpaghettiWatch:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.default_mode = config.getchoice(
            'mode', {m: m for m in MODES}, 'off')
        self.start_height = config.getfloat('start_height', 10., minval=0.)
        self.pause_below = config.getfloat('pause_below', 185., minval=0.)
        self.folder = config.get('program_folder', '/home/sovol/klipper/bed_ai')
        self.pictures = config.get('picture_folder', os.path.join(
            self.folder, 'outputs/spaghetti_monitor'))
        self.log_file = os.path.join(self.folder, 'spaghetti_monitor.log')
        self.flag_file = os.path.join(self.folder,
                                      'spaghetti_collection_mode.flag')
        self.fits = self._check_program()
        self.keep = config.getint('keep_pictures', 300, minval=0)
        main_file = self.printer.get_start_args()['config_file']
        self.save_file = os.path.join(os.path.dirname(main_file),
                                      'spaghetti_watch.saved')
        self.mode, self.is_saved = self.default_mode, True
        self.step = 'waiting'     # waiting, checking, watching, stopped, failed
        self.problem = self.notice = ''
        self.high_since = None    # (time, filament) since the start height
        self.began = None         # when this print began
        self.log_place, self.log_rest = 0, ''
        self.last_line = self.last_bed = 0.
        self.no_pause_until = self.look_until = 0.
        self.restarts = 0
        self.flag_ours = True     # put Sovol's own setting back when idle
        self.tries, self.wake = 0, 0.
        self.next_tidy = 0.
        self.children = []
        self.commands = {}
        self.timer = None
        self.gcode = self.printer.lookup_object('gcode')
        self.gcode.register_command('SPAGHETTI_WATCH', self.cmd_SPAGHETTI_WATCH,
                                    desc=self.cmd_SPAGHETTI_WATCH_help)
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
    def _check_program(self):
        # Another version of Sovol's program may write other lines
        try:
            with open(os.path.join(self.folder, 'spaghetti_monitor.py'), 'r',
                      encoding='utf-8', errors='replace') as f:
                text = f.read()
        except OSError:
            return False
        return all(n in text for n in NEEDED)
    def _handle_ready(self):
        self.mode = self._read_saved()
        lookup = self.printer.lookup_object
        if not self.fits:
            logging.warning("spaghetti_watch: spaghetti_monitor.py is another"
                            " version, is off")
            return
        for name in ('camera_health_check', 'spaghetti_monitor_start',
                     'spaghetti_monitor_stop'):
            command = getattr(lookup(SHELL + name, None), 'command', None)
            if not command:
                logging.warning("spaghetti_watch: no %s, is off", name)
                return
            self.commands[name] = command
        self.print_stats = lookup('print_stats')
        self.variables = lookup('save_variables')
        self.gcode_move = lookup('gcode_move')
        self.print_start = lookup('print_start', None)
        reactor = self.printer.get_reactor()
        self.timer = reactor.register_timer(self._check,
                                            reactor.monotonic() + CHECK_TIME)
    def _run(self, name):
        # In the background: a head change or a print line never waits for it
        self.children = [c for c in self.children if c.poll() is None]
        # nice: the camera work comes after the screen and the web page. With
        # normal_priority.py it also stays off Klipper's own processor
        self.children.append(subprocess.Popen(
            ['nice', '-n', '10'] + list(self.commands[name]), stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    def _save(self, **values):
        self.gcode.run_script('\n'.join(
            "SAVE_VARIABLE VARIABLE=%s VALUE=%s" % v for v in values.items()))
    def _get(self, name, default=None):
        return self.variables.allVariables.get(name, default)
    def _say(self, msg):
        self.gcode.respond_info(msg)
    def _check(self, eventtime):
        if self.printer.is_shutdown():
            return self.printer.get_reactor().NEVER
        try:
            self._step(eventtime)
        except Exception:
            # A watch that fails must never stop a print
            logging.exception("spaghetti_watch")
            self.step, self.problem = 'failed', "see klippy.log"
        self.children = [c for c in self.children if c.poll() is None]
        return self.printer.get_reactor().monotonic() + CHECK_TIME
    def _step(self, eventtime):
        stats = self.print_stats.get_status(eventtime)
        if stats['state'] not in ('printing', 'paused'):
            # Sovol's own code has stopped the watch at the end or the cancel
            self.step, self.problem, self.tries, self.wake = 'waiting', '', 0, 0.
            self.notice, self.high_since, self.no_pause_until = '', None, 0.
            self.began = None
            self.restarts, self.look_until = 0, 0.
            if self.flag_ours and stats['state'] != 'error':
                self.flag_ours = False
                self._set_flag(bool(self._get('spaghetti_collection_mode')))
            return
        printing = stats['state'] == 'printing'
        if self.began is None:
            self.began = eventtime
        if (self.step != 'watching' and self.step != 'checking' and printing
            and self._get('spaghetti_detection')):
            # Switched on by hand. Its own setting says if it pauses
            self._start_reading(eventtime)
            self.step, self.problem, self.next_tidy = 'watching', '', eventtime
        if self.step == 'watching':
            if not self._get('spaghetti_detection'):
                # Switched off by hand: leave it off for this print
                self.step, self.notice = 'stopped', ''
                return
            if eventtime >= self.next_tidy:
                self.next_tidy = eventtime + TIDY_TIME
                self._tidy()
            self._read_log(eventtime, printing)
            return
        if (printing and self.step in ('waiting', 'checking', 'failed')
            and self._is_low(eventtime)):
            # Below the start height nothing was due yet, so nothing went wrong
            self.step, self.problem, self.tries, self.wake = 'waiting', '', 0, 0.
            self.high_since = None
            return
        if self.mode == 'off' or not printing or eventtime < self.wake:
            return
        if self.step == 'waiting':
            if not self._is_high(eventtime, stats['filament_used']):
                return
            self.tries += 1
            self.step, self.wake = 'checking', 0.
            self.deadline = eventtime + CAMERA_TIME
            self._set_pausing()
            self._save(camera_health_ok='False', camera_error_code='-1')
            self._run('camera_health_check')
        elif self.step == 'checking':
            error = int(self._get('camera_error_code', -1))
            if self._get('camera_health_ok') and error != -1:
                self._save(spaghetti_detection='True')
                self._start_reading(eventtime)
                self._run('spaghetti_monitor_start')
                self.step, self.problem = 'watching', ''
                self.next_tidy = eventtime
                self._say("Spaghetti watch: on, %s" % (
                    "saves pictures only" if self.mode == 'record'
                    else "pauses the print when it sees spaghetti"))
            elif error != -1 or eventtime > self.deadline:
                self.problem = PROBLEMS.get(error, "the camera check failed"
                                            if error != -1 else "no answer from"
                                            " the camera check")
                if self.tries < TRIES:
                    self.step, self.wake = 'waiting', eventtime + RETRY_TIME
                    return
                self.step = 'failed'
                self._say("Spaghetti watch: not running in this print, %s. The"
                          " print carries on" % (self.problem,))
    def _height(self):
        return self.gcode_move.get_status()['gcode_position'][2]
    def _is_low(self, eventtime):
        if self._height() < self.start_height:
            return True
        if self.print_start is None or eventtime - self.began > START_MAX:
            return False
        return bool(self.print_start.get_status(eventtime).get('before_layer_1'))
    def _is_high(self, eventtime, filament):
        # Loading also happens with the bed low: wait until it has printed there for
        # some seconds
        if filament <= 0.:
            self.high_since = None
            return False
        if self.high_since is None:
            self.high_since = (eventtime, filament)
        since, before = self.high_since
        return eventtime - since >= STEADY_TIME and filament > before
    def _set_pausing(self):
        # Sovol's "collection" setting is the one that never pauses
        record = self.mode == 'record'
        if bool(self._get('spaghetti_collection_mode', False)) != record:
            self._save(spaghetti_collection_mode=str(record))
    def _start_reading(self, eventtime):
        try:
            self.log_place = os.path.getsize(self.log_file)
        except OSError:
            self.log_place = 0
        self.log_rest = ''
        self.last_line = self.last_bed = eventtime
        self._keep_flag()
    def _keep_flag(self):
        # With this file there, Sovol's program itself never pauses the print
        self.flag_ours = True
        self._set_flag(True)
    def _set_flag(self, on):
        try:
            if on == os.path.exists(self.flag_file):
                return
            if on:
                open(self.flag_file, 'a').close()
            else:
                os.unlink(self.flag_file)
        except OSError:
            logging.exception("spaghetti_watch: %s", self.flag_file)
    def _new_lines(self):
        try:
            size = os.path.getsize(self.log_file)
            if size < self.log_place:
                self.log_place, self.log_rest = 0, ''
            if size == self.log_place:
                return []
            with open(self.log_file, 'rb') as f:
                f.seek(max(self.log_place, size - READ_MAX))
                data = f.read(READ_MAX)
                self.log_place = f.tell()
        except OSError:
            return []
        lines = (self.log_rest + data.decode('utf-8', 'replace')).split('\n')
        self.log_rest = lines.pop()[-1000:]
        return lines
    def _read_log(self, eventtime, printing):
        self._keep_flag()
        lines = self._new_lines()
        if not printing:
            # Sovol's program rests in a pause
            self.last_line = self.last_bed = eventtime
            return
        height = self._height()
        low = height < self.start_height
        spaghetti = False
        for line in lines:
            if SPAGHETTI in line:
                spaghetti = True
            if BED_FOUND in line or SPAGHETTI in line:
                self.last_bed = eventtime
        if lines:
            self.last_line = eventtime
        if low:
            self.last_bed = eventtime
        notice = ''
        if eventtime - self.last_line >= SILENT_TIME:
            notice = SILENT_NOTICE
            if self.restarts < TRIES:
                # Does nothing if the program still runs
                self.restarts += 1
                self.last_line = self.last_bed = eventtime
                self._run('spaghetti_monitor_start')
                notice = self.notice
        elif self.notice == SILENT_NOTICE and not lines:
            notice = self.notice
        elif eventtime - self.last_bed >= NO_BED_TIME:
            notice = NO_BED_NOTICE
        if spaghetti:
            self._found(eventtime, height)
        if not notice and eventtime < self.look_until:
            notice = LOOK_NOTICE
        if notice != self.notice:
            self.notice = notice
            if notice:
                self._say("Spaghetti watch: " + notice)
    def _found(self, eventtime, height):
        if self._get('spaghetti_collection_mode'):
            self._say("Spaghetti watch: this looks like spaghetti. The picture is"
                      " saved, the print carries on")
        elif height < self.start_height:
            logging.info("spaghetti_watch: a result below the start height, no"
                         " pause")
        elif eventtime < self.no_pause_until:
            logging.info("spaghetti_watch: seen again after a pause, no pause")
        elif height > self.pause_below:
            self.look_until = self.no_pause_until = eventtime + AGAIN_TIME
        else:
            self.no_pause_until = eventtime + AGAIN_TIME
            logging.info("spaghetti_watch: spaghetti in 3 of 5 pictures, pause")
            self.gcode.run_script("SPAGHETTI_DETECTED")
    def _tidy(self):
        if self.keep:
            threading.Thread(target=self._remove_old, daemon=True).start()
    def _remove_old(self):
        # Sovol never removes these pictures, and a bad view saves one every 5 s
        try:
            for part in ('defect', 'seg_fail'):
                folder = os.path.join(self.pictures, part)
                if not os.path.isdir(folder) or os.path.islink(folder):
                    continue
                files = []
                with os.scandir(folder) as found:
                    for f in found:
                        if (f.is_file(follow_symlinks=False)
                            and f.name.endswith(('.jpg', '.json'))):
                            files.append((f.stat().st_mtime, f.path))
                files.sort()
                for when, path in files[:-self.keep]:
                    os.unlink(path)
        except Exception:
            logging.exception("spaghetti_watch: removing old pictures")
    # The choice, in a small file of its own
    def _read_saved(self):
        try:
            with open(self.save_file, 'r') as f:
                saved = f.read(100).strip()
        except FileNotFoundError:
            return self.default_mode
        except Exception:
            logging.exception("spaghetti_watch: can't read the saved choice")
            return self.default_mode
        return saved if saved in MODES else self.default_mode
    def _write_saved(self, value):
        try:
            with open(self.save_file + '.new', 'w') as f:
                f.write(value + '\n')
                f.flush()
                os.fsync(f.fileno())
            os.replace(self.save_file + '.new', self.save_file)
        except Exception:
            logging.exception("spaghetti_watch: can't save the choice")
            return False
        return True
    cmd_SPAGHETTI_WATCH_help = ("Show or choose the spaghetti watch for every"
                                " print: MODE=OFF, RECORD or PAUSE")
    def cmd_SPAGHETTI_WATCH(self, gcmd):
        mode = gcmd.get('MODE', None)
        if mode is not None:
            mode = mode.strip().lower()
            if mode not in MODES:
                raise gcmd.error("SPAGHETTI_WATCH needs MODE=OFF, RECORD or"
                                 " PAUSE")
            if self.timer is None:
                raise gcmd.error("The spaghetti watch doesn't fit this printer's"
                                 " files")
            self.mode, self.is_saved = mode, self._write_saved(mode)
            if self.step == 'watching':
                # The choice also counts for the print that is running
                if mode == 'off':
                    self.step, self.notice = 'stopped', ''
                    self._run('spaghetti_monitor_stop')
                    self.gcode.run_script_from_command(
                        "SAVE_VARIABLE VARIABLE=spaghetti_detection VALUE=False")
                else:
                    record = mode == 'record'
                    self.gcode.run_script_from_command(
                        "SAVE_VARIABLE VARIABLE=spaghetti_collection_mode"
                        " VALUE=%s" % (record,))
            elif self.step in ('stopped', 'failed'):
                self.step, self.tries, self.wake = 'waiting', 0, 0.
        msg = "Spaghetti watch: " + ABOUT[self.mode]
        if self.mode != 'off' and self.start_height:
            msg += ". It starts at a height of %g mm" % (self.start_height,)
        if self.notice:
            msg += ". " + self.notice
        if self.problem:
            msg += ". Last problem: " + self.problem
        if not self.is_saved:
            msg += ". It couldn't be saved, so a restart undoes this choice"
        gcmd.respond_info(msg)
    def get_status(self, eventtime):
        return {'mode': self.mode, 'modes': MODES, 'state': self.step,
                'problem': self.problem, 'notice': self.notice,
                'start_height': self.start_height, 'saved': self.is_saved,
                'available': self.timer is not None}

def load_config(config):
    return SpaghettiWatch(config)
