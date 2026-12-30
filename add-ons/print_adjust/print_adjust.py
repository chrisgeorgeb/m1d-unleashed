# Nozzle height and filament flow during a print. Version 1.
#
#  * NOZZLE_HEIGHT moves the nozzle a little during a print, and takes the change off
#    again when the print ends. Sovol's code never does that.
#  * M221 (filament flow) is held at 100% during a head change and then put back.
#    Klipper sets it to 100% each time T0 and T1 to T6 change over, and the moves
#    that lock a head on the carriage are extruder moves, which M221 would shorten.
import logging

LIMIT = .3          # mm in total, up or down
CHECK_TIME = 1.

class PrintAdjust:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.gcode_move = self.printer.load_object(config, 'gcode_move')
        self.height = 0.
        self.expected = None    # the offset this part left behind
        self.held = None        # the flow to put back after a head change
        self.old = {}
        self.gcode.register_command('NOZZLE_HEIGHT', self.cmd_NOZZLE_HEIGHT,
                                    desc=self.cmd_NOZZLE_HEIGHT_help)
        self.printer.register_event_handler('klippy:ready', self._ready)
    def _ready(self):
        self.print_stats = self.printer.lookup_object('print_stats')
        for name, wrap in (('_T_SPEED_LOCK', self._lock),
                           ('_T_SPEED_RESTORE', self._restore)):
            old = self.gcode.register_command(name, None)
            if old is None:
                logging.warning("print_adjust: there is no %s", name)
                continue
            self.old[name] = old
            self.gcode.register_command(name, wrap)
        self.reactor.register_timer(self._check, self.reactor.NOW)
    # Flow
    def _lock(self, gcmd):
        flow = self.gcode_move.extrude_factor
        if self.held is None and abs(flow - 1.) > .0001:
            self.held = flow
            self.gcode.run_script_from_command('M221 S100')
        self.old['_T_SPEED_LOCK'](gcmd)
    def _restore(self, gcmd):
        self.old['_T_SPEED_RESTORE'](gcmd)
        if self.held is not None:
            flow, self.held = self.held, None
            self.gcode.run_script_from_command('M221 S%.4f' % (flow * 100.,))
    # Height
    def _offset(self):
        # Without the part that belongs to copy and mirror prints
        mesh = self.printer.lookup_object('bed_mesh', None)
        mode = getattr(getattr(mesh, 'splitter', None), 'mode_z_offset', 0.)
        return self.gcode_move.homing_position[2] - mode
    def _state(self):
        return self.print_stats.get_status(self.reactor.monotonic())['state']
    cmd_NOZZLE_HEIGHT_help = ("Move the nozzle during a print: ADJUST=0.02 is"
                              " higher, ADJUST=-0.02 lower, RESET=1 back to 0")
    def cmd_NOZZLE_HEIGHT(self, gcmd):
        if gcmd.get_int('RESET', 0):
            step = -self.height
        else:
            step = gcmd.get_float('ADJUST', minval=-.1, maxval=.1)
        if self._state() != 'printing':
            raise gcmd.error("The nozzle height can only change while it prints")
        if abs(self.height + step) > LIMIT + .0001:
            raise gcmd.error("The nozzle height can change by %.1f mm at most"
                             % (LIMIT,))
        now = self.reactor.monotonic()
        homed = self.printer.lookup_object('toolhead').get_status(now)['homed_axes']
        if 'z' not in homed:
            raise gcmd.error("The nozzle height can change when the printer has homed")
        before = self._offset()
        try:
            self.gcode.run_script_from_command(
                'SET_GCODE_OFFSET Z_ADJUST=%.4f MOVE=1 MOVE_SPEED=5' % (step,))
        finally:
            # The offset can be set although the move failed
            self.expected = self._offset()
            self.height = round(self.height + self.expected - before, 4)
        gcmd.respond_info("Nozzle height %+.2f mm" % (self.height,))
    def _check(self, eventtime):
        if self.held is not None and self._state() not in ('printing', 'paused'):
            # The print ended on a failed head change. The next print has its own flow
            self.held = None
        if self.expected is not None and self._state() not in ('printing',
                                                               'paused'):
            self.reactor.register_callback(self._take_off)
        return eventtime + CHECK_TIME
    def _take_off(self, eventtime):
        with self.gcode.get_mutex():
            if self.expected is None or self._state() in ('printing', 'paused'):
                return
            height, expected = self.height, self.expected
            self.height, self.expected = 0., None
            # Someone else may have set the offset since: then leave it alone
            if height and abs(self._offset() - expected) < .001:
                self.gcode_move.cmd_SET_GCODE_OFFSET(
                    self.gcode.create_gcode_command(
                        'SET_GCODE_OFFSET', 'SET_GCODE_OFFSET',
                        {'Z_ADJUST': '%.4f' % (-height,)}))
    def get_status(self, eventtime):
        flow = self.gcode_move.extrude_factor if self.held is None else self.held
        return {'height': self.height, 'flow': round(flow * 100., 1),
                'height_limit': LIMIT}

def load_config(config):
    return PrintAdjust(config)
