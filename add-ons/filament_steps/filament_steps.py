# Shows each step of loading and unloading filament on the Sovol M1D, makes Stop work
# at once, and has choices that make both shorter. Version 14
#
#   FILAMENT_OPTION NAME=rewind VALUE=no_wait  Sovol waits for the winding back twice: once
#                                              while it runs, and as long again after it.
#                                              This leaves out the second wait
#   FILAMENT_OPTION NAME=rewind VALUE=quick    the same, and at 50 mm/s with a soft start
#                                              instead of 30 mm/s without one
#   FILAMENT_OPTION NAME=put_back VALUE=no     don't change back to the old head
#   FILAMENT_OPTION NAME=put_back VALUE=dock   put the head in its dock, and fetch none
#   FILAMENT_OPTION NAME=batch_heat VALUE=next heat the next head while one is worked on
#   FILAMENT_OPTION NAME=stop VALUE=usual      Stop waits for the running step again
#   FILAMENT_OPTION NAME=heat_feed VALUE=early feed along the tube while the head heats.
#                                              The last piece waits until it is hot
#   FILAMENT_OPTION NAME=heat_feed VALUE=always  also while the printer homes and changes
#                                              heads, and with several heads: the next
#                                              filament while the present head pushes
#                                              out. Needs batch_heat for its heat
#   FILAMENT_OPTION NAME=insert VALUE=far      filament put in the feeder goes most of the
#                                              way to an empty head, not only 100 mm
#   FILAMENT_OPTION NAME=end VALUE=out         push the end out of the feeder after an
#                                              unload, to change the spool
#   FILAMENT_BATCH HEADS=2,4 TEMPS=220,240     for the screen, before several heads. With
#                              OWN=1 these temperatures replace those of the commands
#   FILAMENT_BACK HEAD=5       wind new filament back out of the tube, without a head
#                              change and without heat. Only if it never reached the head
#   FILAMENT_AT_NOZZLE HEAD=0 VALUE=1  a person saw plastic come out. VALUE=0: none did
#
# Stop comes in through Klipper's API (filament_steps/stop), because a command would
# wait in line behind the step that has to stop. Moonraker offers it as
# POST /printer/filament_steps/stop. A head change or homing is never cut short, and
# filament that is already on its way out is always wound back first.
#
# A load or unload that ended with an error doesn't leave a head hot: 20 s later its
# heat is off, except in a print.
#
# New filament and a head change at the same time: Sovol turns the selector to the new
# filament and feeds later, without a look whether it is still there. This one feeds
# nothing then, and the new filament gets its turn after the head change.
#
# at_nozzle in the status says for each head if its filament is really loaded. The sensors
# alone can't: filament pushed into T0 by hand reaches them, but not the nozzle. It is
# true after a load that wasn't stopped, or once a print or a person pushed out enough. It
# is false after an unload, or when a sensor lets go. None is not known. A load of a head
# that isn't loaded always pushes out, also if the sensors see filament already.
#
# loose in the status says for each head if its filament end lies loose in the feeder
# after an unload: out of the drive, but still on the sensor. A person pulls it out.
# Until then a load is refused. For T0 it means that the end is still on both sensors
# after an unload, and that nobody pulled it back past one of them. A load of T0 is never
# refused: guess says how likely it is that it works, and why.
#
# A load of T0 looks at the power of its heater, because plastic that flows takes heat.
# If none flows after Sovol's 90 mm it pushes on, up to 160 mm: that brings an end that
# the gear just grips to the nozzle. If still none flows, the head isn't loaded, and last
# has needs: "push". Then a person has to open the levers and push the filament in.
#
# tube in the status says for each head where filament is that was put in the feeder and
# isn't loaded yet: {state, distance, total, why}, or None. The states:
#   waiting    the feeder is busy with other filament, this has its turn after it
#   moving     on its way in, distance mm from the feeder
#   back       on its way out, after FILAMENT_BACK
#   in_tube    in the tube, distance of total mm
#   at_feeder  only the first piece was taken in, and why it stopped there
#   stuck      the feeder can't move it, distance is None
# can_go_back says for each head if FILAMENT_BACK would work now.
#
# This file is an addition. It changes none of Sovol's files or macros: it runs around
# their commands. Every choice starts on what Sovol does, except Stop, which starts on
# quick. It is only loaded if there is a [filament_steps] section.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, os, time

QUICK_SPEED, QUICK_ACCEL = 50., 1200.   # what Sovol uses to feed with this motor
MOVED_ENOUGH = .7        # Sovol's own limit for filament that is stuck
PIECE = 5.               # mm of purge that Stop may have to wait for
AHEAD = 1.               # seconds of purge given to the motors at a time
LONG_PULL = 50.          # the pull that takes the tip out of the head
CHECK_TIME = .2
SENSOR_TIME = 1.         # for the sensor in the head to let go
STANDBY = 160.           # for heads that wait for their turn, too cool to drip
HEATING_AT_ONCE = 3      # as many as the logs have shown on full power together
LEARN_FROM = 300.        # mm, a shorter load says too little about the tube
FEED_PIECE = 20.         # mm at a time, as Sovol's own load
HOT_ROOM = 60.           # the last mm to the sensor, only fed once the head is hot
FAR_PIECE = 50.          # mm at a time after putting filament in
FAR_ROOM, FAR_PART = 150., .15  # stay this far from the head, or this part of the tube
BACK_ROOM = 250.         # the same where the length is only estimated from a load
# Without any load there is Sovol's length for winding back. The six tubes of one printer
# were 10 to 70 mm longer than that
UNKNOWN_ROOM = 100.
OLD_PIECE = 140.         # mm from the head's sensor where new filament can't press it
STUCK = 60.              # mm in which the wheel has to show at least half
OUT_PIECE, OUT_MOST = 25., 250.  # mm to push the end out of the feeder after an unload
OUT_MOVED = .7           # less of a piece at the feeder's wheel: the end left the drive
WAY_BACK = .9            # so much of the way back must be measured to call an end loose
GRIPPED = 3              # steps of the wheel in Sovol's first feed, which has about 22
BY_HAND = 3              # steps of the wheel that show that a person pushed it back in
FAR_PAUSE = 2.           # seconds to let go of the filament
FAR_WAIT = 30.           # seconds that another command may hold it up
TRY_AGAIN = 1.5          # seconds before a new try, if the feeder's wheel stood still
TRIES = 2                # and how often in one heating
FLOW_AHEAD = .5          # seconds of feeding given to the motor at a time
HELD = 50.               # mm pushed out before the head can pull filament by itself
FOLLOWS = 25.            # mm after which the feeder's wheel shows that it does
GRIP_TIME = 15.          # seconds to wait for filament that is being taken in
AFTER_UNLOAD = 5.        # seconds in which a wobbling filament end is not a new one
FORGET = 20.             # seconds without a command before a job counts as over
PUSH_TIME = 300.         # the same while T0 is hot and a person has to push filament in
STAY_STOPPED = 60.       # seconds in which later steps of a stopped job are refused
FEEDER_BUTTON = 'gcode_button nozzle_filament_1'
T0_BUTTON = 'gcode_button nozzle_pla'
PUSHED = 90.             # mm pushed out that count as loaded: what Sovol's load does
# T0 is filled by hand. Its levers may still be open, and then the motor turns without
# moving the filament, so a print must push out much more. The screen counts the same
PUSHED_T0 = {None: 50., False: 500.}     # in a print; nobody knows, or put in by hand
MELTS = 150.             # C. Below it nothing comes out, as for cold_check
PUSHED_T0_HAND = 60.     # by a person, who sees it come out
LOOK_FIRST, LOOK_TIME = 8., 1.   # seconds to the first look at the sensors, and between
LOOK_T0 = .2             # seconds between looks at T0's old end
LOOK_AGAIN = 10.         # seconds to the next one after an error
VERSION = 14
# Holding the heat takes .00238 of T0's full power for each degree above the room, and
# melting plastic more, about 3 s late. The control swings, so the 40 mm of the push that
# took the most count. Measured, more for each mm/s of the push:
#   220 degrees: two loads with plastic .045 and .054, without at most .018
#   190 degrees: three pushes of 60 mm with plastic .019 to .029, three without .004 to .011
# FLOW_POWER: (temperature, up to here no plastic, from here on plastic). Between them
# nobody can tell
HOLD_POWER, FLOW_WINDOW = .00238, 40.
FLOW_POWER = ((190., .014, .017), (220., .02, .03))
# Without plastic only 190 and 220 degrees were measured, so elsewhere the heater can say
# yes, but never no. Hotter takes .0035 for each degree, from 130 to 220 it was .0033
MEASURED, HOT_POWER = (185., 225.), .0035
T0_FEED = 160.           # mm: 105 from the gear to the nozzle at most, and the window
PUSH_MORE = "Extruding more filament"
NO_PLASTIC = "No plastic came out of T0"
UNSURE = "Not sure if plastic came out of T0"
PUSH_WATCH = 120.        # seconds that a push of another add-on is watched
EVENTS = 20              # of T0 that are kept
BACK_LOOKS = 3           # looks without filament in the head, so not a flicker
SETTLE = 5.              # seconds after a start until the sensors have reported
T0_FAN = 'fan_generic fan0'
T0_SENSOR = 'filament_switch_sensor nozzle_filament_0'
OPTIONS = [
    ('rewind', "Winding filament back", "Sovol waits half a minute longer than needed",
     [['usual', "As Sovol does"], ['no_wait', "Without the extra wait"],
      ['quick', "Also faster, like loading"]]),
    ('put_back', "After loading or unloading", "Changing back takes about 10 seconds",
     [['usual', "Fetch the old toolhead again"], ['no', "Leave the last head on"],
      ['dock', "Put the head in its dock"]]),
    ('batch_heat', "Several heads in a row", "Heating the heads that come next",
     [['usual', "As now"], ['next', "Next head early"],
      ['all', "All warm, next one hot"]]),
    ('heat_feed', "While a head heats for a load", "Feeding takes about 35 seconds",
     [['usual', "Wait, then feed"], ['early', "Feed along the tube already"],
      ['always', "From the start, next head too"]]),
    ('insert', "Filament put in the feeder", "Only for a head that is empty",
     [['usual', "Grip it, 100 mm"], ['far', "Feed it close to the head"]]),
    ('end', "Filament end after unloading", "Out means: ready to change the spool",
     [['usual', "Stays in the feeder"], ['out', "Push it out of the feeder"]]),
    ('stop', "The Stop button", "Homing and head changes always finish first",
     [['quick', "Stops as soon as it can"], ['usual', "Waits for the current step"]])]
TITLES = {
    'home': "Homing", 'change': "Changing head", 'heat': "Heating",
    'shape': "Shaping the tip", 'cool': "Cooling the tip",
    'pull': "Pulling out of the head", 'rewind': "Winding back",
    'feed': "Feeding to the head", 'purge': "Pushing filament through",
    'finish': "Finishing", 'dock': "Putting the head in its dock",
    'return': "Changing back to the old head"}
PLAN = {('unload', True): ['change', 'heat', 'shape', 'cool', 'pull', 'rewind',
                           'finish'],
        ('unload', False): ['change', 'heat', 'shape', 'cool', 'pull', 'finish'],
        ('load', True): ['change', 'heat', 'feed', 'purge', 'finish'],
        ('load', False): ['change', 'heat', 'purge', 'finish'],
        (None, True): ['change', 'heat'], (None, False): ['change', 'heat']}

class FilamentSteps:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.save_file = os.path.join(os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file'])), 'filament_steps.saved')
        self.values = {o[0]: o[3][0][0] for o in OPTIONS}
        self.load_mm = {}        # head: how far its last load had to feed
        self.tube_mm = {}        # head: from the feeder to the sensor in the head
        self.place = {}          # channel: how far new filament is in, if known
        self.seen = {}           # channel: how much of that the feeder's wheel saw
        self.empty_seen, self.fresh = set(), set()
        self.loose = {}          # channel: steps of its wheel when its end came loose
        self.was_loose = set()   # loose ends that are being taken in again
        self.stay = {}           # channel: why new filament stays at the feeder
        self.stuck = {}          # channel: what the feeder can't do with it
        self.cleared = set()     # channels whose tube is empty after an unload
        self.steps_before = 0    # of the wheel, before Sovol's first feed
        self.old_end = False     # T0's filament end is on its sensors since an unload
        self.old_looks = 0
        self.old_off = False     # it was pulled back out of the sensor in the head
        self.old_seen = 0
        self.old_from = 0.
        self.t0_events = []      # its loads, unloads and sensors: [when, what]
        self.t0_seen = None
        self.push_speed, self.push_seen, self.push_until = 0., [], 0.
        self.push_timer = self.reactor.register_timer(self._look_push)
        self.old_timer = self.reactor.register_timer(self._look_old_end)
        self.purge_power = []    # of T0's heater while it pushes out
        self.back = None         # winding back without heat
        self.loose_gone = set()  # those whose sensor saw nothing at the last look
        self.returned = set()    # channels where an unload brought the end back
        self.unloaded_at = {}
        self.under_way = set()   # channels whose end moves, so the file can't know it
        self.marks = {}          # channel: [(mm sent, mm on the wheel)]
        self.flow = None         # feeding beside everything else
        self.flow_timer = self.reactor.register_timer(self._flow_step)
        self.pulls_alone = True  # until a head couldn't pull its filament by itself
        self.motion = self.printer.load_object(config, 'motion_queuing')
        self.at_nozzle = {}      # head: whether its filament was loaded to the nozzle
        self.pushed = {}         # (head, by hand): mm pushed out since it wasn't
        self.gone = set()        # heads whose sensor saw nothing at the last look
        self.push_from = None    # (head, where its extruder was)
        self.is_noted = True     # at_nozzle is in the file
        self.look_failed = False
        self.look_timer = self.reactor.register_timer(self._look)
        self.trapq = self.motion.allocate_trapq()
        self.trapq_append = self.motion.lookup_trapq_append()
        self.far = None          # the long feed after putting filament in
        self.far_timer = self.reactor.register_timer(self._far_step)
        self.is_saved = True
        self.base = {}
        self.job = None
        self.last = None
        self.batch = ([], 0., False)
        self.changes = 0         # head changes and unloads that new filament waits for
        self.depth = 0           # commands of a load or unload that are running
        self.idle_since = 0.
        self.stopped_at = None   # when a stopped job last sent something
        self.aux = None
        self.timer = self.reactor.register_timer(self._check)
        self.gcode = self.printer.lookup_object('gcode')
        self.gcode.register_command(
            'FILAMENT_OPTION', self.cmd_FILAMENT_OPTION,
            desc="Show the choices for loading and unloading, or set NAME= VALUE=")
        self.gcode.register_command(
            'FILAMENT_STOP', self.cmd_FILAMENT_STOP,
            desc="Stop a load or unload. Waits behind the running command")
        self.gcode.register_command(
            'FILAMENT_BATCH', self.cmd_FILAMENT_BATCH,
            desc="The heads that the next load or unload will do: HEADS= TEMPS=")
        self.gcode.register_command(
            'FILAMENT_BACK', self.cmd_FILAMENT_BACK,
            desc="Wind new filament back out of the tube, without heat: HEAD=")
        self.gcode.register_command(
            'FILAMENT_AT_NOZZLE', self.cmd_FILAMENT_AT_NOZZLE,
            desc="Whether a person saw plastic come out: HEAD= VALUE=0 or 1")
        self.printer.lookup_object('webhooks').register_endpoint(
            'filament_steps/stop', self._handle_stop)
        self.printer.add_object('load_steps', LoadSteps(self))
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
    def _handle_ready(self):
        lookup = self.printer.lookup_object
        self.aux = lookup('auxiliary_feed', None)
        self.toolhead = lookup('toolhead')
        self.mcu = lookup('mcu')
        self.heaters = lookup('heaters')
        self.print_stats = lookup('print_stats', None)
        self.gcode_move = lookup('gcode_move')
        self._read_saved()
        # Before their first report, the sensors say that there is no filament
        self.old_from = self.reactor.monotonic() + SETTLE
        if self.old_end:
            self.reactor.update_timer(self.old_timer, self.old_from)
        self.reactor.update_timer(self.look_timer,
                                  self.reactor.monotonic() + LOOK_FIRST)
        for name, func in (
            ('_MEMORY_NOZZLE', self._memory), ('G28', self._home),
            ('_T_INNER', self._change), ('_AUX_PREHEAT', self._preheat),
            ('_HEATING_NOZZLE', self._preheat),
            ('_FLEXIBL_LOAD_FILAMENT', self._load),
            ('_EXTRUDERF_LOAD', self._load),
            ('_FLEXIBL_UNLOAD_FILAMENT', self._unload),
            ('_EXTRUDERF_UNLOAD', self._unload),
            ('AUX_FEED_LOAD_FILAMENT', self._feed),
            ('AUX_FEED_UNLOAD_CHECK', self._unload_check),
            ('AUX_FEED_UNLOAD_FILAMENT', self._rewind),
            ('_CLEAR_EXTRUDER_COOLING', self._clear),
            ('_CLEAR_EXTRUDER_FILAMENT_COOLING', self._clear),
            ('_CLEAR_EXTRUDER_FILAMENT_MORE_COOLING', self._clear_more),
            ('_QUIT_PROCESS', self._clear)):
            self._wrap(name, func)
        aux = self.aux
        if aux is not None and hasattr(aux, '_load_loop'):
            self.base_load_loop = aux._load_loop
            self.base_issue_move = aux._unload_issue_move
            self.base_finish_load = aux._finish_load
            aux._finish_load = self._finish_load
            aux._load_loop = self._load_loop
            aux._unload_issue_move = self._issue_move
        if aux is not None and hasattr(aux, '_prefeed_done_callback'):
            self.base_prefeed_done = aux._prefeed_done_callback
            self.base_enqueue = aux._enqueue_prefeed
            self.base_can_start = aux._can_start_prefeed
            self.base_switch = aux._get_switch_sensor_state
            aux._prefeed_done_callback = self._prefeed_done
            aux._enqueue_prefeed = self._enqueue
            aux._can_start_prefeed = self._can_start
            if hasattr(aux, '_prefeed_start_after_selector'):
                self.base_prefeed_start = aux._prefeed_start_after_selector
                aux._prefeed_start_after_selector = self._prefeed_start
            for name in ('reset_all_leds', '_update_all_leds'):
                if hasattr(aux, name):
                    self._keep_new(name)
            aux._get_switch_sensor_state = self._switch
    def _wrap(self, name, func):
        # The new function gets the command and what ran before
        base = self.gcode.ready_gcode_handlers.get(name)
        if base is None:
            return logging.warning("filament_steps: no %s", name)
        def run(gcmd):
            return func(self._parsed(gcmd), base)
        self.gcode.ready_gcode_handlers[name] = run
    def _parsed(self, gcmd):
        # At this level NAME=VALUE has not been taken apart yet
        if gcmd.get_command() in ('G1', 'G4', 'G28'):
            return gcmd
        return self.gcode._get_extended_params(gcmd)

    # The job, from the press on the screen to the end
    def _new_job(self):
        self.job = {'kind': None, 'head': None, 'started': self.reactor.monotonic(),
                    'stopping': False, 'pulled': False, 'out': None, 'had': None,
                    'problem': None, 'stages': [], 'planned': [], 'clearing': False,
                    'purge': None, 'rewind': None, 'measured': None, 'target': 0.,
                    'decided': False, 'heating': False, 'changing': False,
                    'feeding': False, 'loaded': False, 'cut_at': False, 'unsure': False,
                    'why': None, 'away': None,
                    'fed': 0., 'pulled_in': 0., 'feed_total': None,
                    'batch': [], 'own': {}, 'done': [], 'preheated': False, 'cleared': False,
                    'waiting': False, 'failed': False, 'heat': {},
                    'inside': None, 'flows': None, 'purge_speed': 0., 'needs': None}
        heads, when, own = self.batch
        if self.reactor.monotonic() - when < FORGET:
            self.job['batch'] = heads
            self.job['own'] = dict(heads) if own else {}
        self.batch = ([], 0., False)
        self.idle_since = self.reactor.monotonic()
        self.reactor.update_timer(self.timer, self.reactor.NOW)
    def _set_head(self, head):
        job = self.job
        if job['head'] == head:
            return
        if job['head'] is not None:
            self._note_result()
            self._note_place(job)
            job['done'].append(job['head'])
        job.update(kind=None, head=head, pulled=False, out=None, had=None,
                   problem=None, stages=[], planned=[], purge=None, rewind=None,
                   measured=None, fed=0., pulled_in=0., feed_total=None,
                   decided=False, loaded=False, cut_at=False, unsure=False, why=None,
                   target=0., away=None, flows=None, purge_speed=0., needs=None,
                   look=None, more=False,
                   started=self.reactor.monotonic())
    def _stage(self, name):
        # From now on
        self.job['planned'] = []
        self._enter(self.reactor.monotonic(), name)
    def _stage_after_moves(self, name):
        # Commands run ahead of the motors, so this counts once they get there
        job = self.job
        def at(print_time):
            job['planned'].append((print_time, name))
        self.toolhead.register_lookahead_callback(at)
    def _enter(self, when, name):
        stages = self.job['stages']
        if not stages or stages[-1][1] != name:
            stages.append((when, name))
    def _stage_now(self, job):
        return job['stages'][-1][1] if job['stages'] else None
    def _update(self, eventtime):
        job = self.job
        if job is None:
            return
        now = self.mcu.estimated_print_time(eventtime)
        while job['planned'] and job['planned'][0][0] <= now:
            self._enter(eventtime, job['planned'].pop(0)[1])
        if job['head'] == 0:
            self._note_power(job)
        button = T0_BUTTON if job['head'] == 0 else FEEDER_BUTTON
        if (job['kind'] == 'unload' and job['had'] and not job['out']
            and not job['decided']):
            if not self._pressed(button) and job['pulled']:
                job['out'] = True
                self.gcode.respond_info(
                    "T%d: the filament is out of the head" % (job['head'],))
                logging.info("filament_steps: T%d's sensor let go in stage %s"
                             % (job['head'], self._stage_now(job)))
                if (job['head'] and job['rewind'] is not None
                    and self._stage_now(job) == 'pull'):
                    self._enter(eventtime, 'rewind')
    def _pressed(self, name):
        button = self.printer.lookup_object(name, None)
        if button is None:
            return None
        return button.get_status(self.reactor.monotonic())['state'] == 'PRESSED'
    def _check(self, eventtime):
        try:
            self._update(eventtime)
            if self.job is None:
                return self.reactor.NEVER
            if self.depth or self._moving():
                self.idle_since = eventtime
                self._warm(eventtime)
            elif self._cut_job() and eventtime - self.idle_since > 1.5:
                # The screen may only switch the heaters off after a stop
                self.reactor.register_callback(self._tidy_later)
                return self.reactor.NEVER
            elif eventtime - self.idle_since > (
                PUSH_TIME if self._waits_for_person() else FORGET):
                if not self._was_left():
                    self._end_job()
                    return self.reactor.NEVER
                if not self.gcode.get_mutex().test():
                    self.reactor.register_callback(self._left_later)
                    return self.reactor.NEVER
                # A macro with own moves between these commands still runs
        except Exception:
            logging.exception("filament_steps")
            self.job = None
            return self.reactor.NEVER
        return self.reactor.monotonic() + CHECK_TIME
    # Heads that come next in a batch
    def _heater(self, head):
        return self.heaters.heaters.get(
            'Nozzle_%d' % (head,) if head else 'extruder')
    def _warm(self, eventtime):
        job, way = self.job, self.values['batch_heat']
        if way == 'usual' or job['stopping'] or self._in_print():
            return
        waiting = [(h, t) for h, t in job['batch']
                   if h != job['head'] and h not in job['done']]
        if job['head'] is None or not waiting:
            return
        full = [h for h, t in job['batch'] if self._is_heating(h, eventtime)]
        for i, (head, temp) in enumerate(waiting):
            if i or job['kind'] is None:
                if way != 'all':
                    break
                temp = min(temp, STANDBY)
            heater = self._heater(head)
            if heater is None or heater.target_temp >= temp:
                continue
            if head not in full:
                if len(full) >= HEATING_AT_ONCE:
                    break
                full.append(head)
            heater.set_temp(temp)
            job['heat'][head] = temp
    def _is_heating(self, head, eventtime):
        heater = self._heater(head)
        if heater is None:
            return False
        temp, target = heater.get_temp(eventtime)
        return target > 0. and temp < target - 10.
    def _cool_batch(self):
        # Nothing of this job stays hot after a stop
        for head in set([h for h, t in self.job['batch']] + [self.job['head']]):
            heater = None if head is None else self._heater(head)
            if heater is not None:
                heater.set_temp(0.)
    def _tidy_later(self, eventtime):
        with self.gcode.get_mutex():
            self._tidy()
    def _tidy(self):
        # After a stop, if the screen didn't send Sovol's own commands for the end
        job = self.job
        if job is None or not self._cut_job():
            return
        try:
            script = []
            if job['preheated'] and not job['cleared']:
                if not self._in_print():
                    script = ["SET_GCODE_VARIABLE MACRO=_global_var"
                              " VARIABLE=last_preheat_nozzle VALUE=-1"]
                script.append("_QUIT_PROCESS")
            elif '_LOAD_PREHEAT_END' in self.gcode.ready_gcode_handlers:
                script = ["_LOAD_PREHEAT_END"]
            for line in script:
                self.gcode.run_script_from_command(line)
        except Exception as e:
            logging.exception("filament_steps: after a stop")
            self.gcode.respond_raw("!! After the stop: %s" % (e,))
        if self.job is job and not self._in_print():
            # Sovol's own end puts back what T0 was set to before
            self._cool_batch()
        self._end_job()
    def _waits_for_person(self):
        # T0 is hot and not loaded, and the screen asks for a push before it
        # sends the load
        job = self.job
        return (job['head'] == 0 and job['kind'] is None and job['preheated']
                and self.at_nozzle.get(0) is False
                and not job['failed'] and not job['cleared'] and not job['stopping'])
    def _was_left(self):
        # Nothing came after an error, or Sovol's end of a load or unload never came
        job = self.job
        return job['failed'] or job['preheated'] and not job['cleared']
    def _left_later(self, eventtime):
        with self.gcode.get_mutex():
            now = self.reactor.monotonic()
            if (self.job is None or self.depth or not self._was_left()
                or now - self.idle_since <= FORGET):
                # Another command was quicker
                self.reactor.update_timer(self.timer, self.reactor.NOW)
                return
            self._leave()
            self._end_job()
    def _leave(self):
        # No moves here: nobody knows what went wrong
        job, script = self.job, []
        if not self._in_print():
            hot = []
            for head, target in sorted(job['heat'].items()):
                heater = self._heater(head)
                # A new target is not from this job
                if target > 0. and heater.target_temp == target:
                    heater.set_temp(0.)
                    hot.append("T%d" % (head,))
            if hot:
                self.gcode.respond_info(
                    "The load or unload didn't go on. The heat is off: %s"
                    % (", ".join(hot),))
            script.append(('_global_var', 'last_preheat_nozzle', '-1'))
        script += [('_global_var', 'flexible_head_heating_completed', 'False'),
                   ('_global_var', 'fixed_head_heating_completed', 'False')]
        script = ["SET_GCODE_VARIABLE MACRO=%s VARIABLE=%s VALUE=%s" % s
                  for s in script if self._variable(s[0], s[1]) is not None]
        if '_LOAD_PREHEAT_END' in self.gcode.ready_gcode_handlers:
            script.append("_LOAD_PREHEAT_END")
        try:
            for line in script:
                self.gcode.run_script_from_command(line)
        except Exception:
            logging.exception("filament_steps: after an error")
    def _note_heat(self):
        # What this job's heads are set to, to know later if someone changed it
        job = self.job
        if job is None:
            return
        for head in set([h for h, t in job['batch']] + [job['head']]):
            heater = None if head is None else self._heater(head)
            if heater is not None:
                job['heat'][head] = heater.target_temp
    def _moving(self):
        run = getattr(self.aux, 'runtime', None)
        return self.flow is not None and not self.flow['over'] or (
            run is not None and (run.loading or run.unloading))
    def _seconds(self):
        # [(step, seconds)], the last one still running
        job, now = self.job, self.reactor.monotonic()
        ends = [s[0] for s in job['stages'][1:]] + [now]
        out = []
        for (start, name), end in zip(job['stages'], ends):
            out.append((name, max(0., end - start)))
        return out
    def _note_result(self):
        job = self.job
        if job['head'] is None or not job['stages']:
            return
        times = self._seconds()
        self.last = {'kind': job['kind'], 'head': job['head'],
                     'seconds': round(sum([t for n, t in times])),
                     'steps': [{'id': n, 'title': TITLES[n], 'seconds': round(t)}
                               for n, t in times],
                     'stopped': job['stopping'], 'problem': job['problem'],
                     'needs': job['needs']}
        logging.info("filament_steps: %s T%d: %s", job['kind'], job['head'],
                     ", ".join(["%s %.1f" % s for s in times]))
    def _end_job(self):
        if self.flow is not None:
            # This may be a timer, and the motor can only be given back in the queue
            self.flow['stop'] = True
            self.reactor.register_callback(
                lambda eventtime, flow=self.flow: self._flow_tidy(flow))
        if self.job is not None:
            self._note_result()
            self._note_place(self.job)
            if self._cut_job():
                self.stopped_at = self.reactor.monotonic()
        self.job = None
    def _is_late(self, gcmd):
        # The screen may still send the steps that were left after a stop. Without a
        # new _MEMORY_NOZZLE they belong to the stopped job, and may not heat again
        now = self.reactor.monotonic()
        if (self.job is not None or self.stopped_at is None or self._in_print()
            or now - self.stopped_at > STAY_STOPPED):
            return False
        self.stopped_at = now
        gcmd.respond_info("Left out after Stop: %s" % (gcmd.get_commandline(),))
        return True
    def _run(self, base, gcmd):
        if self.job is not None and not self.depth:
            self.job['failed'] = False
        self.depth += 1
        try:
            base(gcmd)
        except Exception:
            if self.job is not None:
                self.job['failed'] = True
            raise
        finally:
            self.depth -= 1
            self._note_heat()
            self.idle_since = self.reactor.monotonic()
    def _in_print(self):
        return (self.print_stats is not None and self.print_stats.get_status(
            self.reactor.monotonic())['state'] in ('printing', 'paused'))
    def _is_printing(self):
        return (self.print_stats is not None and self.print_stats.get_status(
            self.reactor.monotonic())['state'] == 'printing')
    # Stop was pressed, and there is something that can be left out
    def _cut(self):
        job = self.job
        return (job is not None and job['stopping'] and not job['pulled']
                and self.values['stop'] == 'quick')

    # Around Sovol's commands
    def _memory(self, gcmd, base):
        self._end_far()
        self._flow_end()
        self._tidy()
        self._end_job()
        self.stopped_at = None
        self._new_job()
        self._run(base, gcmd)
    def _home(self, gcmd, base):
        self._end_far()
        if self.job is None:
            return base(gcmd)
        before = self.job['stages'][-1][1] if self.job['stages'] else None
        self._stage('home')
        self._run(base, gcmd)
        if self.job is not None and before is not None:
            self._stage(before)
    def _change(self, gcmd, base):
        self._end_far()
        # The head's motor also turns its lock, which pushes nothing out
        self._note_push()
        self.changes += 1
        try:
            self._change_head(gcmd, base)
        finally:
            self.changes -= 1
            self.push_from = None
    def _change_head(self, gcmd, base):
        if self.job is None:
            return base(gcmd)
        head, on = gcmd.get_int('T', 0), self._on_carriage()
        # T0 has no dock. If no other head is on, nothing changes for it
        is_there = on == head or not head and on not in range(1, 7)
        if self.job['clearing']:
            if not is_there:
                self._stage('return')
        else:
            self._set_head(head)
            self.job['away'] = on if not head and not is_there else None
            self._stage('heat' if is_there else 'change')
        job = self.job
        job['changing'] = not job['clearing']
        if job['changing']:
            self._flow_own()
        elif self.flow is not None:
            self._flow_end()
        try:
            self._run_inside(base, gcmd)
        finally:
            job['changing'] = False
    def _preheat(self, gcmd, base):
        if self._is_late(gcmd):
            return
        if self.job is None:
            self._new_job()
        t0 = gcmd.get_command() == '_HEATING_NOZZLE'
        self._set_head(0 if t0 else gcmd.get_int('N', 1))
        temp = self.job['own'].get(self.job['head'])
        if temp is not None and gcmd.get_float('T', 0.) > 0.:
            # A filament type that a person added: its temperature, not the one that
            # Sovol's screen program keeps for the nearest type that it knows
            params = dict(gcmd.get_command_parameters(), T='%d' % (temp,))
            name = gcmd.get_command()
            gcmd = self.gcode.create_gcode_command(name, ' '.join(
                [name] + ['%s=%s' % (k, v) for k, v in params.items()]), params)
        self.job['target'] = gcmd.get_float('T', 0.)
        self._stage('heat')
        job = self.job
        job['preheated'], job['cleared'] = True, False
        job['heating'] = not t0
        try:
            self._run_inside(base, gcmd)
        finally:
            job['heating'] = False
    def _load(self, gcmd, base):
        self._start('load', gcmd, base)
    def _unload(self, gcmd, base):
        self._start('unload', gcmd, base)
    def _start(self, kind, gcmd, base):
        if self._is_late(gcmd):
            return
        t0 = gcmd.get_command().startswith('_EXTRUDERF')
        if self.job is None:
            if self._is_refused(kind, 0 if t0 else self._on_carriage()):
                return
            return self._note_job(kind, 0 if t0 else self._on_carriage(), None,
                                  lambda: base(gcmd))
        job = self.job
        # The filament may be at the sensor now, so this comes before that is read
        self._flow_end()
        if self._cut():
            return
        job['kind'] = kind
        job['had'] = self._pressed(T0_BUTTON if t0 else FEEDER_BUTTON)
        if job['head'] is None:
            # No head change came before it, so it is for the head on the carriage
            job['head'] = 0 if t0 else self._on_carriage()
        if (kind == 'load' and not t0 and job['feed_total'] is None
            and job['head'] in self.aux.nozzle_to_channel):
            job['feed_total'] = self._way_to_head(
                job['head'], self.aux.nozzle_to_channel[job['head']])
        if (kind == 'load' and job['fed'] and job['had']
            and '_HEAD_LOADED_AGAIN' in self.gcode.ready_gcode_handlers):
            # The filament got there early. Without this the load would take it for a
            # head that was full already, and push nothing out
            self.gcode.run_script_from_command(
                "_HEAD_LOADED_AGAIN T=%d SKIPPED=1" % (job['head'],))
        if kind == 'load' and job['why'] and not job['fed']:
            gcmd.respond_info("T%d wasn't fed while it heated: %s"
                              % (job['head'], job['why']))
        if self._is_refused(kind, job['head']):
            return
        if kind == 'unload' and not t0 and self._is_far_away(job):
            return self._unload_tube(gcmd, job)
        self._stage('shape' if kind == 'unload' else 'purge' if t0 else 'feed')
        sensor = (self.printer.lookup_object(T0_SENSOR, None)
                  if t0 and kind == 'unload' else None)
        was_on = (sensor is not None and sensor.get_status(
            self.reactor.monotonic()).get('enabled'))
        old_piece = kind == 'load' and not t0 and self._is_old_piece(job)
        if old_piece:
            job['unsure'] = True        # this load can't measure the tube
        job['inside'] = kind
        try:
            self._note_job(kind, 0 if t0 else job['head'], job,
                           lambda: self._run_inside(base, gcmd))
        except Exception:
            if was_on:
                # Sovol switches it off first and on again in the last line
                self._sensor_on()
            raise
        finally:
            job['inside'] = None
        if self.job is job:
            if old_piece and not job['stopping']:
                self._set_at_nozzle(job['head'], False)
                self._save_at_nozzle()
                job['problem'] = ("T%d held an old piece of filament. Load it once more"
                                  % (job['head'],))
                gcmd.respond_info(job['problem'])
            self._stage_after_moves('finish')
    def _is_far_away(self, job):
        channel = self.aux.nozzle_to_channel.get(job['head'])
        return (not job['had'] and channel in self.place and not self._in_print()
                and hasattr(self, 'base_enqueue') and self._selector_is_home()
                and self._has_filament(channel)
                and self._ends_short(job['head'], channel, job['fed']))
    def _unload_tube(self, gcmd, job):
        # There is nothing in the head, so nothing to shape and to pull. Sovol's check
        # would turn the short way into a fault
        head = job['head']
        channel = self.aux.nozzle_to_channel[head]
        self._note_place(job)
        self.changes += 1
        try:
            self._wait_for_grip()
            if channel not in self.place or self._cut():
                return
            job['rewind'] = (self._feeder_place(), channel, self.place[channel])
            self._stage('rewind')
            say, is_fault = self._wind_back(head, channel)
            job['measured'] = job['rewind'][2]
        finally:
            self.changes -= 1
        self._set_at_nozzle(head, False)
        self._save_at_nozzle()
        if is_fault:
            job['problem'] = say
        gcmd.respond_info("T%d: %s" % (head, say))
        self._stage('finish')
    def _is_old_piece(self, job):
        # The head's sensor is pressed, but the new filament can't be there yet. This
        # load only pushes out what is in the head
        head = job['head']
        channel = self.aux.nozzle_to_channel.get(head)
        if (not job['had'] or channel not in self.place
            or self.at_nozzle.get(head) is True or self._in_print()):
            return False
        return self._ends_short(head, channel, job['fed'])
    def _ends_short(self, head, channel, fed):
        # New filament is still so far away that it can't press the head's sensor
        tube, room = self._tube(head, channel)
        return self.place[channel] + fed < tube - min(OLD_PIECE, room - 10.)
    def _is_refused(self, kind, head):
        # The feeder can't grip a loose end, and Sovol's load would turn the motor until
        # its time is over. In a print all stays as it was, so that Sovol sees the fault
        if (kind != 'load' or not head or self._in_print()
            or self.aux.nozzle_to_channel.get(head) not in self.loose):
            return False
        problem = "T%d's filament lies loose in the feeder" % (head,)
        if self.job is not None:
            self.job['problem'] = problem
        self.gcode.respond_info(
            "Not loaded: %s. Pull it out, then put filament in" % (problem,))
        return True
    # Is the filament at the nozzle, or only at the sensors?
    def _on_carriage(self):
        return (self.aux._get_current_nozzle_id()
                if hasattr(self.aux, '_get_current_nozzle_id') else None)
    def _sees(self, head):
        # None if nobody knows. A docked head: what was seen when it was picked up
        if head:
            seen = self._variable('_HEAD_LOADED', 't%d' % (head,))
            return None if seen not in (0, 1) else bool(seen)
        inlet = self.printer.lookup_object(T0_SENSOR, None)
        if inlet is None:
            return None
        return bool(inlet.get_status(self.reactor.monotonic())['filament_detected']
                    and self._pressed(T0_BUTTON))
    def _set_at_nozzle(self, head, value):
        self.pushed[head, True] = self.pushed[head, False] = 0.
        if self.at_nozzle.get(head) != value:
            self.at_nozzle[head] = value
            self.is_noted = False
    def _note_job(self, kind, head, job, run):
        # Around Sovol's macro that feeds and pushes out, or pulls out
        if head is None or not 0 <= head <= 6:
            return run()
        if kind == 'load':
            self._guard_load(head)
            before = self._pushed_out(head)
        try:
            run()
        except Exception:
            self._set_at_nozzle(head, False)
            if not head:
                self._note_event(kind + ' failed')
            if kind == 'unload' and not head:
                self._note_old_end(self._sees(0))
            raise
        flows = None
        if kind == 'load' and not head and job is not None:
            flows = self._flows(job)
        if kind == 'unload':
            if job is None or job['pulled']:
                self._set_at_nozzle(head, False)
                if not head:
                    self._note_old_end(self._sees(0))
                    self._note_event('unload')
        elif flows is not None and not job['stopping']:
            self._note_flow(flows)
            if not flows:
                job['problem'], job['needs'] = NO_PLASTIC, 'push'
                self.gcode.respond_info(
                    NO_PLASTIC + ". Open the levers at the toolhead, push the filament in"
                    " and load again")
        elif not head and self.old_end:
            self._set_at_nozzle(head, False)
            after = self._pushed_out(head)
            if (job is None or not job['stopping']) and (
                None in (before, after) or after - before >= HELD):
                # The old end may still be loose, and the heater couldn't tell
                fan = job is None or (job['look'] or {}).get('extra') is None
                self.gcode.respond_info(
                    UNSURE + (". Switch the part fan off, open" if fan else ". Open")
                    + " the levers at the toolhead, push the filament in and load again")
                if job is not None:
                    job['problem'], job['needs'] = UNSURE, 'push'
        elif job is not None and job['stopping']:
            if not self.at_nozzle.get(head):
                self._set_at_nozzle(head, False)
        elif self._sees(head) or head and self._pressed(FEEDER_BUTTON):
            # A load that was refused, as for a cold head, ends without an error too.
            # It pushed nothing out, so what was known before still counts
            after = self._pushed_out(head)
            if None in (before, after) or after - before >= HELD:
                self._set_at_nozzle(head, True)
                if not head:
                    self._note_event('load')
        if kind == 'load' and not head:
            # Sovol's macro looked before this was known, and took T0 for empty
            self._guard_load(head)
        self._save_at_nozzle()
    def _note_event(self, what):
        self.t0_events = (self.t0_events + [[round(time.time()), what]])[-EVENTS:]
        self.is_noted = False
    def _look_t0(self, eventtime):
        # What happened at its sensors, for the best guess
        if eventtime < self.old_from:
            return
        inlet = self.printer.lookup_object(T0_SENSOR, None)
        if inlet is None:
            return
        now = (bool(inlet.get_status(eventtime)['filament_detected']),
               bool(self._pressed(T0_BUTTON)))
        before, self.t0_seen = self.t0_seen, now
        if before is None or before == now:
            return
        for i, name in enumerate(('inlet', 'head')):
            if before[i] != now[i]:
                what = name + (' on' if now[i] else ' off')
                if what == 'inlet off' and self._is_printing():
                    what = 'runout'
                self._note_event(what)
    def _guess(self):
        # T0 has nothing that sees filament move, so this is the best guess
        inlet = self.printer.lookup_object(T0_SENSOR, None)
        if inlet is None:
            return None
        inlet = inlet.get_status(self.reactor.monotonic())['filament_detected']
        head, known = self._pressed(T0_BUTTON), self.at_nozzle.get(0)
        last = self.t0_events[-1][1] if self.t0_events else None
        if not inlet and not head:
            state, loaded, why = 'empty', False, "Both sensors see no filament"
        elif not inlet:
            state, loaded = 'unknown', None
            why = "The end went past the inlet, and the sensor in the head still sees it"
        elif not head:
            state, loaded = 'at_inlet', False
            why = "The filament doesn't reach the sensor in the head"
        elif known:
            state, loaded, why = 'loaded', True, "It was loaded, and no sensor let go"
        elif last == 'no plastic':
            state, loaded, why = 'failed', False, "No plastic came out at the last load"
        elif self.old_end:
            state, loaded = 'old_end', False
            why = "It was unloaded, and its end was not moved since"
        else:
            # In the head, and not loaded or unloaded since
            state, loaded = 'ready', known
            why = "Both sensors see filament, and it was not loaded yet"
        return {'state': state, 'loaded': loaded, 'why': why}
    # T0's motor lets go of the end in an unload, but the end stays on both sensors
    # until a person pulls it out. A load pushes out nothing then. Pulled back past the sensor in the head and pushed in again
    # is enough: the inlet sits before that sensor, and may see filament all the time
    def _note_old_end(self, is_there):
        is_there = bool(is_there)
        if self.old_end != is_there:
            self.old_end, self.is_noted = is_there, False
        if self.old_off:
            self.old_off, self.is_noted = False, False
        self.old_looks = self.old_seen = 0
        self.reactor.update_timer(self.old_timer, self.reactor.NOW if is_there
                                  else self.reactor.NEVER)
    def _look_old_end(self, eventtime):
        if eventtime < self.old_from:
            return self.old_from
        try:
            inlet = self.printer.lookup_object(T0_SENSOR).get_status(eventtime)
            # In a print that only says that the end went past the inlet
            is_out = not inlet['filament_detected'] and not self._is_printing()
            self.old_looks = self.old_looks + 1 if is_out else 0
            if self.old_looks >= 2:
                self._end_is_gone()
                if self._pressed(T0_BUTTON):
                    self.gcode.respond_info(
                        "T0's inlet is empty, but the sensor in the head still sees"
                        " filament. A piece may be left in it")
            elif not is_out and self._was_pushed_again():
                self._end_is_gone()
                self.gcode.respond_info("T0's filament was pulled back and pushed in"
                                        " again")
        except Exception:
            logging.exception("filament_steps: T0's old end")
            return self.reactor.monotonic() + LOOK_AGAIN
        if not self.old_end:
            return self.reactor.NEVER
        return self.reactor.monotonic() + LOOK_T0
    def _end_is_gone(self):
        self.old_end = self.old_off = self.is_noted = False
        self._set_at_nozzle(0, False)
    def _was_pushed_again(self):
        # The sensor in the head went off and on, and it was a person: T0's motor may
        # have done it in a print, a load or an unload
        job = self.job
        if self._is_printing() or (
            job is not None and job['head'] == 0 and job['kind'] is not None):
            self.old_seen = 0
            return False
        if bool(self._pressed(T0_BUTTON)) != self.old_off:
            # As it was at the last look: in, or still pulled back
            self.old_seen = 0
            return False
        self.old_seen += 1
        if self.old_off:
            return self.old_seen >= 2
        if self.old_seen >= BACK_LOOKS:
            self.old_off, self.is_noted, self.old_seen = True, False, 0
        return False
    def cmd_FILAMENT_AT_NOZZLE(self, gcmd):
        head = gcmd.get_int('HEAD', minval=0, maxval=6)
        value = bool(gcmd.get_int('VALUE', minval=0, maxval=1))
        if self.job is not None:
            raise gcmd.error("Wait until the load or unload has ended")
        if value and not self._sees(head):
            raise gcmd.error("The sensors of T%d see no filament" % (head,))
        if not head:
            self._note_old_end(not value and self._sees(0))
        self._set_at_nozzle(head, value)
        self._guard_load(head)
        self._save_at_nozzle()
        gcmd.respond_info("T%d is %sloaded" % (head, "" if value else "not "))
    def _note_power(self, job):
        heater = self._heater(0)
        power = getattr(heater, 'last_pwm_value', None)
        if (self._stage_now(job) in ('purge', 'finish') and power is not None
            and heater.target_temp > 0.):
            self.purge_power.append((self.reactor.monotonic(), power))
        elif self.purge_power:
            # About one value for each second
            looks, self.purge_power = [p for t, p in self.purge_power], []
            size = int(1. / CHECK_TIME)
            logging.info("filament_steps: T0's heater power from the push on: %s",
                         " ".join(["%.2f" % (sum(looks[i:i + size]) / size,)
                                   for i in range(0, len(looks) - size + 1, size)]))
    def _flows(self, job):
        # Whether plastic comes out of T0 in this load. None if the heater can't tell
        speed = job['purge_speed']
        if speed and not job['flows'] and not self._is_printing():
            job['look'] = self._judge_power(self.purge_power, speed)
            job['flows'] = job['look']['flows']
        return job['flows']
    def _needs_more(self, job):
        # Pushed out all, and the heater can tell, but it shows no plastic yet
        return not self._flows(job) and (job['look'] or {}).get('extra') is not None
    def _judge_power(self, seen, speed):
        fan = self.printer.lookup_object(T0_FAN, None)
        now, heater = self.reactor.monotonic(), self._heater(0)
        res = {'flows': None, 'extra': None, 'limit': None, 'why': None}
        if speed <= 0. or not seen:
            return dict(res, why="The heater's power wasn't seen")
        if fan is not None and fan.get_status(now)['speed'] > 0.:
            return dict(res, why="The part fan cools the nozzle, and that takes power")
        # The highest mean of any 40 mm since the push began
        window, most, first, total = FLOW_WINDOW / speed, None, 0, 0.
        for i, (when, power) in enumerate(seen):
            total += power
            while seen[first][0] < when - window:
                total -= seen[first][1]
                first += 1
            looks = i + 1 - first
            if (when - seen[0][0] >= window - 2. * CHECK_TIME
                and looks >= .8 * window / CHECK_TIME):
                most = max(total / looks, most or 0.)
        if most is None:
            return dict(res, why="The push was shorter than %d mm" % (FLOW_WINDOW,))
        target, highest = heater.target_temp, 220.
        extra = most - (HOLD_POWER * (min(target, highest) - 25.)
                        + HOT_POWER * max(0., target - highest))
        (cool, low_1, limit_1), (hot, low_2, limit_2) = FLOW_POWER
        part = min(1., max(0., (target - cool) / (hot - cool)))
        limit = (limit_1 + part * (limit_2 - limit_1)) * speed
        low = (low_1 + part * (low_2 - low_1)) * speed
        logging.info("filament_steps: T0's heater took up to %.3f more than to hold the"
                     " heat, with plastic at least %.3f, without at most %.3f"
                     % (extra, limit, low))
        flows, why = None, "T0's heater takes more, but not enough to be sure"
        if extra >= limit:
            flows, why = True, "T0's heater takes the heat of the plastic"
        elif not MEASURED[0] <= target <= MEASURED[1]:
            why = "Not measured without plastic at this temperature"
        elif extra <= low:
            flows, why = False, "T0's heater takes no more than without plastic"
        return dict(res, flows=flows, extra=round(extra, 3), limit=round(limit, 3),
                    why=why)
    # The same look for other add-ons, as for the purge at the start of a print.
    # watch_begin(speed) right before the push, watch_end() after it and after M400. The
    # push needs 60 mm, and no wait before watch_end: time without a push looks empty. That
    # changes nothing yet, watch_result(True or False) does
    def watch_begin(self, speed):
        self.push_speed, self.push_seen = float(speed), []
        self.push_until = self.reactor.monotonic() + PUSH_WATCH
        self.reactor.update_timer(self.push_timer, self.reactor.NOW)
    def watch_end(self):
        self.reactor.update_timer(self.push_timer, self.reactor.NEVER)
        seen, self.push_seen, self.push_until = self.push_seen, [], 0.
        self.push_from = None
        res = self._judge_power(seen, self.push_speed)
        return res
    def watch_result(self, flows):
        # What the other add-on concludes from one or more looks
        self._note_flow(bool(flows))
    def _note_flow(self, flows):
        self._set_at_nozzle(0, flows)
        self._note_event('load' if flows else 'no plastic')
        if flows:
            self._note_old_end(False)
    def _look_push(self, eventtime):
        power = getattr(self._heater(0), 'last_pwm_value', None)
        if power is None or eventtime > self.push_until:
            return self.reactor.NEVER
        self.push_seen.append((eventtime, power))
        return eventtime + CHECK_TIME
    def _pushed_out(self, head):
        # mm that the motor of this head has pushed out since Klipper started
        self.toolhead.get_last_move_time()
        extruder = self.printer.lookup_object(
            'flexible_extruder' if head else 'extruder', None)
        return getattr(extruder, 'last_position', None)
    def _guard_load(self, head):
        # load_preheat leaves out a load if it takes the head for full. Only this knows
        # about filament put in by hand, a stopped load and a restart
        is_there, line = self.at_nozzle.get(head), None
        if head and is_there is False and self._pressed(FEEDER_BUTTON):
            if '_HEAD_LOADED_AGAIN' in self.gcode.ready_gcode_handlers:
                line = "_HEAD_LOADED_AGAIN T=%d SKIPPED=1" % (head,)
        elif (not head and is_there is not None
              and self._variable('_HEAD_LOADED', 't0_fed') is not None):
            line = ("SET_GCODE_VARIABLE MACRO=_HEAD_LOADED VARIABLE=t0_fed VALUE=%d"
                    % (is_there,))
        if line is not None:
            self.gcode.run_script_from_command(line)
    def _look(self, eventtime):
        try:
            self._note_push()
            self._look_loose()
            self._look_t0(eventtime)
            for head in range(7):
                if self._sees(head) is not False:
                    self.gone.discard(head)
                elif head not in self.gone:
                    # Twice, because a sensor can flicker
                    self.gone.add(head)
                else:
                    self._set_at_nozzle(head, False)
            self._save_at_nozzle()
        except Exception:
            if not self.look_failed:
                logging.exception("filament_steps: is the filament at the nozzle?")
            self.look_failed = True
            return self.reactor.monotonic() + LOOK_AGAIN
        self.look_failed = False
        return self.reactor.monotonic() + LOOK_TIME
    def _note_push(self):
        # What a print or a person pushes out counts too. A load or unload doesn't: that
        # one is judged at its end, and a push that another add-on watches by that one
        if (self.changes or self.job is not None
            or self.reactor.monotonic() < self.push_until):
            self.push_from = None
            return
        extruder = self.toolhead.get_extruder()
        head = 0 if extruder.get_name() == 'extruder' else self._on_carriage()
        at = getattr(extruder, 'last_position', None)
        before, self.push_from = self.push_from, (head, at)
        if (before is None or before[0] != head or at is None or head is None
            or self.at_nozzle.get(head) or not self._sees(head)
            or not self._is_hot(head)):
            return
        by_hand = not self._is_printing()
        if by_hand and not head and self.old_end:
            # The motor may turn without filament
            return
        pushed = max(0., self.pushed.get((head, by_hand), 0.) + at - before[1])
        self.pushed[head, by_hand] = pushed
        enough = PUSHED
        if not head:
            enough = (PUSHED_T0_HAND if by_hand
                      else PUSHED_T0[self.at_nozzle.get(head)])
        if pushed >= enough - 1.5:
            self._set_at_nozzle(head, True)
            if not head:
                self._note_old_end(False)
                self._note_event('pushed out')
    def _is_hot(self, head):
        heater = self._heater(head)
        return heater is None or heater.smoothed_temp >= MELTS
    def _save_at_nozzle(self):
        if not self.is_noted and not self._in_print():
            self.is_noted = True
            self._write_saved()
    def _sensor_on(self):
        try:
            self.gcode.run_script_from_command(
                "SET_FILAMENT_SENSOR SENSOR=%s ENABLE=1" % (T0_SENSOR.split()[-1],))
        except Exception:
            logging.exception("filament_steps: T0's sensor")
    def _run_inside(self, base, gcmd):
        # Waits and feeds only go through here while a step of a job runs
        handlers, mine = self.gcode.ready_gcode_handlers, {}
        for name, func in (('TEMPERATURE_WAIT', self._wait), ('G1', self._g1),
                           ('G4', self._dwell),
                           ('SET_HEATER_TEMPERATURE', self._set_heater)):
            old = handlers.get(name)
            if old is None:
                continue
            def run(g, func=func, old=old):
                return func(self._parsed(g), old)
            handlers[name] = run
            mine[name] = (run, old)
        try:
            self._run(base, gcmd)
        finally:
            for name, (run, old) in mine.items():
                if handlers.get(name) is run:
                    handlers[name] = old
    def _wait(self, gcmd, base):
        job = self.job
        if job is None:
            return base(gcmd)
        if job['kind'] == 'unload' and not job['pulled']:
            job['target'] = gcmd.get_float('MAXIMUM', 0.)
            self._stage_after_moves('cool')
        if self._cut():
            return
        name = gcmd.get('SENSOR').split()[-1]
        heater = self.heaters.heaters.get(name)
        if heater is None:
            return base(gcmd)
        low = gcmd.get_float('MINIMUM', float('-inf'))
        high = gcmd.get_float('MAXIMUM', float('inf'), above=low)
        if job['stages'] and job['stages'][-1][1] == 'change':
            # A cold head is heated while it hangs in its dock
            self._stage('heat')
            job['target'] = heater.target_temp
        if self.values['heat_feed'] == 'always':
            feed = None
            if job['heating'] and name == 'Nozzle_%s' % (job['head'],):
                self._flow_own()
        else:
            feed = self._early_feed(name)
        if self.values['stop'] != 'quick' and feed is None:
            return base(gcmd)
        # Sovol's own wait, but Stop can end it
        try:
            self._wait_here(gcmd, heater, low, high, feed)
        finally:
            if job['feeding'] and self.flow is None:
                self._early_end(job)
    def _wait_here(self, gcmd, heater, low, high, feed):
        eventtime, told = self.reactor.monotonic(), 0.
        while not self.printer.is_shutdown() and not self._cut():
            temp, target = heater.get_temp(eventtime)
            if low <= temp <= high:
                return
            if feed is not None and not feed():
                feed = None
            if eventtime - told >= 1.:
                told = eventtime
                self.toolhead.get_last_move_time()
                gcmd.respond_raw(self.heaters._get_temp(eventtime))
            eventtime = self.reactor.pause(eventtime + (
                .25 if feed is None else min(.25, max(.02, self._motor_left()))))
    def _dwell(self, gcmd, base):
        if not self._cut():
            base(gcmd)
    def _set_heater(self, gcmd, base):
        # A step that still runs may not switch the heat on again after a stop. The last
        # line of an unload puts the old temperature back, 3 s before the heat goes off:
        # the filament is out, so this only makes the nozzle hot and lets it drip
        job = self.job
        emptied = job is not None and job['inside'] == 'unload' and job['pulled']
        cut = self._cut() or (
            (self._cut_job() or emptied) and not self._in_print())
        if cut and gcmd.get_float('TARGET', 0.) > 0.:
            return
        base(gcmd)
    def _g1(self, gcmd, base):
        job = self.job
        if job is None or job['kind'] is None:
            # Not in a head change: those feeds turn the lock
            return base(gcmd)
        params = gcmd.get_command_parameters()
        if 'E' not in params or set(params) - {'G', 'E', 'F'}:
            return base(gcmd)
        if self._cut():
            return
        length = float(params['E'])
        if job['kind'] == 'unload':
            if length <= -LONG_PULL and not job['pulled']:
                self._update(self.reactor.monotonic())
                self._stage_after_moves('pull')
                job['pulled'] = True
            elif job['stages'][-1][1] == 'cool' or any(
                [n == 'cool' for t, n in job['planned']]):
                self._stage_after_moves('shape')
            return base(gcmd)
        if job['kind'] != 'load' or length < 2 * PIECE:
            return base(gcmd)
        self._stage_after_moves('purge')
        begin = []
        self.toolhead.register_lookahead_callback(begin.append)
        move = self.gcode_move
        speed = float(params.get('F', 300.)) * getattr(move, 'speed_factor', 1. / 60.)
        job['purge'], job['more'] = (begin, length, speed), False
        ahead = self._next_to_feed()
        judge = job['head'] == 0 and not self._is_printing()
        if judge:
            job['purge_speed'] = speed
        if (self.values['stop'] != 'quick' and ahead is None and not judge) or (
            move.absolute_coord and move.absolute_extrude):
            return base(gcmd)
        done = apart = 0.
        while not self._cut():
            if length <= 0.:
                if not judge or done >= T0_FEED or not self._needs_more(job):
                    break
                length, job['more'] = PIECE, True
            if ahead is not None and done >= HELD:
                if not apart:
                    self._flow_next(*ahead)
                    apart = done
                missing = self._left_behind(job, done - apart)
                if missing:
                    length += missing
                    ahead = None
            step = min(PIECE, length)
            length -= step
            done += step
            base(self.gcode.create_gcode_command(
                'G1', 'G1 E%.3f' % (step,), dict(params, E='%.3f' % (step,))))
            now = self.reactor.monotonic()
            early = (self.toolhead.get_last_move_time() - AHEAD
                     - self.mcu.estimated_print_time(now))
            if early > 0.:
                self.reactor.pause(now + early)
    def _clear(self, gcmd, base):
        job, name = self.job, gcmd.get_command()
        if name != '_QUIT_PROCESS' and self._is_late(gcmd):
            return
        if job is None:
            return base(gcmd)
        job['clearing'] = job['cleared'] = True
        self._stage('finish')
        head, then, way_back = job['head'], None, 'usual'
        unsure = name != '_QUIT_PROCESS' and self._is_unsure(job)
        if name == '_CLEAR_EXTRUDER_FILAMENT_COOLING' and head:
            way = way_back = self._way()
            old = self._old_head()
            if way == 'usual' and unsure and old not in (None, head):
                # Sovol's end picks up the old head, and then the sensor sees that one
                then = 'fetch'
            elif way == 'dock':
                then = 'dock'
            if then is not None or way == 'no':
                self.gcode.run_script_from_command(
                    "SET_GCODE_VARIABLE MACRO=_global_var"
                    " VARIABLE=last_preheat_nozzle VALUE=-1")
        if then != 'dock' and way_back != 'no':
            self._flow_end()
        try:
            if name != '_QUIT_PROCESS' and head and not unsure:
                self._remember_head()
            self._run(base, gcmd)
            if unsure:
                self._look_again(job)
            if then == 'fetch':
                self._run(lambda gcmd: self.gcode.run_script_from_command(
                    "_T_INNER T=%d MAP=0\nSYNC_ACTIVE_TOOL_OFFSET_RUNTIME"
                    % (old,)), gcmd)
            elif then == 'dock' and not job['stopping']:
                self._run(lambda gcmd: self._dock(job), gcmd)
        except Exception:
            if self.job is job:
                self._leave()
            raise
        finally:
            if self.job is job:
                if self._cut_job() and not self._in_print():
                    self._cool_batch()
                self._end_job()
    def _way(self):
        if self._in_print():
            return 'usual'
        return 'no' if self._cut_job() else self.values['put_back']
    def _old_head(self):
        old = self._variable('_global_var', 'last_preheat_nozzle')
        return old if old is not None and 1 <= old <= 6 else None
    def _variable(self, macro, name):
        macro = self.printer.lookup_object('gcode_macro ' + macro, None)
        try:
            return int(macro.variables[name])
        except Exception:
            return None
    def _dock(self, job):
        # Sovol's own command for it. The sensor can't see the head after this
        changer = self.printer.lookup_object('nozzle_changer')
        head, now = job['head'], self.reactor.monotonic()
        state = changer.get_status(now)
        homed = self.toolhead.get_status(now)['homed_axes']
        if (state['current_nozzle_id'] != head or state['lock_status'] != 'LOCKED'
            or state['system_state'] == 'FAULT' or set('xyz') - set(homed)):
            self.gcode.respond_info("T%d stays on the carriage, because it"
                                    " can't be put away safely now" % (head,))
            return
        self._stage('dock')
        self.gcode.run_script_from_command("PLACE_NOZZLE NOZZLE_N=%d" % (head,))
        if changer.get_status(self.reactor.monotonic())['current_nozzle_id'] > 0:
            job['problem'] = "T%d isn't in its dock" % (head,)
            return
        self.gcode.run_script_from_command(
            "NC_RESTORE_AXIS_LIMIT\nSAVE_GCODE_STATE NAME=_filament_steps_dock\n"
            "G90\nMOVE_TO_MACHINE_POSITION X=369 F=9000\nM400\n"
            "RESTORE_GCODE_STATE NAME=_filament_steps_dock MOVE=0")
    # Is the filament out? On the printer the sensor in the head let go only when the
    # head drove off, 4 s after the filament was back. So this waits for that, and is
    # decided before another head is picked up
    def _is_unsure(self, job):
        return bool(job['kind'] == 'unload' and job['head'] and job['had']
                    and job['measured'] is not None
                    and self._pressed(FEEDER_BUTTON))
    def _look_again(self, job):
        self._wait_for_sensor()
        if self._is_unsure(job) and not (self._in_print() or job['stopping']):
            # In front of the docks, away from the nearest side
            way = -20 if self.toolhead.get_position()[0] > 200. else 20
            self.gcode.run_script_from_command(
                "SAVE_GCODE_STATE NAME=_filament_steps_look\nG91\n"
                + "G1 X%d F12000\nG1 X%d F12000\n" % (way, -way) * 2 +
                "M400\nRESTORE_GCODE_STATE NAME=_filament_steps_look MOVE=0")
            self._wait_for_sensor()
        self._update(self.reactor.monotonic())
        # From here on the sensor may belong to another head, or to none
        job['decided'] = True
        if self._is_unsure(job) and job['problem'] is None:
            job['problem'] = "T%d still seems to hold filament" % (job['head'],)
            self.gcode.respond_info(
                "%.0f mm came back, but the sensor in T%d still sees filament."
                " Look if a piece is left in the head"
                % (job['measured'], job['head']))
        self._remember_head()
    def _wait_for_sensor(self):
        eventtime = self.reactor.monotonic()
        end = eventtime + SENSOR_TIME
        while eventtime < end and self._pressed(FEEDER_BUTTON):
            eventtime = self.reactor.pause(eventtime + .1)
    def _remember_head(self):
        if '_HEAD_LOADED_UPDATE' in self.gcode.ready_gcode_handlers:
            self.gcode.run_script_from_command("_HEAD_LOADED_UPDATE")
    def _cut_job(self):
        return (self.job is not None and self.job['stopping']
                and self.values['stop'] == 'quick')
    def _clear_more(self, gcmd, base):
        if self._is_late(gcmd):
            return
        if self.job is None:
            return base(gcmd)
        self._stage('finish')
        job = self.job
        job['cleared'] = True
        self._run(base, gcmd)
        if self._is_unsure(job):
            self._look_again(job)
        elif job['head']:
            self._remember_head()

    # Around the feeder
    def _feed(self, gcmd, base):
        self.cleared.discard(self.aux.runtime.current_channel)
        if self.job is not None:
            self._flow_end()
            if self._cut():
                return
            self._wait_for_grip()
            self._starts_moving(self.aux.runtime.current_channel)
            self.aux.current_load_dist = 0.     # it still held the last load's
        base(gcmd)
    def _wait_for_grip(self):
        # Sovol gives up if other filament is just being taken in, which takes 3 s
        run, end = self.aux.runtime, self.reactor.monotonic() + GRIP_TIME
        while ((run.prefeeding or self._selector_moves()) and not self._cut()
               and self.reactor.monotonic() < end):
            self.reactor.pause(self.reactor.monotonic() + .1)
    def _load_loop(self, eventtime):
        aux = self.aux
        if self.job is None:
            return self.base_load_loop(eventtime)
        if aux.runtime.loading and self._cut():
            # As at the end of a load, but without calling it done or failed
            aux.runtime.loading = False
            aux._restore_feed_current()
            aux._set_sync_mode(True)
            aux._refresh_sensor_and_led()
            job = self.job
            job['fed'], job['cut_at'] = job['fed'] + aux.current_load_dist, True
            self.gcode.respond_info("Load stopped after %.0f mm"
                                    % (aux.current_load_dist,))
            return self.reactor.NEVER
        return self.base_load_loop(eventtime)
    def _finish_load(self):
        # How far this head's filament had to come, for the percentage next time
        self.base_finish_load()
        job, aux = self.job, self.aux
        if aux.current_load_dist > 0. or job is not None and job['fed']:
            # Else the head was full, and new filament behind an old end is still new
            self._is_taken(aux.runtime.current_channel)
        if job is None:
            # Not from the screen, but the filament is in the head all the same
            self.place.pop(aux.runtime.current_channel, None)
            self.returned.discard(aux.runtime.current_channel)
            self.cleared.discard(aux.runtime.current_channel)
            self._write_saved()
        if job is None or not job['head']:
            return
        head, channel = str(job['head']), aux.runtime.current_channel
        place = self.place.pop(channel, None)
        self.returned.discard(channel)
        self.cleared.discard(channel)
        self.under_way.discard(channel)
        job['loaded'] = True
        dist = job['fed'] + aux.current_load_dist
        if dist <= 0.:
            return
        if job['unsure']:
            # Nobody knows how much of it moved
            pass
        elif place is None or place <= aux.prefeed_length:
            # After a long first feed this would say less than the next load needs
            # The same if the end was left somewhere in the tube
            self.load_mm[head] = dist if place is not None else max(
                dist, self.load_mm.get(head, 0.))
        if place is not None and not job['unsure']:
            tube, old = place + dist, self.tube_mm.get(head)
            seen = (self.seen.get(channel, 0.) + job['pulled_in']
                    + self._pulled_in(channel))
            if tube < (old or 0.):
                self.tube_mm[head] = tube
            elif (tube >= LEARN_FROM and .8 * tube <= seen <= 1.25 * tube
                  and (old is None or tube > 1.2 * old)):
                self.tube_mm[head] = tube
        self._write_saved()
    def _pulled_in(self, channel):
        # What the wheel at the feeder has measured since it was last reset
        pulses = self.aux._get_channel_pulse_count(channel,
                                                   self.reactor.monotonic())
        return (pulses or 0) * self.aux._get_motion_mm_per_pulse(channel)
    def _push(self, length):
        self.aux._exec_gcode(
            "FORCE_MOVE STEPPER=feed_stepper DISTANCE=%s VELOCITY=%s ACCEL=%s"
            % (length, QUICK_SPEED, QUICK_ACCEL))
    def _is_stuck(self, channel, sent):
        # Only the last mm count, or a jam far along the tube wouldn't show
        seen, marks = self._pulled_in(channel), self.marks.setdefault(
            channel, [(0., 0.)])
        while len(marks) > 1 and sent - marks[1][0] >= STUCK:
            marks.pop(0)
        if sent - marks[-1][0] >= FEED_PIECE / 2.:
            marks.append((sent, seen))
        way = sent - marks[0][0]
        return way >= STUCK and seen - marks[0][1] < .5 * way
    def _is_taken(self, channel):
        # Filament that was put in a moment ago may still wait for its turn, or Sovol's
        # watch hasn't noticed it. Once a load moves it, a turn would push 100 mm more
        run = self.aux.runtime
        if channel not in self.aux.channels or not self.base_switch(channel):
            return
        run.prefeed_queue = [c for c in run.prefeed_queue if c != channel]
        self.aux.channels[channel].switch_last_state = True
        self.empty_seen.discard(channel)
        self.fresh.discard(channel)
    def _starts_moving(self, channel):
        # If Klipper stops in the middle, a saved place would be too near to the feeder,
        # and the next feed would push into the head
        self.under_way.add(channel)
        self.stay.pop(channel, None)
        self.stuck.pop(channel, None)
        self._is_taken(channel)
        if channel in self.place or channel in self.returned:
            self._write_saved()
    def _let_motor_finish(self):
        while self._motor_left() > 0. and not self.printer.is_shutdown():
            self.reactor.pause(self.reactor.monotonic()
                               + min(.1, self._motor_left() + .01))
    def _reset_wheel(self, channel):
        self.marks.pop(channel, None)
        sensor = self.aux.channels[channel].motion_sensor_name
        # Sovol switches it off at the start of a head change and on again at the end
        for line in ("SET_FILAMENT_MOTION_SENSOR SENSOR=%s ENABLE=1",
                     "SET_FILAMENT_MOTION_SENSOR SENSOR=%s SOURCE=STEPPER",
                     "RESET_FILAMENT_MOTION_SENSOR SENSOR=%s"):
            self.aux._exec_gcode(line % (sensor,))
    def _wheel_on(self, channel):
        wheel = self.aux.channels[channel]
        if not wheel.motion_obj.get_status(self.reactor.monotonic()).get(
            'enabled', True):
            self.aux._exec_gcode("SET_FILAMENT_MOTION_SENSOR SENSOR=%s ENABLE=1"
                                 % (wheel.motion_sensor_name,))

    def _note_place(self, job):
        # Where the end is after a load that wasn't finished
        if not job['head'] or job['loaded'] or self.aux is None:
            return
        channel = self.aux.nozzle_to_channel.get(job['head'])
        if job['kind'] != 'unload' and channel in self.under_way:
            self._is_taken(channel)
        if job['kind'] == 'load' and not job['cut_at'] or (
            job['kind'] == 'unload' and job['fed'] and job['measured'] is None):
            self.place.pop(channel, None)
            self.returned.discard(channel)
        elif job['kind'] != 'unload' and job['fed']:
            self.returned.discard(channel)
            if channel in self.place:
                self.place[channel] += job['fed']
                self.seen[channel] = (self.seen.get(channel, 0.)
                                      + job['pulled_in'])
        if (job['fed'] or channel in self.under_way) and (
            self.flow is None or self.flow['channel'] != channel):
            self.under_way.discard(channel)
            if not self._in_print():
                self._write_saved()
        job['fed'] = 0.

    # Feeding along the tube while the head heats. On the carriage its sensor watches,
    # and the last piece is left to Sovol's own load, when the head is hot. A head that
    # is only just being picked up can't be trusted to see filament, so there the end
    # stays well away from it
    def _early_feed(self, heater):
        job, aux = self.job, self.aux
        head, sees = job['head'], job['heating']
        if (not (sees or job['changing']) or self.values['heat_feed'] != 'early'
            or not head or heater != 'Nozzle_%d' % (head,)
            or not hasattr(self, 'base_load_loop')
            or not hasattr(self, 'base_switch')):
            return None
        run, channel = aux.runtime, aux.nozzle_to_channel[head]
        why, way, room = self._may_feed(head, channel, sees)
        if why is None and run.current_channel != channel:
            why = "the feeder was at channel %d" % (run.current_channel,)
        elif why is None and self._pressed(FEEDER_BUTTON):
            why = "the sensor in the head saw filament"
        if why is not None:
            job['why'] = why
            return None
        job['feed_total'], end = job['fed'] + way, job['fed'] + way - room
        state = {'begin': job['fed'], 'tries': 0, 'until': 0.}
        was_sync = run.sync_mode
        run.loading = job['feeding'] = True
        self._starts_moving(channel)
        aux._boost_feed_current()
        self.gcode_move.reset_last_position()
        self._reset_wheel(channel)
        aux._set_sync_mode(False)
        job['was_sync'] = was_sync
        # Shorter pieces where the sensor watches. Each one costs 0.15 s
        size = FEED_PIECE if sees else FAR_PIECE
        def feed():
            if (self._motor_left() > .03 or self._selector_moves()
                or self.reactor.monotonic() < state['until']):
                return True
            if self._pressed(FEEDER_BUTTON):
                pass                    # nearer than expected
            elif self._is_stuck(channel, job['fed'] - state['begin']):
                # One wrong look may not end it. What was sent still counts as fed,
                # which can only end too far from the head
                now, sent = self.reactor.monotonic(), job['fed'] - state['begin']
                logging.info(
                    "filament_steps: T%d: %.0f mm sent, wheel %.0f mm, channel %s,"
                    " selector at %s, in a head change: %s, try %d", head, sent,
                    self._pulled_in(channel), run.current_channel,
                    getattr(aux.selector_stepper, 'commanded_pos', None), not sees,
                    state['tries'] + 1)
                job['unsure'] = True
                state['tries'] += 1
                if state['tries'] < TRIES:
                    job['pulled_in'] += self._pulled_in(channel)
                    self._reset_wheel(channel)
                    state.update(begin=job['fed'], until=now + TRY_AGAIN)
                    return True
                self.gcode.respond_info(
                    "The filament for T%d doesn't move, the load tries again when the"
                    " head is hot" % (head,))
            elif job['fed'] + FEED_PIECE <= end:
                piece = min(FEED_PIECE if state['tries'] else size, end - job['fed'])
                job['fed'] += piece
                self._push(piece)
                return True
            self._early_end(job)
            return False
        return feed
    def _may_feed(self, head, channel, sees):
        # (why not, mm to the head's sensor, mm to stay away from it)
        aux, run = self.aux, self.aux.runtime
        way, room = self._way_to_head(head, channel), HOT_ROOM
        why = None
        if self._in_print():
            why = "a print is paused"
        elif run.loading or run.unloading or run.prefeeding:
            why = "the feeder was busy"
        elif not self.base_switch(channel):
            why = "there was no filament in the feeder"
        elif channel in self.loose:
            why = "its filament lies loose in the feeder"
        elif sees and self._pressed(FEEDER_BUTTON):
            why = "the sensor in the head saw filament"
        elif sees and aux._get_current_nozzle_id() != head:
            why = "the head was not on the carriage"
        elif not sees and self._may_be_full(head, channel):
            why = "the head in its dock may hold filament"
        elif not sees and channel in self.place:
            room = self._tube(head, channel)[1]
        elif not sees and channel in self.returned:
            room = BACK_ROOM
        elif not sees:
            why = "nobody knows where the filament ends"
        if why is None and way - room < FEED_PIECE:
            why = "the filament was close to the head already"
        return why, way, room
    def _may_be_full(self, head, channel):
        # What the head's sensor said last can be about a small piece in the head. After
        # an unload that the wheel saw come all the way back, the tube is empty, and
        # feeding stops well before the head
        return (self._at_sensor(head)
                or self._variable('_HEAD_LOADED', 't%d' % head) != 0
                and (channel not in self.cleared
                     or self.at_nozzle.get(head) is True))
    def _selector_moves(self):
        now = self.mcu.estimated_print_time(self.reactor.monotonic())
        return (self.aux.runtime.channel_change_in_progress or getattr(
            self.aux.selector_stepper, 'next_cmd_time', 0.) > now)
    def _tube(self, head, channel):
        # From the feeder to the sensor in the head, and how far to stay away from it.
        # Loads before this was measured started where Sovol's grip ended
        tube, load = [mm.get(str(head)) for mm in (self.tube_mm, self.load_mm)]
        if tube is not None:
            return tube, max(FAR_ROOM, FAR_PART * tube)
        if load is not None:
            tube = load + self.aux.prefeed_length
            return tube, max(BACK_ROOM, FAR_PART * tube)
        return self.aux.unload_async_length_per_channel[channel], UNKNOWN_ROOM
    def _early_end(self, job):
        aux = self.aux
        self._let_motor_finish()
        job['pulled_in'] += self._pulled_in(aux.runtime.current_channel)
        job['feeding'] = aux.runtime.loading = False
        aux._restore_feed_current()
        # In a head change the feeder isn't tied to the head's motor, which then turns
        # the lock
        aux._set_sync_mode(job['was_sync'])
        aux._refresh_sensor_and_led()
    def _way_to_head(self, head, channel):
        # From where the filament is now to the sensor
        place = self.place.get(channel)
        if place is not None:
            way = self._tube(head, channel)[0] - place
        else:
            way = self.load_mm.get(
                str(head), self.aux.unload_async_length_per_channel[channel])
        job = self.job
        return way - (job['fed'] if job is not None and job['head'] == head else 0.)

    # Feeding beside everything else. FORCE_MOVE holds back all other motors, so this
    # gives the feeder's motor moves of its own, as Klipper does for a MANUAL_STEPPER
    # with SYNC=0. While Sovol's macros tie that motor to the head's, this waits. Only a
    # timer adds moves, and only commands start and end it
    def _flow_own(self):
        # The filament of the head that is worked on
        job = self.job
        head = job['head']
        if (self.values['heat_feed'] != 'always' or not head
            or not hasattr(self, 'base_switch') or self._cut()):
            return self._flow_end()
        # Its own filament may be on the way already
        self._flow_end(self.flow is not None and self.flow['head'] == head)
        channel = self.aux.nozzle_to_channel[head]
        sees = self.aux._get_current_nozzle_id() == head
        why, way, room = self._may_feed(head, channel, sees)
        if why is not None:
            job['why'] = why
            return
        job['feed_total'], job['feeding'] = job['fed'] + way, True
        self._flow_start(head, channel, way - room, True)
    def _next_to_feed(self):
        # (head, channel, mm) that can be fed while the present head pushes out
        job = self.job
        if (self.values['heat_feed'] != 'always' or not self.pulls_alone
            or not job['head'] or job['stopping']
            or not hasattr(self, 'base_switch')):
            return None
        waiting = [h for h, t in job['batch']
                   if h != job['head'] and h not in job['done']]
        if not waiting or not waiting[0]:
            return None
        head = waiting[0]
        channel = self.aux.nozzle_to_channel[head]
        why, way, room = self._may_feed(head, channel, False)
        if why is None and channel not in self.place:
            why = "nobody knows where the filament ends"
        if why is not None:
            logging.info("filament_steps: T%d isn't fed ahead: %s", head, why)
            return None
        return head, channel, way - room
    def _flow_next(self, head, channel, length):
        mine = self.aux.nozzle_to_channel[self.job['head']]
        # Waits until the motors are where the commands are
        self._flow_start(head, channel, length, False)
        self._reset_wheel(mine)
    def _left_behind(self, job, sent):
        # The present head has to pull its filament without the feeder. If the wheel
        # shows that it doesn't, the feeder goes back to it. Returns the mm it missed
        flow = self.flow
        sent -= self._motor_left() * job['purge'][2]
        if flow is None or flow['own'] or flow['checked'] or sent < FOLLOWS:
            return 0.
        flow['checked'] = True
        channel = self.aux.nozzle_to_channel[job['head']]
        seen = self._pulled_in(channel)
        logging.info("filament_steps: T%d pulled %.0f of %.0f mm by itself",
                     job['head'], seen, sent)
        if seen >= .4 * sent:
            return 0.
        self.pulls_alone = False
        self.gcode.respond_info(
            "T%d can't pull its filament without the feeder, so the next head is fed"
            " after it" % (job['head'],))
        self._flow_end()
        return max(0., sent - seen)
    def _flow_start(self, head, channel, length, own):
        aux = self.aux
        self._starts_moving(channel)
        aux._boost_feed_current()
        aux._set_sync_mode(False)
        self._reset_wheel(channel)
        self.flow = {'head': head, 'channel': channel, 'own': own, 'left': length,
                     'total': length, 'sent': 0., 'begin': 0., 'end': 0., 'pos': 0.,
                     'mine': False, 'stop': False, 'over': False, 'checked': False,
                     'tries': 0, 'until': 0., 'turns': 0}
        self.reactor.update_timer(self.flow_timer, self.reactor.NOW)
    def _flow_step(self, eventtime):
        flow = self.flow
        if flow is None or flow['over'] or self.printer.is_shutdown():
            return self.reactor.NEVER
        try:
            wait = self._flow_more(flow)
        except Exception:
            logging.exception("filament_steps: feeding beside other work")
            flow['over'] = True
            return self.reactor.NEVER
        return self.reactor.monotonic() + wait
    def _flow_more(self, flow):
        # Gives the motor the next piece. Returns when to look again
        run, channel, job = self.aux.runtime, flow['channel'], self.job
        ahead = flow['end'] - self.mcu.estimated_print_time(self.reactor.monotonic())
        if (flow['stop'] or job is None or job['stopping'] or self._in_print()
            or not self.base_switch(channel) or (
                self.aux._get_current_nozzle_id() == flow['head']
                and self._pressed(FEEDER_BUTTON))):
            flow['left'] = 0.
        if flow['left'] < FEED_PIECE:
            if ahead > 0.:
                return ahead + .02
            flow['over'] = True
            return 0.
        if run.sync_mode:
            # The motor belongs to the head's again. Klipper has finished the piece
            flow['mine'] = False
            return .05
        if self._selector_moves():
            return .05
        if run.current_channel != channel:
            if not (run.selector_homed and self.aux.selector_stepper.get_status(
                0.)['home_state']):
                return .2
            if ahead > 0.:
                return ahead + .01
            flow['turns'] += 1
            if flow['turns'] > 5:
                raise self.printer.command_error("The selector is needed elsewhere")
            self._turn_selector(channel)
            return .05
        if self.reactor.monotonic() < flow['until']:
            return .05
        moved = flow['sent'] - flow['begin'] - max(0., ahead) * QUICK_SPEED
        if self._is_stuck(channel, moved):
            if ahead > 0.:
                return ahead + .05
            return self._flow_stuck(flow, moved)
        if ahead > FLOW_AHEAD:
            return ahead - FLOW_AHEAD
        if not flow['mine']:
            self._take_motor()
            flow['mine'], flow['pos'] = True, 0.
        self._wheel_on(channel)
        flow['end'] = self._add_piece(flow['end'], flow['pos'], FEED_PIECE)
        flow['pos'] += FEED_PIECE
        flow['sent'] += FEED_PIECE
        flow['left'] -= FEED_PIECE
        if flow['own']:
            job['fed'] += FEED_PIECE
        else:
            self.place[channel] = self.place.get(channel, 0.) + FEED_PIECE
        return .02
    def _flow_stuck(self, flow, moved):
        channel, job = flow['channel'], self.job
        seen = self._pulled_in(channel)
        flow['tries'] += 1
        logging.info("filament_steps: T%d: %.0f mm sent, wheel %.0f mm, try %d",
                     flow['head'], moved, seen, flow['tries'])
        if flow['own']:
            job['unsure'] = True
        if flow['own'] and flow['tries'] < TRIES:
            job['pulled_in'] += seen
            self._reset_wheel(channel)
            flow.update(begin=flow['sent'],
                        until=self.reactor.monotonic() + TRY_AGAIN)
            return .05
        if not flow['own']:
            # Its own load starts as if nothing was known
            self.place.pop(channel, None)
            self.stuck[channel] = "it doesn't move any more"
        self.gcode.respond_info(
            "The filament for T%d doesn't move, the load tries again when the head is"
            " hot" % (flow['head'],))
        flow['left'] = 0.
        return .02
    def _flow_end(self, goes_on=False):
        flow = self.flow
        if flow is None:
            return
        flow['stop'] = True
        end = self.reactor.monotonic() + 5.
        while (not flow['over'] and not self.printer.is_shutdown()
               and self.reactor.monotonic() < end):
            self.reactor.pause(self.reactor.monotonic() + .02)
        if self.flow is not flow:
            return
        self.flow = None
        aux, job, seen = self.aux, self.job, self._pulled_in(flow['channel'])
        if flow['own']:
            if job is not None:
                job['pulled_in'] += seen
                job['feeding'] = False
            if job is None or job['head'] != flow['head']:
                self.under_way.discard(flow['channel'])
                self._write_saved()
        else:
            if flow['channel'] in self.place:
                self.seen[flow['channel']] = (self.seen.get(flow['channel'], 0.)
                                              + seen)
            self.under_way.discard(flow['channel'])
            if not goes_on:
                self._write_saved()
                self._back_to_carriage()
        aux._restore_feed_current()
        aux._set_sync_mode(True)
        aux._refresh_sensor_and_led()
        logging.info("filament_steps: T%d was fed %.0f of %.0f mm beside other work",
                     flow['head'], flow['sent'], flow['total'])
    def _back_to_carriage(self):
        # The feeder moves with the motor of the head on the carriage, so it has to be
        # at that head's filament
        aux = self.aux
        channel = aux.nozzle_to_channel.get(aux._get_current_nozzle_id())
        if (channel is None or aux.runtime.current_channel == channel
            or not aux.selector_stepper.get_status(0.)['home_state']):
            return
        self._turn_selector(channel)
        while self._selector_moves() and not self.printer.is_shutdown():
            self.reactor.pause(self.reactor.monotonic() + .05)
    def _flow_tidy(self, flow):
        with self.gcode.get_mutex():
            if self.flow is flow:
                self._flow_end()
    def _take_motor(self):
        # Free since the change to ASYNC, which waited for its last step
        stepper = self.aux.force_move.lookup_stepper('feed_stepper')
        stepper.set_position((0., 0., 0.))
        stepper.set_trapq(self.trapq)
        self.motion.check_step_generation_scan_windows()
    def _soonest(self):
        return self.motion.calc_step_gen_restart(
            self.mcu.estimated_print_time(self.reactor.monotonic()))
    def _add_piece(self, after, pos, length):
        start = max(after, self._soonest())
        ramp = QUICK_SPEED / QUICK_ACCEL
        cruise = length / QUICK_SPEED - ramp
        self.trapq_append(self.trapq, start, ramp, cruise, ramp, pos, 0., 0.,
                          1., 0., 0., 0., QUICK_SPEED, QUICK_ACCEL)
        end = start + ramp + cruise + ramp
        self.motion.note_mcu_movequeue_activity(end)
        return end
    def _turn_selector(self, channel):
        # As Sovol's own, but this can also run while the printer homes
        selector, aux = self.aux.selector_stepper, self.aux
        pos = aux._selector_position_for_channel(channel)
        aux.runtime.current_channel = channel
        selector.next_cmd_time = selector._submit_move(
            max(selector.next_cmd_time, self._soonest()), pos,
            aux.selector_velocity, selector.accel)
        self.motion.note_mcu_movequeue_activity(selector.next_cmd_time)

    # Filament put in the feeder. Sovol grips it and feeds 100 mm. This goes on from
    # there if the head is empty. A head in its dock can't say that filament arrives, so
    # it stops well before that
    def _switch(self, channel):
        is_there = self.base_switch(channel)
        if not is_there:
            self.empty_seen.add(channel)
            self.returned.discard(channel)
            for known in (self.place, self.stay, self.stuck):
                known.pop(channel, None)
        return is_there
    def _enqueue(self, channel):
        # Also called at start-up, for filament that has been there all along
        since = self.reactor.monotonic() - self.unloaded_at.get(channel, -1000.)
        if channel in self.empty_seen and (since > AFTER_UNLOAD
                                           or channel in self.loose):
            self._take_in(channel)
        self.empty_seen.discard(channel)
        self.base_enqueue(channel)
    def _take_in(self, channel):
        # New filament, or a loose end that a person pushed in again. The first can
        # follow the second within a second, so only the wheel can tell if the feeder
        # has it
        self.fresh.add(channel)
        if channel in self.loose:
            self.was_loose.add(channel)
            self._not_loose(channel)
    def _keep_new(self, name):
        # Sovol sets all lights after a load, an unload or homing, and marks filament
        # that was put in meanwhile as seen, so it is never taken in
        aux, base = self.aux, getattr(self.aux, name)
        def run(*args, **kwargs):
            new = [c for c in sorted(self.empty_seen)
                   if c != aux.runtime.current_channel
                   and not aux.channels[c].switch_last_state]
            try:
                return base(*args, **kwargs)
            finally:
                for channel in new:
                    aux.channels[channel].switch_last_state = False
        setattr(aux, name, run)
    def _can_start(self, eventtime=None):
        if self.flow is not None or self.changes:
            return False
        # In a head change the selector belongs to the head that is picked up, and it
        # would stay at the new filament
        job = self.job
        if job is not None and (job['changing'] or self._stage_now(job) in (
            'home', 'change', 'return', 'dock')):
            return False
        return self.base_can_start(eventtime)
    def _prefeed_start(self, eventtime, channel):
        # The selector had time to get there, and a head change may have sent it on
        run = self.aux.runtime
        if run.current_channel == channel:
            self._wheel_on(channel)
            self.steps_before = self._wheel_steps(channel)
            return self.base_prefeed_start(eventtime, channel)
        logging.info("filament_steps: channel %s isn't fed yet, the selector went to"
                     " channel %s", channel, run.current_channel)
        run.prefeeding, run.active_prefeed_channel = False, None
        if channel not in run.prefeed_queue:
            run.prefeed_queue.insert(0, channel)
        return self.reactor.NEVER
    def _end_prefeed(self, eventtime):
        # Sovol's end selects the head on the carriage. In a head change that can still
        # be the old one, and the change has chosen already. Filament that can't have
        # its turn now would keep Sovol's end from doing anything
        aux, run = self.aux, self.aux.runtime
        queue, select = [], aux._switch_to_current_nozzle_channel
        if run.prefeed_queue and not self._can_start(eventtime):
            queue, run.prefeed_queue = run.prefeed_queue, []
        if run.current_channel != run.active_prefeed_channel:
            aux._switch_to_current_nozzle_channel = lambda: None
        try:
            return self.base_prefeed_done(eventtime)
        finally:
            aux._switch_to_current_nozzle_channel = select
            run.prefeed_queue = queue + [
                c for c in run.prefeed_queue if c not in queue]
    def _prefeed_done(self, eventtime):
        channel = self.aux.runtime.active_prefeed_channel
        room = 0.
        if channel in self.fresh:
            self.fresh.discard(channel)
            if self._has_grip(channel):
                room = self._far_room(channel)
            self.was_loose.discard(channel)
        if room < FAR_PIECE:
            return self._end_prefeed(eventtime)
        self.far = {'channel': channel, 'head': self._head_of(channel), 'sent': 0.,
                    'total': room, 'held': None, 'stop': False, 'said': None}
        self.reactor.update_timer(self.far_timer, eventtime + FAR_PAUSE)
        return self.reactor.NEVER
    def _first_steps(self, channel):
        # Of the wheel, since Sovol's first feed began
        steps = self._wheel_steps(channel)
        return steps - (self.steps_before if steps >= self.steps_before else 0)
    def _has_grip(self, channel):
        aux, head = self.aux, self._head_of(channel)
        steps, length = self._first_steps(channel), aux.prefeed_length
        if not self.base_switch(channel):
            return False                # pulled out again
        if steps < GRIPPED:
            if channel in self.was_loose:
                self.loose[channel] = self._wheel_steps(channel)
                self.is_noted = False
            else:
                self.stuck[channel] = "the feeder doesn't grip it"
            if head is not None:
                self.gcode.respond_info(
                    "T%d: the feeder doesn't grip the filament. Push it in further"
                    % (head,))
            return False
        seen = steps * aux._get_motion_mm_per_pulse(channel)
        # A person may have pushed it to the drive only after the motor began
        self.place[channel] = self.seen[channel] = (
            length if seen >= MOVED_ENOUGH * length else seen)
        return True
    def _head_of(self, channel):
        for head, its in self.aux.nozzle_to_channel.items():
            if its == channel:
                return head
    def _far_room(self, channel):
        head, why = self._head_of(channel), None
        self.stay.pop(channel, None)
        self.stuck.pop(channel, None)
        if self.values['insert'] != 'far' or head is None:
            return 0.
        if self.job is not None:
            why = "a load or unload is running"
        elif self._in_print():
            why = "a print is running or paused"
        elif self._may_be_full(head, channel):
            why = "the head may hold filament"
        if why is not None:
            self.stay[channel] = why
            self.gcode.respond_info("T%d: new filament stays at the feeder: %s"
                                    % (head, why))
            return 0.
        tube, room = self._tube(head, channel)
        return tube - room - self.place[channel]
    def _at_sensor(self, head):
        return (self.aux._get_current_nozzle_id() == head
                and self._pressed(FEEDER_BUTTON))
    def _far_step(self, eventtime):
        far, run = self.far, self.aux.runtime
        if far is None or self.printer.is_shutdown():
            return self.reactor.NEVER
        try:
            channel, now = far['channel'], self.reactor.monotonic()
            if not far['sent'] and not far['held']:
                self._reset_wheel(channel)
                self._starts_moving(channel)
            left = self._motor_left()
            if self._is_stuck(channel, far['sent'] - left * QUICK_SPEED):
                far['said'] = "it doesn't move any more"
            if (far['said'] or far['stop'] or self.job is not None
                or self._in_print() or run.current_channel != channel
                or not run.prefeeding or not self.base_switch(channel)
                or self._at_sensor(far['head'])
                or far['sent'] + FAR_PIECE > far['total']):
                self._end_far()
                return self.reactor.NEVER
            mutex = self.gcode.get_mutex()
            if mutex.test():
                # Something else is running, and the two would wait for each other
                far['held'] = far['held'] or now
                if now - far['held'] > FAR_WAIT:
                    self._end_far()
                    return self.reactor.NEVER
                return now + .25
            far['held'] = None
            far['sent'] += FAR_PIECE
            self.place[channel] = self.place.get(channel, 0.) + FAR_PIECE
            with mutex:
                self._push(FAR_PIECE)
        except Exception:
            logging.exception("filament_steps: feeding new filament")
            self._end_far()
            return self.reactor.NEVER
        return self.reactor.monotonic() + max(.02, self._motor_left() - .05)
    def _end_far(self):
        far, self.far = self.far, None
        if far is None:
            return
        self.reactor.update_timer(self.far_timer, self.reactor.NEVER)
        self._let_motor_finish()
        if far['sent']:
            self.seen[far['channel']] = (self.aux.prefeed_length
                                         + self._pulled_in(far['channel']))
        self.gcode.respond_info(
            "T%d: new filament is %.0f mm along its tube%s"
            % (far['head'], self.place.get(far['channel'], 0.),
               "" if far['said'] is None else ", " + far['said']))
        if far['said'] is not None:
            self.place.pop(far['channel'], None)
            self.stuck[far['channel']] = far['said']
        self.under_way.discard(far['channel'])
        self._write_saved()
        # Other filament that was put in meanwhile has its turn later
        run = self.aux.runtime
        queue, run.prefeed_queue = run.prefeed_queue, []
        self._end_prefeed(self.reactor.monotonic())
        run.prefeed_queue = queue
    def _feeder_place(self):
        stepper = self.aux.force_move.lookup_stepper('feed_stepper')
        when = stepper.get_mcu().estimated_print_time(self.reactor.monotonic())
        return stepper.get_past_mcu_position(when) * self.aux._get_step_dist()
    def _unload_check(self, gcmd, base):
        # Sovol refuses to wind back while new filament is taken in, so that waits
        self.changes += 1
        try:
            self._unload_now(gcmd, base)
        finally:
            self.changes -= 1
    def _unload_now(self, gcmd, base):
        job = self.job
        if job is None or self._cut():
            if job is None:
                base(gcmd)
            return
        self._wait_for_grip()
        try:
            channel = gcmd.get_int('CHANNEL', 0) or job['head']
            job['rewind'] = (self._feeder_place(), channel,
                             self.aux.unload_async_length_per_channel[channel])
        except Exception:
            logging.exception("filament_steps: no progress for this unload")
        if job['had'] is None or not job['had'] or job['out']:
            self._stage('rewind')
        base(gcmd)
        # Sovol only says so and carries on if the filament didn't move
        if self.job is job and job['measured'] is None:
            job['problem'] = "The filament didn't come out"
    def _rewind(self, gcmd, base):
        aux, job = self.aux, self.job
        quick = self.values['rewind'] == 'quick'
        usual = aux.unload_async_velocity
        if job is not None:
            job['measured'] = 0.
            self._stage('rewind')
        if quick:
            aux.unload_async_velocity = max(usual, QUICK_SPEED)
        try:
            base(gcmd)
        finally:
            aux.unload_async_velocity = usual
            if job is not None:
                job['waiting'] = False
        channel = aux.runtime.current_channel
        place = self.place.pop(channel, None)
        for known in (self.stay, self.stuck):
            known.pop(channel, None)
        self.returned.discard(channel)
        self.unloaded_at[channel] = self.reactor.monotonic()
        pulses = aux._get_channel_pulse_count(channel, self.reactor.monotonic())
        sent = aux.unload_async_retract_dist
        if pulses is None or sent <= 0.:
            return
        moved = pulses * aux._get_motion_mm_per_pulse(channel)
        if job is not None:
            job['measured'] = moved
        if moved >= sent * WAY_BACK:
            self.cleared.add(channel)
        if place is not None:
            # Filament that never reached the head has a shorter way
            sent = min(sent, place)
        if moved >= sent * MOVED_ENOUGH:
            self.returned.add(channel)
            if self.values['end'] == 'out' and not self._in_print() and not (
                job is not None and job['stopping']):
                self._push_out(channel, moved >= sent * WAY_BACK)
        if not self._in_print():
            self._write_saved()
        if moved < sent * MOVED_ENOUGH:
            problem = "Only %.0f of %.0f mm was wound back" % (moved, sent)
            if job is not None:
                job['problem'] = problem
            if quick:
                aux._respond_prompt("%s. Check the spool and the feeder"
                                    % (problem,))
    def _push_out(self, channel, is_back):
        # Sovol stops where the end is just about to leave the drive. This takes it out
        # of there, but not off the sensor behind it: on the printer that worked once in
        # eight unloads, and more turns didn't help. Then only a person can take it out,
        # and it comes easily. The wheel can't tell this from filament that slips, but
        # that would have to begin just here, after a way back without a fault
        aux, sent, is_free = self.aux, 0., False
        sensor = aux.channels[channel].switch_obj
        if sensor is None or self._head_of(channel) is None:
            return
        self.returned.discard(channel)
        self._reset_wheel(channel)
        aux._set_sync_mode(False)
        aux._boost_feed_current()
        try:
            before, wheel = 0., []
            while (sent < OUT_MOST and not is_free
                   and sensor.runout_helper.filament_present
                   and not (self.job is not None and self.job['stopping'])):
                self._push(-OUT_PIECE)
                self._let_motor_finish()
                sent += OUT_PIECE
                seen = self._pulled_in(channel)
                is_free = seen - before < OUT_MOVED * OUT_PIECE
                before = seen
                wheel.append("%.0f" % (seen,))
            # Tells an end that left the feeder's grip from filament that slips
            logging.info("filament_steps: T%d pushed out %.0f mm, the wheel saw %s",
                         self._head_of(channel), sent, ", ".join(wheel) or "nothing")
        finally:
            aux._restore_feed_current()
            aux._set_sync_mode(True)
        if sensor.runout_helper.filament_present:
            say = "the end is still at the feeder's sensor. Pull it out by hand"
            if is_back and is_free:
                self.loose[channel] = self._wheel_steps(channel)
                say = "unloaded. The end is loose in the feeder, pull it out"
        else:
            say = "the filament is out of the feeder"
        self.gcode.respond_info("T%d: %s (%.0f mm more)"
                                % (self._head_of(channel), say, sent))
    def _wheel_steps(self, channel):
        return self.aux._get_channel_pulse_count(
            channel, self.reactor.monotonic()) or 0
    def _look_loose(self):
        # Out, or pushed in again so far that the drive has it
        for channel, before in list(self.loose.items()):
            steps = self._wheel_steps(channel)
            sensor = self.aux.channels[channel].switch_obj
            if steps < before:
                self.loose[channel] = steps         # the count began again
            if not sensor.runout_helper.filament_present:
                # Twice, because it can flicker while a person pulls
                if channel in self.loose_gone:
                    self._not_loose(channel)
                else:
                    self.loose_gone.add(channel)
                continue
            self.loose_gone.discard(channel)
            if steps - before >= BY_HAND:
                if self._is_idle() and hasattr(self, 'base_enqueue'):
                    self._take_in(channel)
                    self.base_enqueue(channel)
                else:
                    self._not_loose(channel)
    def _not_loose(self, channel):
        self.loose_gone.discard(channel)
        if self.loose.pop(channel, None) is not None:
            self.is_noted = False
    def _is_idle(self):
        run = self.aux.runtime
        return not (self.job is not None or self.changes or self._in_print()
                    or run.loading or run.unloading)

    # Winding back without heat, for filament that never reached the head
    def _why_not_back(self, head):
        if self.aux is None or not hasattr(self, 'base_enqueue'):
            return "The feeder isn't there"
        channel = self.aux.nozzle_to_channel.get(head)
        if channel is None:
            return "FILAMENT_BACK needs HEAD=1 to 6"
        name = "T%d's filament" % (head,)
        if not self._is_idle():
            return "Not during a print, a load or an unload"
        if channel not in self.place or not self._has_filament(channel):
            return "Nobody knows how far %s is in. Use Unload" % (name,)
        if self.at_nozzle.get(head) is True or self._at_sensor(head):
            return "%s may be in the head. Use Unload" % (name,)
        return None
    def _has_filament(self, channel):
        sensor = self.aux.channels[channel].switch_obj
        return sensor is not None and sensor.runout_helper.filament_present
    def cmd_FILAMENT_BACK(self, gcmd):
        head = gcmd.get_int('HEAD')
        why = self._why_not_back(head)
        if why is not None:
            raise gcmd.error(why)
        aux, run = self.aux, self.aux.runtime
        channel = aux.nozzle_to_channel[head]
        self.changes += 1               # no other filament is taken in meanwhile
        try:
            if self.far is not None:
                self.far['stop'] = True
            self._wait_for_grip()
            if run.prefeeding or run.loading or run.unloading:
                raise gcmd.error("The feeder is busy. Try again")
            if not self._selector_is_home():
                raise gcmd.error("Home the printer first")
            if channel not in self.place:
                raise gcmd.error(self.stuck.get(channel) or "The filament is gone")
            say, is_fault = self._wind_back(head, channel)
        finally:
            self.changes -= 1
        if is_fault:
            raise gcmd.error(say)
        gcmd.respond_info("T%d: %s" % (head, say))
    def _selector_is_home(self):
        return (self.aux.runtime.selector_homed
                and self.aux.selector_stepper.get_status(
                    self.reactor.monotonic())['home_state'])
    def _wind_back(self, head, channel):
        # Returns what to say, and whether that is a fault
        aux, run = self.aux, self.aux.runtime
        way, sent, seen, is_free = self.place[channel], 0., 0., False
        self.back = {'channel': channel, 'stop': False}
        run.unloading = True            # Sovol's watch keeps out of it
        self._starts_moving(channel)
        aux._set_sync_mode(False)
        aux._boost_feed_current()
        try:
            self._turn_selector(channel)
            while self._selector_moves() and not self.printer.is_shutdown():
                self.reactor.pause(self.reactor.monotonic() + .05)
            self._reset_wheel(channel)
            while (sent < way + OUT_MOST and not is_free and not self.back['stop']
                   and self._has_filament(channel)
                   and not self.printer.is_shutdown()):
                # Short pieces near the feeder, to see where the drive loses the end
                piece = FAR_PIECE if way - sent > 2. * FAR_PIECE else OUT_PIECE
                self._push(-piece)
                self._let_motor_finish()
                sent, before, seen = sent + piece, seen, self._pulled_in(channel)
                self.place[channel] = max(0., way - seen)
                is_free = seen - before < (.5 if piece == FAR_PIECE
                                           else OUT_MOVED) * piece
        finally:
            is_stopped = self.back['stop']
            self.back = None
            run.unloading = False
            self.under_way.discard(channel)
            self.unloaded_at[channel] = self.reactor.monotonic()
            is_back = seen >= WAY_BACK * way - OUT_PIECE
            is_free = is_free and is_back
            if is_free or not is_stopped or not self._has_filament(channel):
                self.place.pop(channel, None)
            if is_free and self._has_filament(channel):
                self.loose[channel] = self._wheel_steps(channel)
            elif not is_stopped and self._has_filament(channel):
                self.stuck[channel] = "it can't be wound back"
            aux._restore_feed_current()
            aux._set_sync_mode(True)
            aux._refresh_sensor_and_led()
            self._back_to_carriage()
            self._write_saved()
        logging.info("filament_steps: T%d wound back %.0f mm, the wheel saw %.0f of"
                     " %.0f", head, sent, seen, way)
        if not self._has_filament(channel):
            return "the filament is out of the feeder", False
        if is_free:
            return "the end is loose in the feeder, pull it out", False
        if is_stopped:
            return "stopped, %.0f mm were wound back" % (seen,), False
        return ("Only %.0f of %.0f mm was wound back. Check the spool and the feeder"
                % (seen, way)), True
    def _issue_move(self, distance, callback):
        # Sovol's own only starts to count the seconds of this move when FORCE_MOVE
        # comes back, which is when the move is nearly over
        aux, job, way = self.aux, self.job, self.values['rewind']
        if job is None or distance <= 0.:
            return self.base_issue_move(distance, callback)
        aux._exec_gcode(
            "FORCE_MOVE STEPPER=feed_stepper DISTANCE=-%s VELOCITY=%s%s"
            % (distance, aux.unload_async_velocity,
               " ACCEL=%s" % (QUICK_ACCEL,) if way == 'quick' else ""))
        aux.unload_async_retract_dist += distance
        wait = distance / aux.unload_async_velocity + .4
        if way != 'usual' or self._cut_job():
            wait = self._motor_left() + .2
        aux._cancel_timer('action_timer')
        aux.action_timer = self.reactor.register_timer(
            callback, self.reactor.monotonic() + wait)
        job['waiting'] = True
    def _motor_left(self):
        now = self.mcu.estimated_print_time(self.reactor.monotonic())
        return max(0., self.toolhead.print_time - now)

    # Stop
    def _stop(self):
        job = self.job
        if job is None:
            for moving in (self.far, self.back):
                if moving is not None:
                    moving['stop'] = True
            return self.far is not None or self.back is not None
        job['stopping'] = True
        if self.back is not None:
            self.back['stop'] = True
        if self.values['stop'] == 'quick' and not self._in_print():
            # No more heat from now on. Sovol's own commands follow later
            self._cool_batch()
            if job['waiting'] and self.aux.action_timer is not None:
                # The filament is back already, only Sovol's second wait is left
                self.reactor.update_timer(
                    self.aux.action_timer, self.reactor.monotonic()
                    + self._motor_left() + .2)
        return True
    def _handle_stop(self, web_request):
        web_request.send({'stopping': self._stop(),
                          'quick': self.values['stop'] == 'quick'})
    def cmd_FILAMENT_STOP(self, gcmd):
        gcmd.respond_info("Stopping" if self._stop()
                          else "Nothing is being loaded or unloaded")

    def cmd_FILAMENT_BATCH(self, gcmd):
        try:
            heads = [int(h) for h in gcmd.get('HEADS').split(',')]
            temps = [float(t) for t in gcmd.get('TEMPS').split(',')]
        except ValueError:
            raise gcmd.error("FILAMENT_BATCH needs numbers with commas")
        if (len(heads) != len(temps) or len(set(heads)) != len(heads)
            or not all([0 <= h <= 6 for h in heads])
            or not all([150. <= t <= 300. for t in temps])):
            raise gcmd.error("FILAMENT_BATCH needs a temperature for each head")
        self.batch = (list(zip(heads, temps)), self.reactor.monotonic(),
                      gcmd.get_int('OWN', 0) != 0)

    # The choices
    def cmd_FILAMENT_OPTION(self, gcmd):
        name = gcmd.get('NAME', None)
        if name is not None:
            name = name.strip().lower()
            table = {o[0]: [c[0] for c in o[3]] for o in OPTIONS}
            if name not in table:
                raise gcmd.error("FILAMENT_OPTION needs NAME=" + ", ".join(table))
            value = gcmd.get('VALUE').strip().lower()
            if value not in table[name]:
                raise gcmd.error("%s needs VALUE=%s"
                                 % (name, ", ".join(table[name])))
            if self.job is not None:
                raise gcmd.error("Wait until the load or unload has ended")
            self.values[name] = value
            self.is_saved = self._write_saved()
        msg = '\n'.join(["%s: %s" % (o[1], dict(o[3])[self.values[o[0]]])
                         for o in OPTIONS])
        if not self.is_saved:
            msg += "\nThis couldn't be saved, so a restart undoes it"
        gcmd.respond_info(msg)
    def _read_saved(self):
        try:
            with open(self.save_file, 'r') as f:
                saved = json.load(f)
            for name, title, about, choices in OPTIONS:
                if saved['values'].get(name) in [c[0] for c in choices]:
                    self.values[name] = saved['values'][name]
            self.load_mm, self.tube_mm = [
                {str(k): float(v) for k, v in saved.get(name, {}).items()}
                for name in ('load_mm', 'tube_mm')]
            # Filament changed while the printer was off ends nearer to the feeder
            # than this says, so too little is fed, not too much
            self.place = {int(k): float(v)
                          for k, v in saved.get('place', {}).items()}
            self.returned = set([int(c) for c in saved.get('returned', [])])
            self.cleared = set([int(c) for c in saved.get('cleared', [])])
            # The wheel counts from 0 again
            self.loose = {int(c): 0 for c in saved.get('loose', [])}
            self.at_nozzle = {int(h): bool(v)
                              for h, v in saved.get('at_nozzle', {}).items()}
            self.old_end = bool(saved.get('old_end', False))
            self.old_off = bool(saved.get('old_off', False))
            self.t0_events = [[int(t), str(what)]
                              for t, what in saved.get('t0_events', [])][-EVENTS:]
            if self.old_end and 'old_off' not in saved:
                # Up to version 11 nobody noted that it was pushed in again
                self.old_end = self.is_noted = False
        except FileNotFoundError:
            pass
        except Exception:
            logging.exception("filament_steps: can't read the saved choices")
    def _write_saved(self):
        try:
            with open(self.save_file + '.new', 'w') as f:
                json.dump({'values': self.values, 'load_mm': self.load_mm,
                           'tube_mm': self.tube_mm,
                           'place': {c: mm for c, mm in self.place.items()
                                     if c not in self.under_way},
                           'returned': sorted(self.returned - self.under_way),
                           'loose': sorted(self.loose),
                           'cleared': sorted(self.cleared),
                           'old_end': self.old_end, 'old_off': self.old_off,
                           't0_events': self.t0_events,
                           'at_nozzle': self.at_nozzle}, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(self.save_file + '.new', self.save_file)
        except Exception:
            logging.exception("filament_steps: can't save the choices")
            return False
        return True

    # For the screen
    def _progress(self, stage, eventtime):
        # (percent, mm done, mm in all, seconds left), None where not known
        job, aux = self.job, self.aux
        if stage in ('pull', 'rewind') and job['rewind'] is not None:
            start, channel, total = job['rewind']
            done = min(total, max(0., start - self._feeder_place()))
            speed = aux.unload_async_velocity
            return (min(99, int(100. * done / total)), done, total,
                    (total - done) / speed)
        if stage == 'feed':
            # Sovol keeps the length after the load, until the next one begins
            done = (aux.current_load_dist if aux.runtime.loading or job['loaded']
                    else 0.)
            done, total = done + job['fed'], job['feed_total']
            percent = None if not total else min(95, int(100. * done / total))
            return percent, done, total, None
        if stage == 'purge' and job['purge'] is not None and job['purge'][0]:
            begin, length, speed = job['purge']
            done = max(0., speed * (
                self.mcu.estimated_print_time(eventtime) - begin[0]))
            if job['more'] and done >= length:
                # Nobody knows how much more, so no time that could go up again
                return 99, min(done, T0_FEED), None, None
            done = min(length, done)
            return (min(99, int(100. * done / length)), done, length,
                    (length - done) / speed)
        return None, None, None, None
    def _pushes_more(self, percent):
        # percent is 99 from the end of the usual length on
        return bool(self.job['more'] and percent == 99)
    def _text(self, stage, percent, temp):
        job = self.job
        name = "the head" if job['head'] is None else "T%d" % (job['head'],)
        if stage is None:
            return "Starting"
        if job['stopping'] and stage != 'finish':
            if stage in ('home', 'change', 'return'):
                return "Stopping after %s" % (
                    "homing" if stage == 'home' else "this head change",)
            if job['pulled']:
                return "Winding the filament back, then stopping"
            return "Stopping"
        if stage == 'change':
            if job['away']:
                return "Putting T%d away" % (job['away'],)
            return "Fetching " + name
        if stage == 'heat' and not job['target']:
            return "Getting %s ready" % (name,)
        if stage == 'heat':
            return "Heating %s, %d of %d °C%s" % (
                name, temp, job['target'], ", feeding" if job['feeding'] else "")
        if stage == 'cool':
            return "Cooling the tip, %d of %d °C" % (temp, job['target'])
        if stage == 'purge' and self._pushes_more(percent):
            return PUSH_MORE
        part = "" if percent is None else ", %d%%" % (percent,)
        if stage == 'rewind' and job['out']:
            return "Out of the head, winding back" + part
        if stage == 'finish' and job['kind'] == 'unload' and not job['head']:
            return "Out of the nozzle, take the filament out by hand"
        if stage == 'pull':
            return TITLES[stage]
        if stage == 'purge' and self.flow is not None and not self.flow['over']:
            part += ", feeding T%d" % (self.flow['head'],)
        return TITLES[stage] + part
    def _in_tube(self, head):
        # Filament that was put in and isn't loaded yet
        aux, channel = self.aux, None
        if aux is not None and hasattr(self, 'base_enqueue'):
            channel = aux.nozzle_to_channel.get(head)
        if channel is None or not self._has_filament(channel) or (
            self.job is not None and self.job['head'] == head):
            return None
        run, place, why = aux.runtime, self.place.get(channel), None
        flow, total = self.flow, self._tube(head, channel)[0]
        if self.back is not None and self.back['channel'] == channel:
            state = 'back'
        elif (self.far is not None and self.far['channel'] == channel
              or flow is not None and not flow['over']
              and flow['channel'] == channel):
            state = 'moving'
        elif run.prefeeding and run.active_prefeed_channel == channel:
            state, place = 'moving', min(aux.prefeed_length, self._first_steps(channel)
                                         * aux._get_motion_mm_per_pulse(channel))
        elif channel in run.prefeed_queue or (
            channel in self.empty_seen
            and not aux.channels[channel].switch_last_state):
            state, place = 'waiting', None
        elif channel in self.stuck:
            state, place, why = 'stuck', None, self.stuck[channel]
        elif place is None or channel in self.loose:
            return None
        elif place <= aux.prefeed_length:
            state, why = 'at_feeder', self.stay.get(channel)
        else:
            state = 'in_tube'
        return {'state': state, 'why': why, 'total': round(total),
                'distance': None if place is None else round(place)}
    def get_status(self, eventtime):
        options = [{'id': n, 'title': title, 'help': about,
                    'value': self.values[n], 'choices': choices,
                    'command': "FILAMENT_OPTION NAME=%s VALUE={value}" % (n,)}
                   for n, title, about, choices in OPTIONS]
        res = {'version': VERSION, 'active': False, 'kind': None, 'head': None, 'stage': None,
               'text': "", 'percent': None, 'distance': None, 'total': None,
               'seconds_left': None, 'temperature': None, 'target': None,
               'out_of_head': None, 'stopping': False,
               'problem': None, 'steps': [], 'waiting': [], 'last': self.last,
               'options': options, 'saved': self.is_saved, 'feeding': False,
               'feeding_next': None, 'pushing_more': False,
               'at_nozzle': [self.at_nozzle.get(h) for h in range(7)],
               'loose': [self.old_end if not h else self.aux is not None
                         and self.aux.nozzle_to_channel.get(h) in self.loose
                         for h in range(7)],
               'guess': [None if h else self._guess() for h in range(7)],
               'tube': [self._in_tube(h) for h in range(7)],
               'own_temps': True,
               'commands': ['FILAMENT_BACK', 'FILAMENT_AT_NOZZLE'],
               'can_go_back': [self._why_not_back(h) is None for h in range(7)],
               'new_filament': None if self.far is None else {
                   'head': self.far['head'], 'distance': round(self.far['sent']),
                   'total': round(self.far['total'])}}
        job = self.job
        if job is None:
            return res
        stage, flow = self._stage_now(job), self.flow
        temp = 0.
        if job['head'] is not None:
            heater = self._heater(job['head'])
            if heater is not None:
                temp = heater.get_temp(eventtime)[0]
        try:
            percent, done, total, left = self._progress(stage, eventtime)
        except Exception:
            percent = done = total = left = None
        if stage == 'heat' and job['feed_total']:
            done, total = job['fed'], job['feed_total']
        # Each step once, in order, with its time once it is over
        times, order = {}, []
        for n, t in self._seconds():
            times[n] = times.get(n, 0.) + t
            if n not in order:
                order.append(n)
        plan = [n for n in PLAN[job['kind'], job['head'] != 0]
                if n != 'change' or n in times or 'heat' not in times]
        order = [n for n in ('home',) if n in order] + plan + [
            n for n in order if n not in plan and n != 'home']
        at = order.index(stage) if stage in order else -1
        steps = [{'id': n, 'title': TITLES[n],
                  'seconds': round(times.get(n, 0.)) if i < at else None}
                 for i, n in enumerate(order)]
        res.update(active=True, kind=job['kind'], head=job['head'], stage=stage,
                   text=self._text(stage, percent, temp), percent=percent,
                   distance=None if done is None else round(done),
                   total=None if total is None else round(total),
                   seconds_left=None if left is None else round(left),
                   temperature=round(temp), target=round(job['target']),
                   pushing_more=stage == 'purge' and self._pushes_more(percent),
                   feeding=job['feeding'], feeding_next=None if flow is None
                   or flow['own'] or flow['over'] else flow['head'],
                   out_of_head=None if not job['had'] else bool(job['out']),
                   stopping=job['stopping'], problem=job['problem'], steps=steps,
                   waiting=[h for h, t in job['batch'] if h != job['head']
                            and h not in job['done']])
        return res

# The few words that the screen shows for a step
class LoadSteps:
    BARS = {None: 0, 'home': 0, 'change': 0, 'heat': 1, 'shape': 1, 'cool': 1,
            'feed': 2, 'purge': 2, 'pull': 2, 'rewind': 2, 'finish': 3, 'dock': 3,
            'return': 3}
    WORDS = {None: "Starting", 'return': "Changing back",
             'dock': "Putting the head away",
             'pull': "Pulling out of the head",
             'feed': "Feeding to the head"}
    def __init__(self, steps):
        self.steps = steps
    def get_status(self, eventtime):
        now = self.steps.get_status(eventtime)
        stage, text = now['stage'], ""
        if now['active']:
            text = self.WORDS.get(stage) or TITLES[stage]
            if stage == 'heat' and not now['target']:
                text = "Getting ready"
            if stage in ('heat', 'cool') and now['target']:
                text = "%s %d of %d \u00b0C" % (
                    "Heating" if stage == 'heat' else "Cooling tip",
                    now['temperature'], now['target'])
                text += ", feeding" if now['feeding'] else ""
            elif now['pushing_more']:
                text = PUSH_MORE
            elif stage == 'rewind' and now['out_of_head']:
                text = "Out of the head, winding back"
            elif (stage == 'finish' and now['kind'] == 'unload'
                  and now['head'] == 0):
                text = "Take the filament out by hand"
        return {'active': now['active'], 'stage': self.BARS[stage], 'text': text,
                'percent': now['percent']}

def load_config(config):
    return FilamentSteps(config)
