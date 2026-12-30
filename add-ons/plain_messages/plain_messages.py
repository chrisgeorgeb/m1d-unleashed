# Plainer messages and a live status line, for the Sovol M1D.
# Version 1
#
# Messages: rewords known messages just before they are shown. klippy.log keeps the
# original wording. A message that isn't in the lists below is shown as it is, and
# errors and popups are never hidden.
#
# Status: says what the printer is doing in Klipper's display message, the one M117
# sets. It is refreshed once a second from a timer. It sends no commands and makes
# no moves, so it can't slow a print down. Sovol's touchscreen doesn't show that
# message. It lists console lines on its message page, so the steps of a print start
# and of a load are also written there, one line each. Head changes are not.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# the configuration has a [plain_messages] section (see plain_messages.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import re, logging

REFRESH = 1.
KEEP_RESULT = 600.       # seconds that "Print finished" stays
REASON_WINDOW = 10.      # a warning this soon before a pause is its reason

def _why(details):
    # Turns "enabled=0, channel_filament=False, docked=True" into words
    vals = {k: v.lower() not in ('false', '0', 'none', '')
            for k, v in re.findall(r'(\w+)=(\w*)', details)}
    def off(*names):
        return any(vals.get(n) is False for n in names)
    why = []
    if off('T0_channel', 'T0_head'):
        why.append("T0 has no filament")
    if off('channel_filament', 'target_channel'):
        why.append("no filament in its feeder")
    if off('target_head_filament'):
        why.append("no filament in the head")
    if off('enabled', 'target_enabled'):
        why.append("the head is switched off in the settings")
    if ((vals.get('docked') is False and vals.get('attached') is False)
        or (vals.get('target_docked') is False
            and vals.get('target_attached') is False)):
        why.append("the head is neither in its dock nor on the carriage")
    return ', '.join(why) or details

def _heads(text):
    return ' and '.join(text.replace(' ', '').split(','))

HEAD_HELP = " Check the head and its dock before you carry on."
# Text to look for, and what to show. None hides it (information only).
# The text must match from start to end.
RULES = [
    # Bed level and T0's height
    (r"Bed Mesh state has been saved to profile \[.*?\] for the current session\..*",
     "Bed scan finished"),
    (r"probe_eddy_current: stddev=\S+ in \d+ queries The SAVE_CONFIG command .*",
     "Bed sensor calibrated"),
    (r"ZoffsetCalibration: Applied and staged eddy temperature drift .*", None),
    (r"ZoffsetCalibration: Toolhead move \.\.\.", None),
    (r"ZoffsetCalibration: Toolhead probing \.\.\.",
     "Measuring T0's height: first touch"),
    (r"ZoffsetCalibration: Toolhead verifying the difference .* (\d+)/10\.",
     r"Measuring T0's height: check \1"),
    (r"ZoffsetCalibration: Toolhead check success\.",
     "Measuring T0's height: the last two touches agree"),
    (r"ZoffsetCalibration: Eddy data already exists",
     "The bed sensor is already calibrated"),
    (r"ZoffsetCalibration: Eddy probe failed \((.*)\)\. Retrying.*",
     r"The bed sensor gave a bad reading, trying again (\1)"),
    (r"ZoffsetCalibration: Eddy calibration failed \((.*)\)\. Reinit.*",
     r"The bed sensor calibration failed, starting it again (\1)"),
    (r"ZoffsetCalibration: Probe stability check failed ten times\..*",
     "T0's touches didn't agree in ten tries. Measuring again."),
    (r"ZoffsetCalibration: Toolhead probe more than ten times\.",
     "T0's height couldn't be measured: the touches kept differing. Clean T0's tip"
     " and the plate, then try again."),
    (r"Must calibrate probe_eddy_current first",
     "The bed sensor isn't calibrated yet. Run a full home (G28) first."),
    # Other calibrations: here SAVE_CONFIG really is needed
    (r"(.*\S)\s+The SAVE_CONFIG command will update the printer config(?:uration)?"
     r"(?: file)? and restart the printer\.?",
     r"\1 To keep this, run SAVE_CONFIG. It restarts the printer."),
    # Everyday errors
    (r"Must home axis first: .*", "Home the printer first"),
    (r"Must home first.*", "Home the printer first"),
    (r"Extrude below minimum temp.*",
     "The nozzle is too cold to move filament. Heat it first."),
    (r"Move out of range: (\S+) (\S+) (\S+).*",
     r"That move would leave the printer's range (X \1, Y \2, Z \3)"),
    (r"SD busy", "A print is already running"),
    (r"Printer is not ready.*",
     "Klipper is still starting. Try again in a moment."),
    (r"No operations in 30min!",
     "The print has been paused for 30 minutes"),
    (r"error: ?Invalid tool number.*", "There is no such head. Use T0 to T6."),
    # Print start, pause and end
    (r"Thermal adjust (?:enabled|disabled)", None),
    (r"AuxFeed: All channels calibrated for clog detection",
     "Clog detection is ready on all feeders"),
    (r"AuxFeed: available channels calibrated for clog detection",
     "Clog detection is ready on the feeders that work"),
    (r"AuxFeed: clog detection disabled for Ch(.*) because the motion sensor .*",
     lambda m: "No clog detection on feeder %s: the motion sensor didn't reset"
     % (_heads(m.group(1).replace('Ch', '')),)),
    (r"Finish Print!", "Print finished"),
    (r"Cancel Print Success!", "Print cancelled"),
    (r"PAUSE Print Success!", "Print paused"),
    (r"Print already paused", "The print is already paused"),
    (r"Print is not paused(?:, resume aborted)?", "The print isn't paused"),
    (r"Error: Fan (\S+) RPM=0 but fan is running",
     r"Fan \1 isn't turning although it is switched on. Check its plug and blades."),
    # Filament
    (r"Channel (\d) Filament Suspected Clog",
     r"Feeder \1's filament stopped moving. Checking for a clog."),
    (r"Channel (\d) Filament Clog",
     r"Feeder \1's filament is stuck. Check for a blocked nozzle or a tangled"
     r" spool, then press Resume."),
    (r"Channel (\d) Filament Broken",
     r"Filament has run out or snapped at feeder \1"),
    (r"Channel (-?\d+) clog check unavailable: motion sensor error\..*",
     r"Feeder \1 couldn't be checked for a clog: its motion sensor gave no reading."
     r" The print stays paused."),
    (r"AuxFeed: Already loading/unloading", "Filament is already loading or unloading"),
    (r"AuxFeed: Cannot (?:load|unload) while prefeeding",
     "The feeder is still taking in filament. Try again when it stops."),
    (r"AuxFeed: Nozzle sensor not configured",
     "The filament sensor in the head isn't set up"),
    (r"AuxFeed Load Failed - (.*)",
     r"Loading failed: \1. Cut the filament tip flat, push it in again and retry."),
    (r"AuxFeed Unload Failed - Filament stuck or clog detected",
     "Unloading failed: the filament is stuck. Heat the head and try again."),
    (r"AuxFeed Unload Failed - (.*)", r"Unloading failed: \1"),
    (r"AuxFeed: (?:Load|Unload) End \(SUCCESS\).*", None),
    (r"AuxFeed: Starting async unload .*", None),
    (r"FILAMENT RUNOUT on T(\d): source filament was unloaded\..*",
     r"Filament ran out on T\1, and the rest was unloaded. Load new filament, then"
     r" press Resume."),
    (r"FILAMENT RUNOUT on T(\d): continue-printing target T(-?\d+) not ready"
     r" \((.*)\)\..*",
     lambda m: "Filament ran out on T%s, and T%s can't take over: %s. The print is"
     " paused." % (m.group(1), m.group(2), _why(m.group(3)))),
    (r"FILAMENT RUNOUT on T(\d): not the configured continue-printing source .*",
     r"Filament ran out on T\1, which has no backup head set. Load new filament,"
     r" then press Resume."),
    (r"FILAMENT RUNOUT on T(\d): continue-printing config invalid .*",
     r"Filament ran out on T\1, and its backup head isn't set up properly. Load new"
     r" filament, then press Resume."),
    (r"RESUME REJECTED: No filament detected in fixed head T0\..*",
     "Can't resume: T0 has no filament. Load it, then press Resume."),
    (r"RESUME REJECTED: \D*T(-?\d+) is not ready[^(]*\((.*)\)\.?",
     lambda m: "Can't resume: T%s isn't ready, %s"
     % (m.group(1), _why(m.group(2)))),
    # Head changes
    (r"(?:E1 )?Failed to grab nozzle T(\d) after retries",
     r"T\1 couldn't be picked up." + HEAD_HELP),
    (r"E1 GRAB T(\d) failed: no retries left, tool change aborted",
     r"T\1 couldn't be picked up." + HEAD_HELP),
    (r"(?:E2 )?Failed to place nozzle T(\d) after retries",
     r"T\1 couldn't be put back in its dock." + HEAD_HELP),
    (r"(?:E3 )?Multiple hotends dropped, please put all hotends back",
     "More than one head is out of its dock. Put them back, then try again."),
    (r"Multiple hotends (?:still )?dropped, please put hotend back first: (.*)",
     lambda m: "More than one head is out of its dock: %s. Put them back first."
     % (_heads(m.group(1)),)),
    (r"(?:E\d )?TOGGLE blocked: multiple slots empty \((.*)\)",
     lambda m: "More than one dock is empty: %s. Put the heads back first."
     % (' and '.join('T' + n for n in re.findall(r'S(\d):0', m.group(1))),)),
    (r"System in FAULT state, operation blocked",
     "Head changes are locked after an earlier fault. Put every head in its dock,"
     " then run NOZZLE_CLEAR_FAULT."),
    (r"(?:E\d )?GRAB T(\d): slot already empty, cannot grab",
     r"T\1 can't be picked up: its dock is empty"),
    (r"(?:E\d )?PLACE T(\d): slot already occupied, cannot place",
     r"T\1 can't be put back: its dock is already full"),
    (r"(?:E\d )?PLACE T(\d): no reliably attached nozzle, cannot place",
     r"T\1 can't be put back: no head was found on the carriage"),
    (r"(?:E\d )?PLACE T(\d): all slots full but nozzle lock did not open",
     r"All docks are full, but the head lock didn't open (T\1)"),
    (r"(?:E\d )?Filament not detected for T(\d), please insert filament and resume",
     r"T\1 has no filament. Load it, then press Resume."),
    (r"T(\d) thermistor fault: temperature=(\S+), tool change rejected",
     r"T\1's temperature reading is wrong (\2 C), so it wasn't picked up. Check its"
     r" cable and contacts."),
    (r"Nozzle state abnormal, expected nozzle T(\d) on hotend but slot is occupied",
     r"T\1 should be on the carriage, but its dock is full. Check the heads."),
    (r"(?:Nozzle state abnormal, please check the system"
     r"|No empty slot, system state abnormal)",
     "The printer can't tell which head is on the carriage. Check the heads."),
    (r"Collision avoidance ignored: .*", None),
    (r"Collision avoidance: (?:saved mode|lift Z|Z not homed|no Z headroom).*", None),
    (r"Collision avoidance done: .*",
     "The head bumped into something. The printer homed again and carries on."),
    (r"Collision avoidance failed: (.*)",
     r"The head bumped into something, and homing again failed: \1"),
]
# Never hidden, whatever the list says
IMPORTANT = ('!!', '##')

# Shown while a command runs. The innermost one counts.
STEPS = {
    'START_PRINT': "Starting the print",
    'HOME_CHANNEL_SELECTOR': "Homing the filament selector",
    'G28': "Homing",
    'QUAD_GANTRY_LEVEL': "Levelling the gantry",
    'Z_OFFSET_CALIBRATION': "Measuring T0's height",
    'BED_MESH_CALIBRATE_BASE': "Scanning the bed",
    'PAUSE': "Pausing",
    'RESUME': "Resuming",
    'CANCEL_PRINT': "Cancelling the print",
    'END_PRINT': "Finishing the print",
    '_EXTRUDERF_LOAD': "Loading T0",
    '_EXTRUDERF_UNLOAD': "Unloading T0",
    '_FLEXIBL_LOAD_FILAMENT': "Loading {head}",
    '_FLEXIBL_UNLOAD_FILAMENT': "Unloading {head}",
    '_TIMEOUT_CLEAN_NOZZLE': "Cleaning {NOZZLE}",
    '_CLOG_RETRY_NOZZLE': "Clearing {NOZZLE} after a clog",
    'INPUT_SHAPER': "Measuring vibration",
    'TOOL_LOCATE': "Measuring where the heads sit",
    'HEAD_HEIGHT_CHECK': "Checking the head heights",
    'PID_CALIBRATE': "Tuning a heater",
}

# These also get a line in the console and on the touchscreen's message page
ANNOUNCED = ('START_PRINT', 'HOME_CHANNEL_SELECTOR', 'G28', 'QUAD_GANTRY_LEVEL',
             'Z_OFFSET_CALIBRATION', 'BED_MESH_CALIBRATE_BASE',
             '_TIMEOUT_CLEAN_NOZZLE', '_EXTRUDERF_LOAD', '_EXTRUDERF_UNLOAD', '_FLEXIBL_LOAD_FILAMENT',
             '_FLEXIBL_UNLOAD_FILAMENT', 'TEMPERATURE_WAIT')

class PlainMessages:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.reword = config.getint('reword', 1, minval=0, maxval=1)
        self.status = config.getint('status', 1, minval=0, maxval=1)
        self.announce = config.getint('announce', 1, minval=0, maxval=1)
        self.save_scan = config.getint('save_bed_scan', 1, minval=0, maxval=1)
        self.rules = [(re.compile(pattern, re.S), text)
                      for pattern, text in RULES]
        self.display = self.printer.load_object(config, 'display_status')
        self.steps = []
        self.shown = None
        self.starting = False
        self.last_line = (-99., '')
        self.notice = (0., '')
        self.last_state = 'standby'
        self.state_time = 0.
        self.base_raw = self.gcode.respond_raw
        if self.reword or self.status:
            self.gcode.respond_raw = self._respond_raw
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
    def _handle_ready(self):
        if self.status or self.announce:
            for cmd, label in STEPS.items():
                self._wrap(cmd, label)
            self._wrap('TEMPERATURE_WAIT', None)
        if self.status:
            self.reactor.register_timer(self._refresh,
                                        self.reactor.monotonic() + REFRESH)
        if self.save_scan:
            self._wrap('SAVE_CONFIG_NO_RESTART', None, self._saved)
            self._wrap('BED_MESH_CALIBRATE', None, self._bed_scan)
    def _wrap(self, cmd, label, handler=None):
        base = self.gcode.register_command(cmd, None)
        if base is None:
            logging.info("plain_messages: no command %s", cmd)
            return
        if handler is None:
            handler = self._step
        self.gcode.register_command(
            cmd, lambda gcmd: handler(gcmd, base, label),
            desc=self.gcode.gcode_help.get(cmd))
    # Messages
    def _respond_raw(self, msg):
        try:
            msg = self._translate(msg)
        except Exception:
            logging.exception("plain_messages: showing the original")
        if msg is not None:
            self.base_raw(msg)
    def _translate(self, msg):
        prefix, lines = '', msg.split('\n')
        m = re.match(r"(//|!!|##|echo:) ?", lines[0])
        if m is not None:
            prefix = m.group(1)
            lines = [l[len(prefix):] if l.startswith(prefix) else l
                     for l in lines]
        text = ' '.join(' '.join(lines).split())
        new = self._reword(text) if self.reword else text
        if prefix in IMPORTANT or (not prefix and text.startswith('Channel ')):
            self.notice = (self.reactor.monotonic(), new or text)
        if not prefix and text.startswith('Channel '):
            # The touchscreen skips lines without a prefix
            msg, prefix = '// ' + msg, '//'
            logging.info("plain_messages: %s", text)
        if new == text:
            return msg
        if new is None:
            return msg if prefix in IMPORTANT else None
        if prefix != '//':
            # Klipper has already logged the // ones
            logging.info("plain_messages: shown for %r: %s", text, new)
        return ('%s %s' % (prefix, new)).strip()
    def _reword(self, text):
        m = re.fullmatch(r"(?:Recoverable tool-change abort: )?(.*?)"
                         r"(; print remains paused|; resume aborted)?", text)
        if m.group(0) != m.group(1):
            text = self._reword(m.group(1)) or m.group(1)
            if m.group(2):
                text = text.rstrip('.') + '. The print stays paused.'
            return text
        for pattern, new in self.rules:
            m = pattern.fullmatch(text)
            if m is not None:
                if new is None:
                    return None
                return new(m) if callable(new) else m.expand(new)
        return text
    # Status
    def _step(self, gcmd, base, label):
        entry = [None]
        try:
            entry[0] = (self._wait_text(gcmd) if label is None
                        else self._label(label, gcmd))
        except Exception:
            logging.exception("plain_messages: no status for this step")
        cmd = gcmd.get_command()
        start = cmd == 'START_PRINT'
        self.starting = self.starting or start
        self.steps.append(entry)
        try:
            if self.announce and cmd in ANNOUNCED:
                self._announce(entry[0])
            res = base(gcmd)
            if self.announce and start:
                self._line("Print start finished")
            return res
        finally:
            self.steps = [e for e in self.steps if e is not entry]
            if start:
                self.starting = False
    def _announce(self, text):
        try:
            text = text() if callable(text) else text
            now = self.reactor.monotonic()
            stats = self.printer.lookup_object('print_stats', None)
            stats = stats.get_status(now) if stats is not None else {}
            if (stats.get('state') == 'printing' and not self.starting
                and stats.get('filament_used')):
                # Under way: head changes and their cleaning stay quiet
                return
            if text:
                self._line(text)
        except Exception:
            logging.exception("plain_messages: no line for this step")
    def _line(self, text):
        now = self.reactor.monotonic()
        when, last = self.last_line
        if text != last or now > when + 5.:
            self.last_line = (now, text)
            self.gcode.respond_info(text)
    def _head(self):
        extruder = self.printer.lookup_object('toolhead').get_extruder()
        if extruder.get_name() == 'extruder':
            return 'T0'
        changer = self.printer.lookup_object('nozzle_changer', None)
        head = changer.get_current_nozzle_id() if changer is not None else -1
        return 'T%d' % (head,) if 1 <= head <= 6 else 'the head'
    def _label(self, label, gcmd):
        if '{head}' in label:
            return lambda: label.format(head=self._head())
        if '{NOZZLE}' in label:
            head = gcmd.get_int('NOZZLE', -1)
            return label.format(NOZZLE='T%d' % (head,) if 0 <= head <= 6
                                else 'the nozzle')
        return label
    def _wait_text(self, gcmd):
        sensor = gcmd.get('SENSOR')
        low = gcmd.get_float('MINIMUM', float('-inf'))
        high = gcmd.get_float('MAXIMUM', float('inf'))
        obj = self.printer.lookup_object('heaters').lookup_heater(
            sensor.split()[-1])
        name = {'heater_bed': 'the bed', 'extruder': 'T0'}.get(
            sensor, sensor.split()[-1].replace('Nozzle_', 'T'))
        def text():
            now = self.reactor.monotonic()
            temp, target = obj.get_temp(now)
            if low <= temp <= high:
                return None
            goal = target if low <= target <= high else (
                low if temp < low else high)
            return ("Heating %s: %.0f of %.0f C" if temp < low else
                    "Cooling %s: %.0f, waiting for %.0f C") % (name, temp, goal)
        return text
    def _current_step(self):
        for entry in reversed(self.steps):
            text = entry[0]() if callable(entry[0]) else entry[0]
            if text:
                return text
        return None
    def _describe(self, now):
        stats = self.printer.lookup_object('print_stats', None)
        stats = stats.get_status(now) if stats is not None else {}
        state = stats.get('state', 'standby')
        if state != self.last_state:
            self.last_state, self.state_time = state, now
        step = self._current_step()
        if step is not None:
            return step
        if state == 'printing':
            if not stats.get('filament_used'):
                return "Starting the print"
            text = "Printing with %s" % (self._head(),)
            info = stats.get('info') or {}
            if info.get('current_layer') and info.get('total_layer'):
                text += ", layer %d of %d" % (info['current_layer'],
                                              info['total_layer'])
            return text
        if state == 'paused':
            when, why = self.notice
            if not why or when < self.state_time - REASON_WINDOW:
                return "Paused"
            return why if why.startswith('Print ') else "Paused. " + why
        if now < self.state_time + KEEP_RESULT:
            if state == 'complete':
                return "Print finished"
            if state == 'cancelled':
                return "Print cancelled"
            if state == 'error':
                return "Print stopped: %s" % (
                    self._reword(' '.join(stats.get('message', '').split()))
                    or 'see the console',)
        return None
    def _refresh(self, eventtime):
        try:
            text = self._describe(eventtime)
            current = self.display.message
            ours = (not current or current == self.shown
                    or current.startswith('Loaded: '))
            if ours and text is not None:
                self.display.message = text
            elif current and current == self.shown:
                # Nothing to say: free the line for the list of loaded heads
                self.display.message = None
            self.shown = text
        except Exception:
            # Never let the status line stop the printer
            logging.exception("plain_messages: status line is off")
            return self.reactor.NEVER
        return eventtime + REFRESH
    # Saving without a restart
    def _saved(self, gcmd, base, label):
        # Sovol's command writes everything to printer.cfg but leaves Klipper's
        # "unsaved" mark on, so Mainsail keeps offering SAVE CONFIG.
        base(gcmd)
        autosave = self.printer.lookup_object('configfile').autosave
        autosave.status_save_pending = {}
        autosave.save_config_pending = False
    def _bed_scan(self, gcmd, base, label):
        # A scan by hand: save it, unless other unsaved changes were waiting
        now = self.reactor.monotonic()
        config = self.printer.lookup_object('configfile')
        stats = self.printer.lookup_object('print_stats', None)
        state = (stats.get_status(now)['state'] if stats is not None
                 else 'standby')
        others = config.get_status(now)['save_config_pending']
        base(gcmd)
        if (others or state in ('printing', 'paused') or self.steps
            or not config.get_status(now)['save_config_pending']):
            return
        self.gcode.run_script_from_command("SAVE_CONFIG_NO_RESTART")
        gcmd.respond_info("Bed scan saved. No restart needed.")

def load_config(config):
    return PlainMessages(config)
