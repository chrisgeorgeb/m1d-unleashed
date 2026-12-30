# Measures what holds Klipper up while it starts, and lets the boards send in time.
#
# It logs lines that begin with "start_times:" 5 s after the start:
# every slow step at klippy:connect and klippy:ready, with its time (wall), the
# time this thread really had the processor (cpu), page faults, and how long it
# took from the first command of a fan to the end of klippy:ready. That is the
# time in which a command that is due in 0.1 s can become late.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import gc, logging, os, resource, time

def usage():
    r = resource.getrusage(resource.RUSAGE_THREAD)
    return time.monotonic(), time.thread_time(), r.ru_minflt, r.ru_majflt, r.ru_nivcsw

def let_boards_send():
    # On the M1D all threads of Klipper have the same real-time priority (FIFO)
    # on one processor.  The threads that send to the boards only run while
    # this one waits.  The fans have just sent commands that are due in 0.1 s,
    # and nothing waits for about 0.09 s after them: so wait here.
    time.sleep(.002)

def add_pause(printer):
    """At klippy:mcu_identify: pause right after the last fan at klippy:ready"""
    handlers = printer.event_handlers.get('klippy:ready', [])
    fans = [i for i, cb in enumerate(handlers)
            if getattr(cb, '__qualname__', '') == 'Fan._handle_ready']
    if fans:
        handlers.insert(fans[-1] + 1, let_boards_send)

class StartTimes:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.min_ms = 2.
        self.steps, self.fan, self.end, self.sent = [], None, None, None
        self.loaded = time.monotonic()
        self.printer.register_event_handler('klippy:mcu_identify', self._wrap)
        self.printer.register_event_handler('klippy:ready', self._ready)
    def _wrap(self):
        # The lists are read when each event starts, so change them before
        try:
            add_pause(self.printer)
            for event in ('klippy:connect', 'klippy:ready'):
                handlers = self.printer.event_handlers.get(event, [])
                handlers[:] = [self._timed(event[7:], cb) for cb in handlers]
        except Exception:
            logging.exception("start_times")
    def _timed(self, event, cb):
        name = getattr(cb, '__qualname__', str(cb))
        def run(*args):
            before = usage()
            try:
                return cb(*args)
            finally:
                after = usage()
                if event == 'ready' and name == 'Fan._handle_ready' and self.fan is None:
                    self.fan = before[0]
                self.end = after[0]
                if name == 'let_boards_send':
                    self.sent = after[0]
                self.steps.append((event, name, before, after))
        return run
    def _ready(self):
        reactor = self.printer.get_reactor()
        reactor.register_timer(self._report, reactor.monotonic() + 5.)
    def _report(self, eventtime):
        try:
            self._write()
        except Exception:
            logging.exception("start_times")
        return self.printer.get_reactor().NEVER
    def _write(self):
        log = lambda text: logging.info("start_times: %s", text)
        for event in ('connect', 'ready'):
            rows = [s for s in self.steps if s[0] == event]
            if not rows:
                continue
            log("%s: %.1f ms in all, %d steps" % (
                event, (rows[-1][3][0] - rows[0][2][0]) * 1e3, len(rows)))
            for _, name, b, a in rows:
                if (a[0] - b[0]) * 1e3 >= self.min_ms:
                    log("%s %-40s %7.1f ms, cpu %7.1f, faults %d/%d, pushed off %d" % (
                        event, name, (a[0] - b[0]) * 1e3, (a[1] - b[1]) * 1e3,
                        a[2] - b[2], a[3] - b[3], a[4] - b[4]))
        if self.fan is not None:
            log("from the first fan command to the end of ready: %.1f ms"
                % ((self.end - self.fan) * 1e3,))
            log("from the first fan command until it is sent: %s (over 100 is late)"
                % ('no pause' if self.sent is None else
                   '%.1f ms' % ((self.sent - self.fan) * 1e3,)))
        log("objects %d, frozen %d" % (len(gc.get_objects()), gc.get_freeze_count()))
        kinds = {0: 'normal', 1: 'FIFO', 2: 'round robin', 3: 'batch', 5: 'idle'}
        for tid in sorted(os.listdir('/proc/self/task'), key=int):
            try:
                with open('/proc/self/task/%s/comm' % (tid,)) as f:
                    comm = f.read().strip()
                t = int(tid)
                log("thread %s %s: %s, priority %d, nice %d, processors %s" % (
                    tid, comm, kinds.get(os.sched_getscheduler(t), '?'),
                    os.sched_getparam(t).sched_priority,
                    os.getpriority(os.PRIO_PROCESS, t),
                    ','.join(str(c) for c in sorted(os.sched_getaffinity(t)))))
            except OSError:
                pass
