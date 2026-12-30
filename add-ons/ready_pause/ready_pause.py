# Lets the boards send in time while Klipper gets ready.
#
# On the M1D all threads of Klipper have the same real-time priority (FIFO 99) on
# one processor. The threads that send to the boards only run while the main thread
# waits. At klippy:ready the fans send commands that are due in 0.1 s, and then
# nothing waits for about 0.09 s. With a little more work there, the commands are
# late and the boards log "Timer too close". So wait 2 ms right after the last fan.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# the configuration has a [ready_pause] section.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging, time

def let_boards_send():
    time.sleep(.002)

class ReadyPause:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.printer.register_event_handler('klippy:mcu_identify', self._add)
    def _add(self):
        # The list is read when klippy:ready starts, so change it before
        handlers = self.printer.event_handlers.get('klippy:ready', [])
        fans = [i for i, cb in enumerate(handlers)
                if getattr(cb, '__qualname__', '') == 'Fan._handle_ready']
        if fans:
            handlers.insert(fans[-1] + 1, let_boards_send)
        else:
            logging.info("ready_pause: no fan commands at the start")

def load_config(config):
    return ReadyPause(config)
