# Finds heads that hold the same filament, for backup_spool.cfg.
# Version 9. Sovol M1D. Simulated only. Not yet tested on a printer.
#
# Backup Spool is one switch: BACKUP_SPOOL_AUTO ENABLE=1 or 0. It stays as it is
# over a restart. When it is on, loaded heads with the same filament type, maker
# and colour on the touchscreen replace each other. When it is off, no head does.
#
# The touchscreen keeps the type, maker and colour of each head in
# user_config.ini. That file is only read here, never written.
# White PLA from Sovol is what the screen shows for a head that nobody ever set,
# so a head with that entry never matches.
# The touchscreen's program only knows a few makers. The new touchscreen pages tell
# it "Generic" for any other one, and keep the real name in save_variables, as
# head_maker_t2 = "ELEGOO/PLA/ff0000". The name counts while the type and colour in
# it are still what the head is set to. The same is true for a filament type that the
# program does not know: it is told the nearest one, and the real name is in
# head_type_t2 = "PLA Matte/PLA/ff0000". So PLA and PLA Matte never replace each other.
import configparser, json, logging, os

SECTION = 'printer_head_'
KEYS = ('filament_type', 'filament_supplier', 'filament_color')
HEADS = range(7)
MAKER_KEY = 'head_maker_t%d'
TYPE_KEY = 'head_type_t%d'
UNNAMED = 'generic'
FACTORY = ('pla', 'sovol', 'ffffffff')
CHECK_TIME = 1.
# The sensors need a moment to report after a start
START_WAIT = 20.
COLOURS = {
    'black': (0, 0, 0), 'white': (255, 255, 255), 'grey': (128, 128, 128),
    'light grey': (200, 200, 200), 'dark grey': (70, 70, 70),
    'red': (225, 20, 20), 'dark red': (130, 0, 0), 'orange': (255, 130, 0),
    'yellow': (245, 230, 0), 'green': (0, 160, 60), 'light green': (130, 220, 110),
    'light blue': (120, 200, 255), 'blue': (0, 110, 255), 'dark blue': (0, 20, 130),
    'purple': (130, 40, 190), 'lilac': (215, 178, 215), 'pink': (255, 120, 180),
    'brown': (120, 70, 30), 'beige': (200, 160, 140)}

def describe(entry):
    kind, maker, colour = entry
    # Eight digits have the transparency in front
    rgb = [int(colour[-6:][i:i + 2], 16) for i in (0, 2, 4)]
    name = min(COLOURS, key=lambda n: sum(
        (a - b) ** 2 for a, b in zip(COLOURS[n], rgb)))
    return "%s %s from %s" % (name, kind, maker)

def same(entry):
    """What has to be equal. Six digits mean a colour that is not transparent."""
    kind, maker, colour = entry
    return kind.lower(), maker.lower(), colour.rjust(8, 'f')

def names(heads):
    heads = ['T%d' % n for n in heads]
    return ' and '.join([', '.join(heads[:-1])] * (len(heads) > 1) + heads[-1:])

class BackupMatch:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        # The value in the .cfg counts until the switch is used once
        self.auto = config.getboolean('auto', True)
        self.path = config.get('file', '/usr/local/etc/user_config.ini')
        self.state_path = os.path.expanduser(config.get(
            'state_file', '~/printer_data/config/backup_match.json'))
        self.entries = {}
        self.on_screen = {}
        self.stamp = None
        self.bad_reads = 0
        self.empty_count = dict.fromkeys(HEADS, 0)
        self.fed = {}
        self.memory = {}
        self.load_state()
        self.printer.register_event_handler('klippy:ready', self.handle_ready)
        self.gcode.register_command(
            'BACKUP_SPOOL_AUTO', self.cmd_AUTO,
            desc="Backup Spool on or off, ENABLE=1 or ENABLE=0")
        self.gcode.register_command(
            '_BACKUP_SPOOL_FACTORY', self.cmd_FACTORY,
            desc="Say which heads still have the factory setting")

    # What is remembered over a restart
    def load_state(self):
        try:
            with open(self.state_path) as f:
                data = json.load(f)
            # The rest of the file belongs to older versions. It is kept for them.
            self.memory = dict(data)
            if 'auto' in data:
                self.auto = bool(data['auto'])
        except FileNotFoundError:
            pass
        except Exception:
            logging.exception("backup_match: could not read %s", self.state_path)
    def save_state(self):
        # Older versions need their three names
        data = dict({'trusted': {}, 'off': [], 'last': {}}, **self.memory)
        data['auto'] = self.auto
        with open(self.state_path + '.new', 'w') as f:
            f.write(json.dumps(data, sort_keys=True))
        os.replace(self.state_path + '.new', self.state_path)
        self.memory = data

    def read_entries(self):
        self.read_screen()
        saved = self.printer.lookup_object('save_variables').allVariables
        self.entries = {n: self.named(e, saved.get(MAKER_KEY % (n,)),
                                      saved.get(TYPE_KEY % (n,)))
                        for n, e in self.on_screen.items()}
    def named(self, entry, maker_note, type_note=None):
        kind, maker, colour = entry
        if maker.lower() == UNNAMED:
            maker = self.kept(entry, maker_note) or maker
        return (self.kept(entry, type_note) or kind, maker, colour)
    def kept(self, entry, note):
        """The name in a note, if its type and colour are still those of the head."""
        parts = [p.strip() for p in str(note or '').replace('|', ' ').split('/')]
        if (len(parts) == 3 and parts[0] and parts[1].lower() == entry[0].lower()
                and parts[2].lower().lstrip('#')[-6:] == entry[2][-6:]):
            return parts[0]
        return None
    def read_screen(self):
        try:
            info = os.stat(self.path)
            stamp = (info.st_mtime_ns, info.st_size, info.st_ino)
            if stamp == self.stamp:
                return
            parser = configparser.RawConfigParser(strict=False)
            with open(self.path, encoding='utf-8-sig') as f:
                parser.read_file(f)
            sections = [dict(parser.items(SECTION + str(n))) for n in HEADS]
            if any(k not in sec for sec in sections for k in KEYS):
                raise ValueError("incomplete")
        except (OSError, ValueError, configparser.Error):
            # Perhaps half written. Read it again, and if it stays like this,
            # nothing matches until it reads properly.
            self.stamp = None
            self.bad_reads += 1
            if self.bad_reads > 3:
                self.on_screen = {}
            return
        self.stamp, self.bad_reads = stamp, 0
        self.on_screen = {}
        for n, sec in enumerate(sections):
            kind, maker, colour = [sec[k].replace('|', ' ').strip() for k in KEYS]
            colour = colour.lower().lstrip('#')
            # The screen shows N/A for a head with sensor_enable 0
            if (kind and maker and len(colour) in (6, 8)
                    and all(c in '0123456789abcdef' for c in colour)
                    and sec.get('sensor_enable', '1').strip().lower()
                    not in ('0', 'false')):
                self.on_screen[n] = (kind, maker, colour)

    def is_fed(self, n, eventtime):
        if n == 0:
            sensor = self.printer.lookup_object(
                'filament_switch_sensor nozzle_filament_0')
            return bool(sensor.get_status(eventtime)['filament_detected'])
        feed = self.printer.lookup_object('auxiliary_feed').get_status(eventtime)
        return bool(feed['switch_states'][int(feed['nozzle_to_channel'][n]) - 1])

    def handle_ready(self):
        self.reactor.register_timer(
            self.check, self.reactor.monotonic() + START_WAIT)
    def check(self, eventtime):
        try:
            self.update(eventtime)
        except Exception:
            # Never stop a print over this. Without matches a runout just pauses.
            logging.exception("backup_match: check failed")
            self.entries, self.fed = {}, {}
        return eventtime + CHECK_TIME
    def update(self, eventtime):
        self.read_entries()
        for n in HEADS:
            if self.is_fed(n, eventtime):
                self.empty_count[n] = 0
                self.fed[n] = True
                continue
            self.empty_count[n] += 1
            # Twice running, so a flicker doesn't count
            if self.empty_count[n] >= 2:
                self.fed[n] = False

    # Who may replace whom
    def is_factory(self, n):
        return n in self.entries and same(self.entries[n]) == FACTORY
    def partners(self):
        """For each head the loaded ones that may take over from it."""
        result = [[] for n in HEADS]
        if self.auto:
            for n in self.entries:
                if not self.is_factory(n):
                    result[n] = [d for d in HEADS if d != n and self.fed.get(d)
                                 and d in self.entries
                                 and same(self.entries[d]) == same(self.entries[n])]
        return result
    def groups(self):
        """Loaded heads with the same filament, two or more."""
        found = {}
        if self.auto:
            for n in HEADS:
                if (self.fed.get(n) and n in self.entries
                        and not self.is_factory(n)):
                    found.setdefault(same(self.entries[n]), []).append(n)
        return [g for g in found.values() if len(g) > 1]
    def factory(self):
        return [n for n in HEADS if self.fed.get(n) and self.is_factory(n)]

    # Commands
    def say_factory(self, respond):
        heads = self.factory()
        if self.auto and len(heads) > 1:
            respond("%s do not replace each other: they still have the factory"
                    " setting, white PLA from Sovol. Set their filament on the"
                    " touchscreen." % names(heads))
    def cmd_FACTORY(self, gcmd):
        self.say_factory(gcmd.respond_info)
    def cmd_AUTO(self, gcmd):
        want = gcmd.get_int('ENABLE', None, minval=0, maxval=1)
        problem = None
        if want is not None:
            self.auto = bool(want)
            try:
                self.save_state()
            except OSError as e:
                logging.exception("backup_match: could not save")
                problem = str(e)
        gcmd.respond_info(
            "Backup Spool is on. If a spool runs out, a toolhead with the same"
            " colour, make and type continues the print." if self.auto else
            "Backup Spool is off. If a spool runs out, the print pauses.")
        if want is not None:
            self.say_factory(gcmd.respond_info)
        if problem:
            raise gcmd.error("Backup Spool: not saved, so a restart changes it"
                             " back (%s)" % problem)

    def get_status(self, eventtime):
        groups = self.groups()
        # makers: this version knows the names that the new touchscreen pages keep
        # types: and the filament types that they keep
        # can_switch: BACKUP_SPOOL_AUTO is there, and no pairs by hand any more
        return {'auto': self.auto, 'can_switch': True, 'makers': True,
                'types': True,
                'partners': self.partners(), 'groups': groups,
                'names': [describe(self.entries[g[0]]) for g in groups],
                'factory': self.factory()}

def load_config(config):
    return BackupMatch(config)
