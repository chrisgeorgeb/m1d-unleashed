# Six small choices for the Sovol M1D. Version 1
#
#   EVERYDAY_OPTION NAME=unload_fan VALUE=on      cool the nozzle with its part fan
#                                                 while a head is unloaded
#   EVERYDAY_OPTION NAME=load_purge VALUE=quick   purge PLA 1.5 times as fast after
#                                                 loading
#   EVERYDAY_OPTION NAME=corners VALUE=8         drive faster through corners
#   EVERYDAY_OPTION NAME=light VALUE=30           main light off after 10, 30 or 60
#                                                 minutes without use
#   EVERYDAY_OPTION NAME=tidy VALUE=weekly        remove old settings copies and logs
#   EVERYDAY_OPTION NAME=safe_save VALUE=on       a power cut can't empty the file
#                                                 with the stored values
#   LIGHT_ON, TIDY, TIDY NOW=1
#
# Every choice starts on what Sovol does. This file is an addition and changes none
# of Sovol's files. For the first two it runs a changed copy of Sovol's macros. If a
# macro isn't what is expected, that choice isn't available and Sovol's own runs.
# It is only loaded if there is an [everyday_options] section.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import configparser, io, ast, json, logging, os, re, subprocess, threading, time

CHECK_TIME = 2.
USUAL_FEED, QUICK_FEED = 300, 450      # mm/min, 12 and 18 mm^3/s
QUICK_TYPES = ['PLA', 'PLA+', 'PLA BASIC', 'PLA MATTE', 'PLA SILK']
SAVE_GAP = 1.                          # seconds between two writes to the disk
KEEP_SETTINGS, KEEP_LOGS = 10, 3
JOURNAL_SIZE = '200M'
WEEK = 7 * 86400.
TIDY_IDLE = 600.
OPTIONS = [
    ('unload_fan', "Cool the nozzle when unloading", "Uses the part fan",
     [['off', "No, as Sovol does"], ['on', "Yes, quicker"]]),
    ('load_purge', "Purge after loading", "The quick one is for PLA only",
     [['usual', "Usual speed"], ['quick', "Quick for PLA"]]),
    ('corners', "Speed through corners", "Faster ones come out softer",
     [['usual', "As Sovol"], ['6.5', "A little faster"], ['8', "Faster"]]),
    ('light', "Main light", "Goes off when the printer isn't used",
     [['on', "Always on"], ['10', "Off after 10 minutes"],
      ['30', "Off after 30 minutes"], ['60', "Off after 1 hour"]]),
    ('tidy', "Remove old copies and logs", "Keeps the newest ones",
     [['off', "Only when I ask"], ['weekly', "Every week"]]),
    ('safe_save', "Protect the stored values", "Against a power cut while saving",
     [['off', "No, as Sovol does"], ['on', "Yes"]])]
FAN = """
    _SET_FAN_SPEED_BASE FAN=%s SPEED=1
    %s
    _SET_FAN_SPEED_BASE FAN=%s SPEED={printer['fan_generic %s'].speed|float}
"""
PURGE = "F{printer.everyday_options.purge_feed[%s]}"
# choice: [(macro, text to find, how often it must be there, new text)]
CHANGES = {
    'unload_fan': [
        ('_EXTRUDERF_UNLOAD', "M109 S160 T0 MAP=0", 1,
         FAN % ('fan0', "M109 S160 T0 MAP=0", 'fan0', 'fan0')),
        ('AUX_FEED_UNLOAD_SYNC_SEQUENCE', "M109 S160 T{current_nozzle} MAP=0", 1,
         FAN % ('fan1', "M109 S160 T{current_nozzle} MAP=0", 'fan1', 'fan1'))],
    'load_purge': [
        ('_EXTRUDERF_LOAD', "G1 E90 F300", 1, "G1 E90 " + PURGE % (0,)),
        ('_FLEXIBL_LOAD_FILAMENT', "G1 E120 F300", 2,
         "G1 E120 " + PURGE % ('nozzle',))]}

class ChangedMacro:
    # What gcode_macro.load_template() needs of a config section
    def __init__(self, name, script):
        self.name, self.script = name, script
    def get_name(self):
        return self.name + " (changed)"
    def get(self, option, default=None):
        return self.script

class SafeSave:
    # Takes over the writing of [save_variables]. The new file is complete on the
    # disk before it replaces the old one, and Klipper doesn't wait for the disk.
    def __init__(self, variables):
        self.variables = variables
        self.original = variables._write_variables
        self.wake = threading.Condition()
        self.text, self.busy, self.stop = None, False, False
        self.error = None
        self.count = 0
        self.thread = None
    def on(self):
        self.variables._write_variables = self._write_variables
    def off(self):
        self.finish()
        self.variables._write_variables = self.original
    def _write_variables(self, newvars, error):
        if self.error is not None:
            # The disk refused the last one: Sovol's way tells the caller why
            self.error = None
            return self.original(newvars, error)
        # The same steps as save_variables.py, in memory
        try:
            varfile = configparser.ConfigParser()
            varfile.add_section('Variables')
            for name, val in sorted(newvars.items()):
                varfile.set('Variables', name, repr(val))
            out = io.StringIO()
            varfile.write(out)
            check = configparser.ConfigParser()
            check.read_string(out.getvalue())
            found = {n: ast.literal_eval(v) for n, v in check.items('Variables')}
        except Exception:
            logging.exception("Unable to save variable")
            raise error("Unable to save variable")
        self.variables.allVariables = found
        with self.wake:
            self.text = out.getvalue()
            if self.thread is None or not self.thread.is_alive():
                self.stop = False
                self.thread = threading.Thread(target=self._work, daemon=True)
                self.thread.start()
            self.wake.notify_all()
    def _work(self):
        while True:
            with self.wake:
                while self.text is None:
                    if self.stop:
                        return
                    self.wake.wait()
                text, self.text, self.busy = self.text, None, True
            try:
                self._to_disk(text)
            except Exception as e:
                logging.exception("everyday_options: can't save the values")
                self.error = str(e)
            with self.wake:
                self.busy = False
                self.count += 1
                self.wake.notify_all()
                if not self.stop:
                    self.wake.wait_for(lambda: self.stop, SAVE_GAP)
    def _to_disk(self, text):
        name = os.path.realpath(self.variables.filename)
        new = name + '.new'
        with open(new, 'w') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.chmod(new, os.stat(name).st_mode & 0o777)
        except FileNotFoundError:
            pass
        os.replace(new, name)
        folder = os.open(os.path.dirname(name), os.O_RDONLY)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)
    def finish(self, limit=3.):
        # Everything on the disk before Klipper stops or this is switched off
        with self.wake:
            self.stop = True
            self.wake.notify_all()
        if self.thread is not None:
            self.thread.join(limit)
            self.thread = None

class EverydayOptions:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        folder = os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file']))
        self.config_folder = folder
        self.log_folder = os.path.join(os.path.dirname(folder), 'logs')
        self.save_file = os.path.join(folder, 'everyday_options.saved')
        self.head_file = config.get('head_file', '/usr/local/etc/user_config.ini')
        self.journal = config.getboolean('tidy_journal', True)
        self.values = {name: choices[0][0]
                       for name, title, about, choices in OPTIONS}
        self.missing = {}         # choice: why it isn't available
        self.is_saved = True
        self.purge_feed = [USUAL_FEED] * 7
        self.head_time = None
        self.templates, self.originals = {}, {}
        self.safe = None
        self.light_off, self.light_seen = False, None
        self.active, self.last_seen = 0., None
        self.tidy = {'state': 'waiting', 'last': 0., 'freed_mb': None}
        self.tidy_thread = None
        self.gcode = self.printer.lookup_object('gcode')
        macros = self.printer.load_object(config, 'gcode_macro')
        # Compiled here, because the boards already wait at klippy:ready
        for option, changes in CHANGES.items():
            try:
                self.templates[option] = self._changed(config, macros, changes)
            except Exception as e:
                logging.warning("everyday_options: %s: %s", option, e)
                self.missing[option] = str(e)
        for name, handler, about in (
            ('EVERYDAY_OPTION', self.cmd_EVERYDAY_OPTION,
             "Show the everyday options, or choose one: NAME= VALUE="),
            ('LIGHT_ON', self.cmd_LIGHT_ON,
             "Light on, and start counting the unused time again"),
            ('TIDY', self.cmd_TIDY,
             "Show which old copies and logs can go. NOW=1 removes them")):
            self.gcode.register_command(name, handler, desc=about)
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
        self.printer.register_event_handler("klippy:disconnect",
                                            self._handle_disconnect)
    def _changed(self, config, macros, changes):
        found = {}
        for name, old, count, new in changes:
            section = 'gcode_macro ' + name
            if not config.has_section(section):
                raise Exception("no macro " + name)
            text = config.getsection(section).get('gcode')
            if text.count(old) != count:
                raise Exception(name + " isn't the version this was made for")
            found[section] = macros.load_template(
                ChangedMacro(section, text.replace(old, new)), 'gcode')
        return found
    def _handle_ready(self):
        lookup = self.printer.lookup_object
        self.toolhead = lookup('toolhead')
        self.corner_speed = self.corner_now = self.toolhead.get_status(
            self.reactor.monotonic())['square_corner_velocity']
        self.print_stats = lookup('print_stats', None)
        self.heaters = lookup('heaters')
        self.led = lookup('output_pin main_led', None)
        if self.led is None:
            self.missing['light'] = "no main light"
        variables = lookup('save_variables', None)
        if variables is None:
            self.missing['safe_save'] = "no [save_variables]"
        else:
            self.safe = SafeSave(variables)
        for changes in self.templates.values():
            for section in changes:
                self.originals[section] = lookup(section).template
        self._read_saved()
        for name in self.values:
            self._apply(name)
        self.active = self.reactor.monotonic()
        self.reactor.register_timer(self._check, self.active + CHECK_TIME)
    def _handle_disconnect(self):
        if self.safe is not None:
            self.safe.finish()
    def _apply(self, name):
        value = self.values[name] if name not in self.missing else None
        for section, template in self.templates.get(name, {}).items():
            use = template if value in ('on', 'quick') else self.originals[section]
            self.printer.lookup_object(section).template = use
        if name == 'safe_save' and self.safe is not None:
            if value == 'on':
                self.safe.on()
            else:
                self.safe.off()
        elif name == 'load_purge':
            self.head_time = None
            self._read_heads()
        elif name == 'corners':
            # Only touched if the choice changes, so a value typed by hand stays
            speed = self.corner_speed if value == 'usual' else float(value)
            if speed != self.corner_now:
                self.toolhead.set_max_velocities(None, None, speed, None)
                self.corner_now = speed
        elif name == 'light':
            self.active = self.reactor.monotonic()
    def _read_heads(self):
        # Which heads hold PLA, from the touchscreen's own file
        try:
            when = os.stat(self.head_file).st_mtime
            if when == self.head_time:
                return
            self.head_time = when
            parser = configparser.RawConfigParser(strict=False)
            parser.read(self.head_file)
            # The screen leaves a head out of this file while it is on "PLA"
            types = [parser.get('printer_head_%d' % i, 'filament_type',
                                fallback='PLA').strip().strip('"').upper()
                     for i in range(7)]
        except Exception as e:
            if self.head_time != 0.:
                logging.warning("everyday_options: %s: %s", self.head_file, e)
            self.head_time, types = 0., [''] * 7
        quick = self.values['load_purge'] == 'quick'
        self.purge_feed = [QUICK_FEED if quick and t in QUICK_TYPES
                           else USUAL_FEED for t in types]
    # Every two seconds
    def _check(self, eventtime):
        if self.printer.is_shutdown():
            return self.reactor.NEVER
        try:
            if self.values['load_purge'] == 'quick':
                self._read_heads()
            idle = self._idle_time(eventtime)
            if self.led is not None and self.values['light'] != 'on':
                self._light(eventtime, idle)
            elif self.light_off:
                self._set_light(1)
            if (self.values['tidy'] == 'weekly' and idle > TIDY_IDLE
                and self.tidy['state'] != 'working'
                and not 0. <= time.time() - self.tidy['last'] < WEEK):
                self._start_tidy()
        except Exception:
            logging.exception("everyday_options")
        return self.reactor.monotonic() + CHECK_TIME
    def _idle_time(self, eventtime):
        busy = False
        if self.print_stats is not None:
            busy = self.print_stats.get_status(eventtime)['state'] in (
                'printing', 'paused')
        targets = [h.target_temp for h in self.heaters.heaters.values()]
        seen = (list(self.toolhead.get_position()), targets)
        if busy or any(targets) or seen != self.last_seen:
            self.active = eventtime
        self.last_seen = seen
        return eventtime - self.active
    def _light(self, eventtime, idle):
        value = self.led.get_status(eventtime)['value']
        if value != self.light_seen:
            # Someone used the light by hand. That counts as use
            if self.light_seen is not None:
                self.active, idle = eventtime, 0.
            self.light_seen = value
            if value:
                self.light_off = False
        if value and idle >= 60. * int(self.values['light']):
            self._set_light(0)
        elif self.light_off and not value and idle <= 0.:
            self._set_light(1)
    def _set_light(self, value, run=None):
        # Through the G-code queue, so never in the middle of Sovol's bed photo,
        # which is one command and needs the light its own way
        self.light_off, self.light_seen = not value, float(value)
        (run or self.gcode.run_script)("SET_PIN PIN=main_led VALUE=%d" % (value,))
    def cmd_LIGHT_ON(self, gcmd):
        self.active = self.reactor.monotonic()
        if self.led is not None and not self.led.get_status(self.active)['value']:
            self._set_light(1, self.gcode.run_script_from_command)
    # Tidying up
    def _old_files(self):
        old = []
        def add(folder, pattern, keep):
            groups = {}
            try:
                names = os.listdir(folder)
            except OSError:
                return
            for n in names:
                m = re.match(pattern + '$', n)
                path = os.path.join(folder, n)
                if m and os.path.isfile(path) and not os.path.islink(path):
                    groups.setdefault(m.group(1), []).append(path)
            for paths in groups.values():
                # The date is in the name, so the names sort by age
                old.extend(sorted(paths)[:-keep])
        add(self.config_folder, r'(printer)-\d{8}_\d{6}\.cfg', KEEP_SETTINGS)
        add(self.log_folder, r'(\w+\.log)\.\d{4}-\d\d-\d\d', KEEP_LOGS)
        return old
    def _start_tidy(self):
        self.tidy['state'] = 'working'
        self.tidy_thread = threading.Thread(target=self._tidy, daemon=True)
        self.tidy_thread.start()
    def _tidy(self):
        freed, problem = 0, None
        for path in self._old_files():
            try:
                size = os.path.getsize(path)
                os.unlink(path)
                freed += size
            except OSError as e:
                problem = str(e)
        if self.journal:
            try:
                out = subprocess.run(
                    ['sudo', '-n', 'nice', '-n', '19', 'journalctl',
                     '--vacuum-size=' + JOURNAL_SIZE], timeout=120,
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT).stdout.decode(errors='replace')
                for n, unit in re.findall(
                    r'freed ([\d.]+)([BKMG])', out):
                    freed += float(n) * 1024 ** 'BKMG'.index(unit)
            except Exception as e:
                problem = "system journal: %s" % (e,)
        if problem:
            logging.warning("everyday_options: tidy: %s", problem)
        self.tidy = {'state': 'done', 'last': time.time(),
                     'freed_mb': round(freed / 1048576., 1)}
        self._write_saved()
    def cmd_TIDY(self, gcmd):
        if not gcmd.get_int('NOW', 0):
            old = self._old_files()
            gcmd.respond_info(
                "%d old files, %.0f MB, can go. The newest %d settings copies and"
                " %d days of each log stay. The system's own journal is cut to %s."
                " TIDY NOW=1 removes them, which can't be undone" % (
                    len(old), sum(os.path.getsize(p) for p in old) / 1048576.,
                    KEEP_SETTINGS, KEEP_LOGS, JOURNAL_SIZE))
            return
        state = self.print_stats.get_status(self.reactor.monotonic())['state']
        if state in ('printing', 'paused'):
            raise gcmd.error("TIDY waits until the print has ended")
        if self.tidy['state'] == 'working':
            raise gcmd.error("TIDY is still busy")
        self._start_tidy()
        gcmd.respond_info("Tidying up in the background")
    # The choices
    def cmd_EVERYDAY_OPTION(self, gcmd):
        name = gcmd.get('NAME', None)
        if name is not None:
            name = name.strip().lower()
            table = {o[0]: [c[0] for c in o[3]] for o in OPTIONS}
            if name not in table:
                raise gcmd.error("EVERYDAY_OPTION needs NAME=" + ", ".join(table))
            value = gcmd.get('VALUE').strip().lower()
            if value not in table[name]:
                raise gcmd.error("%s needs VALUE=%s" % (
                    name, ", ".join(table[name])))
            if name in self.missing and value != table[name][0]:
                raise gcmd.error("%s isn't available: %s" % (
                    name, self.missing[name]))
            self.values[name] = value
            self._apply(name)
            self.is_saved = self._write_saved()
        msg = '\n'.join("%s: %s" % (title, dict(choices)[self.values[n]])
                        for n, title, about, choices in OPTIONS)
        if not self.is_saved:
            msg += "\nThis couldn't be saved, so a restart undoes it"
        gcmd.respond_info(msg)
    def _read_saved(self):
        try:
            with open(self.save_file, 'r') as f:
                saved = json.load(f)
            for name, title, about, choices in OPTIONS:
                value = saved['values'].get(name)
                if value in [c[0] for c in choices] and name not in self.missing:
                    self.values[name] = value
            self.tidy['last'] = float(saved.get('tidied', 0.))
        except FileNotFoundError:
            pass
        except Exception:
            logging.exception("everyday_options: can't read the saved choices")
    def _write_saved(self):
        try:
            with open(self.save_file + '.new', 'w') as f:
                json.dump({'values': self.values, 'tidied': self.tidy['last']}, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(self.save_file + '.new', self.save_file)
        except Exception:
            logging.exception("everyday_options: can't save the choices")
            return False
        return True
    def get_status(self, eventtime):
        return {'options': [
                    {'id': n, 'title': title,
                     'help': (about if n not in self.missing else
                              "Not available on this version"),
                     'value': self.values[n],
                     'choices': choices if n not in self.missing else choices[:1],
                     'command': "EVERYDAY_OPTION NAME=%s VALUE={value}" % (n,)}
                    for n, title, about, choices in OPTIONS],
                'purge_feed': self.purge_feed, 'light_off': self.light_off,
                'tidy': dict(self.tidy), 'saved': self.is_saved}

def load_config(config):
    return EverydayOptions(config)
