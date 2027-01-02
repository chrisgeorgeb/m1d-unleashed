# Is the printer healthy? Tests for the Sovol M1D. Version 2.
#
#   SELF_TEST TEST=system      boards and motor drivers, sensors, storage and network,
#                              camera and light. One fault doesn't stop the others
#   SELF_TEST TEST=object      the camera sees an object that you put on the bed
#   SELF_TEST TEST=spin        each fan turns at the right speed
#   SELF_TEST TEST=travel      X, Y and Z travel their full length and lose no steps
#   SELF_TEST TEST=height      the bed sensor measures one point ten times
#   SELF_TEST TEST=heaters     each nozzle and the bed heat fast enough
#   SELF_TEST_STOP             ends the test that runs now
#
# No test changes a setting. The bed must be empty for travel, height and object.
# test_run (version 3) starts these tests one after another, together with the toolhead
# change test and the filament selector test, and keeps the results.
#
# Some limits compare a value with the last good one of the same printer, so that wear
# shows before a print fails. They are kept in self_test.saved, beside printer.cfg.
#
# This one file has two parts:
#  - Klipper loads it for the [self_test] section (see self_test.cfg)
#  - Klipper starts it a second time as a separate program for the camera, the memory
#    and the network, so that Klipper itself never waits for those
#
# This file is an addition. It changes none of Sovol's files.
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, os, subprocess, sys, time

NAMES = {'mcu': "Mainboard 1", 'main_mcu': "Mainboard 2",
         'extruder_mcu': "Toolhead 0 board",
         'flexible_extruder_mcu': "Toolheads 1 to 6 board",
         'nozzle_heater_mcu': "Nozzle heater board",
         'auxiliary_feed_mcu': "AFS board", 'hot_mcu': "Chamber heater board"}
NOT_NEEDED = ('hot_mcu',)               # the chamber heater is an extra
DRIVERS = {'stepper_x': "X motor of toolhead 0",
           'dual_carriage': "X motor of toolheads 1 to 6",
           'stepper_y': "Y motor 1", 'stepper_y1': "Y motor 2",
           'stepper_z': "Z motor 1", 'stepper_z1': "Z motor 2",
           'stepper_z2': "Z motor 3", 'stepper_z3': "Z motor 4",
           'extruder': "Filament motor of toolhead 0",
           'flexible_extruder': "Filament motor of toolheads 1 to 6",
           'manual_stepper extruder_z_stepper': "Lift motor of toolhead 0",
           'manual_stepper tool_changer_stepper': "Selector motor of the AFS",
           'extruder_stepper feed_stepper': "Filament motor of the AFS"}
LISTEN = 8.                 # seconds in which no message between the boards may be lost
LOST = 5                    # so many repeated messages are too many
LOW_MEMORY, REFUSED = 80, 3  # MB, and refused requests since the start
HOT_COMPUTER = 80.          # C
COLD, SPREAD = 45., 8.      # C. Nozzles that were off for long have the same temperature
GRAVITY = 9806.65           # mm/s2. A sensor at rest measures this
GRAVITY_OFF = .25
FAN_TIME = 24.              # s. A nozzle fan needs up to 10 s for its full speed
FAN_STEADY = .03
FAN_LOW = .7                # of the other fans, or of its last good speed
FAN_SLOWER = .9             # a part fan at 60% must turn at less than this share
HOT_NOZZLE = 45.            # C. Above it Sovol's code runs the nozzle fan
ROOM = 30.                  # mm above the bed during the travel test
LEAVE = 3
AXIS_LOOK, AXIS_BAD = .1, .5    # mm. A lost step is at least about 0.8 mm
HEIGHT_LOOK, HEIGHT_BAD = .03, .08      # mm between the lowest and highest measurement
HEAT_FROM, HEAT_TO, HEAT_SET = 100., 140., 158.     # C, the nozzle test
HEAT_LEAST = 3.4            # C/s. Measured on healthy nozzles: 4.6 to 5.6
HEAT_SLOW, HEAT_FAST = .8, 1.4      # share of the last good value
HEAT_DEAD, HEAT_DEAD_TIME = 6., 14. # so little in so many seconds: it doesn't heat
BED_RISE, BED_TIME, BED_HOT = 10., 90., 60.
BED_DEAD, BED_DEAD_TIME = 1.5, 45.
BED_LEAST = .15             # C/s. Measured on a healthy bed: 0.40 to 0.45
QUICK = 2.                  # s. A quicker answer teaches the camera nothing
WORST = ('passed', 'check', 'failed')
MOST_ACCEL = 10000.         # mm/s2, for the moves of a test
# How bed_check ends a homing if nobody said that the bed is clear. No fault of a part
NOT_CLEAR = {"Bed check: stopped": "The bed isn't clear",
             "Bed check: nobody answered": "Nobody answered the question about the bed"}

class Stopped(Exception):
    pass

def short(value, digits=2):
    return ("%%.%df" % (digits,)) % (value,)

class Report:
    # What one test found. The worst line decides
    def __init__(self):
        self.rows, self.state, self.text, self.group = [], 'passed', "", ""
    def add(self, name, value, state='passed', why=""):
        # state None: shown, but it doesn't count
        row = {'name': name, 'value': value, 'state': state or 'info'}
        if self.group:
            row['group'] = self.group
        self.rows.append(row)
        if state in WORST and WORST.index(state) > WORST.index(self.state):
            self.state, self.text = state, why or "%s: %s" % (name, value)

class SelfTest:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        folder = os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file']))
        self.folder = folder
        self.save_file = os.path.join(folder, 'self_test.saved')
        self.camera = config.get('camera', "http://localhost:8080/?action=snapshot")
        self.light = config.get('light', 'main_led')
        self.center = config.getfloatlist('center', (154.5, 148.5), count=2)
        self.x_range = config.getfloatlist('x_range', (0., 295.), count=2)
        self.x_range_other = config.getfloatlist('x_range_other', (75., 360.), count=2)
        self.y_range = config.getfloatlist('y_range', (5., 290.), count=2)
        self.z_high = config.getfloat('z_high', 130., minval=60., maxval=300.)
        self.speed = config.getfloat('speed', 400., above=0.)
        self.script = os.path.abspath(__file__)
        if self.script.endswith('.pyc'):
            self.script = self.script[:-1]
        self.active, self.ask_stop, self.line, self.part = None, False, "", 0.
        self.begun = 0.
        self.span = (0., 1.)        # the piece of the whole test that runs now
        self.steps = []             # the groups of the system test: name and state
        self.question = None        # what a person must do now: title and text
        self.bed_empty = True       # False while the object can be on the bed
        self.results, self.good = {}, {}
        self._read_saved()
        for name, handler, text in (
                ('SELF_TEST', self.cmd_SELF_TEST, "Test a part of the printer: TEST="),
                ('SELF_TEST_STOP', self.cmd_SELF_TEST_STOP, "End the self-test")):
            self.gcode.register_command(name, handler, desc=text)
        self.printer.lookup_object('webhooks').register_endpoint(
            'self_test/stop', self._handle_stop)
    # What the printer has
    def _object(self, name):
        return self.printer.lookup_object(name, None)
    def _status(self, name):
        obj = self._object(name)
        return {} if obj is None else obj.get_status(self.reactor.monotonic())
    def tests(self):
        # id: seconds
        have = {'system': 40, 'spin': 45, 'travel': 150, 'height': 60,
                'heaters': 300}
        if hasattr(self._object('bed_check'), '_look'):
            have['object'] = 60
        return have
    def _fitted(self):
        active = self._status('save_variables').get('variables', {}).get(
            'active_nozzles') or []
        return [h for h in range(7) if h >= len(active) or active[h]]
    # Commands
    def cmd_SELF_TEST(self, gcmd):
        test = gcmd.get('TEST', '').strip().lower()
        if test not in self.tests():
            raise gcmd.error("SELF_TEST needs TEST= with one of: %s"
                             % (', '.join(sorted(self.tests())),))
        if self.active is not None:
            raise gcmd.error("A self-test is already running")
        state = self._status('print_stats').get('state')
        if state in ('printing', 'paused'):
            raise gcmd.error("No self-test now: a print is %s" % (state,))
        feeder = self._status('auxiliary_feed')
        if feeder.get('loading') or feeder.get('unloading'):
            raise gcmd.error("No self-test now: filament is being loaded or unloaded")
        self.active, self.ask_stop, self.line, self.part = test, False, "", 0.
        self.begun = self.reactor.monotonic()
        if test == 'object':
            # A person takes part. A print that starts must not wait for the G-code lock
            # until they answer, so this test holds it only while it looks
            self.reactor.register_callback(lambda e: self._test(gcmd, test))
        else:
            self._test(gcmd, test)
    def _test(self, gcmd, test):
        try:
            report = Report()
            getattr(self, '_test_' + test)(report)
        except Stopped as e:
            report.state, report.text = 'stopped', str(e) or "You stopped it"
        except self.printer.command_error as e:
            if self.printer.is_shutdown() and test != 'object':
                raise
            why = [t for s, t in NOT_CLEAR.items() if str(e).startswith(s)]
            report.state = 'stopped' if self.ask_stop or why else 'failed'
            report.text = ("You stopped it" if self.ask_stop else
                           why[0] if why else self._plain(e))
        except Exception as e:
            logging.exception("self_test: %s", test)
            report.state, report.text = 'failed', "The test itself went wrong: %s" % (e,)
        finally:
            self.active, self.question, self.line = None, None, ""
            self.span, self.steps = (0., 1.), []
        if report.state == 'passed' and not report.text:
            report.text = "No problem found"
        self.results = dict(self.results, **{test: {
            'time': int(time.time()), 'state': report.state, 'text': report.text,
            'rows': report.rows}})
        self._save()
        gcmd.respond_info("Self-test %s: %s. %s%s" % (
            test, {'check': "look at this"}.get(report.state, report.state), report.text,
            ''.join(["\n%s: %s" % (r['name'], r['value']) for r in report.rows])))
    def cmd_SELF_TEST_STOP(self, gcmd):
        if not self.stop():
            gcmd.respond_info("No self-test is running")
    def _handle_stop(self, web_request):
        web_request.send({'stopping': self.stop()})
    def stop(self):
        if self.active is None:
            return False
        self.ask_stop = True
        if self.question is not None:
            self._object('bed_check')._answer('stop', force=True)
        return True
    def _plain(self, error):
        lines = [l.strip() for l in str(error).split('\n') if l.strip()]
        text = lines[0] if lines else "It gave no result"
        return text[:1].upper() + text[1:]
    # Small tools
    def _wait(self, seconds):
        end = self.reactor.monotonic() + seconds
        while 1:
            if self.ask_stop:
                raise Stopped()
            now = self.reactor.monotonic()
            if self.printer.is_shutdown():
                raise self.printer.command_error("The printer stopped")
            if now >= end:
                return
            self.reactor.pause(min(end, now + .1))
    def _say(self, line, part):
        if self.ask_stop:
            raise Stopped()
        first, share = self.span
        self.line, self.part = line, first + share * part
    def _run(self, script):
        if self.ask_stop:
            raise Stopped()
        self.gcode.run_script_from_command(script)
    def _program(self, *args, timeout=30.):
        # The camera, the memory and the network in a program of their own. It gets
        # normal priority, and no processor that sends commands to the boards
        cmd = [sys.executable, self.script] + [str(a) for a in args]
        if os.path.exists("/usr/bin/taskset"):
            cmd = ["/usr/bin/taskset", "-c", "3"] + cmd
        end, text, child = self.reactor.monotonic() + timeout, b"", None
        try:
            child = subprocess.Popen(cmd, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            os.set_blocking(child.stdout.fileno(), False)
            while 1:
                try:
                    more = os.read(child.stdout.fileno(), 65536)
                    if not more:
                        break
                    text += more
                    continue
                except BlockingIOError:
                    pass
                if self.reactor.monotonic() > end:
                    return {'error': "it took too long"}
                self._wait(.05)
            return json.loads(text.decode())
        except (OSError, ValueError):
            logging.exception("self_test: program")
            return {'error': "the test program failed"}
        finally:
            if child is not None:
                child.kill()
                child.wait()
                child.stdout.close()
    # The parts that need no movement, no heat and no person. A fault in one group
    # doesn't stop the others
    def _test_system(self, report):
        groups = [("Boards", self._test_boards), ("Sensors", self._test_sensors),
                  ("Storage and Network", self._test_storage),
                  ("Camera and Light", self._test_cameras)]
        done = []
        for i, (title, test) in enumerate(groups):
            # A new list each time, else Klipper doesn't report the change
            self.steps = done + [{'name': title, 'state': 'running'}] + [
                {'name': name, 'state': 'waiting'} for name, t in groups[i + 1:]]
            self.span, report.group = (i / 4., .25), title
            try:
                test(report)
            except Stopped:
                raise
            except Exception as e:
                if self.printer.is_shutdown():
                    raise
                if self.ask_stop:
                    raise Stopped()
                if isinstance(e, self.printer.command_error):
                    text = self._plain(e)
                else:
                    logging.exception("self_test: %s", title)
                    text = "The test itself went wrong: %s" % (e,)
                report.add("This check", "Not completed", 'failed',
                           "%s: %s" % (title, text))
            found = [r['state'] for r in report.rows if r['group'] == title]
            done = done + [{'name': title, 'state': max(
                [s for s in found if s in WORST] or ['passed'], key=WORST.index)}]
    # Boards and motor drivers
    def _test_boards(self, report):
        boards = self.printer.lookup_objects('mcu')
        def read():
            found = {}
            for name, mcu in boards:
                short_name = name.split()[-1]
                s = (mcu.get_status(self.reactor.monotonic()) or {}).get(
                    'last_stats') or {}
                bus = self._status('canbus_stats ' + short_name)
                found[short_name] = [s.get('bytes_retransmit') or 0,
                                     s.get('bytes_invalid') or 0,
                                     bus.get('rx_error') or 0, bus.get('tx_error') or 0,
                                     bus.get('bus_state')]
            return found
        self._say("Listening to the boards", 0.)
        first = read()
        self._wait(LISTEN)
        last = read()
        for name, mcu in boards:
            name = name.split()[-1]
            title = NAMES.get(name, name)
            if hasattr(mcu, 'is_available') and not mcu.is_available():
                if name not in NOT_NEEDED:
                    report.add(title, "No answer", 'failed',
                               "The %s does not answer" % (title,))
                continue
            again, bad, rx, tx = [b - a for a, b in zip(first[name][:4], last[name][:4])]
            bus = last[name][4]
            if bus not in (None, 'active'):
                report.add(title, "Bad connection", 'failed',
                           "The connection of the %s has many errors. Check its cable"
                           % (title,))
            elif rx + tx > 0 or bad > 0 or again > LOST:
                report.add(title, "Messages lost", 'check',
                           "Messages to the %s were lost. Check its cable" % (title,))
            else:
                report.add(title, "Good")
        drivers = [(n, o) for n, o in self.printer.lookup_objects()
                   if n.startswith('tmc') and hasattr(o, 'mcu_tmc')]
        self._say("Asking the motor drivers", .7)
        good = 0
        for name, driver in drivers:
            stepper = name.split(None, 1)[1]
            title = DRIVERS.get(stepper, stepper)
            tmc = driver.mcu_tmc
            mcu = tmc.get_mcu() if hasattr(tmc, 'get_mcu') else None
            if mcu is not None and hasattr(mcu, 'is_available') and not mcu.is_available():
                continue            # its board is in the list already
            value, state, why = self._ask_driver(tmc)
            if state == 'passed':
                good += 1
            else:
                report.add(title, value, state, "%s: %s" % (title, why))
            self._wait(.02)
        if good:
            report.add("Motor drivers", "%d of %d good" % (good, len(drivers)))
        host = self._status('temperature_sensor Host_temp').get('temperature')
        if host:
            hot = host > HOT_COMPUTER
            report.add("Computer", "%.0f\u00b0" % (host,), 'check' if hot else 'passed',
                       "The computer of the printer is hot. Check the mainboard fan")
    def _ask_driver(self, tmc):
        values = {}
        for reg in ('DRV_STATUS', 'GSTAT'):
            for i in range(3):
                try:
                    values[reg] = tmc.get_register(reg)
                    break
                except self.printer.command_error:
                    if self.printer.is_shutdown():
                        raise
                    self._wait(.05)
            else:
                return "No answer", 'failed', "The driver does not answer"
        fields = tmc.get_fields()
        status = fields.get_reg_fields('DRV_STATUS', values['DRV_STATUS'])
        power = fields.get_reg_fields('GSTAT', values['GSTAT'])
        if any([status.get(f) for f in ('s2ga', 's2gb', 's2vsa', 's2vsb')]):
            return "Short circuit", 'failed', "The motor or its cable has a short circuit"
        if status.get('ot'):
            return "Too hot", 'failed', "The driver is too hot"
        if power.get('uv_cp'):
            return "Low voltage", 'failed', "The voltage of the driver is too low"
        if status.get('otpw'):
            return "Hot", 'check', "The driver is hot. Check the mainboard fan"
        return "Good", 'passed', ""
    # Sensors
    def _test_sensors(self, report):
        self._say("Toolhead docks", 0.)
        fitted = self._fitted()
        for i in range(3):
            changer = self._status('nozzle_changer')
            held = (changer.get('current_nozzle_id')
                    if changer.get('has_nozzle_attached') else None)
            empty = [h for h in fitted if h
                     and changer.get('nozzle_%d_state' % (h,)) == 0]
            wrong = [h for h in empty if h != held]
            both = held if held and held in fitted and held not in empty else None
            if not wrong and both is None:
                break
            self._wait(.3)          # the switches report a moment late
        for h in wrong:
            report.add("Dock %d" % (h,), "Toolhead missing", 'failed',
                       "Toolhead %d is not in its dock and not on the carriage" % (h,))
        if both is not None:
            report.add("Dock %d" % (both,), "Wrong signal", 'failed',
                       "Dock %d and the carriage both report toolhead %d. One sensor is"
                       " wrong" % (both, both))
        if not wrong and both is None and changer:
            report.add("Toolhead docks", "Good")
        self._say("Temperature sensors", .3)
        heaters = self._object('heaters').heaters
        now, temps, warm = self.reactor.monotonic(), {}, False
        for h in fitted:
            heater = heaters.get('Nozzle_%d' % (h,) if h else 'extruder')
            if heater is not None:
                temp, target = heater.get_temp(now)
                temps[h] = temp
                warm = warm or target > 0. or temp > COLD
        if warm:
            report.add("Temperature sensors", "Nozzles too warm to compare", None)
        elif len(temps) > 2:
            middle = sorted(temps.values())[len(temps) // 2]
            off = [h for h in temps if abs(temps[h] - middle) > SPREAD]
            for h in off:
                report.add("Nozzle %d" % (h,), "%.0f\u00b0" % (temps[h],), 'check',
                           "The temperature sensor of toolhead %d reads %.0f\u00b0, the"
                           " others %.0f\u00b0" % (h, temps[h], middle))
            if not off:
                report.add("Temperature sensors", "%.0f\u00b0 to %.0f\u00b0" % (
                    min(temps.values()), max(temps.values())))
        for n, (name, title) in enumerate((
                ('lis2dw extruder', "Vibration sensor of toolhead 0"),
                ('lis2dw flexible_extruder', "Vibration sensor of toolheads 1 to 6"))):
            chip = self._object(name)
            if chip is None:
                continue
            self._say(title, .5 + .25 * n)
            size = self._gravity(chip)
            if size is None:
                report.add(title, "No answer", 'failed',
                           "The %s does not answer. Check its cable"
                           % (title[:1].lower() + title[1:],))
            elif abs(size / GRAVITY - 1.) > GRAVITY_OFF:
                report.add(title, "%.1f g" % (size / GRAVITY,), 'check',
                           "The %s measures %.1f g at rest. It must be 1 g" % (
                               title[:1].lower() + title[1:], size / GRAVITY))
            else:
                report.add(title, "Good")
    def _gravity(self, chip):
        try:
            client = chip.start_internal_client()
            try:
                self._object('toolhead').dwell(.6)
            finally:
                client.finish_measurements()
            samples = client.get_samples()
        except self.printer.command_error:
            if self.printer.is_shutdown():
                raise
            return None
        if not samples:
            return None
        means = [sum([s[i] for s in samples]) / len(samples) for i in (1, 2, 3)]
        return sum([m * m for m in means]) ** .5
    # Memory and network
    def _test_storage(self, report):
        self._say("Memory and network", .2)
        got = self._program('storage', self.folder, timeout=25.)
        if got.get('error'):
            raise self.printer.command_error(got['error'])
        free, share = got['free'] / 1e9, got['free'] / max(1., got['size'])
        report.add("Free space", "%.1f GB" % (free,),
                   'failed' if free < .2 else 'check' if free < 1. else 'passed',
                   "Only %.1f GB is free. Delete old files" % (free,))
        if got.get('write_error'):
            report.add("Memory", "Cannot save", 'failed',
                       "The printer cannot save a file")
        elif got.get('worn') is not None:
            worn = got['worn']
            report.add("Memory", "Good" if worn < 9 else "Worn",
                       'check' if worn >= 9 else 'passed',
                       "The memory of the printer is worn. Make a backup")
        if got.get('memory') is not None:
            low, killed = got['memory'] < LOW_MEMORY, got.get('killed') or 0
            report.add("Working memory", "%d MB free" % (got['memory'],),
                       'check' if low or killed or (got.get('refused') or 0) > REFUSED
                       else 'passed',
                       "The computer of the printer ran out of memory. Switch the printer"
                       " off and on" if killed else
                       "The computer of the printer has little free memory. Switch the"
                       " printer off and on")
        if got.get('gateway') is None:
            report.add("Network", "Not connected", None)
            return
        if got.get('signal') is not None:
            weak = got['signal'] < -75
            report.add("Wi-Fi signal", "%d dBm" % (got['signal'],),
                       'check' if weak else 'passed', "The Wi-Fi signal is weak")
        if got.get('lost') is not None:
            # A router may be set not to answer at all. That is no fault
            if got['lost'] >= 100:
                report.add("Router", "Gives no answer", None)
            else:
                report.add("Router", "%.0f ms" % (got['time'],) if not got['lost'] else
                           "%d%% lost" % (got['lost'],),
                           'check' if got['lost'] > 20 else 'passed',
                           "%d%% of the network messages were lost" % (got['lost'],))
    # Cameras and light
    def _light_value(self):
        # SET_PIN only queues a change
        pin = self._object('output_pin ' + self.light)
        if pin is None:
            return None
        self._object('toolhead').wait_moves()
        end, queue = self.reactor.monotonic() + 3., getattr(pin, 'gcrq', None)
        while queue is not None and queue.rqueue and self.reactor.monotonic() < end:
            self.reactor.pause(self.reactor.monotonic() + .05)
        return pin.get_status(self.reactor.monotonic()).get('value') or 0.
    def _test_cameras(self, report):
        before = self._light_value()
        looks = {}
        try:
            for n, on in enumerate((1, 0) if before is not None else (1,)):
                self._say("Bed camera, light %s" % ("on" if on else "off",), .3 * n)
                if before is not None:
                    self._run("SET_PIN PIN=%s VALUE=%d" % (self.light, on))
                    self._light_value()
                    self._wait(2.)
                looks[on] = self._program('picture', self.camera)
        finally:
            if before is not None and not self.printer.is_shutdown():
                self.gcode.run_script_from_command(
                    "SET_PIN PIN=%s VALUE=%.4f" % (self.light, before))
        lit, dark = looks[1], looks.get(0) or {}
        if lit.get('error'):
            report.add("Bed camera", "No picture", 'failed',
                       "The bed camera gives no picture. Check its cable")
        else:
            report.add("Bed camera", "%d x %d" % tuple(lit['size']))
            if before is not None and not dark.get('error'):
                # In a bright room the camera balances some of the light
                change = lit['mean'] - dark['mean']
                part = lit['spread'] < 3. and dark['spread'] < 3.
                if part:
                    report.add("Picture", "All one colour", 'check',
                               "The bed camera shows nothing. Look at its lens")
                if abs(change) < 2. and abs(lit['spread'] - dark['spread']) < 2.:
                    report.add("Light", "No change", 'check',
                               "The picture is the same with the light on and off. Look"
                               " at the light")
                else:
                    report.add("Light", "Good")
        # The other cameras give no picture here: another program can use them. So only
        # their connection is tested, against the most that this printer ever had
        self._say("Other cameras", .8)
        count = self._program('cameras').get('count')
        if count is None:
            return
        known = max(count, self.good.get('cameras') or 0)
        if count < known:
            report.add("Cameras", "%d of %d" % (count, known), 'failed',
                       "Only %d of %d cameras are connected. Check the cables" % (
                           count, known))
        elif count > 1:
            report.add("Cameras", "%d connected" % (count,))
        self.good['cameras'] = known
    # Foreign Object Detection. A person puts one object on the bed
    def _ask(self, title, text, res):
        bed = self._object('bed_check')
        self.question = {'title': title, 'text': text}
        try:
            answer, seconds = bed._ask('step', res, title, text)
        finally:
            self.question = None
        if answer == 'stop' and not self.ask_stop and bed._must_leave():
            raise Stopped("A print started")
        if self.ask_stop or answer == 'stop':
            self.ask_stop = True
            raise Stopped()
        return answer == 'done', seconds
    def _test_object(self, report):
        bed = self._object('bed_check')
        bed._must_be_free(self.gcode)
        # Until the end nobody knows if the object is still on the bed
        self.bed_empty = True
        bed.busy, bed.leave = True, False
        try:
            self._look_for_object(bed, report)
        finally:
            bed.busy = False
            bed._end_helper()
    def _see(self, bed, look):
        mutex = self.gcode.get_mutex()
        while mutex.test():
            if bed._must_leave():
                raise Stopped("A print started")
            self._wait(.1)
        if bed._must_leave():
            raise Stopped("A print started")
        with mutex:
            res = bed._with_light(look)
        if res.get('error') or not res.get('plate'):
            raise self.printer.command_error(
                "The camera gave no picture" if res.get('error')
                else "The camera does not see the bed")
        return res
    def _look_for_object(self, bed, report):
        words = {'clear': "Clear", 'object': "Object", 'unsure': "Not sure"}
        self._say("Looking at the empty bed", .1)
        # The person has just said that the bed is empty, so Z may move to its height
        empty = self._see(bed, lambda: bed._check(True))
        first = bed._guess(empty)
        self.bed_empty = False
        done, seconds = self._ask("Put An Object On The Bed",
                                  "Use a small object, for example a coin or a tool.",
                                  empty)
        if not done:
            raise Stopped("Nobody touched Done")
        self._say("Looking for the object", .5)
        full = self._see(bed, bed._look_here)
        second = bed._guess(full)
        learned = {}
        if second != 'object' and seconds >= QUICK:
            # The place of the object comes from the difference of the two pictures
            self._say("Learning from the picture", .7)
            learned = bed._program('missed', full['id'], empty['id'])
        if first != 'clear':
            bed._program('learn', empty['id'], "", "")
        if not self._ask("Take The Object Off", "Leave the bed empty.", full)[0]:
            raise Stopped("Nobody touched Done")
        self.bed_empty = True
        report.add("Empty bed", words[first], 'passed' if first == 'clear' else 'check',
                   "It saw an object on the empty bed" if first == 'object' else
                   "It was not sure about the empty bed")
        report.add("With an object", words[second],
                   'passed' if second == 'object' else 'check', "It did not see the object" if second == 'clear' else
                   "It was not sure about the object")
        if second != 'object':
            report.state = 'check'
            report.text = ("It did not see the object" if second == 'clear' else
                           "It was not sure about the object")
            if learned.get('placed'):
                report.add("Added to the model", "Yes", None)
                report.text += ". The picture is now in its model"
            else:
                report.add("Added to the model", "No", None)
        elif report.state == 'passed':
            report.text = "It saw the object"
    # Fans
    def _test_spin(self, report):
        fitted, fans, now = self._fitted(), [], self.reactor.monotonic()
        heaters = self._object('heaters').heaters
        tested = self._object('nozzle_fans')
        if tested is not None and getattr(tested, 'test', None) is not None:
            raise self.printer.command_error("The nozzle fan test is running")
        for h in fitted:
            obj = self._object('heater_fan ' + (
                'Nozzle_fan_%d' % (h,) if h else 'extruder_fan'))
            heater = heaters.get('Nozzle_%d' % (h,) if h else 'extruder')
            if obj is not None and heater is not None:
                fans.append((h, obj, heater))
        self._say("Nozzle fans", 0.)
        ours = [f for f in fans if not f[1].last_speed]
        try:
            for h, obj, heater in ours:
                obj.fan.set_speed(1.)
            speeds = self._steady([obj for h, obj, heater in fans])
        finally:
            # A nozzle can pass 45 C meanwhile. Sovol's code then has the last word
            for h, obj, heater in ours:
                obj.fan.set_speed(obj.last_speed)
        full = {}
        for (h, obj, heater), (value, rpm) in zip(fans, speeds):
            full[h] = rpm / value if value and rpm else 0.
        turning = sorted([r for r in full.values() if r])
        middle = turning[len(turning) // 2] if turning else 0.
        last = self.good.get('nozzle_fans') or {}
        kept = {}
        for (h, obj, heater), (value, rpm) in zip(fans, speeds):
            title, r = "Nozzle fan %d" % (h,), full[h]
            if not r:
                report.add(title, "Does not turn", 'failed',
                           "The nozzle fan of toolhead %d does not turn" % (h,))
                continue
            usual = max(middle, last.get(str(h)) or 0.)
            slow = r < FAN_LOW * usual
            report.add(title, "%d RPM" % (round(rpm, -1),),
                       'check' if slow else 'passed',
                       "The nozzle fan of toolhead %d is slow. Clean it" % (h,))
            kept[str(h)] = last.get(str(h)) if slow and last.get(str(h)) else round(r)
        self.good['nozzle_fans'] = kept
        self._part_fans(report)
    def _steady(self, objs):
        # (speed, RPM) of each fan when it holds its speed
        begun, last = self.reactor.monotonic(), None
        self._wait(3.)
        while 1:
            now = self.reactor.monotonic()
            found = []
            for o in objs:
                s = o.get_status(now)
                found.append((s.get('speed') or 0., s.get('rpm') or 0.))
            if last is not None and all([
                    b[1] and abs(b[1] - a[1]) <= FAN_STEADY * b[1]
                    for a, b in zip(last, found)]):
                return found
            if now > begun + FAN_TIME:
                return found
            last = found
            self._wait(2.)
    def _part_fans(self, report):
        fans = [(n, t, must, self._object('fan_generic ' + n)) for n, t, must in (
            ('fan0', "Part fan of toolhead 0", True),
            ('fan1', "Part fan of toolheads 1 to 6", True),
            ('fan2', "Auxiliary fan", False), ('fan3', "Exhaust fan", False))]
        fans = [f for f in fans if f[3] is not None]
        if not fans:
            return
        self._say("Part fans", .5)
        before = [obj.fan.last_req_value for n, t, must, obj in fans]
        fans_on = fans
        try:
            # Sovol's code reports a fan as broken after 20 s without a signal
            for value in (1., .6):
                # Not a fan without a signal: a second start within 20 s gives an error
                for n, t, must, obj in fans_on:
                    obj.fan.set_speed(value)
                self._wait(7.)
                now = self.reactor.monotonic()
                rpm = [obj.get_status(now).get('rpm') or 0. for n, t, must, obj in fans]
                if value == 1.:
                    high = rpm
                    for (n, t, must, obj), r in zip(fans, rpm):
                        if not r:
                            obj.fan.set_speed(0.)
                    fans_on = [f for f, r in zip(fans, rpm) if r]
        finally:
            for (n, t, must, obj), old in zip(fans, before):
                obj.fan.set_speed(old)
        last, kept = self.good.get('part_fans') or {}, {}
        for (n, title, must, obj), a, b in zip(fans, high, rpm):
            old = last.get(n)
            if not a:
                if must or old:
                    report.add(title, "Does not turn", 'failed',
                               "The %s does not turn" % (title[:1].lower() + title[1:],))
                else:
                    report.add(title, "Not fitted", None)
                if old:
                    kept[n] = old
                continue
            slow, stuck = old and a < FAN_LOW * old, b > FAN_SLOWER * a
            report.add(title, "%d RPM" % (round(a, -1),),
                       'check' if slow or stuck else 'passed',
                       "The %s is %s" % (
                           title[:1].lower() + title[1:],
                           "slow. Clean it" if slow else
                           "always at full speed. The printer cannot control it"))
            kept[n] = old if slow else round(a)
        self.good['part_fans'] = kept
    # X, Y and Z
    def _positions(self):
        # The steps since the start against the place that the switch gives
        toolhead = self._object('toolhead')
        toolhead.wait_moves()
        toolhead.flush_step_generation()
        found = {}
        for s in toolhead.get_kinematics().get_steppers():
            if s.get_name() in ('stepper_x', 'dual_carriage', 'stepper_y', 'stepper_y1'):
                found[s.get_name()] = (s.get_mcu_position() * s.get_step_dist()
                                       - s.get_commanded_position())
        return found
    def _probe(self):
        self._run("G90\nG1 Z10 F600\nG1 X%.1f Y%.1f F9000\nG1 Z6 F600\nM400\nPROBE" % (
            self.center[0], self.center[1]))
        z = self._status('probe').get('last_z_result')
        self._run("G90\nG1 Z10 F600")
        return z
    def _home(self):
        self._run("G28\nM400")
        homed = self._status('toolhead').get('homed_axes', '')
        if not all([a in homed for a in 'xyz']):
            raise self.printer.command_error("Homing did not finish")
    def _travel(self, x_range):
        x0, x1 = x_range
        y0, y1 = self.y_range
        self._calm()        # a toolhead change can leave another limit
        for i in range(LEAVE):
            for x, y in ((x1, y0), (x1, y1), (x0, y1), (x0, y0), (x1, y1), (x0, y0)):
                self._run("G90\nG1 X%.1f Y%.1f F%d\nM400" % (x, y, self.speed * 60.))
    def _calm(self):
        toolhead = self.printer.lookup_object('toolhead')
        if toolhead.max_accel > MOST_ACCEL:
            toolhead.set_max_velocities(None, MOST_ACCEL, None, None)
    def _test_travel(self, report):
        toolhead = self.printer.lookup_object('toolhead')
        before = toolhead.max_accel
        try:
            self._calm()
            self._test_axes(report)
        finally:
            if not self.printer.is_shutdown():
                toolhead.set_max_velocities(None, before, None, None)
    def _test_axes(self, report):
        self._say("Homing", 0.)
        self._home()
        self._run("_T_INNER T=0 MAP=0")
        start, before = self._positions(), self._probe()
        self._say("X and Y, toolhead 0", .35)
        self._run("G90\nG1 Z%.1f F600" % (ROOM,))
        self._travel(self.x_range)
        changer, other = self._status('nozzle_changer'), False
        if changer.get('has_nozzle_attached') and changer.get('current_nozzle_id'):
            # The toolhead on the carriage stays there, so nothing is fetched
            self._say("X and Y, toolhead %d" % (changer['current_nozzle_id'],), .5)
            self._run("_T_INNER T=%d MAP=0" % (changer['current_nozzle_id'],))
            self._travel(self.x_range_other)
            self._run("_T_INNER T=0 MAP=0")
            other = True
        self._say("Z", .65)
        self._run("G90\nG1 Z%.1f F600\nM400" % (self.z_high,))
        after = self._probe()
        self._say("Homing again", .85)
        ends = []
        for i in range(2):
            self._run("G28 X Y\nM400")
            ends.append(self._positions())
        for names, title in ((('stepper_x',), "X of toolhead 0"),
                             (('dual_carriage',), "X of toolheads 1 to 6"),
                             (('stepper_y', 'stepper_y1'), "Y")):
            names = [n for n in names if n in start and n in ends[-1]]
            if not names:
                continue
            if names == ['dual_carriage'] and not other:
                report.add(title, "Not tested: no toolhead on the carriage", None)
                continue
            off = max([abs(e[n] - start[n]) for n in names for e in ends])
            self._judge(report, title, off, AXIS_LOOK, AXIS_BAD)
        if before is not None and after is not None:
            self._judge(report, "Z", abs(after - before), HEIGHT_LOOK * 2., .3)
    def _judge(self, report, title, off, look, bad):
        state = 'failed' if off > bad else 'check' if off > look else 'passed'
        report.add(title, "%.2f mm off" % (off,), state,
                   "%s lost its place by %.2f mm. Look for something in its way and at"
                   " its %s" % (title, off, "screws" if title == "Z" else "belt")
                   if state == 'failed' else
                   "%s came back with a difference of %.2f mm" % (title, off))
    # Bed sensor
    def _test_height(self, report):
        homed = self._status('toolhead').get('homed_axes', '')
        self._say("Homing", 0.)
        if not all([a in homed for a in 'xyz']):
            self._home()
        self._run("_T_INNER T=0 MAP=0")
        found = []
        for i in range(10):
            self._say("Measurement %d of 10" % (i + 1,), .4 + .06 * i)
            z = self._probe()
            if z is None:
                raise self.printer.command_error("The bed sensor gave no height")
            found.append(z)
        spread = max(found) - min(found)
        report.add("Difference", "%.3f mm" % (spread,),
                   'failed' if spread > HEIGHT_BAD else
                   'check' if spread > HEIGHT_LOOK else 'passed',
                   "The bed sensor gave heights that differ by %.3f mm" % (spread,))
        report.add("Measurements", "10", None)
        if report.state == 'passed':
            report.text = "Ten measurements differ by %.3f mm" % (spread,)
    # Heaters
    def _test_heaters(self, report):
        heaters, fitted = self._object('heaters').heaters, self._fitted()
        jobs = [("Nozzle %d" % (h,), heaters.get('Nozzle_%d' % (h,) if h else 'extruder'),
                 str(h)) for h in fitted]
        jobs = [j for j in jobs if j[1] is not None]
        bed = heaters.get('heater_bed')
        every = [j[1] for j in jobs] + ([bed] if bed is not None else [])
        kept = dict(self.good.get('heaters') or {})
        try:
            for heater in every:
                heater.set_temp(0.)
            if bed is not None:
                self._say("Bed", 0.)
                self._heat_bed(report, bed, kept)
            for n, (title, heater, key) in enumerate(jobs):
                self._say(title, .2 + .8 * n / len(jobs))
                self._heat_nozzle(report, title, heater, key, kept)
        finally:
            for heater in every:
                heater.set_temp(0.)
        self.good['heaters'] = kept
    def _temp(self, heater):
        return heater.get_temp(self.reactor.monotonic())[0]
    def _rise(self, heater, low, high, target, dead, dead_time, longest):
        # C/s between two temperatures at full power. None: it doesn't heat
        heater.set_temp(target)
        begun, first = self.reactor.monotonic(), self._temp(heater)
        old, at_low = (begun, first), None
        power = []
        while 1:
            self._wait(.2)
            now, temp = self.reactor.monotonic(), self._temp(heater)
            if at_low is None and temp >= low:
                at_low = now if first >= low else self._between(old, (now, temp), low)
            if at_low is not None:
                power.append(heater.get_status(now)['power'])
            if temp >= high:
                at_high = self._between(old, (now, temp), high)
                full = sum(power) / len(power) if power else 1.
                return (high - low) / max(.1, at_high - at_low), full
            if now > begun + dead_time and temp < first + dead:
                return None, 0.
            if now > begun + longest:
                return max(.01, (temp - first) / (now - begun)), 1.
            old = (now, temp)
    def _between(self, a, b, temp):
        if b[1] <= a[1]:
            return b[0]
        return a[0] + (b[0] - a[0]) * min(1., max(0., (temp - a[1]) / (b[1] - a[1])))
    def _heat_nozzle(self, report, title, heater, key, kept):
        end = self.reactor.monotonic() + 420.
        while self._temp(heater) > HEAT_FROM - 10.:
            if self.reactor.monotonic() > end:
                report.add(title, "Too hot to test", None)
                return
            self.line = "%s cools down" % (title,)
            self._wait(1.)
        self.line = title
        rate, power = self._rise(heater, HEAT_FROM, HEAT_TO, HEAT_SET, HEAT_DEAD,
                                 HEAT_DEAD_TIME, 90.)
        heater.set_temp(0.)
        self._heat_result(report, title, rate, power, key, kept, HEAT_LEAST)
    def _heat_bed(self, report, bed, kept):
        begin = self._temp(bed)
        if begin > BED_HOT:
            report.add("Bed", "Too warm to test", None)
            return
        # Cold and warm beds heat at different speeds, so each has its own last value
        key = 'bed%d' % (int(begin // 15),)
        low = begin + 3.
        rate, power = self._rise(bed, low, low + BED_RISE, low + BED_RISE + 20.,
                                 BED_DEAD, BED_DEAD_TIME, BED_TIME + 60.)
        bed.set_temp(0.)
        self._heat_result(report, "Bed", rate, power, key, kept, BED_LEAST)
    def _heat_result(self, report, title, rate, power, key, kept, least):
        if rate is None:
            report.add(title, "Does not heat", 'failed', "%s does not heat. Check its"
                       " heater and its temperature sensor" % (title,))
            return
        value, old = "%s\u00b0 per second" % (short(rate, 1 if rate >= 1. else 2),), \
            kept.get(key)
        if power < .9:
            report.add(title, "Not at full power", None)
            return
        if rate < least or (old and rate < HEAT_SLOW * old):
            report.add(title, value, 'check', "%s heats slowly. Its heater or its"
                       " temperature sensor may be loose" % (title,))
        elif old and rate > HEAT_FAST * old:
            report.add(title, value, 'check', "%s heats faster than before. Its"
                       " temperature sensor may be loose" % (title,))
        else:
            report.add(title, value)
            kept[key] = round(rate, 3)
    # Kept after a restart
    def _save(self):
        try:
            with open(self.save_file + '.new', 'w') as f:
                json.dump({'results': self.results, 'good': self.good}, f)
            os.replace(self.save_file + '.new', self.save_file)
        except Exception:
            logging.exception("self_test: can't save the results")
    def _read_saved(self):
        try:
            with open(self.save_file) as f:
                saved = json.load(f)
            self.good = dict(saved['good'])
            self.results = {str(k): {
                'time': int(r['time']), 'state': str(r['state']), 'text': str(r['text']),
                'rows': [{str(k): str(v) for k, v in x.items()} for x in r['rows']]}
                for k, r in saved['results'].items()}
        except FileNotFoundError:
            pass
        except Exception:
            logging.exception("self_test: can't read the results")
            self.results, self.good = {}, {}
    def get_status(self, eventtime):
        return {'active': self.active, 'line': self.line, 'part': round(self.part, 2),
                'steps': self.steps, 'question': self.question,
                'results': self.results,
                'stopping': self.active is not None and self.ask_stop}

def load_config(config):
    return SelfTest(config)

# The separate program
def picture(url):
    import urllib.request
    import cv2
    import numpy as np
    cv2.setNumThreads(1)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for i in range(3):              # the first one can be old
        data = opener.open(url, timeout=5).read()
        time.sleep(.15)
    full = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    if full is None:
        raise ValueError("no picture")
    small = cv2.resize(full, (80, 45), interpolation=cv2.INTER_AREA)
    return {'size': [full.shape[1], full.shape[0]], 'mean': float(small.mean()),
            'spread': float(small.std())}

def first_line(path):
    try:
        with open(path) as f:
            return f.readline().strip()
    except OSError:
        return ""

def cameras():
    names = [first_line('/sys/class/video4linux/%s/name' % (n,))
             for n in os.listdir('/sys/class/video4linux')
             if first_line('/sys/class/video4linux/%s/index' % (n,)) in ('', '0')]
    return {'count': len([n for n in names if 'amera' in n])}

def storage(folder):
    import glob, re
    s = os.statvfs(folder)
    res = {'free': s.f_bavail * s.f_frsize, 'size': s.f_blocks * s.f_frsize}
    test = os.path.join(folder, '.self_test.tmp')
    try:
        data = os.urandom(65536)
        with open(test, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        with open(test, 'rb') as f:
            if f.read() != data:
                res['write_error'] = True
    except OSError:
        res['write_error'] = True
    finally:
        if os.path.exists(test):
            os.remove(test)
    # The memory chip counts its own wear in steps of 10%
    for path in glob.glob('/sys/block/mmcblk*/device/life_time'):
        steps = [int(v, 16) for v in re.findall(r'0x[0-9a-fA-F]+', first_line(path))]
        end = first_line(os.path.join(os.path.dirname(path), 'pre_eol_info'))
        if steps and max(steps):
            res['worn'] = max(res.get('worn') or 0, 10 if end in ('0x02', '0x03')
                              else max(steps))
    try:
        with open('/proc/meminfo') as f:
            res['memory'] = int(re.search(r'MemAvailable:\s+(\d+)', f.read()).group(1)) // 1024
        out = subprocess.run(['dmesg'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             timeout=5).stdout.decode(errors='replace')
        res['refused'] = out.count('page allocation failure')
        res['killed'] = out.count('Out of memory')
    except (OSError, AttributeError, subprocess.SubprocessError):
        pass
    # The router: the way to all other networks
    gateway = device = None
    try:
        with open('/proc/net/route') as f:
            for line in f.readlines()[1:]:
                p = line.split()
                if p[1] == '00000000' and int(p[3], 16) & 2:
                    device = p[0]
                    gateway = '.'.join([str(int(p[2][i:i + 2], 16))
                                        for i in (6, 4, 2, 0)])
                    break
    except (OSError, IndexError, ValueError):
        pass
    res['gateway'] = True if gateway else None
    if not gateway:
        return res
    for tool in ('/usr/sbin/iw', '/sbin/iw', '/usr/bin/iw'):
        if os.path.exists(tool):
            try:
                out = subprocess.run([tool, 'dev', device, 'link'], timeout=5,
                                     stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL).stdout.decode()
                level = re.search(r'signal:\s*(-\d+)', out)
                if level:
                    res['signal'] = int(level.group(1))
            except (OSError, subprocess.SubprocessError):
                pass
            break
    try:
        out = subprocess.run(['ping', '-n', '-c', '10', '-i', '0.2', '-W', '2', gateway],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             timeout=12).stdout.decode()
        lost = re.search(r'([\d.]+)% packet loss', out)
        mean = re.search(r'= [\d.]+/([\d.]+)/', out)
        if lost and (mean or float(lost.group(1)) >= 100.):
            res['lost'] = int(float(lost.group(1)))
            res['time'] = float(mean.group(1)) if mean else 0.
    except (OSError, subprocess.SubprocessError):
        pass
    return res

if __name__ == '__main__':
    try:
        # Klipper runs with real-time priority. This program must not have that
        os.sched_setscheduler(0, os.SCHED_OTHER, os.sched_param(0))
        os.nice(5)
    except (AttributeError, OSError):
        pass
    try:
        answer = {'picture': picture, 'cameras': cameras, 'storage': storage}[sys.argv[1]](*sys.argv[2:])
    except Exception as e:
        answer = {'error': str(e) or "it failed"}
    print(json.dumps(answer), flush=True)
