# Makes macros that read the printer's settings quick. For the Sovol M1D.
# Version 1
#
# Klipper copies everything that a macro reads. "printer.configfile" is the whole
# configuration, over 500 sections, and three macros of a head change read it, only to
# see if there is a feeder and which current a motor has. These copies were two thirds
# of all the time that Klipper needed for the macros of a head change.
#
# The configuration doesn't change while Klipper runs, so macros get the original here
# and not a copy. What they read is the same. A macro must not write in it; Sovol's
# macros and ours don't.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if the
# configuration has a [light_config] section. If it doesn't fit this Klipper, it does
# nothing and all works as before.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging

class Original(dict):
    # The same dictionary, but a copy of it is the thing itself
    def __deepcopy__(self, memo):
        return self

class LightConfig:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.active = False
        self.printer.register_event_handler('klippy:ready', self._handle_ready)
    def _handle_ready(self):
        try:
            main = self.printer.lookup_object('configfile')
            places = [(main, 'status_raw_config'), (main.validate, 'status_settings')]
            found = [getattr(place, name) for place, name in places]
            if not all(type(settings) is dict for settings in found):
                raise Exception("the settings aren't where they were expected")
            for (place, name), settings in zip(places, found):
                setattr(place, name, Original(settings))
            self.active = True
        except Exception:
            # Never keep the printer from starting
            logging.exception("light_config: doesn't fit this Klipper, is off")
    def get_status(self, eventtime):
        return {'active': self.active}

def load_config(config):
    return LightConfig(config)
