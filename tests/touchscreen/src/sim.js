// One printer that goes on all the time: filament, prints and heat, with times like those of a real printer. The purge of toolheads 1 to 6 is an estimate.
const SIM = (() => {
  const FEED = [0, 1460, 1410, 1370, 1280, 1231, 1200]         // mm from the feeder to the sensor in the head, measured
  const NAMES_OF = { home: 'Homing', change: 'Changing head', heat: 'Heating', shape: 'Shaping the tip', cool: 'Cooling the tip', pull: 'Pulling out of the head', rewind: 'Winding back', feed: 'Feeding to the head', purge: 'Pushing filament through', finish: 'Finishing', dock: 'Putting the head in its dock' }
  // t0: 0 no filament, 1 at the first sensor, 2 in the toolhead. old: the end that an unload left there
  let t0, afs, queue, feeding, job, was = '', listeners = [], spools0 = null
  const fs = o => { M.filament_steps = Object.assign({}, M.filament_steps, o) }, said = o => { M['gcode_macro _HEAD_LOADED'] = Object.assign({}, M['gcode_macro _HEAD_LOADED'], o) }
  const opt = id => ((M.filament_steps.options || []).find(o => o.id === id) || {}).value
  const printing = () => !!PRINT && M.print_stats.state === 'printing'
  const loadedList = () => { const l = [], e = []; for (let n = 0; n < 7; n++) ((n ? afs[n].loaded : t0.at === 2) ? l : e).push('T' + n); return (l.length ? 'Loaded: ' + l.join(' ') : '') + (e.length ? (l.length ? ' | ' : '') + 'Empty: ' + e.join(' ') : '') }

  // What the printer's own programs say about the filament
  function tell() {
    const tube = n => { const c = afs[n]; if (!n || !c.there || c.loaded || c.loose || (job && job.head === n)) return null
      const state = c.back ? 'back' : feeding && feeding.n === n ? 'moving' : queue.includes(n) ? 'waiting' : c.at > 100 ? 'in_tube' : 'at_feeder'
      return { state, why: null, total: FEED[n] - 100, distance: state === 'waiting' ? null : Math.round(c.at) } }
    const all = [0, 1, 2, 3, 4, 5, 6]
    fs({ version: 12, at_nozzle: all.map(n => n ? afs[n].loaded : t0.loaded), loose: all.map(n => n ? afs[n].there && afs[n].loose : t0.old), tube: all.map(tube), can_go_back: all.map(n => { const x = tube(n); return !!x && /in_tube|at_feeder/.test(x.state) }), commands: ['FILAMENT_BACK', 'FILAMENT_AT_NOZZLE'],
      guess: all.map(n => n ? null : t0.inletOff ? { state: 'unknown', loaded: null, why: 'The end went past the inlet, and the sensor in the head still sees it' } : { state: t0.at === 0 ? 'empty' : t0.at === 1 ? 'at_inlet' : t0.loaded ? 'loaded' : t0.old ? 'old_end' : 'ready', loaded: t0.loaded, why: '' }), new_filament: feeding && feeding.far ? { head: feeding.n, distance: Math.round(afs[feeding.n].at - 100), total: feeding.to - 100 } : null })
    M.auxiliary_feed = Object.assign({}, M.auxiliary_feed, { switch_states: [1, 2, 3, 4, 5, 6].map(n => afs[n].there), prefeeding: !!feeding, active_prefeed_channel: feeding ? feeding.n : 0, selector_homed: true })
    M['filament_switch_sensor nozzle_filament_0'] = { filament_detected: t0.at > 0 && !t0.inletOff }; M['gcode_button nozzle_pla'] = { state: t0.at === 2 ? 'PRESSED' : 'RELEASED' }
    const now = JSON.stringify([t0, afs, queue, feeding && feeding.n, !!RUN, !!PRINT, job && job.head]); if (now !== was) { was = now; listeners.forEach(f => f()) }
  }

  // ---- movements
  homeSteps = () => {
    const at = (h, f) => () => { M.quick_home = Object.assign({}, M.quick_home, { homing: h }); if (f) f() }, out = m => !(M['manual_stepper ' + m] || {}).home_state, ready = m => { M['manual_stepper ' + m] = { home_state: true } }
    return [[1.5, () => { setMsg('Homing'); M.toolhead = Object.assign({}, M.toolhead, { homed_axes: '' }); at('xyz')() }], [7, at('y')], [5, at('x')], [out('extruder_z_stepper') ? 14 : .5, at('next')], [20, at('z', () => ready('extruder_z_stepper'))], [out('tool_changer_stepper') ? 3 : .3, at('next')],
      [3, () => { ready('tool_changer_stepper'); at(null)(); M.toolhead = Object.assign({}, M.toolhead, { homed_axes: 'xyz' }); M.gcode_move.gcode_position = [217, 210, 10, 0] }]]
  }
  const changeTime = () => { const s = M.head_change_speed; return (s.seconds || {})[s.level] || 4.2 }
  const plan = n => { M.nozzle_changer = Object.assign({}, M.nozzle_changer, { system_state: 'READY', plan_grab_target: n > 0, plan_target_id: n }) }
  selectSteps = n => n && M.nozzle_changer.current_nozzle_id !== n ? [[changeTime(), () => { plan(n); setMsg('') }], [.3, () => headOn(n)]] : [[1, () => {}], [0, () => headOn(n)]]
  heatSteps = (n, t) => [[600, () => { heaterOf(n).target = t; setMsg('Heating T' + n) }, () => heaterOf(n).temperature > t - .5]]
  const putAway = n => [[6, () => { stage('dock') }], [.3, () => { M.nozzle_changer = { current_nozzle_id: -1, has_nozzle_attached: false }; M.toolhead.extruder = 'extruder'; tweak('NozzleChanger', { current_nozzle_id: -1 }) }]]
  const first = sequence
  sequence = (steps, done, id) => {         // a second job waits for the first one
    if (feeding) stopFeed()
    if (RUN) { RUN.steps.push([0, () => setTimeout(() => sequence(steps, done, id), 0)]); return }
    first(steps, done, id)
  }

  // ---- loading and unloading
  function stage(id, seconds, total) {
    const t = nowS(); if (job.stage && job.stage !== id) job.took[job.stage] = (job.took[job.stage] || 0) + t - job.since
    if (job.stage !== id) job.since = t
    if (!job.order.includes(id)) job.order.push(id)
    Object.assign(job, { stage: id, from: t, lasts: seconds || 0, total: total || null }); follow()
  }
  function follow() {
    if (!job) return; const gone = nowS() - job.from, part = job.total ? Math.min(1, gone / job.lasts) : null, h = heaterOf(job.head), pc = part == null ? null : Math.min(99, Math.floor(100 * part))
    const at = job.order.indexOf(job.stage), head = job.head
    const text = job.stage === 'heat' ? `Heating T${head}, ${Math.round(h.temperature)} of ${h.target} °C` : job.stage === 'cool' ? `Cooling the tip, ${Math.round(h.temperature)} of ${h.target} °C` : job.stage === 'change' ? 'Fetching T' + head : NAMES_OF[job.stage] + (pc == null ? '' : ', ' + pc + '%')
    fs({ active: true, kind: job.kind, head, stage: job.stage, text, percent: pc, distance: part == null ? null : Math.round(part * job.total), total: job.total, seconds_left: null, temperature: Math.round(h.temperature), target: h.target, feeding: job.stage === 'feed', stopping: STOPPING, problem: null,
      steps: job.order.map((n, i) => ({ id: n, title: NAMES_OF[n], seconds: i < at ? Math.round(job.took[n] || 0) : null })) })
    M.load_steps = { active: true, stage: { home: 0, change: 0, heat: 1, shape: 1, cool: 1, feed: 2, purge: 2, pull: 2, rewind: 2 }[job.stage] ?? 3, text, percent: pc }
  }
  function ends(more) {
    const t = nowS(); job.took[job.stage] = (job.took[job.stage] || 0) + t - job.since
    const last = { kind: job.kind, head: job.head, seconds: Math.round(t - job.began), steps: job.order.map(n => ({ id: n, title: NAMES_OF[n], seconds: Math.round(job.took[n] || 0) })), stopped: false, problem: null, needs: null, ...more }
    job = null; fs({ active: false, kind: null, head: null, stage: null, text: '', percent: null, distance: null, total: null, feeding: false, stopping: false, steps: [], last }); M.load_steps = { active: false }
  }
  filamentJob = (list, type) => {
    const load = type === 'Load', map = load ? 'MaterialIn' : 'MaterialOut', steps = [], move = (id, s, mm, f) => [s, () => { if (f) f(); stage(id, s, mm) }]
    tweak('MaterialChangedState', { start_material_changed: true })
    list.forEach((n, i) => {
      const max = MAPS['PrinterHeat' + n].peek().temperature_max, h = () => heaterOf(n), c = afs[n]
      steps.push([.3, () => { put_(map, n); job = { head: n, kind: load ? 'load' : 'unload', began: nowS(), order: [], took: {} }; h().target = max; stage(i || !needHome().length ? 'change' : 'home') }])
      if (!i) steps.push(...needHome().map((s, k) => k ? s : [s[0], () => { s[1](); h().target = 140 }]), [0, () => { h().target = max; stage('change') }])
      steps.push(...(n ? selectSteps(n) : [[2, () => headOn(0)]]), [900, () => { stage('heat'); setMsg('') }, () => h().temperature >= max - .3], [2, () => {}])
      if (load) {
        const no = !n && (t0.old || t0.at < 2), far = n && c.at > 200, rest = n ? Math.max(250, FEED[n] - c.at) : 0
        if (n) steps.push([1, () => setMsg('Loading T' + n)], move('feed', far ? 9.5 : 9.5 + rest / 80, Math.round(rest)))
        steps.push(move('purge', n ? 22 : no ? 24 : 13.5, n ? 120 : no ? 160 : 90, () => setMsg('Loading T' + n)))
        steps.push([4.2, () => { stage('finish'); setMsg(''); if (n) { Object.assign(c, { loaded: true, loose: false, at: FEED[n] }); said({ ['t' + n]: 1, ['again_t' + n]: 0 }) } else if (!no) { t0.loaded = true; said({ t0: 1, t0_fed: 1, again_t0: 0 }) } }])
        if (n) steps.push([0, () => { h().target = 0 }], ...putAway(n))
        steps.push([.3, () => { h().target = 0; ends(no ? { needs: 'push' } : {}) }])
      } else {
        steps.push(move('shape', 9, null, () => setMsg('Unloading T' + n)), [400, () => { h().target = 160; if (job) job.fan = true; stage('cool') }, () => h().temperature <= 163.7], [4.8, () => { if (job) job.fan = false; stage('shape') }], move('pull', n ? 6 : 5.5))
        if (n) steps.push([7.5, () => { stage('rewind', 36, FEED[n]) }], [28.5, () => { M.auxiliary_feed = Object.assign({}, M.auxiliary_feed, { unloading: true }) }], [4, () => { M.auxiliary_feed = Object.assign({}, M.auxiliary_feed, { unloading: false }); Object.assign(c, { loaded: false, loose: c.there, at: 0 }); said({ ['t' + n]: 0 }) }], [4, () => { stage('finish'); setMsg('') }], [0, () => { h().target = 0 }], ...putAway(n))
        else steps.push([1, () => { t0.loaded = false; t0.old = t0.at === 2; said({ t0_fed: 0 }); stage('finish'); setMsg('') }])
        steps.push([.3, () => { h().target = 0; ends() }])
      }
    })
    sequence(steps, () => { hold(() => client.filamentProcessSucceed()); tweak('MaterialChangedState', { start_material_changed: false }); setTimeout(() => hold(() => client.filamentProcessStop()), 900) })
  }
  const put_ = (map, n) => put0(map, { current_toolhead: 'T' + n, start_material_changed: true })
  const put0 = window.put
  const cutJob = () => { const n = job ? job.head : -1, st = job && job.stage
    if (n > 0 && /feed|purge|pull|rewind/.test(st)) { Object.assign(afs[n], { loaded: false, loose: false, at: Math.round(FEED[n] * .6) }); said({ ['t' + n]: 0 }) }
    if (n === 0 && job.kind === 'unload' && /pull|finish/.test(st)) { t0.loaded = false; t0.old = t0.at === 2; said({ t0_fed: 0 }) } }
  stopFilament = () => {
    if (!MAPS.MaterialChangedState.peek().start_material_changed || STOPPING) return; STOPPING = true
    setTimeout(() => { STOPPING = false; RUN = null; busyNow(printing()); setMsg(''); M.quick_home = Object.assign({}, M.quick_home, { homing: null }); for (let k = 0; k < 7; k++) heaterOf(k).target = 0
      cutJob()
      M.auxiliary_feed = Object.assign({}, M.auxiliary_feed, { unloading: false }); if (job) ends({ stopped: true }); tweak('MaterialChangedState', { start_material_changed: false }); hold(() => client.filamentProcessStop()) }, 1200)
  }
  endJob = () => {}; pullSoon = () => {}
  const goBack = n => { const c = afs[n], from = c.at; if (!c.there || c.loaded || !(from > 0)) return [[.5, () => say('!! The filament is gone')]]
    return [[2.5, () => {}], [from / 32 + .5, () => { c.back = { from, t: nowS(), lasts: from / 32 } }], [1.5, () => { c.back = null; c.at = 0; c.loose = true }]] }
  const steps0 = stepsOf; stepsOf = s => { const m = /^FILAMENT_BACK HEAD=(\d)/.exec(s); return m ? goBack(+m[1]) : steps0(s) }

  // ---- filament that a person puts in: the AFS takes 100 mm, and then goes on along the tube to a place before the toolhead
  function startFeed() {
    if (feeding || RUN || (PRINT && M.print_stats.state !== 'paused') || !queue.length || M.webhooks.state !== 'ready') return
    const n = queue.shift(); feeding = { n, t: nowS(), far: false, to: 100 }
  }
  function stopFeed() { if (feeding) { feeding = null; busyNow(!!RUN || printing()) } }
  function feedTick() {
    startFeed(); if (!feeding) return; const c = afs[feeding.n], gone = nowS() - feeding.t; if (!RUN) busyNow(true)
    if (gone < 3.5) c.at = Math.max(1, gone / 3.5 * 100)
    else if (opt('insert') === 'usual' || PRINT) {      // in a paused print the AFS takes only 100 mm
       c.at = 100; stopFeed() }
    else { feeding.far = true; feeding.to = FEED[feeding.n] - 250; c.at = Math.min(feeding.to, 100 + (gone - 3.5) * 33); if (c.at >= feeding.to) stopFeed() }
  }

  // ---- a print: its steps, words and times
  const START = [['home', 'Homing'], ['purge', 'Purging the heads'], ['bed', 'Heating the bed, cleaning T0'], ['level', 'Levelling the bed'], ['height', 'Measuring the height'], ['scan', 'Quick bed check']]
  stepPrint = k => {
    if (k) return
    M.print_ahead = Object.assign({}, M.print_ahead, { state: 'ready', layer: 0, layers: PRINT.j.layers }); const p = PRINT, took = {}; let at = -1, since = 0; p.step = 0; spools0 = M.print_ahead.spools.slice()
    const go = i => () => { const t = nowS(); if (at >= 0) took[START[at][0]] = Math.round(t - since); at = i; since = t; M.print_start = Object.assign({}, M.print_start, { stage: i < 0 ? '' : (i + 1) + ' of 6: ' + START[i][1], steps: START.map(([id, title]) => ({ id, title, seconds: took[id] ?? null })) }) }
    const warm = (n, t, words) => [900, () => { heaterOf(n).target = t; p.words = [words, n, t] }, () => heaterOf(n).temperature > t - 3], used = p.j.g.map((g, i) => g ? i : -1).filter(i => i > 0), bed = M.heater_bed
    const steps = [[2.6, () => setMsg('Starting the print')], [0, () => { go(0)(); M.extruder.target = 140 }], ...(needHome().length ? homeSteps() : [[1, () => {}]]), [0, go(1)]]
    for (const n of used) steps.push(...selectSteps(n), warm(n, 220, 'Heating'), [17, () => { p.words = null; setMsg('Cleaning T' + n) }], [0, () => { heaterOf(n).target = 160 }])
    steps.push([0, go(2)], [1, () => headOn(0)], warm(0, 190, 'Heating'), [10, () => { p.words = null; setMsg('Cleaning T0') }], [1800, () => setMsg('Heating the bed'), () => bed.temperature > bed.target - 1],
      [20.5, () => { go(3)(); M.extruder.target = 130; setMsg('Levelling the gantry') }], [0, () => { M.quad_gantry_level = { applied: true } }], [600, () => { go(4)(); p.words = ['Cooling', 0, 130] }, () => M.extruder.temperature < 133.5], [31, () => { p.words = null; setMsg("Measuring T0's height") }], [8.7, () => setMsg('Homing')], [17, () => { go(5)(); setMsg('Scanning the bed') }],
      [0, () => { const f = p.j.g.findIndex(g => g > 0); go(-1)(); p.first = f; headOn(f) }], ...[0].map(() => [900, () => { heaterOf(p.first).target = 220; p.words = ['Heating', p.first, 220] }, () => heaterOf(p.first).temperature > 217]), [6, () => { p.words = null; setMsg('Cleaning T' + p.first) }])
    sequence(steps, () => { if (PRINT !== p) return; p.step = 7; if (p.stopAfter) { endPrint('cancelled'); return } p.p = 0; busyNow(true); M.print_stats.print_duration = .1; p.startTook = M.print_stats.total_duration })
  }
  printTick = dt => {
    const s = M.print_stats, p = PRINT; if (!p || s.state !== 'printing') return
    s.total_duration += dt; if (p.words) { const [w, n, t] = p.words, m = `${w} T${n}: ${Math.round(heaterOf(n).temperature)}${w === 'Cooling' ? `, waiting for ${t} C` : ` of ${t} C`}`; M.display_status = { message: m, progress: M.display_status.progress } }
    if (p.step < 7) return
    const tot = Math.max(60, p.j.h * 3600 - (p.startTook || 0)); if (p.wait != null) { const h = heaterOf(p.wait); if (h.temperature < h.target - 3) { M.display_status = { message: `Heating T${p.wait}: ${Math.round(h.temperature)} of ${h.target} C`, progress: M.display_status.progress }; return } p.wait = null } if (p.ending) { p.ending -= dt; if (p.ending <= 0) endPrint('complete'); return }
    p.p = Math.min(1, p.p + dt / tot * M.gcode_move.speed_factor); s.print_duration += dt; s.filament_used = 200 + p.p * p.j.g.reduce((a, b) => a + b, 0) * 334; liveNow()
    const used = p.j.g.map((g, i) => g ? i : -1).filter(i => i >= 0), t = Math.floor(s.print_duration / 40), n = used[t % used.length], nx = used[(t + 1) % used.length], lay = Math.max(1, Math.ceil(p.p * p.j.layers)); if (ACTIVE() !== n) headOn(n)
    M.display_status = { message: `Printing with T${n}, layer ${lay} of ${p.j.layers}`, progress: p.p }; M.virtual_sdcard = { progress: p.p * .98 }
    for (const i of used) heaterOf(i).target = i === n || i === nx ? 220 : 160
    M.gcode_move.gcode_position = [150, 140, lay * p.j.high, 0]; M['fan_generic fan0'] = { speed: n ? 0 : .6 }; M['fan_generic fan1'] = { speed: n ? .6 : 0 }
    M.print_ahead = Object.assign({}, M.print_ahead, { state: 'ready', layer: lay, layers: p.j.layers, next_head: used.length > 1 ? nx : null, next_in: 40 - s.print_duration % 40, changes_left: used.length > 1 ? Math.floor((1 - p.p) * tot / 40) : 0, time_left: (1 - p.p) * tot, needs: p.j.g.map(g => g * (1 - p.p)), low: p.j.g.map((g, i) => g * (1 - p.p) > (M.print_ahead.spools[i] ?? 1e9) ? i : -1).filter(i => i >= 0), spools: spools0.map((g, i) => g == null ? null : Math.max(0, Math.round(g - p.j.g[i] * p.p))) })
    if (M.print_ahead.pause_at && lay >= M.print_ahead.pause_at) { M.print_ahead.pause_at = null; pausePrint('Paused before layer ' + lay + '. Press Resume to continue.'); return }
    const bare = n ? !afs[n].there : t0.at === 0 || t0.inletOff; if (bare) { ranOut(p, n); return }
    if (p.p >= 1) { p.ending = 21; M.heater_bed.target = 0; for (let k = 0; k < 7; k++) heaterOf(k).target = 0; M.display_status = { message: 'Finishing the print', progress: 1 } }
  }
  // The words of plain_messages. For T1 to T6 the printer unloads the rest first (PAUSE in Macro.cfg)
  const paused = m => { M.display_status = { message: 'Paused. ' + m, progress: M.display_status.progress } }
  const ranOut = (p, n) => {
    if (!n) { pausePrint('Paused. Filament ran out on T0. Load new filament, then press Resume.'); return }
    pausePrint('Paused. Filament has run out or snapped at feeder ' + n)
    setTimeout(() => { if (PRINT !== p || M.print_stats.state !== 'paused') return; if (!afs[n].there) { afs[n].loaded = false; afs[n].at = 0; said({ ['t' + n]: 0 }); tell() } if (!job) paused(`Filament ran out on T${n}, and the rest was unloaded. Load new filament, then press Resume.`) }, 40000)
  }
  const pause0 = pausePrint, resume0 = resumePrint, end0 = endPrint, stop0 = stopAll, restart0 = restart
  pausePrint = m => { if (!PRINT) return; if (PRINT.step < 7 && RUN) { PRINT.held = RUN; RUN = null } else { PRINT.kept = {}; for (let n = 0; n < 7; n++) { const h = heaterOf(n); if (h.target > 40) { PRINT.kept[n] = h.target; h.target = 40 } } PRINT.on = ACTIVE(); M['fan_generic fan0'] = { speed: 0 }; M['fan_generic fan1'] = { speed: 0 } } pause0(m) }
  // A pause lets the nozzles cool to 40 degrees (HOLD_TEMP in nozzle_changer.py). The print goes on when the toolhead is hot again
  resumePrint = () => { if (!PRINT) return; const on = PRINT.on, p = PRINT; if (p.kept && (on ? !afs[on].there || !afs[on].loaded : !t0.loaded || t0.inletOff)) { paused(on && !afs[on].there ? `Can't resume: T${on} isn't ready, no filament in its feeder. The print stays paused.` : on ? `T${on} has no filament. Load it, then press Resume.` : "Can't resume: T0 has no filament. Load it, then press Resume."); hold(() => client.resumePrintResult('error')); return }
    if (p.kept) { for (const n in p.kept) heaterOf(+n).target = p.kept[n]; p.wait = on; p.kept = null }
    resume0(); if (PRINT.held) { RUN = PRINT.held; PRINT.held = null } }
  // A Stop during the print start waits until the start steps are finished, as on the printer
  endPrint = how => { const p = PRINT; if (how === 'cancelled' && p && p.step < 7 && RUN) { p.stopAfter = true; return } if (p && p.step < 7) RUN = null; M.quick_home = Object.assign({}, M.quick_home, { homing: null }); end0(how); if (how === 'complete') M.display_status = { message: 'Print finished', progress: 1 } }
  const cut = () => { cutJob(); job = null; feeding = null; for (let n = 1; n < 7; n++) afs[n].back = null; fs({ active: false, stage: null, head: null, kind: null, steps: [] }); PRINT = null }
  stopAll = w => { cut(); stop0(w) }; restart = () => { cut(); restart0(); for (const k of ['extruder_z_stepper', 'tool_changer_stepper']) M['manual_stepper ' + k] = { home_state: false } }
  // Head changes in a test take their real time
  const torture0 = torture; torture = c => { torture0(c); if (RUN) RUN.steps.forEach(s => { if (s[0] === 1.6) s[0] = changeTime() }) }

  // ---- heat, in degrees for each second: 45 s from 50 to 220, 95 s for a usual bed
  tick = () => {
    const t = performance.now(), dt = Math.min(1, (t - LAST) / 1000); LAST = t; if (!(dt > 0)) return
    for (let n = 0; n < 7; n++) {
      const h = heaterOf(n), fast = job && job.fan && job.head === n ? .0152 : .0086
      if (h.target > h.temperature + .05) h.temperature = Math.min(h.target, h.temperature + Math.max(.4, 8.75 - .0336 * (h.temperature - 20)) * dt)
      else if (h.temperature > Math.max(h.target, 21) + .05) h.temperature = Math.max(h.target, 21, h.temperature - (h.temperature - 20) * fast * dt)
      const f = M['heater_fan ' + (n ? 'Nozzle_fan_' + n : 'extruder_fan')], hot = h.temperature > 50; f.speed = FANS_AT ?? (hot ? .35 : 0); f.rpm = f.speed ? Math.round(14900 * f.speed + n * 31) : 0
    }
    const b = M.heater_bed; if (b.target > b.temperature) b.temperature = Math.min(b.target, b.temperature + .36 * dt); else if (b.temperature > Math.max(21, b.target)) b.temperature = Math.max(b.target, 21, b.temperature - Math.max(.004, (b.temperature - 20) * .0008) * dt)
    if (RUN && !(PRINT && PRINT.step < 7 && M.print_stats.state === 'paused' && !job)) { RUN.left -= dt; if (RUN.left <= 0 || (RUN.until && RUN.until())) advance() }
    for (let n = 1; n < 7; n++) { const c = afs[n]; if (c.back) c.at = Math.max(1, c.back.from * (1 - (nowS() - c.back.t) / c.back.lasts)) }
    feedTick(); if (job) follow()
    M.motion_report = Object.assign({}, M.motion_report, { live_extruder_velocity: !job ? PUSH : job.stage === 'purge' ? 5 : job.stage === 'shape' ? -20 : 0 })
    printTick(dt); calTick(dt)
    if (!RUN && !PRINT && !M.display_status.message) M.display_status = { message: loadedList(), progress: M.display_status.progress }
    tell()
  }

  // ---- what a hand does at the printer
  const why = n => !n ? '' : afs[n].loaded && afs[n].there ? 'The toolhead holds it. Unload it first' : job && job.head === n ? 'The printer moves it now' : afs[n].back ? 'The printer moves it now' : ''
  const api = {
    insert(n) { const c = afs[n]; if (c.there || job && job.head === n) return false; Object.assign(c, { there: true, loaded: false, at: 0, loose: false }); said({ ['t' + n]: 0 }); queue.push(n); tell(); return true },
    pull(n) { const c = afs[n]; if (!c.there || why(n)) return false; if (feeding && feeding.n === n) stopFeed(); queue = queue.filter(x => x !== n); Object.assign(c, { there: false, at: 0, loose: false }); tell(); return true },
    runOut(n) { const c = afs[n]; if (!c.there || !c.loaded || job) return false; c.there = false; tell(); return true },
    pushZero() { if (t0.inletOff && !(job && job.head === 0)) { Object.assign(t0, { inletOff: false, loaded: false, old: false }); said({ t0: 1, t0_fed: 0 }); tell(); return true } if (t0.at === 2 || job && job.head === 0) return false; t0.at++; t0.old = false; if (t0.at === 2) said({ t0: 1 }); tell(); return true },
    pullZero() { if (!t0.at || t0.inletOff || t0.loaded || job && job.head === 0) return false; if (t0.at === 2) { t0.at = 1; tell(); setTimeout(() => { if (t0.at === 1) { t0.at = 0; t0.old = false; said({ t0: 0, t0_fed: 0 }); tell() } }, 1500) } else { t0.at = 0; t0.old = false; said({ t0: 0 }); tell() } return true },
    runOutZero() { if (!t0.loaded || job) return false; if (t0.inletOff) return false; t0.inletOff = true; tell(); return true },
    endPrint() { if (!PRINT || PRINT.step < 7 || M.print_stats.state !== 'printing') return false; PRINT.p = Math.max(PRINT.p, .9995); return true },
    state() { return { t0: { ...t0 }, afs: Object.fromEntries([1, 2, 3, 4, 5, 6].map(n => [n, { ...afs[n], tube: M.filament_steps.tube[n], why: why(n) }])), queue: queue.slice(), feeding: feeding ? feeding.n : null, job: job ? { head: job.head, kind: job.kind, stage: job.stage } : null, busy: !!RUN || !!feeding, homed: M.toolhead.homed_axes === 'xyz', print: PRINT ? { state: M.print_stats.state, part: PRINT.p, starting: PRINT.step < 7 } : null, heat: [0, 1, 2, 3, 4, 5, 6].map(n => [Math.round(heaterOf(n).temperature), heaterOf(n).target]), bed: [Math.round(M.heater_bed.temperature), M.heater_bed.target], carriage: M.nozzle_changer.current_nozzle_id, page: UI.page, sub: UI.sub } },
    changed(f) { listeners.push(f) },
    begin() {       // cold, not homed. All toolheads are loaded, only toolhead 6 has no filament
      reset(); fillStart(window.VERSION); RUN = null; PRINT = null; CALRUN = null; SILENT = false; STOPPING = false; job = null; feeding = null; queue = []; t0 = { at: 2, loaded: true, old: false }; afs = {}
      for (let n = 1; n < 7; n++) { afs[n] = n < 6 ? { there: true, loaded: true, loose: false, at: FEED[n] } : { there: false, loaded: false, loose: false, at: 0 }; M['heater_generic Nozzle_' + n].temperature = 21 }
      fs({ options: OPT_LOAD().map(o => o.id === 'insert' ? { ...o, value: 'far' } : o), last: null }); said({ reload_guard: 1, t0: 1, t0_fed: 1, again_t0: 0, t1: 1, t2: 1, t3: 1, t4: 1, t5: 1, t6: 0 })
      put('PrinterHeat6', Object.assign({}, MAPS.PrinterHeat6.peek(), { filament_type: 'PLA', temperature_max: 220 }))
      M.head_dock_check = Object.assign({}, M.head_dock_check, { heads: ['docked', 'carriage', 'docked', 'docked', 'docked', 'docked', 'docked'] }); M.bed_mesh.profile_name = 'default'; Object.assign(DB, { t0_loaded: true, unloaded: [], head_empty: [], home_times: undefined }); M.print_ahead.spools = [820, 640, 410, 930, 275, 60, 1000]; M.display_status.message = loadedList(); STORE.length = 0; tell()
    }
  }
  return api
})()
