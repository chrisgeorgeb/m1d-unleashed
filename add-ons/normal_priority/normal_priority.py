# Programs that Klipper starts don't hold up Klipper. Version 1
#
# On the Sovol M1D all threads of Klipper run with real-time priority (FIFO 99) on
# processor 1 only. A program that Klipper starts gets the same priority and the same
# processor. While such a program works, for example while Python loads the camera
# check, nothing goes to the boards.
#
# This gives each program normal priority and the other processors, from its first
# step. It covers all that Klipper starts: RUN_SHELL_COMMAND, the add-ons, and the
# calculations that Klipper does in a process of its own.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if the
# configuration has a [normal_priority] section. It stays on until the Klipper service
# restarts without that section.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging, os, shutil, subprocess

CHRT, TASKSET, NICE = "/usr/bin/chrt", "/usr/bin/taskset", "/usr/bin/nice"
SovolPopen = getattr(subprocess.Popen, 'normal_priority_base', subprocess.Popen)

def others():
    # The processors that Klipper doesn't use. Empty if it isn't tied to some.
    # Processor 0 also handles the interrupts, so leave it out if two others are free
    free = set(range(os.cpu_count() or 1)) - os.sched_getaffinity(0)
    return free - {0} if len(free) > 2 else free

def is_real_time():
    policy = os.sched_getscheduler(0) & ~getattr(os, 'SCHED_RESET_ON_FORK', 0)
    return policy in (os.SCHED_FIFO, os.SCHED_RR)

def prefix():
    # chrt comes first, so that the rest already runs with normal priority
    words = []
    if is_real_time() and os.path.exists(CHRT):
        words += [CHRT, '-o', '0']
    free = others()
    if free and os.path.exists(TASKSET):
        words += [TASKSET, '-c', ','.join(str(n) for n in sorted(free))]
    nice = os.getpriority(os.PRIO_PROCESS, 0)
    if nice < 0 and os.path.exists(NICE):
        words += [NICE, '-n', str(-nice)]
    return words

class Popen(SovolPopen):
    normal_priority_base = SovolPopen
    def __init__(self, args, *more, **named):
        try:
            args = self._with_prefix(args, more, named)
        except Exception:
            # The program must start in any case
            logging.exception("normal_priority: %s", args)
        SovolPopen.__init__(self, args, *more, **named)
    def _with_prefix(self, args, more, named):
        if more or named.get('executable'):
            return args
        if named.get('shell'):
            named['shell'] = False
            rest = [args] if isinstance(args, (str, bytes)) else list(args)
            return prefix() + ['/bin/sh', '-c'] + rest
        words = [args] if isinstance(args, (str, bytes)) else list(args)
        path = (named.get('env') or os.environ).get('PATH')
        name = os.path.join(named.get('cwd') or '', os.fspath(words[0]))
        if shutil.which(name if '/' in os.fspath(words[0]) else words[0],
                        path=path) is None:
            # Not there: let the caller get the usual error
            return args
        return prefix() + words

def in_child():
    # For a process that Klipper forks, as for the input shaper
    try:
        free = others()
        if is_real_time():
            os.sched_setscheduler(0, os.SCHED_OTHER, os.sched_param(0))
        if free:
            os.sched_setaffinity(0, free)
        nice = os.getpriority(os.PRIO_PROCESS, 0)
        if nice < 0:
            os.nice(-nice)
    except Exception:
        pass

class NormalPriority:
    def __init__(self, config):
        self.printer = config.get_printer()
        if not hasattr(subprocess.Popen, 'normal_priority_base'):
            # Once in the life of Klipper's process: RESTART keeps the process
            subprocess.Popen = Popen
            os.register_at_fork(after_in_child=in_child)
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
    def _handle_ready(self):
        words = prefix()
        logging.info("normal_priority: %s", "programs start with: " + ' '.join(words)
                     if words else "nothing to do, Klipper itself runs normally")
    def get_status(self, eventtime):
        return {'active': bool(prefix())}

def load_config(config):
    return NormalPriority(config)
