# Lets all moves end before Sovol's SAVE_CONFIG_NO_RESTART saves. Version 1
#
# That command reads the whole configuration again and flushes the disk. Klipper stands
# still for about half a second, and the boards get no steps in that time. After a bed
# scan nothing moves any more, but Sovol's command doesn't make sure of it.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if the
# configuration has a [save_wait] section (see save_wait.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging

COMMAND = 'SAVE_CONFIG_NO_RESTART'

class SaveWait:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.gcode = self.printer.lookup_object('gcode')
        self.printer.register_event_handler("klippy:connect", self._connect)
    def _connect(self):
        # Before plain_messages.py, which wraps the command at klippy:ready
        base = self.gcode.register_command(COMMAND, None)
        if base is None:
            logging.info("save_wait: no command %s", COMMAND)
            return
        def save(gcmd):
            self.printer.lookup_object('toolhead').wait_moves()
            base(gcmd)
        self.gcode.register_command(COMMAND, save,
                                    desc=self.gcode.gcode_help.get(COMMAND))

def load_config(config):
    return SaveWait(config)
