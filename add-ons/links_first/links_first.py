# The links to the boards go before Klipper's calculations. Version 1
#
# On the Sovol M1D all threads of Klipper run with real-time priority (FIFO 99) on one
# processor. With equal priority a thread that computes is not interrupted. So while
# Klipper calculates a head change, the threads that send the commands to the boards
# must wait, also for steps that are ready since long. A board then gets them late and
# writes "Timer too close".
#
# This lowers only the main thread, by one step, after all boards are connected. The
# threads of the links can then interrupt it. It stays real-time, so all programs
# outside Klipper still wait for it as before.
#
# This file is an addition. It changes none of Sovol's files. To undo it, remove the
# [links_first] section and restart the Klipper SERVICE.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging, os

# RESTART and FIRMWARE_RESTART keep the process: its new threads start with the lowered
# priority of the main thread, so each of them needs one more step. Not below this
LOWEST = 50

class LinksFirst:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.priority = None
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
    def _handle_ready(self):
        try:
            # 0 is the calling thread, which is the main thread here
            flag = getattr(os, 'SCHED_RESET_ON_FORK', 0)
            policy = os.sched_getscheduler(0)
            if policy & ~flag not in (os.SCHED_FIFO, os.SCHED_RR):
                logging.info("links_first: nothing to do, Klipper runs normally")
                return
            now = os.sched_getparam(0).sched_priority
            if now <= LOWEST:
                logging.info("links_first: off until the Klipper service restarts,"
                             " priority %d", now)
                return
            os.sched_setscheduler(0, policy, os.sched_param(now - 1))
            self.priority = os.sched_getparam(0).sched_priority
            logging.info("links_first: main thread from priority %d to %d", now,
                         self.priority)
        except Exception:
            # Klipper works without it
            logging.exception("links_first")
    def get_status(self, eventtime):
        return {'active': self.priority is not None, 'priority': self.priority}

def load_config(config):
    return LinksFirst(config)
