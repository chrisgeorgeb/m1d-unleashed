# Switches the light at once, also while another command runs, for the Sovol M1D.
# Version 1
#
# SET_PIN waits in the queue of commands, behind a test, a head change or loading.
# This adds the web call quick_light/set (Moonraker: POST /printer/quick_light/set
# with {"on": true}), which does not wait there. It gives the change to Klipper's own
# [output_pin main_led], which puts it after what it already has planned for that
# pin. No movement is touched. While the bed check looks at the bed it is refused,
# because the check needs the light its own way.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging

LEAD = .25     # seconds ahead, as Klipper does for moves. A busy host needs the margin

class QuickLight:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.pin_name = 'output_pin ' + config.get('pin', 'main_led')
        self.pin = None
        self.printer.lookup_object('webhooks').register_endpoint(
            'quick_light/set', self._handle_set)
        self.printer.register_event_handler('klippy:ready', self._handle_ready)
    def _handle_ready(self):
        pin = self.printer.lookup_object(self.pin_name, None)
        # Another version of Klipper may not have this. Then SET_PIN is used
        if hasattr(getattr(pin, 'gcrq', None), 'send_async_request'):
            self.pin = pin
        else:
            logging.info("quick_light: %s can't be used", self.pin_name)
    def _checking(self):
        check = self.printer.lookup_object('bed_check', None)
        if check is None:
            return False
        if getattr(check, 'busy', False) is not True:
            return False
        # Version 3 asks you to look at the bed. Then you may want the light
        status = getattr(check, 'get_status', None)
        now = self.printer.get_reactor().monotonic()
        return status is None or status(now).get('state') != 'asking'
    def _handle_set(self, web_request):
        on = web_request.get('on')
        if on in (True, 1, '1', 'true', 'True'):
            value = 1.
        elif on in (False, 0, '0', 'false', 'False'):
            value = 0.
        else:
            raise web_request.error("quick_light/set needs on: true or false")
        if self.pin is None or self.printer.is_shutdown():
            raise web_request.error("The light can't be switched now")
        if self._checking():
            raise web_request.error("The printer looks at the bed with its camera"
                                    " now. Try again in some seconds.")
        queue = self.pin.gcrq
        now = self.printer.get_reactor().monotonic()
        queue.send_async_request(value, queue.mcu.estimated_print_time(now) + LEAD)
        web_request.send({'on': bool(self.pin.last_value)})
    def get_status(self, eventtime):
        return {'available': self.pin is not None}

def load_config(config):
    return QuickLight(config)
