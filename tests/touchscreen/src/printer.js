const SUITE = [
  { id: 'fans', title: 'Nozzle fans', help: 'Finds how slow each fan can turn', seconds: 120, moves: false },
  { id: 'camera', title: 'Bed camera', help: 'Looks if the bed is empty', seconds: 60, moves: false },
  { id: 'selector', title: 'Filament selector', help: 'Goes to each feeder and back', seconds: 120, moves: false },
  { id: 'heads', title: 'Head changes', help: '42 changes between all heads', seconds: 300, moves: true },
  { id: 'shake', title: 'Vibration', help: 'Shakes two heads, very loud', seconds: 540, moves: true },
  { id: 'noise', title: 'Motor noise', help: 'Measures the X and Y motors', seconds: 270, moves: true }]
// The pretend printer: it gives the pages the same kind of answers as a real one. Nothing here talks to a real printer.
// sim.js replaces a part of it: the filament, the prints and the heat, with times like those of a real printer.
let COPY = null        // made by FILE_HEADS
const COLS = ['#6a6a6a', '#ffffff', '#eeff00', '#d8b2d2', '#0084ff', '#ff0000', '#bc948a']
const nowS = () => Date.now() / 1000
const GC = '/home/sovol/printer_data/gcodes/'
const JOBS = [
  { name: '7-colour boat', path: '7-colour boat.gcode', pic: 'boat', h: 2.95, g: [6, 9.4, 5.1, 7.7, 6.2, 5.9, 1.2], ago: 3600, layers: 240, high: .2 },
  { name: 'Desk tidy', path: 'Desk tidy.gcode', pic: 'tidy', h: 4.1, g: [0, 88, 0, 0, 21, 0, 0], ago: 90000, layers: 410, high: .2 },
  { name: 'Phone stand', path: 'Phone stand.gcode', pic: 'stand', h: 1.6, g: [0, 0, 0, 0, 0, 38, 0], ago: 170000, layers: 320, high: .2 },
  { name: 'Gear set, 24 teeth', path: 'Gear set, 24 teeth.gcode', pic: 'gear', h: 3.3, g: [31, 0, 0, 0, 24, 0, 0], ago: 260000, layers: 90, high: .2 },
  { name: 'Name plate', path: 'Name plate.gcode', pic: 'plate', h: .8, g: [0, 14, 0, 0, 0, 5, 0], ago: 400000, layers: 24, high: .2 },
]
// The files that flow_test writes have no picture
const TESTS = { flow: { name: 'm1d-flow-test', path: 'm1d-flow-test.gcode', pic: '', h: .15, g: [3, 0, 0, 0, 0, 0, 0], ago: 7000, layers: 6, high: .2 }, k: { name: 'm1d-k-test', path: 'm1d-k-test.gcode', pic: '', h: .08, g: [2, 0, 0, 0, 0, 0, 0], ago: 9000, layers: 2, high: .2 } }
JOBS.push(TESTS.flow, TESTS.k)
// More files: older prints, and calibrations from the slicer
const MORE = [['flowrate_0_PLA_0.2_31m12s', 'flowrate', .52, 15, 60000], ['flowrate_0_PETG_0.2_29m40s', 'flowrate', .49, 14, 69000], ['First_layer_PLA_0.24_12m', '', .2, 2, 71000],
  ['PA Test_PLA_0.2_6m10s', 'patest', .1, 2, 130000], ['PA Test_PETG_0.2_9m3s', 'patest', .15, 3, 131000], ['Seven_toolhead_test_PLA_0.2_14m', '', .23, 3, 300000],
  ['Boat_colour_PLA_0.2_3h3m', 'boat', 3.05, 35, 210000], ['Boat_colour_PLA_0.16_4h12m', 'boat', 4.2, 35, 216000], ['Mirror_bracket_PLA_0.2_38m', '', .63, 10, 420000]].map(([n, pic, h, w, ago]) => ({ name: n, path: n + '.gcode', pic, h, g: [w, 0, 0, 0, 0, 0, 0], ago, layers: 40, high: .2 }))
const thumbOf = p => p ? 'pictures/' + p + '.svg' : ''
// The lists of options, as the add-ons give them
const NO_SHAPE = () => ({ active: false, temps: [], at: 0, temp: 0, stage: '', seconds_left: 0, share: 0, stopping: false, results: [], ended: null, problem: '', time: 0 })
const OPT_START = () => ([{"id": "bed_scan", "title": "Bed scan", "help": "Quick scans fully if the heights look off", "value": "quick", "choices": [["full", "Every print"], ["quick", "Quick check first"], ["area", "Print area"]], "command": "PRINT_START_SET BED_SCAN={value}"}, {"id": "settle", "title": "Bed settling time", "help": "Extra wait at temperature before levelling", "value": "1", "choices": [["0", "Off"], ["1", "1 minute"], ["2", "2 minutes"], ["5", "5 minutes"], ["10", "10 minutes"]], "command": "PRINT_START_SET SETTLE={value}"}, {"id": "purge_time", "title": "When heads purge", "help": "At the start finds a blocked head early", "value": "start", "choices": [["first_use", "At each head's first use"], ["start", "All before the first layer"]], "command": "PRINT_START_SET PURGE_TIME={value}"}, {"id": "purge_length", "title": "Purge amount", "help": "Filament each head pushes out first", "value": "30", "choices": [["30", "30 mm"], ["20", "20 mm"], ["15", "15 mm"]], "command": "PRINT_START_SET PURGE_LENGTH={value}"}, {"id": "t0_heat", "title": "Heat T0", "help": "Warming T0 in the last part of a full scan", "value": "during", "choices": [["after", "After the scan"], ["during", "During the scan"]], "command": "PRINT_START_SET T0_HEAT={value}"}])
const OPT_DAY = () => ([{"id": "unload_fan", "title": "Cool the nozzle when unloading", "help": "Uses the part fan", "value": "on", "choices": [["off", "No, as Sovol does"], ["on", "Yes, quicker"]], "command": "EVERYDAY_OPTION NAME=unload_fan VALUE={value}"}, {"id": "load_purge", "title": "Purge after loading", "help": "The quick one is for PLA only", "value": "quick", "choices": [["usual", "Usual speed"], ["quick", "Quick for PLA"]], "command": "EVERYDAY_OPTION NAME=load_purge VALUE={value}"}, {"id": "corners", "title": "Speed through corners", "help": "Faster ones come out softer", "value": "usual", "choices": [["usual", "As Sovol"], ["6.5", "A little faster"], ["8", "Faster"]], "command": "EVERYDAY_OPTION NAME=corners VALUE={value}"}, {"id": "light", "title": "Main light", "help": "Goes off when the printer isn't used", "value": "30", "choices": [["on", "Always on"], ["10", "Off after 10 minutes"], ["30", "Off after 30 minutes"], ["60", "Off after 1 hour"]], "command": "EVERYDAY_OPTION NAME=light VALUE={value}"}, {"id": "tidy", "title": "Remove old copies and logs", "help": "Keeps the newest ones", "value": "weekly", "choices": [["off", "Only when I ask"], ["weekly", "Every week"]], "command": "EVERYDAY_OPTION NAME=tidy VALUE={value}"}, {"id": "safe_save", "title": "Protect the stored values", "help": "Against a power cut while saving", "value": "on", "choices": [["off", "No, as Sovol does"], ["on", "Yes"]], "command": "EVERYDAY_OPTION NAME=safe_save VALUE={value}"}])
const OPT_LOAD = () => ([{"id": "end", "title": "Filament end after an unload", "help": "", "value": "out", "choices": [["usual", "In the feeder"], ["out", "Out of the feeder"]], "command": "FILAMENT_OPTION NAME=end VALUE={value}"}, {"id": "rewind", "title": "Winding filament back", "help": "Sovol waits half a minute longer than needed", "value": "no_wait", "choices": [["usual", "As Sovol does"], ["no_wait", "Without the extra wait"], ["quick", "Also faster, like loading"]], "command": "FILAMENT_OPTION NAME=rewind VALUE={value}"}, {"id": "put_back", "title": "After loading or unloading", "help": "Changing back takes about 10 seconds", "value": "usual", "choices": [["usual", "Pick up the old head again"], ["no", "Leave the last head on"], ["dock", "None"]], "command": "FILAMENT_OPTION NAME=put_back VALUE={value}"}, {"id": "batch_heat", "title": "Several heads in a row", "help": "Heating the heads that come next", "value": "next", "choices": [["usual", "As now"], ["next", "Next head early"], ["all", "All warm, next one hot"]], "command": "FILAMENT_OPTION NAME=batch_heat VALUE={value}"}, {"id": "heat_feed", "title": "Feed while heating", "help": "", "value": "early", "choices": [["always", "From the start"], ["early", "During"], ["usual", "After"]], "command": "FILAMENT_OPTION NAME=heat_feed VALUE={value}"}, {"id": "insert", "title": "New filament", "help": "", "value": "far", "choices": [["far", "Far"], ["usual", "100 mm"]], "command": "FILAMENT_OPTION NAME=insert VALUE={value}"}, {"id": "stop", "title": "The Stop button", "help": "Homing and head changes always finish first", "value": "quick", "choices": [["quick", "Stops as soon as it can"], ["usual", "Waits for the current step"]], "command": "FILAMENT_OPTION NAME=stop VALUE={value}"}])
const perHead = (a, b) => Object.fromEntries([0, 1, 2, 3, 4, 5, 6].map(n => ['T' + n, typeof b === 'object' ? b[n] || 0 : a + n % 2]))
// The toolhead changes of the last prints, newest first (pretend figures)
const SWAPS = () => [[1423, 4.2, 4.0, 5.1, 2, 5, 0, 10620, 8.1], [816, 4.2, 4.0, 5.6, 0, 3, 0, 8040, 6.4], [60, 4.3, 4.1, 4.9, 1, 6, 0, 2150, 3.2], [312, 4.3, 4.0, 9.4, 6, 4, 1, 14700, 31], [42, 5.6, 5.3, 6.4, 3, 1, 0, 3900, 9.5], [540, 5.7, 5.3, 6.9, 5, 2, 0, 12900, 22], [128, 5.6, 5.4, 6.2, 0, 1, 0, 7320, 17], [96, 4.4, 4.1, 5.3, 4, 0, 0, 5200, 12]].map(([changes, average, , slowest, slowest_from, slowest_to, retries, seconds, m], i) => ({ file: 'print ' + i, finished: nowS() - 9000 - i * 40000, state: i === 4 ? 'cancelled' : 'complete', level: average > 5 ? 'middle' : 'fast', changes, average, fastest: .7, slowest, slowest_from, slowest_to, retries, print_seconds: seconds, filament_mm: m * 1000, timed: changes, per_head: Object.fromEntries([0, 1, 2, 3, 4, 5, 6].map(n => ['T' + n, Math.round(changes / 7)])), seconds_by_head: Object.fromEntries([-3.4, .5, .6, .5, .8, .5, .5].map((d, n) => ['T' + n, +(average + d).toFixed(2)])) }))
const TORTURE = () => ({ state: 'passed', done: 250, count: 250, finished: nowS() - 7200, average: 4.17, slowest: 6.2, slowest_from: 0, slowest_to: 4, retries: 0, late_commands: 0, position_error: .02, per_head: perHead(35), recent: Array.from({ length: 40 }, (_, i) => 4.1 + .2 * Math.sin(i)), retries_by_head: perHead(0, {}) })
const day = 86400
// Pretend values, as head_change_stats gives them: only changes that put one of T1 to T6 back and fetch another one
let STATS1 = false
const REAL = (c, a, d) => { const per = {}, s = {}; [0, .17, .16, .18, .18, .18, .13].forEach((k, n) => { if (n) { per['T' + n] = Math.round(c * k); s['T' + n] = +(a + [0, 0, -.1, -.1, 0, .4, .2][n]).toFixed(2) } }); const changes = Object.values(per).reduce((x, y) => x + y, 0); return Object.assign({ changes, per_head: per, seconds_by_head: s, timed: changes, average: a, fastest: +(a - .7).toFixed(1), fastest_from: 3, fastest_to: 2, slowest: +(a + 1.3).toFixed(1), slowest_from: 6, slowest_to: 5, retries: 0 }, d) }
const FIL = mm => Object.fromEntries([.3, .2, .1, .15, .05, .12, .08].map((k, n) => ['T' + n, Math.round(mm * k)]))
const STATS8 = () => SWAPS().map(p => Object.assign({}, p, { filament_by_head: FIL(p.filament_mm), real: REAL(p.changes * .75, +(p.average + .4).toFixed(1), { slowest: p.slowest, slowest_from: 6, slowest_to: 4 }) }))
const care = () => ({
  rods: { title: 'Clean and grease the rails', state: 'due', percent_used: 104, hours_left: -8, every_hours: 200, every_days: 90, how: 'Wipe the X and Y rails with a lint-free cloth. Put a thin line of grease on each rail. Move the carriage from end to end by hand.', last_done: nowS() - 71 * day, source: "The rail maker's advice" },
  dock: { title: 'Clean the head docks', state: 'soon', percent_used: 88, hours_left: 12, every_hours: 100, how: 'Remove filament pieces from each dock. Wipe the contacts with a dry cloth.', last_done: nowS() - 24 * day, source: 'Your own interval', changed_by_owner: true },
  z: { title: 'Grease the Z screws', state: 'ok', percent_used: 42, hours_left: 174, every_hours: 300, every_days: 180, how: 'Wipe the old grease from the screws. Put a little new grease on each screw. Move the bed up and down one time.', last_done: nowS() - 60 * day, source: "Sovol's manual" },
  belts: { title: 'Look at the belts', state: 'ok', percent_used: 31, hours_left: 345, every_hours: 500, how: 'Look for damage and loose teeth. Both X belts must have the same tension.', recorded: false, source: 'Usual for belts of this type' },
  noz: { title: 'Clean the outside of the nozzles', state: 'ok', percent_used: 12, hours_left: 44, every_hours: 50, how: 'Heat the nozzle to 200 °C. Brush the outside with a brass brush.', last_done: nowS() - 4 * day, source: 'Usual for this type' },
})
// A pretend bed: a little lower at the edges, higher in the middle, in mm
const realMap = k => Array.from({ length: 20 }, (_, j) => Array.from({ length: 20 }, (_, i) => { const x = i / 9.5 - 1, y = j / 9.5 - 1; return +(k * (.07 - .13 * x * x - .1 * y * y + .03 * x * y + .02 * x + .008 * Math.sin(i * 1.3 + j * .9))).toFixed(4) }))
const shape = k => Array.from({ length: 20 }, (_, j) => Array.from({ length: 20 }, (_, i) => +(k * (Math.sin(i / 6) * Math.cos(j / 7) + (i - j) / 60)).toFixed(4)))

// Outlines from above, as the slicer writes them (mm)
const OUTLINES = () => { const boat = [[-34, -13], [8, -15], [24, -10], [36, 0], [24, 10], [8, 15], [-34, 13]], gear = Array.from({ length: 24 }, (_, i) => [28 * Math.cos(i * Math.PI / 12), 28 * Math.sin(i * Math.PI / 12)]), plate = [[-52, -14], [-48, -18], [48, -18], [52, -14], [52, 14], [48, 18], [-48, 18], [-52, 14]]
  return [['Boat_ID_0_COPY_0', 86, 232, boat], ['Boat_ID_1_COPY_0', 86, 182, boat], ['Name_plate_ID_2_COPY_0', 236, 214, plate], ['Gear_ID_3_COPY_0', 180, 98, gear]].map(([name, x, y, l]) => ({ name, center: [x, y], polygon: l.map(p => [x + p[0], y + p[1]]) })) }
const M = {}, MAPS = {}, DB = { last_level: { time: nowS() - 9800, bed: 55, print: true, ok: true, tolerance: .05, rounds: [{ range: .19, corners: [-.08, .02, .11, -.05] }, { range: .03, corners: [-.01, .01, .02, -.01] }] },}, STORE = []
function say(m, type = 'response') { STORE.push({ time: nowS(), type, message: m }); if (STORE.length > 400) STORE.shift() }
function reset() {
  FANS_AT = null; PUSH = 0
  for (const o of [M, DB]) for (const k in o) delete o[k]
  Object.assign(DB, { colours: LIGHTS.saved(), region: 'uk', quiet: false, messages_seen: nowS() - 700, calibrated: { step0: nowS() - 9 * day, step2: nowS() - 9 * day, step3: nowS() - 2 * day, step6: nowS() - .3 * day }, home_times: { cold: 18, warm: 16 }, last_level: { time: nowS() - 9800, bed: 55, print: true, ok: true, tolerance: .05, rounds: [{ range: .19, corners: [-.08, .02, .11, -.05] }, { range: .03, corners: [-.01, .01, .02, -.01] }] }, calibration_run: null, console: ['HELP', 'M105', 'G28', 'HEAD_CHANGE_SPEED'], last_scan: null })
  Object.assign(M, {
    webhooks: { state: 'ready', state_message: 'Printer is ready' }, print_stats: { state: 'standby', filename: '', total_duration: 0, print_duration: 0, filament_used: 0, info: {} }, display_status: { message: '', progress: 0 }, virtual_sdcard: { progress: 0 },
    quad_gantry_level: { applied: false }, 'manual_stepper extruder_z_stepper': { home_state: false }, 'manual_stepper tool_changer_stepper': { home_state: false }, toolhead: { extruder: 'extruder', homed_axes: '', axis_maximum: [360, 305, 355, 0] }, idle_timeout: { state: 'Ready' }, gcode_move: { speed_factor: 1, gcode_position: [0, 0, 10, 0] }, motion_report: { live_position: [0, 0, 10, 0] },
    extruder: { temperature: 22, target: 0 }, heater_bed: { temperature: 21, target: 0 }, nozzle_changer: { current_nozzle_id: 1, has_nozzle_attached: true }, save_variables: { variables: { backup_spool_groups: [[2, 5]], head_makers_own: '' } },
    print_adjust: { height: 0, flow: 100, height_limit: .3 }, phase_correction: { job: null }, steady_zero: { message: '', guide: null }, test_run: { stops_any: true, running: false, stopping: false, tests: SUITE, last: { camera: { time: nowS() - 3000, state: 'passed', text: 'The bed is empty' } }, run: [], seconds_left: 0, finished: 0, why: '' }, nozzle_fans: { options: [{ id: 'nozzle_fans', title: 'Nozzle fans', help: 'Slower and quieter when a head needs less cooling', value: 'need', choices: [['sovol', 'One speed, as Sovol'], ['need', 'As much as needed']], command: 'NOZZLE_FANS MODE={value}' }], lowest: {}, testing: '' }, quick_light: { available: true }, bed_check: { state: 'idle', learned: true, last_test: null, most_plates: 8, plate: 'Smooth black', plates: [{ number: 1, name: 'Smooth black', stored: nowS() - 5400 }, { number: 2, name: 'Textured gold', stored: nowS() - 90000 }] },
    auxiliary_feed: { switch_states: [true, true, true, true, true, false], nozzle_to_channel: { 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6 }, unloading: false }, 'gcode_macro _HEAD_LOADED': { t0_fed: 1, again_t0: 0, t1: 1, t2: 1, t3: 1, t4: 1, t5: 0, t6: 0 }, 'filament_switch_sensor nozzle_filament_0': { filament_detected: true }, 'gcode_button nozzle_pla': { state: 'PRESSED' },
    quick_home: { homing: null, motor_time: '30', motors_off_in: 1700, motor_time_saved: true, active: true }, head_care: { parked_fans: 1 }, head_change_stats: { prints: SWAPS() }, head_change_speed: { level: 'fast', levels: ['fast', 'middle', 'steady', 'stock'], tuned: null, stock_available: true, seconds: { stock: 15.8, steady: 10, middle: 5.6, fast: 4.2, tuned: null }, seconds_real: { stock: 15.8, steady: 10.5, middle: 6.3, fast: 4.6, tuned: null }, estimate: { base: 3.325, base_real: 3.725, travel: 12950, accel: 1270, dock: 760 }, fast: { travel_speed: 30000, swap_accel: 10000, dock_speed: 2400, seat_speed: 180 }, limits: { travel_speed: [6000, 30000], swap_accel: [3000, 11000], dock_speed: [600, 3000] } },
    head_torture_test: { state: 'idle', running: false, seconds_per_change: 4.2, max_count: 1000, last: TORTURE() }, skip_object: { fits: true, can_skip: true, labelled: true, skipped: 0, left: 4 }, spaghetti_watch: { mode: 'pause', available: true, state: 'waiting', saved: true },
    vibration_test: { state: 'idle', when: Qt.formatDate(new Date(Date.now() - 3 * 86400000), 'yyyy-MM-dd') + ' 14:20', can_use: ['1Y', '0Y'], in_use: ['0X', '1X'], can_go_back: true, results: [
      { id: '0X', who: 'T0', head: 0, axis: 'X', peak: 48, now_left: 5, best_left: .6, best_accel: 9000, verdict: 'better' }, { id: '0Y', who: 'T0', head: 0, axis: 'Y', peak: 41, now_left: 9, best_left: 3, best_accel: 5200, verdict: 'trade' },
      { id: '1X', who: 'T1 to T6', head: 1, axis: 'X', peak: 45, now_left: 4, best_left: .4, best_accel: 9400, verdict: 'better' }, { id: '1Y', who: 'T1 to T6', head: 1, axis: 'Y', peak: 39, now_left: 8, best_left: 2.6, best_accel: 5000, verdict: 'trade' }] },
    maintenance: { hours_printed: 212, history_read: true, jobs: care() }, print_start: { options: OPT_START(), steps: [], maps: [{ bed: 50, time: nowS() - 30000, checks: 0, plate: '' }, { bed: 55, time: nowS() - 60000, checks: 3, plate: '' }, { bed: 60, time: nowS() - 60000, checks: 0, plate: '' }], bed_shape: NO_SHAPE(), bed_shape_times: { heat_per_degree: 2.8, settle: 120, level: 50, scan: 48, home: 30, height: 65 }, last_map: null }, purge_place: { cool: 2, on: true, routine: 'original', routine_now: 'original', waiting: false, saved: true }, everyday_options: { options: OPT_DAY(), tidy: { state: 'done', freed_mb: 640 }, light_off: false },
    file_heads: { state: 'idle', check: false, file: '', map: '0123456', path: '', why: '' }, print_ahead: { state: 'idle', spools: [820, 640, 410, 930, 275, 60, null], needs: [] }, speed_limit_test: { running: false, last: { state: 'passed', best: 16000, advice: 12000, rounds: [8000, 10000, 12000, 14000, 16000].map(a => ({ accel: a, passed: true })) } },
    flow_test: { now: {}, results: {}, defaults: { temp: 220, bed: 55, flow: .96, k: .04, start_flow: [.96, .96, .96, .96, .96, .96, .96], start_k: [.04, .04, .04, .04, .04, .04, .08] } },
    head_dock_check: { enabled: true, state: '', missing: [], heads: ['carriage', 'docked', 'docked', 'docked', 'docked', 'docked', 'off'] },
    head_limit_test: { state: 'idle', running: false, last: null }, upgrade_backup: { state: 'idle', time: null, text: '' }, load_steps: { active: false }, filament_steps: { active: false, options: OPT_LOAD(), steps: [] }, 'gcode_macro _BACKUP_SPOOL': { enabled: 1 }, backup_match: { auto: true, can_switch: true, makers: true, groups: [] },
    'fan_generic fan0': { speed: 0 }, 'fan_generic fan1': { speed: 0 }, 'temperature_sensor Host_temp': { temperature: 52.3 }, 'heater_fan extruder_fan': { speed: 0, rpm: 0 }, mcu: { last_stats: { bytes_retransmit: 9, bytes_invalid: 0 } }, 'mcu main_mcu': { last_stats: { bytes_retransmit: 9, bytes_invalid: 0 } }, 'mcu extruder_mcu': { last_stats: { bytes_retransmit: 0, bytes_invalid: 0 } },
    bed_mesh: { profile_name: 'default', probed_matrix: realMap(1), profiles: { default: { points: realMap(1), mesh_params: { x_count: 20, y_count: 20, min_x: 15, min_y: 0, max_x: 328, max_y: 288 } } } },
    exclude_object: { objects: OUTLINES(), excluded_objects: [], current_object: 'Boat_ID_1_COPY_0' },
  })
  for (let n = 1; n < 7; n++) { M['heater_generic Nozzle_' + n] = { temperature: 20 + n % 3, target: 0 }; M['heater_fan Nozzle_fan_' + n] = { speed: 0, rpm: 0 } }
  hold(() => {
    put('NozzleChanger', Object.assign({ current_nozzle_id: 1 }, Object.fromEntries([0, 1, 2, 3, 4, 5, 6].map(n => ['active_nozzle_' + n, 1]))))
    put('DeviceStates', { print_status: 0, klippy_status: 2, webhooks_state: 'ready', main_led_state: 1, probe_is_calibrated: true, timelapse_enabled: false, webhooks_state_message: '' })
    put('PrintStates', { print_stats: {} }); put('JobGcodeData', {}); put('HeaterBed', { max_temp: 110 }); put('Cavity', { current_temp: 24, target_temp: 0, max_temp: 60 })
    put('SysConfig', { timezone_min: 0, cam1_connected: true, cam2_connected: true, languages: ['en_US', 'de_DE', 'es_ES', 'fr_FR', 'zh_CN'].map((l, i) => ({ lang: l, isChecked: !i })), logs_upload_progress: 0 })
    put('ScreenSleep', { current_auto_sleep: 0, auto_sleep_items: [{ name: 5 }, { name: 15 }, { name: 30 }, { name: 60 }] })
    put('StaticData', { filament_supplier: [{ name: 'Sovol' }, { name: 'Generic' }], filament_color: COLS.concat(['#1d1d1d', '#f28c1e', '#2fa84f', '#7a3fb5', '#c0c0c0', '#8a5a2b', '#00b5b5']).map(c => ({ filamentColor: c })), filament_supplier_data: { Sovol: [['PLA', 1], ['PETG', 1], ['ABS', 1], ['TPU', 1], ['N/A', 0]], Generic: [['PLA', 1], ['PETG', 1], ['ABS', 1], ['ASA', 1], ['TPU', 1]] } })
    put('WlanInfo', { is_enable: true, is_connected: true, wireless_ssid: 'Workshop', wireless_ip: '192.0.2.20', network_list: [['Next door', -84, 1], ['Workshop', -48, 1, 1], ['Cafe', -60, 0], ['Upstairs', -66, 1], ['Garage', -78, 1]].map(([ssid, signal_level, p, c]) => ({ ssid, bssid: ssid, signal_level, requires_psk: !!p, is_connected: !!c })), network_list_memory: [{ ssid: 'Workshop', bssid: 'any' }, { ssid: 'Upstairs', bssid: 'any' }] })
    put('SaveVariables', { chamber_hot_online: false, map_nozzles_enabled: true, map_nozzles: [0, 1, 2, 3, 4, 5, 6], ai_detection_enabled: false, print_jam_detection_disabled: false, continue_printing_nozzle_enabled: false })
    put('MaterialChangedState', { start_material_changed: false }); put('MaterialIn', { current_toolhead: '' }); put('MaterialOut', { current_toolhead: '' })
    put('GcodeMove', { toolhead0: { model_fan_speed: 0, model_fan_factor: 1 }, toolhead1: { model_fan_speed: 0, model_fan_factor: 1 }, gcode_move: { gcode_x: 100, gcode_z: 50 } }); put('ToolChanger', Object.assign({ tool_number: 0, offset_t1: [.12, -.08, .02], offset_t2: [.05, .1, -.01], offset_t3: [-.04, .06, .03], offset_t4: [.1, 0, 0], offset_t5: [0, -.05, .01], offset_t6: [.02, .03, 0] }, Object.fromEntries([0, 1, 2, 3, 4, 5, 6].map(n => ['change_pos_t' + n, [20 + 46.5 * n, 296.4]]))))
    put('PrinterConfig', { primary_x_rotation_distance: 40, dual_x_rotation_distance: 40 }); put('OtaInfo', { have_latest: false, current_version: 'V1.8.6', latest_version: 'V1.8.6', description_1: '' }); put('MachineInfo', { model: 'Sovol M1D', firmwre_version: 'V1.8.6', sn_code: 'PRETEND0001', cpu_use_ratio: .09, memory_use_ratio: .42 }); put('UserInfo', { user_id: '', accept_policy: 0 })
    for (let n = 0; n < 7; n++) { put('PrinterHeat' + n, { name: 'T' + n, filament_color: COLS[n], filament_type: n === 6 ? 'PETG' : 'PLA', filament_supplier: 'Sovol', temperature_max: n === 6 ? 245 : 220, size: '0.4' }); put('Toolhead' + n, { max_temp: 300 }) }
    put('EditPrinterHeat', Object.assign({}, MAPS.PrinterHeat0.peek()))
    put('gcodes', { local_gcode: JOBS.map(fileRow), usb_gcode: [] })
  })
  STORE.length = 0
  const t = nowS(); for (const [ago, m, k] of [[2400, '// Head change test passed: 250 changes'], [1900, '// Homing'], [1500, '// Parked heads: nozzle fans at 100% of their normal speed'], [600, 'G29', 'command'], [600, '!! Unknown command:"G29"'], [300, '// Homing'], [240, '// Loaded: T0 T1 T2 T3 T4']]) STORE.push({ time: t - ago, type: k || 'response', message: m })
  const mark = m => [m.length, m[0][0], m[19][19], m[10][10]]; DB.last_scan = { time: t - 9000, bed: 55, mark: mark(M.bed_mesh.probed_matrix) }
}
function fileRow(j) { return { name: j.path, path: GC + j.path, png_path: thumbOf(j.pic), time: Math.floor(j.h) + 'h' + Math.round(j.h % 1 * 60) + 'm', weight: String(Math.round(j.g.reduce((a, b) => a + b))), print_mode: 'MULTI_NOZZLE_PRINT', mode_head: '0', filament_used_mm: j.g.map(g => Math.round(g * 330)), filament_type: j.types || Array(7).fill('PLA'), filament_color: (j.cols || COLS).slice(), nozzle_diameter: Array(7).fill(.4), models_range: [100, 100, 200, 200] } }
function put(k, v) { if (MAPS[k]) MAPS[k].set(v); else { MAPS[k] = new Cell(v); MAPS[k].name = k } }
function tweak(k, v) { put(k, Object.assign({}, MAPS[k].peek(), v)) }

// What the pages ask through Sovol's program
const P2 = name => () => MAPS[name].get()
const profiles = {}
for (const [f, k] of Object.entries({ parseSaveVariablesProfile: 'SaveVariables', parseSysConfigProfile: 'SysConfig', parseDeviceStatesProfile: 'DeviceStates', parseUserInfoProfile: 'UserInfo', parseToolChangerProfile: 'ToolChanger', parseWlanInfoProfile: 'WlanInfo', parseScreenSleepProfile: 'ScreenSleep', parseOtaInfoProfile: 'OtaInfo', parseJobGcodeData: 'JobGcodeData', parseGcodeMoveProfile: 'GcodeMove', parseStaticProfile: 'StaticData', parsePrinterConfigProfile: 'PrinterConfig', parsePrintStatesProfile: 'PrintStates', parseNozzleChangerProfile: 'NozzleChanger', parseMaterialOutProfile: 'MaterialOut', parseMaterialInProfile: 'MaterialIn', parseMaterialChangedStateProfile: 'MaterialChangedState', parseMachineInfoProfile: 'MachineInfo', parseHeaterBedProfile: 'HeaterBed', parseEditPrinterHeatProfile: 'EditPrinterHeat', parseCavityProfile: 'Cavity' })) profiles[f] = P2(k)
profiles.getPrinterHeatProfile = t => MAPS['PrinterHeat' + String(t).slice(1)] ? MAPS['PrinterHeat' + String(t).slice(1)].get() : {}
profiles.getToolheadProfile = t => (MAPS['Toolhead' + String(t).slice(1)] || { get: () => ({}) }).get()

// ---- what the printer does, step by step. Each job is a list of [seconds, what to do at its start]
let RUN = null, RUN_ID = 0
const ACTIVE = () => M.toolhead.extruder === 'extruder' ? 0 : M.nozzle_changer.current_nozzle_id
const heaterOf = n => n ? M['heater_generic Nozzle_' + n] : M.extruder
const setMsg = m => { M.display_status.message = m; if (m) say('// ' + m) }
const busyNow = b => { M.idle_timeout = { state: b ? 'Printing' : 'Ready' } }
function sequence(steps, done, id) { RUN = { steps: steps.slice(), done, at: 0, id }; busyNow(true); advance() }
function advance() {
  const r = RUN; if (!r) return
  while (r.steps.length) { const [t, f, until] = r.steps.shift(); if (f) f(); r.until = until; r.left = t; if (t > 0 || until) return }
  RUN = null; busyNow(M.print_stats.state === 'printing'); setMsg(''); if (r.done) r.done(); if (r.id) hold(() => client.msgTransmitToQml(r.id))
}
let homeSteps = () => [[.6, () => { setMsg('Homing'); M.quick_home.homing = 'start'; M.toolhead.homed_axes = '' }], [3, () => { M.quick_home.homing = 'y' }], [3.5, () => { M.quick_home.homing = 'x' }], [3, () => { M.quick_home.homing = 'next' }], [4.5, () => { M.quick_home.homing = 'z' }], [2, () => { M.quick_home.homing = 'next' }], [0, () => { M.quick_home.homing = null; M.toolhead.homed_axes = 'xyz'; M.gcode_move.gcode_position = [217, 210, 20, 0]; setMsg('') }]]
const needHome = () => /x/.test(M.toolhead.homed_axes) && /z/.test(M.toolhead.homed_axes) ? [] : homeSteps()
function headOn(n) { M.toolhead.extruder = n ? 'flexible_extruder' : 'extruder'; if (n) M.nozzle_changer = { current_nozzle_id: n, has_nozzle_attached: true }; tweak('ToolChanger', { tool_number: n }); tweak('NozzleChanger', { current_nozzle_id: M.nozzle_changer.current_nozzle_id }) }
let selectSteps = n => n && M.nozzle_changer.current_nozzle_id !== n ? [[4, () => setMsg('Changing to T' + n)], [0, () => headOn(n)]] : [[1, () => setMsg('Selecting T' + n)], [0, () => headOn(n)]]
let heatSteps = (n, t) => [[30, () => { heaterOf(n).target = t; setMsg('Heating T' + n) }, () => Math.abs(heaterOf(n).temperature - t) < 2]]
// The bed shape at one or more bed temperatures, quicker than the real one
// The speed of the nozzle now, an example: quick on long lines, slow on short ones, no flow on the way to the next line
const liveNow = () => { const [v, e] = [[182, 5.9], [96, 3.2], [240, 6.1], [131, 4.4], [388, 0], [160, 5.3]][Math.floor(nowS()) % 6]; M.motion_report = Object.assign({}, M.motion_report, { live_velocity: v, live_extruder_velocity: e }) }
const bedMap = t => M.nearlyFlat ? shape(.012) : realMap(+(1 + (t - 55) / 250).toFixed(4))
const rangeOf = a => { const l = a.flat(); return +(Math.max(...l) - Math.min(...l)).toFixed(3) }
function shapeSteps(temps, level, scan) {
  const out = [], set = o => { M.print_start = Object.assign({}, M.print_start, { bed_shape: Object.assign({}, M.print_start.bed_shape, o) }) }, was = M.heater_bed.target, home = needHome()
  const each = 34, total = temps.length * each + home.length * 3, left = (i, d) => ({ seconds_left: Math.max(2, Math.round((temps.length - i) * each - d)), share: Math.min(.99, (i * each + d) / total) })
  out.push([0, () => set({ active: true, temps, at: 0, temp: temps[0], stage: 'home', results: [], ended: null, problem: '', stopping: false, time: nowS(), ...left(0, 0) })], ...home)
  temps.forEach((t, i) => {
    out.push([60, () => { M.heater_bed.target = t; setMsg(''); set({ at: i, temp: t, stage: 'heat', ...left(i, 2) }) }, () => Math.abs(M.heater_bed.temperature - t) < 1], [5, () => set({ stage: 'settle', ...left(i, 10) })])
    if (level) out.push([4, () => { set({ stage: 'level', ...left(i, 15) }); setMsg('Levelling the gantry') }], [0, () => { levelLines(0, [10.01, 9.99, 9.99, 10.01], .02); M.quad_gantry_level = { applied: true } }])
    if (scan) out.push([3, () => { set({ stage: 'height', ...left(i, 19) }); setMsg('') }], [0, () => set({ stage: 'scan', ...left(i, 22) })], ...scanSteps().map(x => [x[0] * .5, x[1]]))
    out.push([0, () => { const map = bedMap(t), res = M.print_start.bed_shape.results.concat([{ bed: t, level: level ? .02 : null, range: scan ? rangeOf(map) : null, ok: true, problem: '' }])
      if (scan) { M.bed_mesh = { profile_name: 'default', probed_matrix: map, profiles: M.bed_mesh.profiles }; M.print_start = Object.assign({}, M.print_start, { maps: M.print_start.maps.filter(x => x.bed !== t).concat([{ bed: t, time: nowS(), checks: 0, plate: '', kept: true }]).sort((a, b) => a.bed - b.bed), last_map: { bed: t, stored: true, why: '', time: nowS() } }) }
      set({ results: res }) }])
  })
  out.push([2, () => { setMsg('Scanning the bed'); M.heater_bed.target = was; set({ active: false, ended: 'done', stage: '' }) }], [0, () => setMsg('')])
  return out
}
function stopShape() { const b = M.print_start.bed_shape; if (!b.active) return; M.print_start = Object.assign({}, M.print_start, { bed_shape: Object.assign({}, b, { stopping: true }) }); if (RUN) { RUN.until = null; RUN.left = 1.5; RUN.steps = [[0, () => { M.heater_bed.target = 0; setMsg(''); M.print_start = Object.assign({}, M.print_start, { bed_shape: Object.assign({}, M.print_start.bed_shape, { active: false, stopping: false, ended: 'stopped', stage: '' }) }) }]] } }
const levelLines = (n, z, r) => { say('// Gantry-relative probe points:\n' + z.map((v, i) => i + ': ' + v.toFixed(6)).join(' ')); say('// Retries: ' + n + '/10 Probed points range: ' + r.toFixed(6) + ' tolerance: 0.050000') }
function stepsOf(script) {
  const out = []; let hot = -1
  for (const l of script.split('\n')) {
    let m
    if (/^G28/.test(l)) out.push(...homeSteps(), [2.5, () => {}])
    else if (m = /^_T_INNER T=(\d)/.exec(l)) out.push(...(out.length ? [] : needHome()), ...selectSteps(+m[1]))
    else if (m = /^PLACE_NOZZLE NOZZLE_N=(\d)/.exec(l)) out.push([3, () => setMsg('Putting T' + m[1] + ' back')], [0, () => { M.nozzle_changer = { current_nozzle_id: -1, has_nozzle_attached: false }; headOn(0) }])
    else if (m = /^M109 T(\d) S(\d+)/.exec(l)) out.push(...heatSteps(+m[1], +m[2]))
    else if (m = /^M104 T(\d) S(\d+)/.exec(l)) out.push([0, () => { heaterOf(+m[1]).target = +m[2] }])
    else if (m = /^G1 E(-?)/.exec(l)) { const w = m[1] ? -5 : 5; out.push([2, () => { setMsg(''); PUSH = w }], [0, () => { PUSH = 0 }]) }
    else if (m = /^PUSH_OUT_MORE HEAD=(\d) TEMP=(\d+)/.exec(l)) out.push(...needHome(), ...selectSteps(+m[1]), ...heatSteps(+m[1], +m[2]), [4, () => { setMsg('Pushing out T' + m[1]); PUSH = 5 }], [0, () => { PUSH = 0; heaterOf(+m[1]).target = 0 }])
    else if (m = /^BED_SHAPE TEMPS=([\d,]+) LEVEL=(\d) SCAN=(\d)/.exec(l)) out.push(...shapeSteps(m[1].split(',').map(Number), m[2] === '1', m[3] === '1'))
    else if (/^BED_MESH_CALIBRATE/.test(l)) out.push(...needHome(), ...scanSteps(), [0, () => { M.bed_mesh = { profile_name: 'default', probed_matrix: realMap(1), profiles: M.bed_mesh.profiles } }])
    else if (/^BED_CHECK_TEST/.test(l)) out.push([4, () => { M.bed_check = Object.assign({}, M.bed_check, { state: 'looking' }) }], [0, () => { const n = camLast ? 0 : [1, 2, 0][CAM_N++ % 3]; M.bed_check = Object.assign({}, M.bed_check, { state: 'idle', last_test: { number: (M.bed_check.last_test || {}).number + 1 || 1, state: n ? 'things' : 'clear', things: n, photo: n ? 'bed-ring.svg' : 'bed-empty.svg', height: 150, seconds: 9 } }) }])
    else if (/^BED_CHECK_LEARN/.test(l)) { const nm = (/NAME="([^"]+)"/.exec(l) || [])[1], nr = +(/PLATE=(\d+)/.exec(l) || [])[1]
      for (let i = 0; i <= 20; i++) out.push([.6, () => { M.bed_check = Object.assign({}, M.bed_check, { state: 'learning', progress: i * 5 }) }])
      out.push([0, () => { const pl = M.bed_check.plates; M.bed_check = Object.assign({}, M.bed_check, { state: 'idle', learned: true, plate: nm || (pl.find(x => x.number === nr) || {}).name || '', plates: nm ? pl.concat([{ number: Math.max(0, ...pl.map(x => x.number)) + 1, name: nm, stored: nowS() }]) : pl.map(x => x.number === nr ? Object.assign({}, x, { stored: nowS() }) : x) }) }]) }
    else if (/^QUAD_GANTRY/.test(l)) out.push(...needHome(), [3, () => { M.quad_gantry_level = { applied: false }; setMsg('Levelling the gantry') }], [3, () => levelLines(0, [10.13, 9.99, 9.82, 10.06], .31)], [3, () => levelLines(1, [10.03, 9.99, 9.95, 10.02], .08)], [0, () => { levelLines(2, [10.01, 9.99, 9.99, 10.01], .02); M.quad_gantry_level = { applied: true } }])
    else if (/^_INPUT_SHAPER|^SHAPER|^_MOTOR/.test(l)) out.push(...needHome(), [6, () => setMsg('Measuring vibration')])
    else command(l)
  }
  return out
}
function scanSteps() { const out = [[.5, () => setMsg('Scanning the bed')]]; for (let i = 0; i < 40; i++) { const r = Math.floor(i / 2), x = (i % 2) ^ (r % 2) ? 328 : 15; out.push([.55, () => { M.motion_report = { live_position: [x, r * 15.16, 2, 0] } }]) } return out }

function command(l) {
  let m; const v = k => { const x = new RegExp(k + '=("?)([^"\\s]+)\\1').exec(l); return x ? x[2] : undefined }
  const setOpt = (o, id, val) => { M[o].options = M[o].options.map(x => x.id === id ? Object.assign({}, x, { value: String(val).toLowerCase() }) : x) }
  if (m = /^M220 S(\d+)/.exec(l)) M.gcode_move.speed_factor = m[1] / 100
  else if (m = /^M221 S(\d+)/.exec(l)) M.print_adjust.flow = +m[1]
  else if (m = /^NOZZLE_HEIGHT ADJUST=(-?[\d.]+)/.exec(l)) M.print_adjust.height = +(M.print_adjust.height + +m[1]).toFixed(3)
  else if (/^NOZZLE_HEIGHT/.test(l)) M.print_adjust.height = +(v('SET') || 0)
  else if (m = /^SET_HEATER_TEMPERATURE HEATER=(\w+) TARGET=(\d+)/.exec(l)) (m[1] === 'extruder' ? M.extruder : M['heater_generic ' + m[1]]).target = +m[2]
  else if (/^M84/.test(l)) { M.toolhead.homed_axes = ''; M.quad_gantry_level = { applied: false } }
  else if (/^MOTOR_TIME/.test(l)) M.quick_home.motor_time = v('TIME')
  else if (/^PARKED_FANS/.test(l)) M.head_care = { parked_fans: +v('FACTOR') }
  else if (/^HEAD_CHANGE_SPEED LEVEL/.test(l)) M.head_change_speed = Object.assign({}, M.head_change_speed, { level: v('LEVEL').toLowerCase() }, v('TRAVEL') ? { levels: ['fast', 'middle', 'steady', 'stock', 'tuned'], tuned: { travel_speed: v('TRAVEL') * 60, swap_accel: +v('ACCEL'), dock_speed: v('DOCK') * 60, seat_speed: 180 } } : {})
  else if (/^UPGRADE_BACKUP COPY=1/.test(l)) { const was = M.upgrade_backup; M.upgrade_backup = Object.assign({}, was, { state: 'working' }); setTimeout(() => { M.upgrade_backup = Object.assign({}, was, { usb: 'copied' }) }, 2000) }
  else if (/^UPGRADE_BACKUP/.test(l)) { M.upgrade_backup = Object.assign({}, M.upgrade_backup, { state: 'working' }); setTimeout(() => { M.upgrade_backup = Object.assign({}, M.upgrade_backup, { state: 'done', time: nowS(), text: '', usb: M.upgrade_backup.stick ? 'copied' : 'none' }) }, 4000) }
  else if (/^HEAD_LIMIT_SAVE/.test(l)) { M.head_change_speed = Object.assign({}, M.head_change_speed, { level: 'tuned', levels: ['fast', 'middle', 'steady', 'stock', 'tuned'], tuned: TESTED.result }) }
  else if (/^SPAGHETTI_WATCH/.test(l)) M.spaghetti_watch = Object.assign({}, M.spaghetti_watch, { mode: v('MODE').toLowerCase() })
  else if (/^FOREIGN_OBJECT_DETECTION ENABLE/.test(l)) tweak('SaveVariables', { ai_detection_enabled: v('ENABLE') === '1' })
  else if (/^SAVE_VARIABLE/.test(l)) { const k = v('VARIABLE'), x = /VALUE=(.*)$/.exec(l)[1], y = x === 'True' ? true : x === 'False' ? false : x.replace(/^'"|"'$/g, ''); if (/^head_|^map_nozzles$/.test(k)) M.save_variables.variables = Object.assign({}, M.save_variables.variables, { [k]: y }); if (k === 'map_nozzles') tweak('SaveVariables', { map_nozzles: [...y].map(Number) }); else if (!/^head_/.test(k)) tweak('SaveVariables', { [k]: y }); if (/jam/.test(k)) setTimeout(() => hold(() => { client.jamDetectionSetResult('ok') }), 300) }
  else if (/^FILE_HEADS/.test(l)) {      // the copy with other toolheads
    const file = /FILE="([^"]*)"/.exec(l)[1], map = v('MAP'), only = /CHECK=1/.test(l); M.file_heads = { state: 'working', check: only, file, map, path: '', why: '' }
    setTimeout(() => hold(() => { if (window.NOREACH) { M.file_heads = { state: 'failed', check: only, file, map, path: '', why: 'T1 does not reach the left side of this print. Use T0 for this colour' }; return } if (only) { M.file_heads = { state: 'done', check: true, file, map, path: '', why: '' }; return } const j = JOBS.find(x => x.path === file), to = [...map].map(Number), g = Array(7).fill(0); j.g.forEach((x, i) => { g[to[i]] += x }); COPY = Object.assign({}, j, { path: 'm1d-changed/' + file, g }); M.file_heads = { state: 'done', check: false, file, map, path: 'm1d-changed/' + file, why: '' } }), 700) }
  else if (/^SPOOL_LEFT/.test(l)) { const n = +v('HEAD'), g = v('GRAMS'), s = M.print_ahead.spools.slice(); s[n] = g === 'OFF' ? null : +g; M.print_ahead = Object.assign({}, M.print_ahead, { spools: s }) }
  else if (m = /^BED_CHECK_PLATES PLATE=(\d+) NAME="([^"]+)"/.exec(l)) M.bed_check = Object.assign({}, M.bed_check, { plates: M.bed_check.plates.map(x => x.number === +m[1] ? Object.assign({}, x, { name: m[2] }) : x) })
  else if (m = /^BED_CHECK_DELETE PLATE=(\d+)/.exec(l)) M.bed_check = Object.assign({}, M.bed_check, { plates: M.bed_check.plates.filter(x => x.number !== +m[1]) })
  else if (m = /^PRINT_START_MAPS DELETE=(\w+)/.exec(l)) M.print_start = Object.assign({}, M.print_start, { maps: M.print_start.maps.filter(x => m[1] !== 'ALL' && x.bed !== +m[1]) })
  else if (m = /^PRINT_START_SET (\w+)=(\S+)/.exec(l)) setOpt('print_start', m[1].toLowerCase(), m[2])
  else if (/^EVERYDAY_OPTION/.test(l)) setOpt('everyday_options', v('NAME'), v('VALUE'))
  else if (m = /^PURGE_PLACE_SET COOL=(\d+)/.exec(l)) M.purge_place = Object.assign({}, M.purge_place, { cool: +m[1] })
  else if (m = /^PURGE_PLACE_SET ROUTINE=(\w+)/.exec(l)) M.purge_place = Object.assign({}, M.purge_place, { routine: m[1].toLowerCase(), routine_now: m[1].toLowerCase() })
  else if (/^FILAMENT_OPTION/.test(l)) setOpt('filament_steps', v('NAME'), v('VALUE'))
  else if (/^NOZZLE_FANS/.test(l)) setOpt('nozzle_fans', 'nozzle_fans', v('MODE'))
  else if (/^(FLOW|K)_TEST/.test(l)) flowTest(l)
  else if (/^CALIBRATION_PICK/.test(l)) flowPick(+v('VALUE'))
  else if (/^CALIBRATION_CLEAR/.test(l)) M.flow_test = Object.assign({}, M.flow_test, { now: {} })
  else if (/^NOZZLE_FAN_TEST/.test(l)) fanTest([])
  else if (/^TEST_RUN_STOP/.test(l)) suiteSet({ stopping: true })
  else if (/^TEST_RUN/.test(l)) suiteRun(/TESTS=([\w,]+)/.exec(l)[1].split(','))
  else if (/^TIDY/.test(l)) { M.everyday_options.tidy = { state: 'working' }; setTimeout(() => { M.everyday_options.tidy = { state: 'done', freed_mb: 212 } }, 3000) }
  else if (/^LIGHT_ON/.test(l)) { M.everyday_options.light_off = false; tweak('DeviceStates', { main_led_state: 1 }) }
  else if (/^BACKUP_SPOOL_AUTO/.test(l)) M.backup_match = Object.assign({}, M.backup_match, { auto: v('ENABLE') === '1' })
  else if (/^BACKUP_SPOOL_CLEAR/.test(l)) M.save_variables.variables.backup_spool_groups = []
  else if (/^BACKUP_SPOOL_(NO|YES)/.test(l)) M.backup_match = Object.assign({}, M.backup_match)
  else if (/^BACKUP_SPOOL HEADS/.test(l)) { const h = v('HEADS').split(',').map(Number), g = M.save_variables.variables.backup_spool_groups.filter(x => !x.some(n => h.includes(n))); if (!/OFF/.test(l)) g.push(h); M.save_variables.variables = Object.assign({}, M.save_variables.variables, { backup_spool_groups: g }) }
  else if (/^LAYER_PAUSE/.test(l)) M.print_ahead = Object.assign({}, M.print_ahead, { pause_at: /OFF/.test(l) ? null : /NEXT/.test(l) ? (M.print_ahead.layer || 0) + 1 : +v('LAYER') })
  else if (/^SKIP_OBJECT/.test(l)) { const n = /NAME="([^"]+)"/.exec(l)[1], me = PRINT; setTimeout(() => hold(() => { if (PRINT === me) skipNow(n) }), SKIP_WAIT) }
  else if (m = /^MAINTENANCE_(\w+) JOB=(\w+)/.exec(l)) { const j = Object.assign({}, M.maintenance.jobs[m[2]]); if (m[1] === 'DONE') Object.assign(j, { state: 'ok', percent_used: 0, hours_left: j.every_hours, last_done: nowS(), can_undo: true, postponed: false, recorded: true, old: M.maintenance.jobs[m[2]] }); if (m[1] === 'UNDO') Object.assign(j, j.old || {}, { can_undo: false }); if (m[1] === 'LATER') j.postponed = true; if (m[1] === 'SET') { if (v('HOURS')) j.every_hours = +v('HOURS'); if (v('DAYS')) j.every_days = +v('DAYS'); j.changed_by_owner = !/RESET/.test(l) } M.maintenance = Object.assign({}, M.maintenance, { jobs: Object.assign({}, M.maintenance.jobs, { [m[2]]: j }) }) }
  else if (m = /^SET_FAN_SPEED FAN=fan(\d) SPEED=([\d.]+)/.exec(l)) { M['fan_generic fan' + m[1]] = { speed: +m[2] }; const k = 'toolhead' + m[1], g = MAPS.GcodeMove.peek(); tweak('GcodeMove', { [k]: Object.assign({}, g[k], { model_fan_speed: +m[2] }) }) }
  else if (m = /^SET_FAN_FACTOR FAN=fan(\d) FACTOR=([\d.]+)/.exec(l)) { const k = 'toolhead' + m[1], g = MAPS.GcodeMove.peek(); tweak('GcodeMove', { [k]: Object.assign({}, g[k], { model_fan_factor: +m[2] }) }) }
  else if (/^VIBRATION_USE/.test(l)) { M.vibration_test = Object.assign({}, M.vibration_test, { in_use: M.vibration_test.in_use.concat(v('ROWS').split(',')), can_go_back: true }) }
  else if (/^VIBRATION_BACK/.test(l)) M.vibration_test = Object.assign({}, M.vibration_test, { in_use: [], can_use: ['0X', '0Y', '1X', '1Y'], can_go_back: false })
  else if (/^HEAD_TORTURE_TEST/.test(l)) torture(+v('COUNT') || 42)
  else if (/^SPEED_LIMIT_TEST/.test(l)) limitTest(+v('MAX') || 16000)
  else if (/^VIBRATION_TEST/.test(l)) shakeTest()
  else if (/^HEAD_LIMIT_TEST/.test(l)) fastestTest()
  else if (m = /^(HEAD_TORTURE|SPEED_LIMIT|HEAD_LIMIT)_STOP/.exec(l)) { const k = { HEAD_TORTURE: 'head_torture_test', SPEED_LIMIT: 'speed_limit_test', HEAD_LIMIT: 'head_limit_test' }[m[1]]; M[k] = Object.assign({}, M[k], { stopping: true }); if (RUN) RUN.steps = [[1.5], ...RUN.steps.slice(-1)] }
  else if (/^(FIRMWARE_RESTART|SAVE_CONFIG|RESTART)/.test(l)) restart()
  else if (/^(M105|FILAMENT_BATCH|HELP|M104)/.test(l)) { if (/HELP/.test(l)) for (const k in HELP) say('// ' + k + ': ' + HELP[k]); if (/M105/.test(l)) say('T0:' + M.extruder.temperature.toFixed(1) + ' /' + M.extruder.target + ' B:' + M.heater_bed.temperature.toFixed(1) + ' /' + M.heater_bed.target) }
  else if (/^(G28|_T_INNER|BED_MESH|QUAD|_INPUT)/.test(l)) sequence(stepsOf(l))
  else if (/^G29|^[A-Z]+$/.test(l) && !HELP[l]) say('!! Unknown command:"' + l + '"')
}
const HELP = { HEAD_TORTURE_TEST: 'Change heads many times', HEAD_CHANGE_SPEED: 'Set the speed of a head change', HELP: 'Report the list of commands', SET_FAN_SPEED: 'Sets the speed of a fan', M105: 'Report the temperatures', G28: 'Home the axes', BED_MESH_CALIBRATE: 'Scan the bed', BED_SHAPE: 'Level and scan the empty bed at one or more temperatures', LIGHT_ON: 'Light on', PARKED_FANS: 'Speed of the fans of parked heads', M84: 'Motors off' }
function script(text) { for (const l of text.split('\n')) if (l.trim()) { say(l, 'command'); if (/^FOREIGN_OBJECT_DETECTION/.test(l.trim()) && M.bed_check.version === 2) bedCommand(l); else command(l.trim()) } }

function restart() { RUN = null; if (M.print_start.bed_shape.active) M.print_start.bed_shape = NO_SHAPE(); setTimeout(() => say('// Klipper state: Ready'), 5000); const t = M.webhooks; M.webhooks = { state: 'startup', state_message: '' }; M.quick_home.homing = null; M.toolhead.homed_axes = ''; for (let n = 0; n < 7; n++) heaterOf(n).target = 0; M.heater_bed.target = 0; tweak('DeviceStates', { klippy_status: 2, webhooks_state: 'startup', webhooks_state_message: '' }); host.isError = false
  setTimeout(() => hold(() => { M.webhooks = { state: 'ready', state_message: 'Printer is ready' }; M.print_stats.state = 'standby'; M.print_stats.filename = ''; tweak('DeviceStates', { klippy_status: 2, webhooks_state: 'ready' }); if (host.currentPageIndex === 18) host.handlePageSwitch(1, 1) }), 5000) }
function stopAll(why) { RUN = null; M.phase_correction = { job: null }; if (M.test_run.running) suiteSet({ running: false, stopping: false, finished: nowS(), why, run: M.test_run.run.map(x => x.state === 'running' ? Object.assign({}, x, { state: 'stopped', text: 'Emergency stop' }) : x.state === 'waiting' ? Object.assign({}, x, { state: 'left', text: 'The run stopped before it' }) : x) }); busyNow(false); setMsg(''); for (const k of ['head_torture_test', 'speed_limit_test', 'head_limit_test']) M[k] = Object.assign({}, M[k], { running: false, state: 'idle', stopping: false }); M.vibration_test = Object.assign({}, M.vibration_test, { state: 'idle', measuring: '' }); M.webhooks = { state: 'shutdown', state_message: why }; M.toolhead.homed_axes = ''; M.quick_home.homing = null; for (let n = 0; n < 7; n++) heaterOf(n).target = 0; M.heater_bed.target = 0; say('!! ' + why); hold(() => { tweak('DeviceStates', { klippy_status: 1, webhooks_state: 'shutdown', webhooks_state_message: why }); host.isError = true; client.klipperIsErrorShutdown(); host.handlePageSwitch(1, 18) }) }

// tests
function torture(count) {
  const start = Object.assign({}, M.head_torture_test, { state: 'homing', running: true, stopping: false, count, done: 0, average: null, slowest: null, retries: 0, late_commands: 0, per_head: perHead(0, {}), recent: [], retries_by_head: perHead(0, {}), seconds_left: count * 4.2, from: null, to: null })
  M.head_torture_test = start; const steps = homeSteps(); let from = 0
  for (let i = 0; i < count; i++) { const to = (from + 1 + (i * 3) % 6) % 7, f = from; from = to; steps.push([1.6, () => { const t = M.head_torture_test, r = 4.05 + .25 * Math.abs(Math.sin(i * 1.7)), ph = Object.assign({}, t.per_head); ph['T' + to]++; const rec = t.recent.concat([r]).slice(-40); M.head_torture_test = Object.assign({}, t, { state: 'running', from: f, to, done: i, seconds_left: (count - i) * 4.2, per_head: ph, recent: rec, average: rec.reduce((a, b) => a + b) / rec.length, slowest: Math.max(t.slowest || 0, r), slowest_from: f, slowest_to: to }); headOn(f); setMsg('') }]) }
  steps.push([0, () => { const t = M.head_torture_test; M.head_torture_test = Object.assign({}, t, { state: 'idle', running: false, last: Object.assign({}, t, { state: t.stopping ? 'stopped' : 'passed', done: t.stopping ? t.done : count, finished: nowS(), position_error: .02 }) }) }])
  sequence(steps)
}
// Several tests in one run
// Motor noise cancelling
function noiseJob(done) {
  const parts = ['Left-right motor, T0', 'Left-right motor, T1 to T6', 'Front-back motors'], n = 90, steps = homeSteps()
  const put = o => { M.phase_correction = { job: Object.assign({ title: 'Motor noise cancelling', line: 'Measuring the motors', part: parts[0], picture: '', step: 1, steps: 3, parts, share: 0, seconds_left: 285, speed: null, stop: 'phase_correction/stop', stopping: false }, o) } }
  steps.unshift([0, () => put({})])
  for (let i = 0; i < n; i++) steps.push([1, () => { const k = Math.floor(i / 30); if (i % 30 === 0 && k < 2) headOn(k ? 3 : 0); put({ part: parts[k], picture: ['x0', 'x1', 'y'][k], step: k + 1, share: i / n, seconds_left: Math.round(270 * (1 - i / n)), speed: [15, 20, 52][Math.floor(i / 5) % 3] }) }])
  steps.push([3, () => put({ line: 'Saving', part: 'Saving the result', step: 3, share: .99, seconds_left: 2 })], [0, () => { M.phase_correction = { job: null, last_job: { time: nowS(), ok: true, stopped: false, text: 'The motors vibrate 89% less.', check: false, seconds: 244, parts: [{ part: parts[0], less: 93 }, { part: parts[1], less: 95 }, { part: parts[2], less: 79 }] } } }])
  if (done) steps.forEach(s => { if (s[0] === 1) s[0] = .25 })     // a part of a run: quicker
  if (done) sequence(steps, done); else setTimeout(() => sequence(steps), 300)
}
// Ends the present test as soon as it can, as the add-on test_run does
function stopTest() {
  if (M.test_run.running) suiteSet({ stopping: true })
  if (M.head_torture_test.running) { M.head_torture_test = Object.assign({}, M.head_torture_test, { stopping: true }); return }
  if (M.test_run.running && M.phase_correction.job) { const r = RUN; RUN = null; busyNow(false); setMsg(''); M.phase_correction = { job: null }; if (r && r.done) r.done(); return }
  if (M.nozzle_fans.testing || M.vibration_test.state === 'measuring') { const r = RUN; RUN = null; busyNow(false); setMsg(''); FANS_AT = null; M.nozzle_fans = Object.assign({}, M.nozzle_fans, { testing: '', test_part: null }); M.vibration_test = Object.assign({}, M.vibration_test, { state: 'failed', measuring: '', problem: 'you stopped it' }); if (r && r.done) r.done() }
}
// The guide of the T0 height check
const BRUSH = ['Get the wire brush', 'Heat T0', 'Brush the T0 tip', 'Wipe the plate', 'Measure again']
function brushStep(n) {
  const t = [['get', 'The printer could not measure the height of T0. Old filament on the tip can cause this.', [['next', 'I have it']], null], ['heat', 'Heat makes the old filament soft', [], 12], ['brush', 'Brush the tip of T0 from all sides, until you see clean metal.', [['next', 'Next']], null], ['wipe', 'Wipe the middle of the plate with a dry cloth. T0 touches the plate there.', [['next', 'Measure again']], null], ['bed', 'T0 cools and touches the plate again. Wait for the result.', [], 40]][n - 1]
  M.steady_zero = { message: '', guide: { title: 'Clean the tip of T0', step: n, steps: BRUSH, text: t[1], picture: t[0], buttons: t[2], seconds_left: t[3], in_print: false, tries: 0 } }
  if (n === 2) { heaterOf(0).target = 200; setTimeout(() => M.steady_zero.guide && brushStep(3), 8000) }
  if (n === 5) { heaterOf(0).target = 0; setTimeout(() => { if (BAD_ONCE && M.steady_zero.guide) { BAD_ONCE = false; brushStep(1); M.steady_zero = { message: '', guide: Object.assign({}, M.steady_zero.guide, { text: 'The height is still bad. Clean the tip again, or use the height that the printer measured.', buttons: [['next', 'Clean again'], ['use', 'Use this height']], tries: 1 }) }; return } if (M.steady_zero.guide) M.steady_zero = { message: '', guide: null, last_guide: { time: nowS(), ok: true, text: 'T0 is measured' } } }, 9000) }
}
let BAD_ONCE = true
function brushAnswer(a) { const g = M.steady_zero.guide; if (!g) return; if (a === 'use') { M.steady_zero = { message: '', guide: Object.assign({}, g, { text: 'The first layer can be too high, or the nozzle can touch the plate.', buttons: [['back', 'Go back'], ['use_sure', 'Use this height']] }) }; return } if (a === 'back') { M.steady_zero = { message: '', guide: Object.assign({}, g, { buttons: [['next', 'Clean again'], ['use', 'Use this height']], text: 'The height is still bad. Clean the tip again, or use the height that the printer measured.' }) }; return } if (a === 'use_sure') { M.steady_zero = { message: '', guide: null, last_guide: { ok: true, text: 'You use the measured height' } }; return } if (a === 'cancel') { heaterOf(0).target = 0; M.steady_zero = { message: '', guide: null } } else brushStep(g.step + 1) }
function suiteSet(o) { M.test_run = Object.assign({}, M.test_run, o) }
function suiteRun(ids) {
  const order = SUITE.map(x => x.id).filter(x => ids.includes(x)), secs = id => SUITE.find(x => x.id === id).seconds
  const put = (i, o) => { const run = M.test_run.run.map((x, j) => j === i ? Object.assign({}, x, o) : x); suiteSet({ run, seconds_left: run.reduce((n, x) => n + (/waiting|running/.test(x.state) ? secs(x.id) : 0), 0) }) }
  suiteSet({ running: true, stopping: false, finished: 0, why: '', run: order.map(id => ({ id, state: 'waiting', text: '' })) })
  const next = i => {
    if (i >= order.length || M.test_run.stopping) { suiteSet({ running: false, stopping: false, seconds_left: 0, finished: nowS(), run: M.test_run.run.map(x => x.state === 'waiting' ? Object.assign({}, x, { state: 'left', text: 'You stopped the run before it' }) : x) }); return }
    const id = order[i], end = text => () => { const r = M.test_run.stopping ? { state: 'stopped', text: 'You stopped it' } : { state: 'passed', text }; put(i, r); suiteSet({ last: Object.assign({}, M.test_run.last, { [id]: Object.assign({ time: nowS() }, r) }) }); next(i + 1) }
    put(i, { state: 'running', text: { camera: 'Looking at the bed', selector: 'Going to each feeder' }[id] || '' })
    if (id === 'fans') { fanTest([]); RUN.done = end('All 7 fans start well at 35%') }
    else if (id === 'heads') { torture(42); RUN.steps.forEach(s => { if (s[0] === 1.6) s[0] = .5 }); RUN.done = end('42 changes, 0.02 mm off, no extra tries') }
    else if (id === 'noise') noiseJob(end('The motors vibrate 89% less'))
    else if (id === 'shake') { shakeTest(); RUN.done = end('Measured. Your settings are good') }
    else sequence([[6, () => {}]], end(id === 'camera' ? 'The camera sees an empty bed' : 'The largest difference is 0.004 mm'))
  }
  next(0)
}
function limitTest(max) { const lv = [8000, 10000, 12000, 14000, 16000, 18000, 20000, 22500].filter(x => x <= max); M.speed_limit_test = Object.assign({}, M.speed_limit_test, { running: true, state: 'homing', levels: lv, rounds: [], best: null, accel: null, stopping: false, seconds_left: lv.length * 60 }); const s = homeSteps(); lv.forEach((a, i) => s.push([5, () => { M.speed_limit_test = Object.assign({}, M.speed_limit_test, { state: 'driving', accel: a, rounds: lv.slice(0, i).map(x => ({ accel: x, passed: true })), best: lv[i - 1] || null, seconds_left: (lv.length - i) * 60 }) }])); s.push([0, () => { const t = M.speed_limit_test, best = t.stopping ? t.best : max; M.speed_limit_test = { running: false, last: { state: t.stopping ? 'stopped' : 'passed', best, advice: best ? Math.round(best * .75 / 500) * 500 : null, rounds: t.stopping ? t.rounds : lv.map(x => ({ accel: x, passed: true })) } } }]); sequence(s) }
function shakeTest() { const h = Math.max(1, M.nozzle_changer.current_nozzle_id), s = [[0, () => { M.vibration_test = Object.assign({}, M.vibration_test, { state: 'measuring', measuring: '' }) }], ...homeSteps()]; for (const x of ['T0 X', 'T0 Y', `T${h} X`, `T${h} Y`]) s.push([6, () => { M.vibration_test = Object.assign({}, M.vibration_test, { measuring: x }) }]); s.push([0, () => { M.vibration_test = Object.assign({}, M.vibration_test, { state: 'done', measuring: '', when: Qt.formatDate(new Date(), 'yyyy-MM-dd') + ' 20:10' }) }]); sequence(s) }
const LADDER = [['swap_accel', 5000], ['swap_accel', 7500], ['swap_accel', 10000], ['swap_accel', 11000], ['travel_speed', 18000], ['travel_speed', 24000], ['travel_speed', 30000], ['dock_speed', 1200], ['dock_speed', 1800], ['dock_speed', 2400], ['dock_speed', 3000]]
const TESTED = { state: 'passed', verdict: 'faster', average: 4.1, retries: 0, result: { travel_speed: 30000, swap_accel: 11000, dock_speed: 2400, seat_speed: 180 }, steps: LADDER.map(([a, b]) => ({ setting: a, value: b, passed: true })), advice: [] }
function fastestTest() { M.head_limit_test = { state: 'running', running: true, phase: 'raise', steps: [], seconds_left: 1500, retries: 0 }; const s = homeSteps(), l = LADDER; l.forEach(([k, v], i) => s.push([4, () => { M.head_limit_test = Object.assign({}, M.head_limit_test, { setting: k, value: v, average: 4.1, steps: l.slice(0, i).map(([a, b]) => ({ setting: a, value: b, passed: true })), seconds_left: (l.length - i) * 200 }) }])); s.push([0, () => { const st = !!M.head_limit_test.stopping; M.head_limit_test = { state: 'idle', running: false, can_save: !st, last: st ? { state: 'stopped', steps: [], advice: [], problem: 'You stopped it', finished: nowS() } : Object.assign({}, TESTED, { finished: nowS() }) } }]); sequence(s) }

function flowTest(l) {
  const v = (n, d) => { const m = new RegExp(n + '=([\\w.]+)').exec(l); return m ? m[1] : d }
  const kind = /^F/.test(l) ? 'flow' : 'k', step = v('STEP', kind === 'flow' ? 'normal' : 'yolo').toLowerCase(), start = +v(kind === 'flow' ? 'FLOW' : 'K', kind === 'flow' ? .96 : .04)
  const [by, n, columns] = { flow: { normal: [.01, 5, 3], yolo: [.002, 3, 4] }, k: { normal: [.005, 0, 17], yolo: [.002, 0, 41] } }[kind][step], values = []
  // K: straight lines over a fixed range, 0 to 0.08, for soft filament 0.08 to 0.16
  if (kind === 'k') for (let i = 0; i < columns; i++) values.push(+((start > .0699 ? .08 : 0) + i * by).toFixed(3))
  else for (let i = -n; i <= (step === 'normal' ? 0 : n); i++) values.push(+(start + i * by).toFixed(3))
  if (kind === 'flow') values.reverse()
  const now = { state: 'printing', kind, step, head: +v('HEAD', 0), temp: +v('TEMP', 220), bed: +v('BED', 55), flow: +v('FLOW', .96), k: +v('K', .04), start, values, columns, labels: values.map(x => kind === 'flow' ? String(Math.round(x * 1000) % 1000).padStart(3, '0') : String(x)), shape: kind === 'flow' ? 'discs' : 'lines', marks: kind === 'flow' ? [] : [.25, .75], seconds: kind === 'flow' ? 540 : step === 'yolo' ? 255 : 120, pick: null, again: false }
  M.flow_test = Object.assign({}, M.flow_test, { now })
  const h = now.head, job = Object.assign({}, TESTS[kind], { g: [0, 1, 2, 3, 4, 5, 6].map(n => n === h ? 3 : 0) }); startPrint(job, now.bed)
  setTimeout(() => { if (PRINT && PRINT.j === job) hold(() => { if (PRINT.step < 7) stepPrint(7); PRINT.p = .97 }) }, 14000)
}
function flowPick(x) {
  const o = M.flow_test.now, results = Object.assign({}, M.flow_test.results), low = x === Math.min(...o.values), high = x === Math.max(...o.values)
  // The best one is at the end of the row: the same step again, from there. In the normal flow step, that goes down only, 0.03 higher
  const again = o.kind === 'k' ? (low || high) && x > 0 && x < .16 : o.step === 'normal' && (low || high), next = again && o.kind === 'flow' && high ? +(x + .03).toFixed(3) : o.kind === 'k' ? x : null
  const defaults = Object.assign({}, M.flow_test.defaults)
  results[o.head] = Object.assign({}, results[o.head], { [o.kind]: x, [o.kind + '_temp']: o.temp, [o.kind + '_time']: nowS(), [o.kind + '_step']: o.step, [o.kind + '_next']: next != null ? next : x })
  M.flow_test = Object.assign({}, M.flow_test, { results, defaults, now: Object.assign({}, o, { state: 'picked', pick: x, again, next }) })
}
// A head that is not in its dock
function dockAnswer(a) { M.head_dock_check = Object.assign({}, M.head_dock_check, { state: '', missing: [] }); if (a === 'cancel') endPrint('cancelled') }

// The nozzle fan test, with the words of the real add-on. bad: heads whose fan does not start well
let FANS_AT = null, PUSH = 0
function fanTest(bad) {
  const at = p => () => { FANS_AT = p / 100; M.nozzle_fans = Object.assign({}, M.nozzle_fans, { testing: p ? 'Fans at ' + p + '%' : 'Waiting until the fans stand still', test_part: 1 - i++ / 10 < 0 ? 1 : i / 10, result: { ok: null, text: '' } }) }; let i = 0
  const text = 'The fan test is done' + (bad.length ? ', ' + bad.length + ' of 7 fans failed' : '') + '\n' + [0, 1, 2, 3, 4, 5, 6].map(n => 'T' + n + ': ' + (bad.includes(n) ? "didn't start well at 35%. It stays at its normal speed until a restart" : 14900 + n * 37 + ' RPM at 100%, lowest speed 35%')).join('\n')
  sequence([...[100, 85, 70, 60, 50, 45, 40, 35, 0].map(p => [2, at(p)]), [2, at(35)], [0, () => {
    FANS_AT = null; const low = {}; for (let n = 0; n < 7; n++) if (!bad.includes(n)) low['T' + n] = .35
    M.nozzle_fans = Object.assign({}, M.nozzle_fans, { testing: '', test_part: null, lowest: low, result: { ok: !bad.length, text } }); say('// ' + text.replace(/\n/g, '\n// ')) }]])
}

// filament
function filamentJob(list, type) {
  const load = type === 'Load', map = load ? 'MaterialIn' : 'MaterialOut'; tweak('MaterialChangedState', { start_material_changed: true }); let steps = []
  list.forEach((n, i) => {
    const max = MAPS['PrinterHeat' + n].peek().temperature_max, names = load ? ['Getting T' + n, 'Heating', 'Feeding filament', 'Pushing out old filament', 'Finishing'] : ['Getting T' + n, 'Heating', 'Extrude and retract', 'Pulling out of the head', 'Winding back', 'Finishing']
    const IDS = load ? ['change', 'heat', 'feed', 'purge', 'finish'] : ['change', 'heat', 'shape', 'pull', 'rewind', 'finish']
    if (!n) { for (const x of ['change', 'rewind']) { const j = IDS.indexOf(x); if (j >= 0) { IDS.splice(j, 1); names.splice(j, 1) } } }
    const st = k => { const t = nowS(); const ids = names.map((x, j) => ({ id: IDS[j], title: x, seconds: j < k ? (F_T[j] = F_T[j] || 6) : null })); M.filament_steps = Object.assign({}, M.filament_steps, { active: true, head: n, steps: ids, kind: load ? 'load' : 'unload', stage: IDS[k], distance: { feed: 0, pull: 0, rewind: 90 }[IDS[k]] ?? null, total: { feed: 700, pull: 1150, rewind: 1150 }[IDS[k]] ?? null, percent: 100 * k / names.length, seconds_left: (names.length - k) * 8 }); M.load_steps = { active: true, stage: Math.min(3, k), text: names[k], percent: null } }
    const F_T = {}
    steps.push([.2, () => { put(map, { current_toolhead: 'T' + n, start_material_changed: true }); st(0) }], ...(i ? [] : needHome()), ...(n ? selectSteps(n) : []), [0, () => { st(n ? 1 : 0) }], ...heatSteps(n, max))
    names.slice(n ? 2 : 1).forEach((x, j) => steps.push([/Finishing/.test(x) ? 2 : 6, () => { st(j + (n ? 2 : 1)); setMsg((load ? 'Loading' : 'Unloading') + ' T' + n); if (/Winding/.test(x)) M.auxiliary_feed.unloading = true }]))
    steps.push([0, () => { heaterOf(n).target = 0; M.auxiliary_feed.unloading = false; if (n) M['gcode_macro _HEAD_LOADED'] = Object.assign({}, M['gcode_macro _HEAD_LOADED'], { ['t' + n]: load ? 1 : 0 }); else { M['gcode_button nozzle_pla'] = { state: load ? 'PRESSED' : 'RELEASED' }; M['gcode_macro _HEAD_LOADED'] = Object.assign({}, M['gcode_macro _HEAD_LOADED'], { t0_fed: load ? 1 : 0 }) } }])
  })
  sequence(steps, () => { endJob(); hold(() => client.filamentProcessSucceed()); if (!load) pullSoon(UI.jobLoaded.length ? UI.jobLoaded.slice() : list) })
}
function endJob() { M.filament_steps = Object.assign({}, M.filament_steps, { active: false, steps: [] }); M.load_steps = { active: false }; M.auxiliary_feed.unloading = false; tweak('MaterialChangedState', { start_material_changed: false }) }
function stopFilament() { if (!MAPS.MaterialChangedState.peek().start_material_changed || STOPPING) return; STOPPING = true; setTimeout(() => { STOPPING = false; RUN = null; busyNow(false); setMsg(''); M.quick_home.homing = null; for (let n = 0; n < 7; n++) heaterOf(n).target = 0; endJob(); hold(() => client.filamentProcessStop()) }, 1200) }
let STOPPING = false

// a print
const PRINT_STEPS = ['Homing', 'Heating the bed', 'Checking the bed shape', 'Heating T0', 'Cleaning the nozzles', 'Purging all heads', 'Printing the first line']
let PRINT = null
function startPrint(j, bed = 55) {
  PRINT = { j, t: 0, step: 0, p: 0 }
  Object.assign(M.print_stats, { state: 'printing', filename: j.path, total_duration: 0, print_duration: 0, filament_used: 0, message: '' }); M.heater_bed.target = bed; busyNow(true); M.display_status = { message: '', progress: 0 }
  SKIP_WAIT = 2500; M.exclude_object = { objects: OUTLINES(), excluded_objects: [], current_object: 'Boat_ID_1_COPY_0' }; M.skip_object = { fits: true, can_skip: true, labelled: true, skipped: 0, left: 4 }
  put('JobGcodeData', { name: j.path, png_path: thumbOf(j.pic) }); tweak('DeviceStates', { print_status: 1, webhooks_state: 'printing' }); stepPrint(0)
}
function stepPrint(k) { PRINT.step = k; const t = [4, 6, 6, 5, 5, 5, 3]; M.print_start = Object.assign({}, M.print_start, { stage: k < 7 ? (k + 1) + ' of 7: ' + (k === 1 ? 'Heating the bed, cleaning T0' : PRINT_STEPS[k]) : '', steps: PRINT_STEPS.map((title, i) => ({ id: 's' + i, title, seconds: i < k ? [16, 74, 41, 38, 33, 52, 8][i] : null })) }); PRINT.left = t[k] || 0
  if (k === 0) M.quick_home.homing = null; if (k === 3) M.extruder.target = 220; if (k === 1) M.toolhead.homed_axes = 'xyz'; if (k === 5) for (let n = 1; n < 6; n++) heaterOf(n).target = PRINT.j.g[n] ? 220 : 0
  if (k === 7) { M.print_start.stage = ''; M.print_stats.filament_used = 200; M.print_stats.total_duration = 262; M.toolhead.homed_axes = 'xyz' } }
function printTick(dt) {
  const s = M.print_stats, p = PRINT; if (!p || s.state !== 'printing') return
  if (p.step < 7) { s.total_duration += dt * 6; p.left -= dt; if (p.left <= 0) stepPrint(p.step + 1); return }
  p.p = Math.min(1, p.p + dt / 600); const tot = p.j.h * 3600; s.print_duration = p.p * tot; s.total_duration = 262 + p.p * tot; s.filament_used = 200 + p.p * p.j.g.reduce((a, b) => a + b, 0) * 334; liveNow()
  M.display_status = { message: '', progress: p.p }; M.virtual_sdcard = { progress: p.p * .98 }      // the place in the file is not the slicer's progress
  const used = p.j.g.map((g, i) => g ? i : -1).filter(i => i >= 0), k = Math.floor(nowS() / 40) % used.length, n = used[k], nx = used[(k + 1) % used.length]; if (ACTIVE() !== n) headOn(n)
  for (const i of used) heaterOf(i).target = i === n || i === nx ? 220 : 160
  const lay = Math.max(1, Math.ceil(p.p * p.j.layers)); M.gcode_move.gcode_position = [150, 140, lay * p.j.high, 0]; M['fan_generic fan' + (n ? 1 : 0)] = { speed: .6 }
  M.print_ahead = Object.assign({}, M.print_ahead, { state: 'ready', layer: lay, layers: p.j.layers, next_head: used.length > 1 ? nx : null, next_in: 40 - nowS() % 40, changes_left: used.length > 1 ? Math.floor((1 - p.p) * tot / 40) : 0, time_left: (1 - p.p) * tot, needs: p.j.g.map(g => g * (1 - p.p)), low: p.j.g.map((g, i) => g * (1 - p.p) > (M.print_ahead.spools[i] ?? 1e9) ? i : -1).filter(i => i >= 0) })
  if (M.print_ahead.pause_at && lay >= M.print_ahead.pause_at) { M.print_ahead.pause_at = null; pausePrint('Paused before layer ' + lay + '. Press Resume to continue.') }
  if (p.p >= 1) endPrint('complete')
}
function pausePrint(m) { M.print_stats.state = 'paused'; M.motion_report = Object.assign({}, M.motion_report, { live_velocity: 0, live_extruder_velocity: 0 }); M.display_status = { message: m || 'Paused', progress: M.display_status.progress }; busyNow(false); tweak('DeviceStates', { print_status: 2, webhooks_state: 'paused' }) }
function resumePrint() { M.print_stats.state = 'printing'; M.display_status = { message: '', progress: M.display_status.progress }; busyNow(true); tweak('DeviceStates', { print_status: 1, webhooks_state: 'printing' }); hold(() => client.resumePrintResult('ok')) }
function endPrint(how) { const o = M.flow_test.now; if (o.state === 'printing') setTimeout(() => hold(() => { M.flow_test = Object.assign({}, M.flow_test, { now: Object.assign({}, o, { state: how === 'complete' ? 'pick' : 'cancelled' }) }) }), 400); M.print_stats.state = how; busyNow(false); M.display_status = { message: '', progress: how === 'complete' ? 1 : 0 }; M.print_start = Object.assign({}, M.print_start, { stage: '', steps: [] }); M.print_ahead = Object.assign({}, M.print_ahead, { state: 'idle', needs: [], low: [], next_head: null }); for (let n = 0; n < 7; n++) heaterOf(n).target = 0; M.heater_bed.target = 0; M['fan_generic fan0'] = M['fan_generic fan1'] = { speed: 0 }; tweak('DeviceStates', { print_status: how === 'complete' ? 4 : 0, webhooks_state: 'ready' }); PRINT = null; if (host.currentPageIndex === 16) hold(() => host.handlePageSwitch(1, 1)) }

// time goes on
let LAST = performance.now()
let SLOWUP = 28
let WARMS = 0      // examples: toolhead 0 heats or cools again and again, degrees for each second
function tick() {
  const t = performance.now(), dt = Math.min(1, (t - LAST) / 1000); LAST = t
  const go = (h, up, down) => { if (!h) return; const g = h.target > 0 ? h.target : 21; if (h.temperature < g) h.temperature = Math.min(g, h.temperature + up * dt); else h.temperature = Math.max(g, h.temperature - down * dt) }
  for (let n = 0; n < 7; n++) { if (WARMS && n === 0) { const e = M.extruder; e.temperature += WARMS * dt; if (Math.abs(e.temperature - e.target) < 3) e.temperature = WARMS > 0 ? 120 : 190 } else go(heaterOf(n), SLOWUP, 6); { const f = M['heater_fan ' + (n ? 'Nozzle_fan_' + n : 'extruder_fan')], hot = heaterOf(n).temperature > 50; f.speed = FANS_AT ?? (hot ? .35 : 0); f.rpm = f.speed ? Math.round(14900 * f.speed + n * 31 + Math.sin(nowS() * 2 + n) * 20) : 0 } }
  go(M.heater_bed, 4, 1); const c = MAPS.Cavity.peek(); if (c.target_temp > 0 && c.current_temp < c.target_temp) tweak('Cavity', { current_temp: Math.min(c.target_temp, c.current_temp + 2 * dt) })
  if (RUN) { RUN.left -= dt; if (RUN.left <= 0 || (RUN.until && RUN.until())) advance() }
  const fs = M.filament_steps; if (fs.active && fs.distance != null) M.filament_steps = Object.assign({}, fs, { distance: Math.min(fs.total, Math.round(fs.distance + dt * 90)) })
  M.motion_report = Object.assign({}, M.motion_report, { live_extruder_velocity: !fs.active ? PUSH : fs.stage === 'purge' ? 5 : fs.stage === 'shape' ? -20 : 0 })
  printTick(dt); calTick(dt)
}

// Sovol's calibration, which our page drives
// Sovol's guide that heats the nozzles for cleaning, quicker than the real one
class Guide extends QObj {
  constructor(cal) {
    super(); this.cal = cal; const f = this.flow = new QObj(); f.$signal('runNodePro', ['nodeId']); f.$signal('nodeProComplete'); f.$signal('nodeProError'); f.$signal('nodeProTimeout'); this.contentData = [f]
    const stop = () => { this.turn = (this.turn || 0) + 1 }
    f.stopNodeFlow = stop
    f.startNodeFlow = () => { stop(); const me = this.turn, l = [[1, 4000], [2, 2500], [4, 2500], [7, 3500, [0, 1, 2]], [8, 3500, [3, 4]], [9, 4500, [5, 6]]]
      const go = i => { if (this.turn !== me) return; if (i === l.length) { hold(() => { this.startNozzleClear = false; this.nozzleClearProcessDone = true; f.nodeProComplete() }); return }
        for (const n of l[i][2] || []) heaterOf(n).target = 130
        if (l[i][0] === 1) M.toolhead.homed_axes = 'xyz'
        hold(() => f.runNodePro(l[i][0])); setTimeout(() => go(i + 1), l[i][1]) }
      setTimeout(() => go(0), 300) }
  }
  startClear() {} quitNozzleClear() { for (let n = 0; n < 7; n++) heaterOf(n).target = 0; this.nozzleClearProcessDone = false }
  startCalibration() { this.quitNozzleClear(); this.cal.startCalibrationOperate() } open() {} }
props(Guide, { startNozzleClear: ['bool', false], nozzleClearProcessDone: ['bool', false], doneEddyCalibration: ['bool', false] })
class Cal extends QObj { constructor() { super(); this.opt_calibration = new Set(); this.$flow = new QObj(); this.$flow.$signal('runNodePro', ['n']); this.$flow.$signal('nodeProComplete'); this.guide = new Guide(this); this.data = [this.$flow, this.guide]; this.children = [] }
  startCalibrationOperate() { const l = [[0, 0], [1, 2], [2, 3], [3, 4], [4, 5], [5, 6]].filter(x => this.opt_calibration.has(x[0])); CALRUN = { l, i: -1, left: 0 }; this.start_calibration = true } }
props(Cal, { start_calibration: ['bool', false], needHomeAxis: ['bool', false] })
let CALRUN = null
function calTick(dt) { const c = CALRUN; if (!c) return; c.left -= dt; if (c.left > 0 || RUN) return; c.i++
  while (c.i < c.l.length && !CAL.opt_calibration.has(c.l[c.i][0])) c.i++
  if (c.i >= c.l.length) { CALRUN = null; hold(() => { CAL.$flow.nodeProComplete(); CAL.start_calibration = false }); restart(); return }
  const id = c.l[c.i][1]; hold(() => CAL.$flow.runNodePro(id)); c.left = 1
  const quiet = steps => { sequence(steps) }
  if (id === 6) quiet([...needHome(), ...scanSteps()]); else if (id === 5) quiet([...needHome(), ...[0, 1, 2, 3, 4, 5, 6].flatMap(n => [[3, () => { headOn(n); setMsg('Measuring T' + n) }]])]); else quiet([...needHome(), [CALRUN.l.length === 1 ? 25 : 7, () => setMsg(id === 3 ? 'Measuring vibration' : '')]]) }

// ---- the names that Sovol's program gives to the pages
class Client extends QObj { constructor() { super(); for (const s of ['promptMessageDialog', 'warningMessageDialog', 'filamentProcessSucceed', 'filamentProcessStop', 'klipperIsErrorShutdown', 'msgTransmitToQml', 'resumePrintResult', 'deviceStatesDataMapChanged', 'detectedPlrPrint', 'plrResumePrintResult', 'jamDetectionSetResult', 'memoryLogsClearMsg', 'memoryPictureClearMsg', 'memoryLogUploadMsg', 'otaNewVersionCheckResult', 'setXyzOffsetValuesResult', 'setChangeNozzlePosError', 'saveChangeNozzlePosResult', 'gcodeFileMsgUsbDiskAdd', 'gcodeFileMsgGcodesUpdate']) this.$signal(s, ['msg']) }
  get gcodeDataMap() { return { gcodes: JSON.stringify(MAPS.gcodes.get()) } } }
let client, host, CAL
function makeClient() {
  client = new Client(); const later = (f, ms = 700) => setTimeout(() => hold(f), ms)
  Object.assign(client, {
    sendGcode: s => script(s), sendGcodeP2P(s) { const id = ++RUN_ID; for (const l of s.split('\n')) if (l.trim()) say(l, 'command'); setTimeout(() => sequence(stepsOf(s), null, id), 60); return id },
    isFile: p => !!p, setLed: v => later(() => tweak('DeviceStates', { main_led_state: v }), 300), setTimelapseEnable: v => later(() => tweak('DeviceStates', { timelapse_enabled: v })), setTimezone: z => later(() => tweak('SysConfig', { timezone_min: z }), 200),
    setExtruderTemp: (n, t) => later(() => { heaterOf(+n).target = +t }, 400), setHeaterBedTemp: t => later(() => { M.heater_bed.target = +t }, 400), setCavityTemp: t => later(() => tweak('Cavity', { target_temp: +t }), 400),
    setNozzlesMapList: l => tweak('SaveVariables', { map_nozzles: l.slice() }), switchToolhead() {}, moveRelative(a, d) { const i = 'XYZ'.indexOf(a), p = M.gcode_move.gcode_position.slice(); p[i] = Math.max(0, p[i] + +d); M.gcode_move.gcode_position = p },
    setEditToolhead: t => put('EditPrinterHeat', Object.assign({}, MAPS['PrinterHeat' + t.slice(1)].peek())), setFilamentType: v => tweak('EditPrinterHeat', { filament_type: v }), setFilamentSupplier: v => tweak('EditPrinterHeat', { filament_supplier: v }), setFilamentColor: v => tweak('EditPrinterHeat', { filament_color: v }), setNozzleSize: v => tweak('EditPrinterHeat', { size: v }),
    updateToolheadFilamentParameter() { const e = MAPS.EditPrinterHeat.peek(); put('PrinterHeat' + e.name.slice(1), Object.assign({}, e, { temperature_max: { PLA: 220, PETG: 245, ABS: 255, ASA: 260, TPU: 225 }[e.filament_type] || 220 })) },
    setNozzleEnable: (n, on) => tweak('NozzleChanger', { ['active_nozzle_' + n]: on ? 1 : 0 }), fetchWiFiList() { later(() => tweak('WlanInfo', {}), 1500) }, setNetworksData: on => tweak('WlanInfo', { is_enable: on, is_connected: on }), requestConnectWiFi: s => later(() => { const w = MAPS.WlanInfo.peek(); tweak('WlanInfo', { wireless_ssid: s, network_list: w.network_list.map(o => Object.assign({}, o, { is_connected: o.ssid === s })) }) }, 1500),
    updateMaterialChangedStateData() {}, setMaterialActionArea() {}, setMaterialActionType() {}, checkAllFilamentSwitch(l) { const e = l.filter(n => n && !M.auxiliary_feed.switch_states[n - 1]); if (e.length) setTimeout(() => say('!! No filament in feeder ' + e.join(', ')), 0); return !e.length }, startFilamentChange: (l, t) => setTimeout(() => filamentJob(l, t), 50), stopFilamentChangeProcess: stopFilament, urgencyStopFilamentChangeProcess: stopFilament,
    updateJobGcodeData(name, path, png_path, time, weight) { client.$j = { name, path, png_path, time, weight } }, updateJobGcodeNozzleData(mode, head, used, type, color, nd, range) { put('JobGcodeData', Object.assign({}, client.$j, { mode, mode_head: head, fil_used: used, fil_type: type, fil_color: color, nozzle_diameter: .4, models_range: range })) },
    startPrint() { const p = String((MAPS.JobGcodeData.peek() || {}).path || '').replace(GC, ''); const j = (COPY && COPY.path === p ? COPY : null) || JOBS.find(x => x.path === p) || JOBS[0]; setTimeout(() => hold(() => printOrAsk(j)), 500) }, pausePrint: () => later(() => pausePrint()), resumePrint: () => later(resumePrint), cancelPrint: () => later(() => endPrint('cancelled'), 1200),
    isColorSimilar(a, b) { const x = rgbaOf(a), y = rgbaOf(b); return Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2]) < .25 }, usbGcodeCopyToLocal() {}, setlanguage: l => tweak('SysConfig', { languages: MAPS.SysConfig.peek().languages.map(x => ({ lang: x.lang, isChecked: x.lang === l })) }), setScreenSleep: n => tweak('ScreenSleep', { current_auto_sleep: n }),
    setPrivacyPolicy: v => tweak('UserInfo', { accept_policy: v ? 1 : 0 }), memoryLogClear: () => later(() => client.memoryLogsClearMsg('ok'), 1200), memoryPictureClear: () => later(() => client.memoryPictureClearMsg('ok'), 1200), setLogsUploadProgress: v => tweak('SysConfig', { logs_upload_progress: v }), memoryLogUpload() { [20, 60, 90].forEach((p, i) => later(() => tweak('SysConfig', { logs_upload_progress: p }), 500 * i)); later(() => client.memoryLogUploadMsg('ok'), 1800) },
    startOtaNewVersionCheck: () => later(() => client.otaNewVersionCheckResult('ok'), 1200), startBluetoothPairing() {}, systemServiceRestart: () => restart(), requestSetBacklight() {}, setSpaghettiDetectionSwitch: v => tweak('SaveVariables', { spaghetti: v }), setXyzOffsetValues: () => later(() => client.setXyzOffsetValuesResult('ok')), setChangeNozzlePosValues(t) { try { const o = JSON.parse(t.replace(/(\d): \{/g, '"$1": {')); const e = {}; for (const n in o) e['change_pos_t' + n] = [o[n].x, o[n].y]; tweak('ToolChanger', e) } catch (e) {} }, saveChangeNozzlePosValues: () => later(() => client.saveChangeNozzlePosResult('ok')), plrResumePrint(yes) { if (yes) later(() => { startPrint(JOBS[0]); stepPrint(6); PRINT.p = .42 }, 1500) }, restoreFactory() {}, gcodeFileRemove(p) { put('gcodes', { local_gcode: MAPS.gcodes.peek().local_gcode.filter(f => f.path !== p), usb_gcode: [] }) },
  })
}
class Host extends QObj { constructor() { super(); this.data = []; this.children = []; this.hist = [1, 1] }
  handlePageSwitch(bar, tag) { this.lastNavigaBarIndex = this.navigaBarIndex; this.lastCurrentPageIndex = this.currentPageIndex; hold(() => { this.navigaBarIndex = bar; this.currentPageIndex = tag }) }
  lastPageMemory() { this.lastNavigaBarIndex = this.navigaBarIndex; this.lastCurrentPageIndex = this.currentPageIndex } setShowPrintPageFlag() {} getDialogOpen(o) { if (o && o.layout === 10) firmRun() } }
props(Host, { visible: ['bool', true], currentPageIndex: ['int', 1], navigaBarIndex: ['int', 1], lastCurrentPageIndex: ['int', 1], lastNavigaBarIndex: ['int', 1], isError: ['bool', false] })

// ---- Moonraker's answers
let PAST = false
function pastJobs() { return ['completed', 'cancelled', 'completed', 'error', 'completed', 'klippy_shutdown', 'completed'].map((st, i) => { const j = JOBS.concat(MORE)[i], whole = 14000, used = st === 'completed' ? whole : 5200; return { filename: j.path, status: st, start_time: nowS() - i * 71000 - 14000, end_time: nowS() - i * 71000 - 6000, total_duration: j.h * 3600 * used / whole, print_duration: j.h * 3400 * used / whole, filament_used: used, exists: true, metadata: { filament_total: whole, filament_weight_total: 42 } } }) }
function history() { return [JOBS[0], TESTS.flow, TESTS.k, JOBS[1]].map((j, i) => ({ filename: j.path, status: ['completed', 'completed', 'cancelled', 'completed'][i], start_time: nowS() - j.ago * 1.2 - 4000, total_duration: j.h * 3600 * (i === 2 ? .2 : 1), print_duration: j.h * 3400, exists: true, metadata: { first_layer_bed_temp: 55, thumbnails: j.pic ? [{ width: 300, relative_path: '.thumbs/' + j.pic + '.png' }] : [] } })) }
function answer(way, path, body) {
  if (SILENT) return { status: 503 }
  const ok = r => ({ status: 200, text: JSON.stringify({ result: r }) })
  if (path.startsWith('/printer/objects/query')) { const out = {}; for (const q of path.split('?')[1].split('&')) { const k = decodeURIComponent(q.split('=')[0]); if (M[k] !== undefined) out[k] = M[k] } return ok({ status: out }) }
  if (path.startsWith('/server/database/item')) { if (way === 'POST') { DB[body.key] = body.value; return ok({}) } const k = /key=(\w+)/.exec(path); return ok({ value: k ? DB[k[1]] ?? null : Object.assign({}, DB) }) }
  if (path.startsWith('/server/m1d_update/')) return modAnswer(path.split('/')[3], ok, body || {})
  if (path.startsWith('/server/gcode_store')) return ok({ gcode_store: STORE.slice(-(+/count=(\d+)/.exec(path)[1])) })
  if (path.startsWith('/printer/gcode/script') && /^COLD_PULL/.test(body.script)) { const m = /HEAD=(\d) TYPE=(\w+)/.exec(body.script), c = M.cold_pull.can[+m[1]]; say(body.script, 'command'); if (!c.ok || window.COLDNO) return { status: 400, text: JSON.stringify({ error: { message: window.COLDNO || c.why } }) }; hold(() => coldGo(+m[1], m[2])); return ok('ok') }
  if (path.startsWith('/printer/filament_steps/stop') && COLDRUN) { M.cold_pull = Object.assign({}, M.cold_pull, { stopping: true }); window.COLDSTOP = (window.COLDSTOP || 0) + 1; return ok({}) }
  if (path.startsWith('/server/history/list')) return ok({ jobs: PAST && /order=desc/.test(path) ? pastJobs() : /order=asc/.test(path) ? [{ start_time: nowS() - 6 * day, filament_used: 210000, metadata: { filament_total: 11501, filament_weight_total: 34.58 } }] : history() })
  if (path.startsWith('/server/history/totals')) return ok({ job_totals: { total_print_time: STATS1 ? 75600 : 763200, total_jobs: STATS1 ? 35 : 48, total_filament_used: 210000, longest_print: STATS1 ? 20340 : 41000 } })
  if (path.startsWith('/server/files/metadata')) { const f = decodeURIComponent(path.split('filename=')[1]), j = JOBS.find(x => x.path === f) || JOBS[0]; return ok({ estimated_time: j.h * 3600, layer_count: j.layers, layer_height: j.high, object_height: +(j.layers * j.high).toFixed(2), first_layer_height: .2, thumbnails: j.pic ? [{ width: 300, relative_path: '.thumbs/' + j.pic + '.png' }] : [] }) }
  if (path.startsWith('/server/files/list')) return ok(JOBS.map(j => ({ path: j.path, modified: nowS() - j.ago })))
  if (path.startsWith('/server/files/directory')) return ok({ disk_usage: { total: 28e9, used: 21.4e9, free: 6.6e9 } })
  if (path.startsWith('/server/files/gcodes/')) { const f = decodeURIComponent(path.replace('/server/files/gcodes/', '')), j = JOBS.find(x => x.path === f); return j ? { status: 206, text: '\n_T_INNER T=' + Math.max(0, j.g.findIndex(x => x > 0)) + ' MAP=0\n; filament used [g] = ' + j.g.join(', ') + '\n; filament used [mm] = ' + j.g.map(x => x * 334).join(', ') + '\n; filament_map = 1,2,3,4,5,6,7\n' } : { status: 404 } }
  if (path.startsWith('/server/temperature_store')) return ok(Object.assign({ extruder: { temperatures: trail(0) }, heater_bed: { temperatures: Array.from({ length: 1200 }, (_, i) => 20 + i * .001) } }, Object.fromEntries([1, 2, 3, 4, 5, 6].map(n => ['heater_generic Nozzle_' + n, { temperatures: trail(n) }]))))
  if (path.startsWith('/printer/objects/list')) return ok({ objects: ['mcu', 'mcu main_mcu', 'mcu extruder_mcu', 'gcode'] })
  if (path.startsWith('/machine/proc_stats')) return ok({ system_cpu_usage: { cpu: 9 + Math.random() * 3 }, system_memory: { total: 2e6, available: 1.1e6, used: 830000 }, system_uptime: 11520 })
  if (path.startsWith('/machine/system_info')) return ok({ system_info: { network: { wlan0: { ip_addresses: [{ family: 'ipv4', address: '192.0.2.20', is_link_local: false }] } } } })
  if (path.startsWith('/printer/gcode/help')) return ok(HELP)
  if (path.startsWith('/printer/gcode/script')) { script(body.script); return ok('ok') }
  if (path.startsWith('/printer/emergency_stop')) { stopAll('Shutdown due to webhooks request'); return ok('ok') }
  if (path.startsWith('/printer/print_start/bed_shape_stop')) { stopShape(); return ok({ stopping: true }) }
  if (path.startsWith('/printer/print_start/bed_map')) { const t = +/bed(?::float)?=([\d.]+)/.exec(path)[1], x = M.print_start.maps.find(x => Math.abs(x.bed - t) < 1.1); return ok(x ? { bed: x.bed, time: x.time, checks: x.checks, kept: !!x.kept, points: bedMap(x.bed), in_use: x.bed === 55 } : {}) }
  if (path.startsWith('/printer/quick_light')) { tweak('DeviceStates', { main_led_state: body.on ? 1 : 0 }); return ok({}) }
  if (path.startsWith('/printer/phase_correction/stop')) { RUN = null; busyNow(false); M.phase_correction = { job: null, last_job: { time: nowS(), ok: false, stopped: true, text: '' } }; return ok({}) }
  if (path.startsWith('/printer/test_run/stop')) { stopTest(); return ok({ stopping: true }) }
  if (path.startsWith('/printer/steady_zero/answer')) { brushAnswer((body || {}).answer || 'cancel'); return ok({}) }
  if (path.startsWith('/printer/filament_steps/stop')) { stopFilament(); return ok({}) }
  if (path.startsWith('/printer/head_dock_check/answer')) { setTimeout(() => hold(() => dockAnswer(body.answer)), 900); return ok({ accepted: true }) }
  if (path.startsWith('/printer/bed_check/answer')) { if (M.bed_check.version === 2) { if (body.question !== M.bed_check.question) return { status: 400 }; setTimeout(() => hold(() => bedAnswer2(body.answer)), 300); return ok({}) } bedAnswer(body.answer); return ok({}) }
  if (path.startsWith('/machine/reboot') || path.startsWith('/machine/shutdown')) { setTimeout(() => { SILENT = true; setTimeout(() => { SILENT = false; restart() }, 9000) }, 600); return ok({}) }
  return ok({})
}
// ---- the update of M1D Unleashed. The versions and the changes are examples
const MODNEWS = ['Example: load and unload are faster', 'Example: new page for the bed mesh', 'Example: a missing toolhead is found before the print starts', 'Example: corrects the time left of a print with many colours', 'Example: smaller corrections on the touchscreen']
const MODSTEPS = [['download', 'Download'], ['check', 'Check the file'], ['save', 'Save the old version'], ['install', 'Install'], ['klipper', 'Restart the printer software'], ['screen', 'Restart the screen']]
let MOD = {}, modTimer = 0
function modSet(more, run) { clearInterval(modTimer); MOD = Object.assign({ installed: '0.1.0', newest: '0.2.0', fresh: true, changes: MODNEWS, size: 8e6, checked: nowS(), checking: false, problem: '', why: '', steps: MODSTEPS, run: null, auto: false, autoFrom: 0, autoNote: '', soon: 0 }, more || {}); if (MOD.soon) { let left = MOD.soon; modTimer = setInterval(() => { left = left > 1 ? left - 1 : 60; MOD = Object.assign({}, MOD, { soon: left }) }, 1000) } if (run) MOD.run = Object.assign({ id: '1', state: 'working', step: 'download', share: 0, text: '', from: '0.1.0', to: '0.2.0', back: false }, run) }
function modRun() {
  const was = { installed: MOD.installed, newest: MOD.newest, firmware: MOD.firmware, auto: MOD.auto }; modSet(Object.assign({}, was, { fresh: false }), { from: was.installed, to: was.newest }); let t = 0; const ends = [5, 7, 9, 13, 22, 27]
  modTimer = setInterval(() => { t += .5; const i = ends.findIndex(e => t < e); if (i < 0) { modSet(Object.assign({}, was, { installed: was.newest, fresh: false }), { state: 'done', from: was.installed, to: was.newest }); return } MOD.run = Object.assign({}, MOD.run, { step: MODSTEPS[i][0], share: i ? 0 : t / 5 }) }, 500)
}
// ---- around a firmware update by Sovol. Firmware 187 and version 0.3.0 are examples
const FIRMSTEPS = [['save', 'Back up the settings'], ['download', 'Get M1D Unleashed'], ['firmware', 'Install the firmware'], ['install', 'Put M1D Unleashed back'], ['klipper', 'Restart the printer software'], ['screen', 'Restart the screen']]
const NEXTFIRM = fits => { M.upgrade_backup = { state: 'done', time: nowS() - 90000, text: '', usb: 'none', stick: true }; if (fits !== null) tweak('OtaInfo', { have_latest: true, current_version: '186_10_1001', latest_version: '187_10_1001', description_1: 'Pretend notes for this copy.<br>Corrects small faults.' }); else tweak('OtaInfo', { have_latest: false, current_version: '186_10_1001', latest_version: '186_10_1001' }) }
const firmSet = (fits, run, more) => { NEXTFIRM(fits); modSet(Object.assign({ installed: '0.2.0', newest: fits ? '0.3.0' : '0.2.0', fresh: false, auto: true, firmware: { now: '186', fits: Object.assign({ 186: '0.2.0' }, fits ? { 187: '0.3.0' } : {}), plan: !!run } }, run ? { steps: FIRMSTEPS } : {}, more || {}), run) }
const firmBack = () => { firmSet(true, { id: '9', kind: 'return', state: 'done', to: '0.3.0', firmware: '187', measure: [], sections: ['simplyprint'] }, { installed: '0.3.0', firmware: { now: '187', fits: { 186: '0.3.0', 187: '0.3.0' }, plan: false } }); tweak('OtaInfo', { have_latest: false, current_version: '187_10_1001', latest_version: '187_10_1001' }) }
function firmReady() { const fits = !!MOD.firmware.fits[187]; firmSet(fits, { id: String(Date.now()), kind: 'ready', step: 'save', to: '187', firmware: '187' }); let t = 0
  modTimer = setInterval(() => { t += .5; if (t < 4) return; if (fits && t < 9) { MOD.run = Object.assign({}, MOD.run, { step: 'download', share: (t - 4) / 5 }); return } clearInterval(modTimer); MOD.run = Object.assign({}, MOD.run, { step: 'firmware', state: 'done' }) }, 500) }
// Sovol's update, and what comes after it. Here it takes seconds
function firmRun() { const fits = !!((MOD.firmware || {}).fits || {})[187]; clearInterval(modTimer); let t = 0; UI.demoUpdate = 3; modTimer = setInterval(() => { t++; if (t === 4) UI.demoUpdate = 5; if (t === 10) { clearInterval(modTimer); UI.demoUpdate = 0; if (fits) firmBack(); else UI.demoUpdate = 7 } }, 1000) }
function modAnswer(what, ok, body = {}) {
  if (what === 'status') { if (!MOD.steps) modSet({ newest: '0.1.0', fresh: false }); const busy = M.print_stats.state === 'printing' || M.print_stats.state === 'paused' || (M.idle_timeout || {}).state === 'Printing'; return ok(Object.assign({}, MOD, { why: busy ? 'Unavailable while printer is operating' : MOD.why })) }
  if (what === 'check') { MOD = Object.assign({}, MOD, { checking: true }); setTimeout(() => { MOD = Object.assign({}, MOD, { checking: false, checked: nowS() }) }, 2500) }
  if (what === 'install') modRun()
  if (what === 'firmware') firmReady()
  if (what === 'auto') MOD = Object.assign({}, MOD, { auto: body.on === true, autoNote: '', autoFrom: 0 })
  if (what === 'later') { clearInterval(modTimer); MOD = Object.assign({}, MOD, { soon: 0, autoFrom: nowS() + 86400 }) }
  if (what === 'clear') MOD = Object.assign({}, MOD, { run: null })
  return ok('ok')
}
const TRAILS = {}; const trail = n => { const a = TRAILS[n] || (TRAILS[n] = Array(1200).fill(21)); a.push(heaterOf(n).temperature); if (a.length > 1200) a.shift(); return a.slice() }
let SILENT = false
// Foreign Object Detection, version 2: pretend answers and pictures
let BL = { mode: 'learning', answers: 14, needed: 30, always_ask: false }, BQ = 100
const bedPut = (more, l) => { if (l) BL = Object.assign({}, BL, l); M.bed_check = Object.assign({ version: 2, state: 'idle', guess: 'clear', question: BQ, kind: 'clear', photo: null, error: null, spots: [], calibration: null, asked_at: nowS(), learning: BL }, more) }
const SPOT = [[0.384, 0.389, .1, .15]]
const bedAsk = (kind, thing, l, more) => { BQ++; bedPut(Object.assign({ state: 'asking', kind, guess: thing ? 'object' : 'clear', photo: (thing ? 'look-part' : 'look-clear') + '.svg?' + BQ, spots: thing ? SPOT : [] }, more || {}), l) }
const bedStep = (n, waits) => { BQ++; bedPut({ state: 'calibrating', calibration: { step: n, steps: 5, text: '', waits } }) }
const soonDo = (f, t) => setTimeout(() => hold(f), t)
// With the check on, the printer asks before a print
let BED_JOB = null
const printOrAsk = j => { if (M.bed_check.version === 2 && (BL.mode === 'learning' || BL.mode === 'ready' && BL.always_ask)) { BED_JOB = j; bedPut({ state: 'looking' }); soonDo(() => bedAsk('clear', false), 2500) } else startPrint(j) }
function bedCommand(l) {
  const v = k => (new RegExp(k + '=(\\d)').exec(l) || [])[1]
  if (v('ENABLE')) bedPut({}, { mode: v('ENABLE') === '0' ? 'off' : BL.answers >= 30 ? 'ready' : 'learning' })
  if (v('ALWAYS_ASK')) bedPut({}, { always_ask: v('ALWAYS_ASK') === '1' })
  if (v('FORGET')) bedPut({}, { mode: 'learning', answers: 0 })
  if (v('CALIBRATE')) bedStep(1, true)
}
function bedAnswer2(a) {
  const b = M.bed_check
  if (b.state === 'calibrating') { if (a === 'stop') { bedPut({}); return } const n = b.calibration.step; bedStep(n, false); soonDo(() => { if (n < 5) bedStep(n + 1, true); else bedPut({}) }, 1500); return }
  if (a === 'stop') { BED_JOB = null; bedPut({}); return }
  if (a === 'done') { bedPut({ state: 'looking', kind: 'remove', guess: 'object', photo: b.photo, spots: b.spots }); soonDo(() => bedAsk('clear', false), 1500); return }
  if (a === 'object') { bedAsk('remove', b.guess === 'object'); return }
  if (b.kind === 'clear' && b.guess === 'object') { bedAsk('again', true); return }
  bedPut({}, { answers: BL.answers + 1, mode: BL.answers + 1 >= BL.needed ? 'ready' : BL.mode }); const j = BED_JOB; BED_JOB = null; soonDo(() => { if (!PRINT && j) startPrint(j) }, 600)
}
function bedAnswer(a) { if (M.bed_check.state === 'learning') { if (RUN) RUN.steps = []; RUN.left = 1; const d = RUN.done; RUN.steps = [[0, () => { M.bed_check = Object.assign({}, M.bed_check, { state: 'idle' }) }]]; return } if (a === 'again') { M.bed_check = { state: 'looking', learned: true }; busyNow(true); setTimeout(() => { M.bed_check = Object.assign({}, BED, { question: ++BED.question }); }, 2500) } else { M.bed_check = { state: 'idle', learned: true }; if (a === 'stop' && PRINT) endPrint('cancelled') } }
let CAM_N = 0, camLast = false
const BED = { state: 'asking', question: 3, reason: 'object', chance: 78, photo: 'bed.svg', in_print: true, heads_cooled: true }
class Ask { constructor() { this.readyState = 0; this.status = 0; this.responseText = '' } open(w, u) { this.w = w; this.u = u.replace(/^http:\/\/127\.0\.0\.1:7125/, '') } setRequestHeader() {} abort() { this.dead = true }
  send(b) { setTimeout(() => { if (this.dead) return; const r = answer(this.w, this.u, b ? JSON.parse(b) : null); this.status = r.status; this.responseText = r.text || ''; this.readyState = 2; this.onreadystatechange && this.onreadystatechange(); if (this.dead) return; this.readyState = 4; this.onreadystatechange && this.onreadystatechange() }, 25) } }
Ask.DONE = 4; Ask.HEADERS_RECEIVED = 2; Ask.OPENED = 1

const homed = () => { M.toolhead.homed_axes = 'xyz'; M.gcode_move.gcode_position = [217, 210, 20, 0] }
// Toolhead 0 has no feeder. 0: empty, 1: past the first sensor, 2: in the head, 3: loaded. On its page, a click on the picture pushes the filament
const headZero = k => { M['filament_switch_sensor nozzle_filament_0'] = Object.assign({}, M['filament_switch_sensor nozzle_filament_0'], { filament_detected: k > 0 }); M['gcode_button nozzle_pla'] = { state: k > 1 ? 'PRESSED' : 'RELEASED' }; M['gcode_macro _HEAD_LOADED'] = Object.assign({}, M['gcode_macro _HEAD_LOADED'], { t0_fed: k > 2 ? 1 : 0 }); DB.t0_loaded = k > 2; hold(() => { if (window.UI && !UI.$gone) UI.t0Kept = k > 2 }) }
const fillAll = () => { M.auxiliary_feed = Object.assign({}, M.auxiliary_feed, { switch_states: [true, true, true, true, true, true] }); M['gcode_macro _HEAD_LOADED'] = { t0_fed: 1, again_t0: 0, t1: 1, t2: 1, t3: 1, t4: 1, t5: 1, t6: 1 } }
// A skip starts when the printer has done its current movement. The last object always stays, as in skip_object.py
let SKIP_WAIT = 2500
const skipNow = n => { const e = M.exclude_object, gone = e.excluded_objects; if (gone.includes(n) || gone.length + 2 > e.objects.length) return; const l = gone.concat([n]), next = e.objects.find(o => !l.includes(o.name))
  M.exclude_object = Object.assign({}, e, { excluded_objects: l, current_object: e.current_object === n ? next.name : e.current_object }); M.skip_object = Object.assign({}, M.skip_object, { left: M.skip_object.left - 1, skipped: M.skip_object.skipped + 1 }) }
const running = (p, j = JOBS[0]) => { fillAll(); homed(); startPrint(j); stepPrint(7); PRINT.p = p; M.heater_bed.temperature = 55; for (let n = 0; n < 7; n++) if (j.g[n]) heaterOf(n).temperature = 190; printTick(.01) }
let PULLED = 0
let pullSoon = l => { if (UI.busy || UI.queue.length) { const me = window.STATE_NAME; setTimeout(() => { if (me === window.STATE_NAME) pullSoon(l) }, 1000); return } const key = ++PULLED; l.forEach((n, i) => setTimeout(() => { if (key !== PULLED) return
  if (n === 0) headZero(0); else M.auxiliary_feed = Object.assign({}, M.auxiliary_feed, { switch_states: M.auxiliary_feed.switch_states.map((v, k) => k === n - 1 ? false : v) }) }, 9000 + i * 1500)) }
let COLDRUN = null
const COLDF = { PLA: { hot: 220, solid: 45, pull: 90 }, PETG: { hot: 245, solid: 60, pull: 120 } }
const coldRest = last => { M.cold_pull = coldIdle(last) }
const coldIdle = last => ({ version: 1, active: false, head: null, type: null, stage: null, text: '', needs: null, stopping: false, try: null, steps: [], last: last || null, filaments: COLDF, not_with: { TPU: 'TPU stretches. Load PLA first' }, can: [0, 1, 2, 3, 4, 5, 6].map(i => ({ ok: i < 6, why: i < 6 ? null : 'There is no filament in T6. Load it first' })) })
function coldGo(n, type) {
  const v = COLDF[type] || COLDF.PLA, S = [['fetch', 'Fetch T' + n, 3], ['heat', 'Heat to ' + v.hot + ' \u00b0C', 10], ['cool', 'Cool to ' + v.solid + ' \u00b0C', 20], ['warm', 'Warm to ' + v.pull + ' \u00b0C', 4], ['pull', 'Pull the filament out', 5], n ? ['back', 'Wind the filament back', 8] : ['take_out', 'Take the filament out', 12]]
  const T0 = nowS(), all = S.reduce((a, x) => a + x[2], 0); busyNow(true); clearInterval(COLDRUN)
  const end = r => { clearInterval(COLDRUN); COLDRUN = null; busyNow(false); coldRest({ head: n, type, result: r, problem: null, tries: 1, seconds: Math.round(nowS() - T0) }) }
  const step = () => { let g = nowS() - T0, i = 0; const gone = g; while (i < S.length && g >= S[i][2]) g -= S[i++][2]; if (i >= S.length) return end('out'); if (M.cold_pull.stopping && i < 4) return end('stopped')
    const id = S[i][0], f = g / S[i][2], from = { heat: 26, cool: v.hot, warm: v.solid }[id], to = { fetch: v.hot, heat: v.hot, cool: v.solid }[id] || v.pull, quiet = id === 'fetch' || id === 'back' || id === 'take_out'
    M.cold_pull = Object.assign({}, M.cold_pull, { active: true, head: n, type, stage: id, text: S[i][1], needs: id === 'take_out' ? 'take_out' : null, temperature: Math.round(from === undefined ? (id === 'fetch' ? 26 : v.pull) : from + (to - from) * f), target: to, seconds_left: quiet ? null : S[i][2] - g, total_left: quiet ? null : all - gone - (n ? 0 : 12), try: 1, last: null, steps: S.map((x, k) => ({ id: x[0], title: x[1], state: k < i ? 'done' : k === i ? 'now' : 'next' })) }) }
  M.cold_pull = Object.assign({}, M.cold_pull, { stopping: false }); COLDRUN = setInterval(() => hold(step), 250); step()
}
// What the simulator starts with: some prints behind it, the newest version, the bed check off
function fillStart(version) {
  PAST = true; if (!JOBS.includes(MORE[0])) JOBS.push(...MORE); put('gcodes', { local_gcode: JOBS.map(fileRow), usb_gcode: [] })
  const l = STATS8(), per = {}; let all = 0; for (let n = 1; n < 7; n++) all += per['T' + n] = l.reduce((a, p) => a + p.real.per_head['T' + n], 0)
  M.head_change_stats = { prints: l, total: { prints: 8, changes: 4000, real_since: nowS() - 9 * day, real_changes: all, real_per_head: per } }
  firmSet(null, null, { installed: version, newest: version }); BED_JOB = null; bedPut({}, { mode: 'off', answers: 0, always_ask: false })
}
