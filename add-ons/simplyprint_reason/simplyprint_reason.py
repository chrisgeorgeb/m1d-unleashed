# Tells SimplyPrint why the Sovol M1D paused or stopped. Version 2
#
# Moonraker's own SimplyPrint part tells SimplyPrint that a print is paused, but not
# why. This part sends the reason as a notification for the printer, and marks it as
# solved when the print goes on or ends. It does the same when Klipper stops.
#
# The reason is the text that plain_messages.py shows while a print is paused
# ("Paused. T3 couldn't be picked up."). A pause without a reason, such as one you
# asked for, sends nothing.
#
# Version 2 also sends the question of the bed check (bed_check.py version 3), while a
# print start waits for the answer. That isn't a pause for Moonraker.
#
# This is a Moonraker component. It goes in moonraker/components/, and moonraker.conf
# needs the line [simplyprint_reason] below [simplyprint]. It changes no other file,
# only uses the connection that [simplyprint] already has, and sends no commands to
# the printer.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
from __future__ import annotations
import asyncio, datetime, logging, uuid

CHECK_TIME = 1.
LOOK_TIME = 180.            # parking the head comes before the reason is shown
SEND_TIME = 3600.           # how long to try while SimplyPrint can't be reached
WARNING, ERROR = 1, 2
MOST_TEXT = 500

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def reason_of(message):
    # None if the display message holds no reason for a pause
    text = ' '.join((message or '').split())
    for start in ('Paused. ', 'Print paused: '):
        if text.startswith(start):
            text = text[len(start):]
            return (text[:1].upper() + text[1:])[:MOST_TEXT] or None
    return None

class SimplyPrintReason:
    def __init__(self, config):
        self.server = config.get_server()
        self.simplyprint = self.server.load_component(config, 'simplyprint')
        self.klippy_apis = self.server.lookup_component('klippy_apis')
        self.loop = self.server.get_event_loop()
        self.open = {}              # what for: the id of the notification
        self.tasks = {}             # what for: the task that sends it
        self.server.register_remote_method('bed_check_question', self._on_question)
        for event, handler in (
            ('job_state:state_changed', self._on_job),
            ('server:klippy_shutdown', self._on_stop),
            ('server:klippy_ready', self._on_ready)):
            self.server.register_event_handler(event, handler)
    # What happens on the printer
    def _on_job(self, event, *args):
        if str(event) == 'paused':
            self._start('pause', self._tell_pause())
        else:
            self._solved('pause')
    def _on_question(self, reason=''):
        # An empty reason: it was answered
        if reason:
            self._start('bed', self._tell(
                'bed', WARNING, "Waiting for you", str(reason)[:MOST_TEXT]))
        else:
            self._solved('bed')
    def _on_stop(self):
        self._solved('bed')
        try:
            message = self.server.lookup_component('klippy_connection')
            message = str(message.state.message)
        except Exception:
            message = ''
        lines = [l.strip() for l in message.split('\n') if l.strip()]
        self._start('stop', self._tell(
            'stop', ERROR, "Printer stopped",
            (lines[0] if lines else "Klipper has stopped")[:MOST_TEXT]))
    def _on_ready(self):
        self._solved('stop')
    # Sending
    def _start(self, what, work):
        self._solved(what)
        self.tasks[what] = self.loop.create_task(self._guard(work))
    async def _guard(self, work):
        try:
            await work
        except asyncio.CancelledError:
            raise
        except Exception:
            logging.exception("simplyprint_reason: nothing was sent")
    async def _tell_pause(self):
        for i in range(int(LOOK_TIME / CHECK_TIME)):
            await asyncio.sleep(CHECK_TIME)
            status = await self.klippy_apis.query_objects(
                {'display_status': ['message'], 'print_stats': ['state']}, {})
            if status.get('print_stats', {}).get('state', 'paused') != 'paused':
                return
            reason = reason_of(status.get('display_status', {}).get('message'))
            if reason is not None:
                await self._tell('pause', WARNING, "Print paused", reason)
                return
    async def _tell(self, what, severity, title, message):
        event = {'event_id': str(uuid.uuid4()), 'type': 'generic',
                 'severity': severity, 'issued_at': now(),
                 'payload': {'title': title, 'message': message}}
        for i in range(int(SEND_TIME / 10.)):
            # Before the wait, so that it can't be solved without us knowing
            self.open[what] = event['event_id']
            if await self.simplyprint.send_sp('notification', {'events': [event]}):
                logging.info(f"simplyprint_reason: sent: {title}: {message}")
                return
            self.open.pop(what, None)
            await asyncio.sleep(10.)
    def _solved(self, what):
        task = self.tasks.pop(what, None)
        if task is not None:
            task.cancel()
        event_id = self.open.pop(what, None)
        if event_id is not None:
            self.simplyprint.send_sp('notification', {'events': [
                {'event_id': event_id, 'resolved_at': now()}]})

def load_component(config):
    return SimplyPrintReason(config)
