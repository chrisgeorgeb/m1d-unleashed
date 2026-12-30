# Lets a person choose other toolheads for a file that already names the real ones
# (SovolSlicer writes "_T_INNER T=2 MAP=0" in files that it sends to the printer, and
# Sovol's own mapping does nothing in such a file). Version 4
#
#   FILE_HEADS FILE="boat.gcode" MAP=0213456    toolhead 1 of the file prints with T2,
#                                               and toolhead 2 with T1
#
# It writes a copy for this print to gcodes/m1d-changed/, with the same name and size.
# The person's file does not change. The copy names the chosen toolheads itself, so all
# other parts (first heat, filament check, next toolhead, backup spool, power cut) read
# the right ones, and need no mapping. Only one copy stays on the disk.
# It refuses a toolhead that cannot reach a part of the print: T0 only gets to X 304, and
# T1 to T6 only from X 54, because T0's carriage stands on the left. Klipper would stop
# the print in the middle with "Move out of range".
# The work is done by a second program, so Klipper does not wait for it.
#
#   FILE_HEADS FILE="boat.gcode" MAP=0213456 CHECK=1    no copy: only looks if the
#               toolheads reach the print. For a file that Sovol's own mapping changes
#
# Status: file_heads = {check, state: "idle" | "working" | "done" | "failed", file, map, path, why}
import logging, os, re, subprocess, sys

FOLDER = 'm1d-changed'
ORDER = '0123456'
# X that each carriage reaches in a normal print, with 2 mm for the offsets of the toolheads
T0_MOST = 302.
OTHERS_LEAST = 56.
TOOL = re.compile(rb'(?:_T_INNER\s+T=|T)([0-6])\b')
X = re.compile(rb'G[0-3] [^;]*?X(-?[0-9.]+)')


class Reach:
    """Where each toolhead number of the file goes to in X: the model, the tower and the brim"""
    def __init__(self):
        self.ends, self.steps, self.both = {}, False, False

    def see(self, line, tool):
        if line[:1] == b'G':
            if line[:3] in (b'G90', b'G91'):
                self.steps = line[:3] == b'G91'
            m = X.match(line)
            if m and tool is not None and not self.steps:
                x = float(m.group(1))
                ends = self.ends.get(tool)
                if ends is None:
                    self.ends[tool] = [x, x]
                elif x < ends[0]:
                    ends[0] = x
                elif x > ends[1]:
                    ends[1] = x
        elif line.startswith((b'COPY_PRINT', b'MIRROR_PRINT')):
            self.both = True

    def judge(self, order, direct):
        """direct: the file names the real toolheads, so a colour that keeps its carriage is right"""
        if self.both:
            # T0 prints together with another toolhead, and the file has only one of the two halves
            if order[0]:
                raise Exception("A copy or mirror print always uses T0. Give T0 its own colour")
            return
        for t, (low, high) in sorted(self.ends.items()):
            new = order[t]
            if direct and (new == 0) == (t == 0):
                continue
            if new == 0 and high > T0_MOST:
                raise Exception("T0 does not reach the right side of this print. Use a different toolhead for this colour")
            if new and low < OTHERS_LEAST:
                raise Exception("T%d does not reach the left side of this print. Use T0 for this colour" % new)


def check(source, order):
    """Only looks. For files with T1, or _T_INNER without MAP=0, too. Returns 0"""
    tool, reach = None, Reach()
    with open(source, 'rb') as a:
        for line in a:
            if line[:1] in b'T_':
                m = TOOL.match(line)
                if m:
                    tool = int(m.group(1))
                    continue
            reach.see(line, tool)
    if tool is None:
        raise Exception("This file does not name a toolhead")
    reach.judge(order, False)
    return 0


def new_line(line, order, tool):
    """One line of the file with the new toolheads, and the toolhead of the file now in use"""
    m = re.match(rb'(\s*_T_INNER\s+T=)([0-6])(\s+MAP=0\b.*)$', line, re.S)
    if m:
        t = int(m.group(2))
        return m.group(1) + b'%d' % order[t] + m.group(3), t
    m = re.match(rb'(\s*M10[49]\b[^;]*?\bT)([0-6])(\b[^;]*\bMAP=0\b.*)$', line, re.S)
    if m:
        return m.group(1) + b'%d' % order[int(m.group(2))] + m.group(3), tool
    # The part fan: fan0 is on T0, fan1 on the carriage of T1 to T6. The same rule as Sovol's
    if tool is not None and (tool == 0) != (order[tool] == 0):
        m = re.match(rb'(\s*SET_FAN_SPEED\s+FAN=fan)([01])(\b.*)$', line, re.S)
        if m:
            return m.group(1) + (b'1' if m.group(2) == b'0' else b'0') + m.group(3), tool
    m = re.match(rb'(; filament_map = )([1-7](?:,[1-7])*)(\s*)$', line, re.S)
    if m:
        return m.group(1) + b','.join(b'%d' % (order[int(n) - 1] + 1) for n in m.group(2).split(b',')) + m.group(3), tool
    return line, tool


def change(source, target, order):
    """Copies the file. Returns the number of changed toolhead lines"""
    tool, count, reach = None, 0, Reach()
    folder = os.path.dirname(target)
    os.makedirs(folder, exist_ok=True)
    for name in os.listdir(folder):       # our own folder: only copies are in it
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            os.remove(path)
    space = os.statvfs(folder)
    if space.f_bavail * space.f_frsize < os.path.getsize(source) + 200e6:
        raise Exception("There is not enough free space for a copy of the file")
    part = target + '.part'
    with open(source, 'rb') as a, open(part, 'wb') as b:
        for line in a:
            reach.see(line, tool)
            if line[:1] in b'_MS ;\t':
                new, tool = new_line(line, order, tool)
                if line.lstrip().startswith(b'_T_INNER'):
                    if b'MAP=0' not in line:
                        raise Exception("This file does not name the real toolheads")
                    count += 1
                line = new
            elif re.match(rb'T[0-6]\s*(;|$)', line):
                raise Exception("This file does not name the real toolheads")
            b.write(line)
        b.flush()
        os.fsync(b.fileno())
    if not count:
        raise Exception("This file does not name the real toolheads")
    reach.judge(order, True)
    if os.path.getsize(part) != os.path.getsize(source):
        raise Exception("The copy has the wrong size")
    os.replace(part, target)
    return count


class FileHeads:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.folder = config.get('path', None)
        self.work = self.timer = None
        self.end = 0.
        self.state = {'state': 'idle', 'check': False, 'file': '', 'map': ORDER, 'path': '', 'why': ''}
        self.printer.register_event_handler('klippy:disconnect', self._stop)
        self.printer.lookup_object('gcode').register_command(
            'FILE_HEADS', self.cmd_FILE_HEADS, desc=self.cmd_FILE_HEADS_help)

    def get_status(self, eventtime):
        return dict(self.state)

    def _stop(self):
        if self.work is not None and self.work.poll() is None:
            self.work.kill()

    cmd_FILE_HEADS_help = "Make a copy of a print file that uses other toolheads"
    def cmd_FILE_HEADS(self, gcmd):
        name, order = gcmd.get('FILE').strip('/'), gcmd.get('MAP')
        if ''.join(sorted(order)) != ORDER:
            raise gcmd.error("MAP needs each of the numbers 0 to 6 one time")
        stats = self.printer.lookup_object('print_stats', None)
        if stats is not None and stats.get_status(self.reactor.monotonic())['state'] in ('printing', 'paused'):
            raise gcmd.error("Not during a print")
        if self.work is not None:
            raise gcmd.error("A copy is being made already")
        if self.folder is None:
            self.folder = self.printer.lookup_object('virtual_sdcard').sdcard_dirname
        only = bool(gcmd.get_int('CHECK', 0))
        # A check may also read a file on a USB stick, which is a link in the folder
        real = os.path.normpath if only else os.path.realpath
        source, root = real(os.path.join(self.folder, name)), real(self.folder)
        if not source.startswith(root + os.sep) or not os.path.isfile(source) or name.startswith(FOLDER + '/'):
            raise gcmd.error("The file is not there: %s" % name)
        path = '' if only else FOLDER + '/' + os.path.basename(name)
        self.state = {'state': 'working', 'check': only, 'file': name, 'map': order, 'path': '', 'why': ''}
        # nice: the printer's own work goes first
        self.work = subprocess.Popen(
            ['nice', '-n', '15', sys.executable, '-I', os.path.abspath(__file__), source, os.path.join(self.folder, path) if path else '-', order],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        self.path, self.end = path, self.reactor.monotonic() + 120.
        self.timer = self.reactor.register_timer(self._look, self.reactor.monotonic() + .1)

    def _look(self, eventtime):
        code = self.work.poll()
        if code is None and eventtime < self.end:
            return eventtime + .1
        why = ''
        if code is None:
            self.work.kill()
            why = "It took too long"
        else:
            words = self.work.stdout.read().decode('utf-8', 'replace').strip()
            if code:
                logging.info("file_heads: %s", words)
                why = words.split('\n')[-1][:200] or "It did not work"
        self.work.stdout.close()
        self.work = None
        self.state = dict(self.state, state='failed' if why else 'done', path='' if why else self.path, why=why)
        return self.reactor.NEVER


def load_config(config):
    return FileHeads(config)


if __name__ == '__main__':
    try:
        order = [int(c) for c in sys.argv[3]]
        print(check(sys.argv[1], order) if sys.argv[2] == '-' else change(sys.argv[1], sys.argv[2], order))
    except Exception as e:
        if os.path.exists(sys.argv[2] + '.part'):
            os.remove(sys.argv[2] + '.part')
        print(e)
        sys.exit(1)
