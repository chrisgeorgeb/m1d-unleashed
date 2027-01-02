# Enhanced vibration test for the Sovol M1D. Version 6
# Version 3: another add-on (test_run) can stop it between two measurements
#
# Version 6: the status shows that a stop was asked for, and a question about the bed
# that ends without "clear" is no fault
#
# Version 5: a setting is type, frequency and damping ratio together. The slower
# axis limits sharp corners, so a higher limit of the other one is no gain
#
# Sovol's own vibration test only shakes the head from 35 to 45 Hz, so it can't see
# a vibration anywhere else, and it always saves what it finds. This one shakes from
# 5 to 100 Hz, compares your present setting with the best measured one, and changes
# nothing until you choose it.
#
#   VIBRATION_TEST              T0, then the head on the other carriage
#   VIBRATION_TEST HEADS=0,3    chooses the heads
#   VIBRATION_TEST AGAIN=1      works out the last measurement again, without moving
#   VIBRATION_USE               uses the new settings that are better in every way
#   VIBRATION_USE ROWS=T0X,T1Y  only these (T1 stands for T1 to T6)
#   VIBRATION_BACK              puts the old settings back
#
# The settings are type, frequency and damping ratio for X and Y, once for T0 and
# once for T1 to T6 together. Sovol's own test writes the first two. They are stored in the same
# place, printer.cfg, so the last one of the two tests counts. Sovol's head changes
# read them from what was loaded at the start. This also updates that, so no restart
# is needed and the printer keeps its position.
#
# This file is an addition. It changes none of Sovol's files and uses Sovol's own
# measuring and saving code. It is only loaded if there is a [vibration_test]
# section.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, os, time

SAVE_NAME = 'vibration_test.saved'
VERSION = 3
SECTION = 'input_shaper'
SUFFIX = {0: '', 1: '_flexible_extruder'}     # T0, and T1 to T6 together
WHO = {0: "T0", 1: "T1 to T6"}
# What Sovol's head changes use if nothing is stored
NO_TYPE, NO_FREQ, NO_DAMPING = 'mzv', '40', 0.001
DAMPING = .1           # for a new setting: Klipper's default, and a usual frame
# A new setting is worth it from these on
LESS_LEFT = 3.         # percentage points less vibration left
TRADE_LEFT = 5.        # the same, if sharp corners must be slower for it
MORE_ACCEL = 1.1       # times the acceleration for sharp corners
LOSES_ACCEL = .9
# How bed_check ends a homing if nobody said that the bed is clear
NOT_CLEAR = {"Bed check: stopped": "the bed isn't clear",
             "Bed check: nobody answered": "nobody answered the question about the bed"}

class VibrationTest:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.freq_start = config.getfloat('freq_start', 5., minval=5.)
        self.freq_end = config.getfloat('freq_end', 100., above=self.freq_start,
                                        maxval=135.)
        self.accel_per_hz = config.getfloat('accel_per_hz', 60., above=0.,
                                            maxval=75.)
        self.hz_per_sec = config.getfloat('hz_per_sec', 1., above=0., maxval=2.)
        main_file = self.printer.get_start_args()['config_file']
        self.save_file = os.path.join(os.path.dirname(main_file), SAVE_NAME)
        self.state, self.problem = 'idle', ''
        self.measuring = ''
        self.stop_asked = False
        self.results = []
        self.when = ''
        self.version = VERSION
        self.before, self.applied, self.before_test = {}, {}, ''
        self.gcode = self.printer.lookup_object('gcode')
        self.gcode.register_command('VIBRATION_TEST', self.cmd_VIBRATION_TEST,
                                    desc=self.cmd_VIBRATION_TEST_help)
        self.gcode.register_command('VIBRATION_USE', self.cmd_VIBRATION_USE,
                                    desc=self.cmd_VIBRATION_USE_help)
        self.gcode.register_command('VIBRATION_BACK', self.cmd_VIBRATION_BACK,
                                    desc=self.cmd_VIBRATION_BACK_help)
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
    def _handle_ready(self):
        try:
            with open(self.save_file, 'r') as f:
                saved = json.load(f)
            version, results = saved.get('version', 1), list(saved['results'])
            need = ['head', 'axis', 'best', 'best_freq']
            if version == VERSION:
                need += ['id', 'who', 'now', 'now_freq', 'now_damping',
                         'best_damping', 'verdict']
            for r in results:
                [r[key] for key in need]
            self.when, self.results = str(saved['when']), results
            self.version = version
            self.before = dict(saved.get('before', {}))
            self.applied = dict(saved.get('applied', {}))
            self.before_test = str(saved.get('before_test', ''))
        except FileNotFoundError:
            pass
        except Exception:
            logging.exception("vibration_test: can't read the last results")
    def _status(self, name):
        now = self.printer.get_reactor().monotonic()
        return self.printer.lookup_object(name).get_status(now)
    def _get_heads(self, gcmd):
        held = self._status('nozzle_changer')['current_nozzle_id']
        nozzles = self.printer.lookup_object('save_variables').allVariables.get(
            'active_nozzles', [1] * 7)
        asked = gcmd.get('HEADS', None)
        if asked is not None:
            try:
                heads = [int(h.strip().upper().lstrip('T'))
                         for h in asked.split(',')]
            except ValueError:
                heads = []
            if not heads or [h for h in heads if not 0 <= h <= 6]:
                raise gcmd.error("VIBRATION_TEST needs HEADS=0 or for example"
                                 " HEADS=0,3 (T0 to T6)")
            return heads
        if held not in range(1, 7):
            loaded = [n for n in range(1, 7) if nozzles[n]]
            held = loaded[0] if loaded else None
        return [0] if held is None else [0, held]
    cmd_VIBRATION_TEST_help = ("Measure vibrations from 5 to 100 Hz and report."
                               " Changes no setting. HEADS=0,3 chooses heads,"
                               " AGAIN=1 works out the last measurement again")
    def cmd_VIBRATION_TEST(self, gcmd):
        if self.state == 'measuring':
            raise gcmd.error("The vibration test is already running")
        if self._status('print_stats')['state'] in ('printing', 'paused'):
            raise gcmd.error("The vibration test can't run during a print")
        tester = self.printer.lookup_object('resonance_tester', None)
        if tester is None:
            raise gcmd.error("The vibration test needs [resonance_tester]")
        if gcmd.get_int('AGAIN', 0):
            self._again(gcmd, tester)
            return
        heads = self._get_heads(gcmd)
        seconds = (self.freq_end - self.freq_start) / self.hz_per_sec
        gcmd.respond_info("Measuring vibrations with %s. This takes about %d"
                          " minutes and is loud. No setting is changed."
                          % (' and '.join('T%d' % h for h in heads),
                             round(len(heads) * (2. * seconds + 40.) / 60.)))
        self.state, self.problem = 'measuring', ''
        self.stop_asked = False
        measured = []
        corner = self._status('toolhead')['square_corner_velocity']
        limits = self._status('toolhead')
        run = self.gcode.run_script_from_command
        try:
            run("G28")
            for head in heads:
                run("_T_INNER T=%d MAP=0\nM400" % (head,))
                measured += self._measure(gcmd, tester, head)
            self.measuring = 'results'
            results = self._compare(tester, measured, corner)
        except Exception as e:
            why = [t for s, t in NOT_CLEAR.items() if str(e).startswith(s)]
            self.state = 'stopped' if self.stop_asked or why else 'failed'
            self.problem = ("you stopped it" if self.stop_asked else
                            why[0] if why else str(e))
            raise
        finally:
            self.measuring = ''
            self._put_back(limits)
        self._finish(gcmd, results, time.strftime('%Y-%m-%d %H:%M'))
    def ask_stop(self):
        # VIBRATION_TEST keeps the queue of commands, so a command would wait
        self.stop_asked = self.state == 'measuring'
    def _finish(self, gcmd, results, when):
        self.state, self.problem = 'done', ''
        self.when, self.results, self.version = when, results, VERSION
        self._save()
        self._report(gcmd)
    def _again(self, gcmd, tester):
        measured = []
        for r in self.results:
            for head, path in r.get('files') or [[r['head'], r.get('file')]]:
                try:
                    measured.append((head, r['axis'].lower(),
                                     self._read_curve(path), path))
                except Exception:
                    logging.exception("vibration_test: can't read a curve")
                    raise gcmd.error("The last measurement is gone (it is kept until"
                                     " the printer is switched off). Run"
                                     " VIBRATION_TEST")
        if not measured:
            raise gcmd.error("There is no measurement yet. Run VIBRATION_TEST")
        corner = self._status('toolhead')['square_corner_velocity']
        self._finish(gcmd, self._compare(tester, measured, corner), self.when)
    def _read_curve(self, path):
        from . import shaper_calibrate
        np = shaper_calibrate.ShaperCalibrate(self.printer).numpy
        with open(path, 'r') as f:
            f.readline()
            rows = [[float(v) for v in line.split(',')[:5]] for line in f
                    if line.strip()]
        if len(rows) < 10:
            raise ValueError("%s is incomplete" % (path,))
        freqs, x, y, z, total = np.array(rows).T
        return self._curve(path, freqs, total, x, y, z)
    def _curve(self, name, freqs, total, x, y, z):
        # Nothing was shaken above freq_end, so nothing above it counts
        from . import shaper_calibrate
        used = freqs <= self.freq_end + 5.
        data = shaper_calibrate.CalibrationData(
            name, freqs[used], total[used], x[used], y[used], z[used])
        data.set_numpy(shaper_calibrate.ShaperCalibrate(self.printer).numpy)
        data._normalized = True
        return data
    def _put_back(self, limits):
        # Sovol's code leaves these changed if it stops halfway
        from . import tmc
        tmc.TMCErrorCheck.resonance_testing = False
        if self.printer.is_shutdown():
            return
        toolhead = self.printer.lookup_object('toolhead')
        toolhead.set_max_velocities(limits['max_velocity'], limits['max_accel'],
                                    limits['square_corner_velocity'],
                                    limits['minimum_cruise_ratio'])
        shaper = self.printer.lookup_object('input_shaper', None)
        if shaper is not None:
            shaper.enable_shaping()
    def _measure(self, gcmd, tester, head):
        from . import resonance_tester, shaper_calibrate
        chip_name = 'lis2dw ' + ('extruder' if not head else 'flexible_extruder')
        chips = tester._parse_chips(chip_name)
        helper = shaper_calibrate.ShaperCalibrate(self.printer)
        name = time.strftime("%Y%m%d_%H%M%S") + '_T%d' % (head,)
        request = self.gcode.create_gcode_command(
            'TEST_RESONANCES', 'TEST_RESONANCES',
            {'FREQ_START': str(self.freq_start), 'FREQ_END': str(self.freq_end),
             'ACCEL_PER_HZ': str(self.accel_per_hz),
             'HZ_PER_SEC': str(self.hz_per_sec)})
        found = []
        for axis_name in 'xy':
            if self.stop_asked:
                raise gcmd.error("you stopped it")
            self.measuring = 'T%d %s' % (head, axis_name.upper())
            axis = resonance_tester.TestAxis(axis_name)
            data = tester._run_test(request, [axis], helper, name,
                                    accel_chips=chips)[axis]
            data.normalize_to_frequencies()
            data = self._curve(name, data.freq_bins, data.psd_sum, data.psd_x,
                               data.psd_y, data.psd_z)
            path = tester.save_calibration_data('vibration_test', name, helper,
                                                axis, data)
            found.append((head, axis_name, data, path))
        return found
    # The present settings
    def _loaded(self):
        # The settings as they were loaded, which every head change reads
        return self.printer.lookup_object('configfile').status_raw_config
    def _stored(self):
        section = self._loaded().get(SECTION, {})
        res = {}
        for suffix in SUFFIX.values():
            for axis in 'xy':
                res['shaper_type_' + axis + suffix] = str(section.get(
                    'shaper_type_' + axis + suffix, NO_TYPE)).lower()
                res['shaper_freq_' + axis + suffix] = str(section.get(
                    'shaper_freq_' + axis + suffix, NO_FREQ))
                res['damping_ratio_' + axis + suffix] = str(section.get(
                    'damping_ratio_' + axis + suffix, NO_DAMPING))
        return res
    def _damping(self, carriage, axis):
        return float(self._loaded().get(SECTION, {}).get(
            'damping_ratio_' + axis + SUFFIX[carriage], NO_DAMPING))
    # Comparing
    def _compare(self, tester, measured, corner):
        from . import shaper_calibrate, shaper_defs
        helper = shaper_calibrate.ShaperCalibrate(self.printer)
        defs = {s.name: s for s in shaper_defs.INPUT_SHAPERS}
        stored = self._stored()
        results = []
        for carriage in sorted(SUFFIX):
            for axis in 'xy':
                sets = [m for m in measured
                        if (m[0] > 0) == (carriage > 0) and m[1] == axis]
                if not sets:
                    continue
                damping = self._damping(carriage, axis)
                def rate(kind, freq, damping):
                    # The worst head counts, with the same rule for old and new
                    if not freq:
                        return 100., 0
                    pulses = defs[kind].init_func(freq, damping)
                    left = max(helper._estimate_remaining_vibrations(
                                   pulses, d, m[2].freq_bins, m[2].psd_sum)[0]
                               for m in sets
                               for d in shaper_calibrate.TEST_DAMPING_RATIOS)
                    return (round(float(left) * 100., 1), int(round(
                        helper.find_shaper_max_accel(pulses, corner), -2)))
                data = sets[0][2]
                data.data_sets = [m[2] for m in sets[1:]]
                best, every = helper.find_best_shaper(
                    data, scv=corner, damping_ratio=DAMPING,
                    max_smoothing=tester.max_smoothing)
                best_freq = round(float(best.freq), 1)
                left, accel = rate(best.name, best_freq, DAMPING)
                kind = stored['shaper_type_' + axis + SUFFIX[carriage]]
                freq = float(stored['shaper_freq_' + axis + SUFFIX[carriage]])
                now_left, now_accel = rate(kind, freq, damping)
                strongest = max(sets, key=lambda m: float(m[2].psd_sum.max()))[2]
                results.append({
                    'id': 'T%d%s' % (carriage, axis.upper()),
                    'who': WHO[carriage], 'axis': axis.upper(),
                    'head': sets[0][0], 'heads': sorted({m[0] for m in sets}),
                    'peak': round(float(strongest.freq_bins[
                        strongest.psd_sum.argmax()]), 1),
                    'now': kind, 'now_freq': freq, 'now_damping': damping,
                    'now_left': now_left,
                    'now_accel': now_accel, 'best': best.name,
                    'best_freq': best_freq, 'best_damping': DAMPING,
                    'best_left': left, 'best_accel': accel,
                    'file': sets[0][3], 'files': [[m[0], m[3]] for m in sets]})
        # A corner needs both axes: the limit of one counts up to that of the other
        limits = {r['id']: max(r['now_accel'], r['best_accel']) for r in results}
        for r in results:
            other = r['id'][:-1] + ('Y' if r['axis'] == 'X' else 'X')
            r['verdict'] = self._verdict(r['now_left'], r['now_accel'],
                                         r['best_left'], r['best_accel'],
                                         limits.get(other))
        return results
    def _verdict(self, now_left, now_accel, left, accel, other):
        less = now_left - left
        if other is not None:
            now_accel, accel = min(now_accel, other), min(accel, other)
        if less >= LESS_LEFT and accel >= LOSES_ACCEL * now_accel:
            return 'better'
        if less >= TRADE_LEFT and accel < LOSES_ACCEL * now_accel:
            # Costs sharp corners at high acceleration: only if you choose it
            return 'trade'
        if (other is not None and accel >= MORE_ACCEL * now_accel
                and less >= -1.):
            return 'better'
        return 'keep'
    def _report(self, gcmd):
        for r in self.results:
            msg = ("%s, %s: strongest at %.0f Hz. Now %s %.1f Hz: %.0f%% of it is"
                   " left, sharp corners up to %d mm/s2. Best %s %.1f Hz: %.0f%%"
                   " left, up to %d mm/s2. " % (
                       r['who'], r['axis'], r['peak'], r['now'], r['now_freq'],
                       r['now_left'], r['now_accel'], r['best'], r['best_freq'],
                       r['best_left'], r['best_accel']))
            msg += {'better': "Better: use the new one.",
                    'trade': "Less vibration, but above %d mm/s2 corners get"
                             " rounder. Only used if you choose it: VIBRATION_USE"
                             " ROWS=%s." % (r['best_accel'], r['id']),
                    'keep': "Keep yours: the gain is too small to matter."}[
                        r['verdict']]
            gcmd.respond_info(msg)
        others = [r['heads'] for r in self.results if r['head']]
        if others:
            gcmd.respond_info("T1 to T6 share one setting. It was measured with %s"
                              " only." % (' and '.join('T%d' % h
                                                       for h in others[0]),))
        if [r for r in self.results if r['verdict'] == 'better']:
            gcmd.respond_info("Nothing was changed. VIBRATION_USE uses the better"
                              " settings, VIBRATION_BACK puts the old ones back.")
        elif [r for r in self.results if r['verdict'] == 'trade']:
            gcmd.respond_info("Nothing was changed.")
        else:
            gcmd.respond_info("Nothing was changed, and nothing needs to be.")
    # Using the new settings, and going back
    def _keys(self, row):
        end = '_' + row['axis'].lower() + SUFFIX[int(row['head'] > 0)]
        return 'shaper_type' + end, 'shaper_freq' + end, 'damping_ratio' + end
    def _same(self, values, stored):
        # Whether these settings are the ones in use
        for key, value in values.items():
            if 'freq' in key or 'damping' in key:
                near = .05 if 'freq' in key else .0005
                if abs(float(value) - float(stored[key])) > near:
                    return False
            elif value != stored[key]:
                return False
        return True
    def _new(self, row):
        kind, freq, damping = self._keys(row)
        return {kind: row['best'], freq: '%.1f' % (row['best_freq'],),
                damping: str(row['best_damping'])}
    def _old(self, row):
        kind, freq, damping = self._keys(row)
        return {kind: row['now'], freq: '%.1f' % (row['now_freq'],),
                damping: str(row['now_damping'])}
    def _check_free(self, gcmd):
        if self.state == 'measuring':
            raise gcmd.error("The vibration test is still running")
        if self._status('print_stats')['state'] in ('printing', 'paused'):
            raise gcmd.error("The vibration settings can't change during a print")
    cmd_VIBRATION_USE_help = ("Use the settings that VIBRATION_TEST found."
                              " ROWS=T0X,T0Y,T1X,T1Y chooses")
    def cmd_VIBRATION_USE(self, gcmd):
        self._check_free(gcmd)
        if not self.results:
            raise gcmd.error("There is no result yet. Run VIBRATION_TEST first")
        if self.version != VERSION:
            raise gcmd.error("The last result is from an older version. Send"
                             " VIBRATION_TEST AGAIN=1 first")
        table = {r['id']: r for r in self.results}
        asked = gcmd.get('ROWS', None)
        if asked is None:
            rows = [r for r in self.results if r['verdict'] == 'better']
            trade = [r['id'] for r in self.results if r['verdict'] == 'trade']
            if not rows and trade:
                raise gcmd.error("No setting is better in every way. To use one with"
                                 " less vibration but rounder corners, send"
                                 " VIBRATION_USE ROWS=%s" % (','.join(trade),))
            if not rows:
                raise gcmd.error("Your settings are as good as the measured ones."
                                 " Nothing was changed")
        else:
            names = [n.strip().upper() for n in asked.split(',') if n.strip()]
            if not names or [n for n in names if n not in table]:
                raise gcmd.error("VIBRATION_USE needs ROWS=%s" % (
                    ','.join(table),))
            rows = [table[n] for n in names]
        stored = self._stored()
        new = {}
        for row in rows:
            if not (self._same(self._old(row), stored)
                    or self._same(self._new(row), stored)):
                raise gcmd.error("The vibration settings were changed after this"
                                 " test. Send VIBRATION_TEST AGAIN=1 first")
            new.update(self._new(row))
        if self._same(new, stored):
            gcmd.respond_info("These settings are already in use")
            return
        memory = (self.before, self.applied, self.before_test)
        before, applied = {}, {}
        if self.before_test == self.when and self._can_go_back(stored):
            # Same test, more rows: the first old values stay the old ones
            before, applied = dict(self.before), dict(self.applied)
        for key, value in new.items():
            before.setdefault(key, stored[key])
            applied[key] = value
        # First on the disk how to go back, then the change
        self.before, self.applied, self.before_test = before, applied, self.when
        self._save()
        try:
            self._store(gcmd, new, stored)
        except Exception:
            self.before, self.applied, self.before_test = memory
            self._save()
            raise
        gcmd.respond_info("The new vibration settings are in use and saved: %s."
                          " VIBRATION_BACK puts the old ones back" % (
                              self._text(new),))
    cmd_VIBRATION_BACK_help = "Put back the settings from before VIBRATION_USE"
    def cmd_VIBRATION_BACK(self, gcmd):
        self._check_free(gcmd)
        stored = self._stored()
        if not self._can_go_back(stored):
            raise gcmd.error(
                "There is nothing to put back" if not self.before else
                "The vibration settings were changed after VIBRATION_USE, so the"
                " old ones weren't put back")
        old = dict(self.before)
        self._store(gcmd, old, stored)
        self.before, self.applied, self.before_test = {}, {}, ''
        self._save()
        gcmd.respond_info("The old vibration settings are back and saved: %s" % (
            self._text(old),))
    def _can_go_back(self, stored):
        return bool(self.before) and self._same(self.applied, stored)
    def _text(self, values):
        parts = []
        for carriage in sorted(SUFFIX):
            for axis in 'xy':
                end = '_' + axis + SUFFIX[carriage]
                if 'shaper_type' + end in values:
                    parts.append("%s %s %s %s Hz" % (
                        WHO[carriage], axis.upper(), values['shaper_type' + end],
                        values['shaper_freq' + end]))
        return ', '.join(parts)
    def _store(self, gcmd, values, old):
        # As Sovol's own test does it: staged for printer.cfg, then saved
        configfile = self.printer.lookup_object('configfile')
        loaded = self._loaded().setdefault(SECTION, {})
        def put(vals):
            for key in vals:
                configfile.set(SECTION, key, vals[key])
                loaded[key] = vals[key]
        put(values)
        try:
            self.gcode.run_script_from_command("SAVE_CONFIG_NO_RESTART")
            if not self._is_in_file(values):
                raise gcmd.error("The settings didn't get into printer.cfg")
        except Exception:
            put({key: old[key] for key in values})
            raise
        self._use_now()
    def _is_in_file(self, values):
        with open(self.printer.get_start_args()['config_file'], 'r') as f:
            text = f.read()
        section, found = '', {}
        for line in text[text.rfind('#*# <'):].split('\n'):
            line = line[4:].strip()
            if line.startswith('['):
                section = line
            elif section == '[%s]' % (SECTION,) and '=' in line:
                key, value = line.split('=', 1)
                found[key.strip()] = value.strip()
        return all(found.get(key) == value for key, value in values.items())
    def _use_now(self):
        # The head that is active now. The others get theirs at a head change
        carriage = int(self._status('toolhead')['extruder'] != 'extruder')
        stored, parts = self._stored(), []
        for axis in 'xy':
            end = '_' + axis + SUFFIX[carriage]
            parts.append("SHAPER_TYPE_{0}={1} SHAPER_FREQ_{0}={2}"
                         " DAMPING_RATIO_{0}={3}".format(
                             axis.upper(), stored['shaper_type' + end],
                             stored['shaper_freq' + end],
                             self._damping(carriage, axis)))
        self.gcode.run_script_from_command(
            "M400\nSET_INPUT_SHAPER " + ' '.join(parts))
    def _save(self):
        try:
            with open(self.save_file + '.new', 'w') as f:
                json.dump({'version': self.version, 'when': self.when,
                           'results': self.results, 'before': self.before,
                           'applied': self.applied,
                           'before_test': self.before_test}, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(self.save_file + '.new', self.save_file)
        except Exception:
            logging.exception("vibration_test: can't save the results")
    def get_status(self, eventtime):
        res = {'state': self.state, 'measuring': self.measuring,
               'stopping': self.state == 'measuring' and self.stop_asked,
               'problem': self.problem, 'when': self.when,
               'results': self.results, 'can_use': [], 'in_use': [],
               'can_go_back': False, 'old_settings': '', 'needs_again': False}
        try:
            stored = self._stored()
            res['can_go_back'] = self._can_go_back(stored)
            if res['can_go_back']:
                res['old_settings'] = self._text(self.before)
            if self.version != VERSION:
                res['needs_again'] = bool(self.results)
                return res
            for row in self.results:
                if self._same(self._new(row), stored):
                    res['in_use'].append(row['id'])
                elif not self._same(self._old(row), stored):
                    res['needs_again'] = True
                elif row['verdict'] != 'keep':
                    res['can_use'].append(row['id'])
            if res['needs_again']:
                res['can_use'] = []
        except Exception:
            # Moonraker asks for this all the time. It must never fail
            logging.exception("vibration_test: status")
        return res

def load_config(config):
    return VibrationTest(config)
