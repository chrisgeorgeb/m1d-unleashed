# Remembers the toolhead offsets and says when they changed, for the Sovol M1D.
# Version 2. Tested in simulation only.
#
# The offsets of T1 to T6 are in printer.cfg. A firmware update, a factory reset or an
# edit by hand can change them, and nobody sees it before a print goes wrong.
#
# This keeps a copy. At each start it compares the offsets with the copy. An offset that
# the printer itself saves (each calibration does, through SAVE_CONFIG) is a wanted
# change: the copy follows it, and the offsets from before it are kept too. Any other
# change is shown, and nothing else happens until a person chooses: put the remembered
# offsets back, or keep the new ones.
#
# It compares saved numbers. It can't see that a nozzle itself moved: measure for that.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if the
# configuration has an [offset_guard] section (see offset_guard.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, math, os, time

HEADS = range(1, 7)
NAMES = ('gcode_x_offset', 'gcode_y_offset', 'gcode_z_offset')
SAME = .0006                # mm. Less than this is rounding
MOST = 5.                   # mm. No offset of this printer is larger
LATER = 3.                  # s after the start, when the boards have time

class OffsetGuard:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        folder = os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file']))
        self.save_file = os.path.join(folder, 'offset_guard.saved')
        # Each is {'offsets': {'T1': [x, y, z]}, 'time': seconds} or empty. expected:
        # only the toolheads whose offsets were saved since the last start
        self.good, self.before, self.expected = {}, {}, {}
        self.changes = {}           # toolhead: {'old', 'new'}
        self.start = {}             # the offsets that this start found
        self.ready = False
        self._read()
        self.printer.register_event_handler("klippy:ready", self._ready)
        self.gcode.register_command(
            'OFFSET_GUARD', self.cmd_OFFSET_GUARD,
            desc="Toolhead offsets: BACK=1 puts the remembered ones back, KEEP=1"
                 " keeps the new ones, BEFORE=1 goes back to those before the last"
                 " calibration")

    # The file
    def _check(self, kept):
        # Only what we could have written, else the numbers could move a nozzle far off
        offsets = kept.get('offsets') if isinstance(kept, dict) else None
        if not isinstance(offsets, dict) or not offsets:
            return {}
        res = {}
        for name, v in offsets.items():
            if (name not in ['T%d' % h for h in HEADS] or not isinstance(v, list)
                or len(v) != 3):
                return {}
            v = [float(a) for a in v]
            if not all(math.isfinite(a) and abs(a) <= MOST for a in v):
                return {}
            res[name] = v
        return {'offsets': res, 'time': int(kept.get('time') or 0)}
    def _read(self):
        try:
            with open(self.save_file) as f:
                saved = json.load(f)
            self.good = self._check(saved.get('good'))
            self.before = self._check(saved.get('before'))
            self.expected = self._check(saved.get('expected'))
        except FileNotFoundError:
            pass
        except Exception:
            logging.exception("offset_guard: can't read %s", self.save_file)
    def _write(self):
        try:
            with open(self.save_file + '.new', 'w') as f:
                json.dump({'good': self.good, 'before': self.before,
                           'expected': self.expected}, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(self.save_file + '.new', self.save_file)
        except Exception:
            logging.exception("offset_guard: can't write %s", self.save_file)

    # The offsets
    def _tools(self):
        res = {}
        for h in HEADS:
            tool = self.printer.lookup_object('tool T%d' % h, None)
            if tool is not None:
                res['T%d' % h] = tool
        return res
    def _now(self):
        return {n: [round(float(getattr(t, a) or 0.), 6) for a in NAMES]
                for n, t in self._tools().items()}
    def _differ(self, old, new):
        return {n: {'old': old[n], 'new': new[n]} for n in sorted(new) if n in old
                and any(abs(a - b) > SAME for a, b in zip(old[n], new[n]))}
    def _remember(self, offsets):
        if self.good and self._differ(self.good['offsets'], offsets):
            self.before = self.good
        self.good = {'offsets': offsets, 'time': int(time.time())}
    def _text(self, n, c):
        return "%s: %s" % (n, ", ".join(
            "%s %.3f to %.3f" % (a, o, w) for a, o, w in zip('XYZ', c['old'], c['new'])
            if abs(o - w) > SAME))

    # The start
    def _ready(self):
        self.reactor.register_callback(self._compare, self.reactor.monotonic() + LATER)
    def _compare(self, eventtime):
        if self.printer.is_shutdown():
            return
        now = self._now()
        if not now or self.ready:
            return
        self.start = now
        saved, self.expected = self.expected, {}
        if not self.good:
            self._remember(now)
            self._write()
        else:
            # What the printer saved counts, also if the file was replaced after it
            wanted = dict(now, **self.good['offsets'])
            wanted.update((saved or {}).get('offsets', {}))
            if saved or set(wanted) - set(self.good['offsets']):
                self._remember(wanted)
                self._write()
            self.changes = self._differ(wanted, now)
        self.ready = True
        if self.changes:
            self.gcode.respond_info(
                "The saved toolhead offsets are different from your last"
                " calibration.\n%s\nOFFSET_GUARD BACK=1 puts the old ones back,"
                " OFFSET_GUARD KEEP=1 keeps the new ones" % "\n".join(
                    self._text(n, c) for n, c in self.changes.items()))
    def apply_save_config_overrides(self, autosave):
        # Sovol's configfile calls this on each object, just before it writes the file.
        # A toolhead counts if an offset of it waits to be saved, also with the same
        # number as before: then a calibration confirmed it
        try:
            if not self.ready:
                self._compare(self.reactor.monotonic())
            kept = dict(self.expected.get('offsets', {}))
            for name, v in self.start.items():
                section = 'tool ' + name
                if not set(NAMES) & set(autosave.status_save_pending.get(section)
                                        or {}):
                    continue
                kept[name] = [
                    autosave.fileconfig.getfloat(section, a)
                    if autosave.fileconfig.has_option(section, a) else old
                    for a, old in zip(NAMES, v)]
            if kept:
                self.expected = {'offsets': kept, 'time': int(time.time())}
                self._write()
        except Exception:
            logging.exception("offset_guard")

    # The choice
    def _refuse_in_print(self, gcmd):
        stats = self.printer.lookup_object('print_stats', None)
        if stats is not None and stats.get_status(
                self.reactor.monotonic())['state'] in ('printing', 'paused'):
            raise gcmd.error("The toolhead offsets can't change during a print")
    def _refuse_pending(self, gcmd):
        # SAVE_CONFIG writes all that waits, also what a person did not save on purpose
        status = self.printer.lookup_object('configfile').get_status(
            self.reactor.monotonic())
        if status.get('save_config_pending'):
            raise gcmd.error("Another change waits to be saved. Save it or restart"
                             " first")
    def _put(self, gcmd, kept):
        self._refuse_in_print(gcmd)
        self._refuse_pending(gcmd)
        wanted, tools = kept['offsets'], self._tools()
        configfile = self.printer.lookup_object('configfile')
        for name, values in wanted.items():
            if name not in tools:
                continue
            for attribute, v in zip(NAMES, values):
                setattr(tools[name], attribute, v)
                configfile.set('tool ' + name, attribute, "%.6f" % v)
        self.changes = {}
        gcmd.respond_info("The toolhead offsets are back. The printer restarts now")
        self.gcode.run_script_from_command("SAVE_CONFIG")
    def cmd_OFFSET_GUARD(self, gcmd):
        if not self.ready:
            raise gcmd.error("The toolhead offsets are not read yet. Try again in a"
                             " moment")
        if gcmd.get_int('BACK', 0):
            if not self.changes:
                raise gcmd.error("The toolhead offsets did not change")
            self._put(gcmd, self.good)
        elif gcmd.get_int('KEEP', 0):
            if not self.changes:
                raise gcmd.error("The toolhead offsets did not change")
            self._remember(self._now())
            self.changes = {}
            self._write()
            gcmd.respond_info("The new toolhead offsets stay")
        elif gcmd.get_int('BEFORE', 0):
            if self.changes:
                raise gcmd.error("The offsets changed. Choose BACK=1 or KEEP=1 first")
            if not self.before:
                raise gcmd.error("There are no toolhead offsets from before")
            self._put(gcmd, self.before)
        else:
            now = self._now()
            gcmd.respond_info("\n".join(
                [("The toolhead offsets changed:" if self.changes
                  else "The toolhead offsets are as remembered")]
                + ([self._text(n, c) for n, c in self.changes.items()]
                   if self.changes else
                   ["%s: X %.3f, Y %.3f, Z %.3f" % ((n,) + tuple(v))
                    for n, v in now.items()])))
    def get_status(self, eventtime):
        return {'ready': self.ready, 'changed': bool(self.changes),
                'changes': self.changes, 'remembered': self.good,
                'before': self.before}

def load_config(config):
    return OffsetGuard(config)
