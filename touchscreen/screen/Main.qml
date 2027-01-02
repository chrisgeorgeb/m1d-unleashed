// New touchscreen pages for the Sovol M1D. Sovol's screen program loads this file
// over its own pages. Sovol's program still does the work: these pages show its data
// and call the same functions its own pages call. Pages that aren't here yet are
// Sovol's own, shown next to this menu.
import QtQuick 2.12
import "Fault.js" as F

Item {
    id: ui
    anchors.fill: parent
    visible: !off && host.visible

    // Sovol's page switcher, and what it is showing
    readonly property var host: rootMainFunctionalInterface
    readonly property int page: host.currentPageIndex
    readonly property bool ours: sub !== "" || [1, 11, 12, 13, 14, 16, 17, 18, 3, 30, 2, 20, 21, 22, 23, 4, 41].indexOf(page) >= 0 || (page === 42 && calibration !== null)
    property string sub: ""         // the page of ours that is open over Sovol's, by name
    property bool off: false
    property string after: ""       // which of our pages to show once Sovol's has changed
    // Our pages that open over any page, and where each was opened from
    property var from: ({})
    function open(name) { var f = {}; for (var k in from) f[k] = from[k]; f[name] = sub; from = f; sub = name }
    function back() { sub = from[sub] || "" }
    property bool detail: false         // the next page opens with what it is for, not with its last result
    property int leftHead: -1           // the toolhead that Set Filament Amounts opens with, when a page selected one
    readonly property bool inTools: {
        var n = sub
        for (var i = 0; i < 5 && n !== "" && n !== "tools"; i++) n = from[n] || ""
        return n === "tools"
    }
    onPageChanged: { if (page === 30) editFrom = [host.lastNavigaBarIndex, host.lastCurrentPageIndex]; if (page === 41) wifiFrom = [host.lastNavigaBarIndex, host.lastCurrentPageIndex]; if (page === 42 && !calibration) findCalibration(); sub = after; after = ""; if (page === 14 && [1, 16, 17].indexOf(host.lastCurrentPageIndex) >= 0) fileFrom = host.lastCurrentPageIndex; if (page !== 3 && page !== 30) fromSetup = 0; if (page === 18) wake() }
    property var editFrom: [3, 3]
    property int fileFrom: 17       // File Details goes back to Home or to Files, where it was opened
    property var cameFrom: ({})     // Move, Toolheads, Adjust and Fans: the menu, the page and the name of our page that each was opened from
    property var wifiFrom: [4, 4]
    // Sovol's calibration page still runs the calibration: ours fills in its choices and
    // starts it. Until it is found, Sovol's own page shows.
    property var calibration: null
    property string calibrationFrom: "settings"
    // From Sovol's calibration page back to a page of Tools
    function toTools(name) { from = Object.assign({}, from, { tools: "", calibrate: "tools", check: "tools" }); if (page === 42) { after = name; host.handlePageSwitch(4, 4); if (page === 42) after = "" } else sub = name }
    function find(item, fits, depth) {
        if (!item || depth > 12) return null
        if (fits(item)) return item
        var c = item.children || []
        for (var i = 0; i < c.length; i++) { var f = find(c[i], fits, depth + 1); if (f) return f }
        return null
    }
    function findCalibration() {
        calibration = find(host, function(o) { return o !== ui && o.opt_calibration !== undefined && typeof o.startCalibrationOperate === "function" && o.needHomeAxis !== undefined }, 0)
    }
    Timer { interval: 400; repeat: true; running: ui.page === 42 && ui.calibration === null; onTriggered: ui.findCalibration() }

    // Printer data
    // What the printer told last. Each part has its own count, so that an answer works out again only the values that use a part
    // that changed. It keeps the object if nothing changed, so that the pages do not work out everything again
    property var s: ({})
    property int answers: 0             // how many answers came
    property var heard: ({ parts: {}, texts: {}, counts: {} })
    Component { id: countType; QtObject { property int n: 0 } }
    property var coldWas: ({})
    function steady(name, v) {      // a cold part between 20 and 21 does not change all the time
        if (coldWas[name] === undefined || Math.abs(v - coldWas[name]) > 0.7) coldWas[name] = Math.round(v)
        return coldWas[name]
    }
    // While the printer software starts, its parts are gone for some seconds. What they can do and what a person set does
    // not change by that, so the pages keep it. What ran has ended
    readonly property var settled: ["print_start", "phase_correction", "quick_home", "head_care", "nozzle_fans", "offset_runs", "print_adjust", "everyday_options", "head_dock_check", "skip_object", "spaghetti_watch", "maintenance", "head_change_speed", "purge_place", "gcode_macro _BACKUP_SPOOL"]
    function isNothing(o) { if (!o) return true; for (var k in o) if (o[k] !== null) return false; return true }
    function atRest(o) { var c = Object.assign({}, o); if ("stage" in c) c.stage = ""; if ("steps" in c) c.steps = []; if ("testing" in c) c.testing = ""; if ("job" in c) c.job = null; if ("homing" in c) c.homing = null; if (c.bed_shape) c.bed_shape = Object.assign({}, c.bed_shape, { active: false }); if (typeof c.state === "string") c.state = ""; return c }
    function take(status) {
        var parts = heard.parts, texts = heard.texts, counts = heard.counts, changed = [], fresh = false, k, o, text
        for (k in status) if (status[k] && Object.keys(status[k]).length === 0) delete status[k]       // Klipper answers {} for a part that it does not have
        if ((status.webhooks || {}).state !== "ready") settled.forEach(function(name) { if (parts[name] && isNothing(status[name])) status[name] = atRest(parts[name]) })
        for (k in status) {
            o = status[k]
            if (o && typeof o.temperature === "number") o.temperature = o.target === 0 ? steady(k, o.temperature) : Math.round(o.temperature * 10) / 10       // no page shows more
            text = JSON.stringify(o)
            if (counts[k] === undefined) { counts[k] = o && o.target !== undefined && counts.extruder && k !== "extruder" && k !== "heater_bed" ? counts.extruder : countType.createObject(ui); fresh = true }        // the toolheads count together
            if (texts[k] !== text) { texts[k] = text; parts[k] = o; changed.push(k) }
        }
        for (k in parts) if (parts[k] !== undefined && status[k] === undefined) { parts[k] = undefined; texts[k] = ""; changed.push(k) }
        if (fresh) {
            var all = {}
            Object.keys(counts).forEach(function(key) { Object.defineProperty(all, key, { enumerable: true, get: function() { return counts[key].n < 0 ? undefined : parts[key] } }) })
            s = all
        } else changed.map(function(key) { return counts[key] }).filter(function(c, i, l) { return l.indexOf(c) === i }).forEach(function(c) { c.n++ })
        answers++
    }
    property int misses: 0
    property bool asking: false
    property bool askNext: false        // a page opened while an answer was on its way: ask again at once
    onSubChanged: if (sub === "detail") { if (asking) askNext = true; else poll() }
    readonly property bool online: misses < 5
    readonly property var stats: s.print_stats || {}
    readonly property string phase: stats.state || ""
    readonly property bool paused: phase === "paused"
    readonly property bool printing: phase === "printing" || phase === "paused"      // from phase alone: through "paused" it is false for a moment at each pause
    readonly property bool ready: online && (s.webhooks || {}).state === "ready"
    readonly property string message: { var m = String((s.display_status || {}).message || ""); return /^Loaded: /.test(m) ? "" : /^Printing with the head/.test(m) ? "Fetching the toolhead" : m }     // the start-up line about loaded heads is no step
    // At a print start the target is 10 degrees higher for a minute, so that the bed heats faster. The pages show the one of the file
    readonly property var bed: {
        var b = s.heater_bed || { temperature: 0, target: 0 }, t = Number((s["gcode_macro _BED_FULL_POWER"] || {}).real_target) || 0
        return t > 0 && Math.abs(b.target - t - 10) < 0.6 ? Object.assign({}, b, { target: t }) : b
    }
    // For each toolhead change the printer goes to 100% and then puts the speed back. The pages keep the speed of the print
    readonly property var speedLock: s["gcode_macro _T_INNER"] || ({})
    readonly property real speedNow: printing && Number(speedLock.speed_hold) > 0 && Number(speedLock.saved_speed_pct) > 0 ? Number(speedLock.saved_speed_pct) / 100 : (s.gcode_move || {}).speed_factor || 1
    readonly property real speed: shown("speed", nextWaits ? nextSpeed : speedNow)
    // A print speed chosen while nothing prints counts for the next print only. It goes to the printer when the print start has ended,
    // so homing and the purge keep their own speed. The end of a print and a cancel put the speed back to 100% by themselves
    property real nextSpeed: 1
    readonly property bool nextWaits: Math.abs(nextSpeed - 1) > 0.001 && (!printing || starting)
    property bool filesInRows: false       // Files: a list in place of the grid
    function keepRows(v) { filesInRows = v; post("/server/database/item", { namespace: "m1d_screen", key: "files_in_rows", value: v }) }
    function keepSpeed(v) { nextSpeed = v; post("/server/database/item", { namespace: "m1d_screen", key: "next_speed", value: v }) }
    function stepSpeed(d) { setSpeed(Math.max(0.5, Math.min(1.5, Math.round((speed + d) * 20) / 20)), 600) }
    function setSpeed(v, wait) {
        if (!printing || starting) { keepSpeed(v); return }
        want("speed", "the speed", v, function(x) { return "M220 S" + Math.round(x * 100) }, wait)
    }
    function askSpeed() { pad.show("Print Speed", "", 150, [80, 100, 120], function(v) { setSpeed(Math.max(50, v) / 100, 0) }, { least: 50, unit: "%", clears: false, first: Math.round(speed * 100), note: "For the next print only. 50 to 150%" }) }
    property real speedGoal: 0          // sent to this print, and not yet seen there
    property int speedTries: 0
    property bool speedOwn: false
    readonly property bool speedDue: online && ready && phase === "printing" && !starting && !finishing && !trial && !calibrating && testKind(stats.filename) === "" && (Math.abs(nextSpeed - 1) > 0.001 || speedGoal > 0)
    onSpeedDueChanged: speedTries = 0
    // A toolhead change can put its own saved speed back over it: so it is checked and sent again
    Timer { interval: 3000; repeat: true; running: ui.speedDue && !ui.pending("speed"); onTriggered: {
        if (Math.abs(ui.nextSpeed - 1) > 0.001) { ui.speedGoal = ui.nextSpeed; ui.keepSpeed(1) }
        if (Math.abs(ui.speedNow - ui.speedGoal) < 0.006 || ui.speedTries > 5) { ui.speedGoal = 0; return }
        ui.speedTries++; ui.speedOwn = true; ui.setSpeed(ui.speedGoal, 0); ui.speedOwn = false
    } }
    function blower(n) { return n ? blow1 : blow0 }      // the two part fans, the same for all pages
    Blow { id: blow0 }
    Blow { id: blow1; fan: 1 }
    readonly property bool copies: /COPY|MIRROR/.test(JSON.stringify(s.dual_carriage || ""))      // two toolheads print the same: both part fans work
    readonly property real fans: Math.max(blow0.run, blow1.run)
    readonly property bool hasQuiet: (s.head_care || {}).parked_fans != null
    // With the nozzle fans "As needed" the fans of cool heads are already slower than Quiet makes them, so its switch has no use
    // While the printer restarts, the add-ons come back one by one, so the switch stays as it was
    property bool showQuiet: false
    function noteQuiet() { if (knows) showQuiet = quietHelps }
    onKnowsChanged: Qt.callLater(noteQuiet)
    onQuietHelpsChanged: Qt.callLater(noteQuiet)
    readonly property bool quietHelps: hasQuiet && !((s.nozzle_fans || {}).options || []).some(function(o) { return o.id === "nozzle_fans" && o.value === "need" })
    readonly property bool quietNow: hasQuiet && s.head_care.parked_fans < 1
    readonly property bool quiet: shown("quiet", quietNow || quietAgain)     // after a restart it goes on again in some seconds
    readonly property bool hasMotors: (s.quick_home || {}).motor_time != null
    readonly property string motorTime: hasMotors ? String(s.quick_home.motor_time).toUpperCase() : ""
    readonly property var chamber: qmlWebSocketParseProfiles.parseCavityProfile() || {}
    // Klipper starts: nothing is known yet, although it already gives numbers
    readonly property string klippy: String((s.webhooks || {}).state || "")
    readonly property bool knows: online && (klippy === "ready" || klippy === "shutdown" || klippy === "error")
    readonly property bool restarting: !silent && (ready ? selectorFirst : !(online && (klippy === "shutdown" || klippy === "error")))
    readonly property bool selectorFirst: settling && message === "Homing the filament selector"       // the last part of each start
    property bool wasUp: false          // the printer was ready before, so this is a restart
    property bool backAgain: false      // for a minute after a restart
    property real downAt: 0
    property real restartedAt: 0        // the last restart that this screen saw: the console shows it
    property real upAt: 0
    onRestartingChanged: { var t = Date.now() / 1000; if (!restarting) upAt = t; else if (t - upAt > 5) downAt = t }
    Timer { interval: 60000; running: ui.backAgain; onTriggered: ui.backAgain = false }
    // The add-on chamber_heat waits for a warm chamber before the print start, when the print file asks for it
    readonly property var chamberHeat: hasChamber && s.chamber_heat || ({})      // without a heater no page names it
    readonly property bool chamberWaits: printing && chamberHeat.waiting === true
    readonly property string chamberNow: degrees(knows ? chamber.current_temp : null, chamber.target_temp, "box")
    property int chamberTook: -1        // how long this print waited, in seconds
    onChamberWaitsChanged: if (!chamberWaits && printing) { skipsHeat = false; if (chamberTook < 0) chamberTook = 0 }
    onChamberHeatChanged: if (chamberWaits) chamberTook = Number(chamberHeat.seconds) || 0
    property bool skipsHeat: false      // Start Now was touched
    function skipHeat() { skipsHeat = true; post("/printer/chamber_heat/skip", {}, function(r) { if (!r) ui.skipsHeat = false; ui.poll() }) }
    readonly property bool hasChamber: !!(qmlWebSocketParseProfiles.parseSaveVariablesProfile() || {}).chamber_hot_online
    onHasChamberChanged: T.box = hasChamber
    readonly property bool lightNow: !!(qmlWebSocketParseProfiles.parseDeviceStatesProfile() || {}).main_led_state
    readonly property bool light: shown("light", lightNow)
    readonly property bool wifi: !!(qmlWebSocketParseProfiles.parseWlanInfoProfile() || {}).is_connected

    // Heads. state: 0 empty, 1 not loaded, 2 loaded, 3 the feeder ran empty, 4 not known
    // inside: the sensor at the head sees filament, but no load pushed it to the nozzle. A person can put it in by hand
    readonly property int onCarriage: { var n = (s.nozzle_changer || {}).current_nozzle_id; return typeof n === "number" ? n : -1 }
    readonly property int activeHead: (s.toolhead || {}).extruder === "extruder" ? 0 : onCarriage === leaves ? -1 : onCarriage
    // From T0 to a toolhead that is not on the carriage: the printer names the other motor first, and the old toolhead is
    // still on the carriage. It does not print. leaves: that toolhead, until another one comes
    property int leaves: -2
    property string motorWas: ""
    property int leftAt: 0
    // The plastic that comes out, from the filament that the print used in the last seconds: the printer's own speed is
    // only right for T0. A new motor makes the count jump, so each change of the toolhead starts again
    property var flowSeen: []
    property real flowRate: 0
    // The printer has no speed of the filament for T1 to T6. So when no print runs, the place of the motor tells that it was
    // ordered to push or to pull. pushWay: 1, -1 or 0, for as long as that takes at 5 mm/s
    property int pushWay: 0
    property real pushTill: 0
    property var motorAt: null
    readonly property real pushes: activeHead > 0 ? pushWay : Number((s.motion_report || {}).live_extruder_velocity) || 0
    function followPush(motor) {
        var e = ((s.gcode_move || {}).position || [])[3], was = motorAt, d = was && e !== undefined ? e - was.e : 0
        motorAt = e === undefined ? null : { e: e, head: activeHead, motor: motor }
        if (activeHead > 0 && phase !== "printing" && was && was.head === activeHead && was.motor === motor && Math.abs(d) > 0.3 && Math.abs(d) < 300 && !(d < -20 && filamentSteps.stage === "purge")) {     // at the end of a load the place starts again near 0: no pull
            pushWay = d > 0 ? 1 : -1
            pushTill = Date.now() + Math.min(20000, Math.max(1300, Math.abs(d) * 200))
        } else if (pushWay !== 0 && (Date.now() > pushTill || activeHead < 1)) pushWay = 0
    }
    function followHead() {
        var motor = String((s.toolhead || {}).extruder || ""), next = ahead.next_head
        followPush(motor)
        if (motorWas === "extruder" && motor !== "extruder" && motor !== "" && phase === "printing" && aheadReady && next > 0 && onCarriage > 0 && next !== onCarriage) { leaves = onCarriage; leftAt = answers }
        else if (leaves > 0 && (motor === "extruder" || onCarriage !== leaves || !printing || next === leaves || answers - leftAt > 40)) leaves = -2
        var now = { t: Number(stats.total_duration) || 0, mm: Number(stats.filament_used) || 0, head: activeHead }, l = flowSeen, last = l[l.length - 1]
        if (phase !== "printing" || activeHead < 0) l = []
        else if (last && (last.head !== now.head || motor !== motorWas || now.t < last.t || Math.abs(now.mm - last.mm) > 10 + 30 * (now.t - last.t))) l = [now]
        else if (!last || now.t > last.t) l = l.filter(function(x, i) { return now.t - x.t < 6 || i === l.length - 1 }).concat([now])
        motorWas = motor
        flowSeen = l
        var span = l.length > 1 ? now.t - l[0].t : 0
        flowRate = span >= 1.5 ? Math.max(0, Math.round((now.mm - l[0].mm) / span * 24.05) / 10) : l.length > 1 ? flowRate : 0
    }
    // After a restart the printer needs some seconds to say again what is in the heads
    property bool settling: true
    Timer { interval: 15000; running: ui.ready; onTriggered: ui.settling = false }
    readonly property var headsBefore: ([])         // the last known state of each head
    // The temperatures are read when somebody uses them. So while a toolhead heats, only the values that show a temperature are worked out again
    function withHeat(n, known, head) {
        var part = n ? "heater_generic Nozzle_" + n : "extruder"
        Object.defineProperty(head, "temperature", { enumerable: true, get: function() { return (ui.s[part] || {}).temperature || 0 } })
        Object.defineProperty(head, "target", { enumerable: true, get: function() { return (ui.s[part] || {}).target || 0 } })
        Object.defineProperty(head, "told", { enumerable: true, get: function() { return known && (ui.s[part] || {}).temperature != null } })
        return head
    }
    readonly property var heads: {
        var list = [], seen = s["gcode_macro _HEAD_LOADED"] || {}, feed = s.auxiliary_feed || {}
        var loose = filamentSteps.loose || []           // unloaded, and the end lies free at the sensor until a person pulls it out
        var truth = filamentSteps.at_nozzle || []       // from set 27: a load ended well, and the filament is still there
        var switches = feed.switch_states || [], channels = feed.nozzle_to_channel || {}
        var state0 = online ? (s.webhooks || {}).state : "", sure = state0 === "ready", known = sure || state0 === "shutdown" || state0 === "error"     // straight from s: knows can be one step behind
        var tubes = filamentSteps.tube || inTube, old0 = isOut(0) || loose[0] === true
        for (var n = 0; n < 7; n++) {
            var info = qmlWebSocketParseProfiles.getPrinterHeatProfile("T" + n) || {}
            var state
            if (n === 0) {
                var inlet = (s["filament_switch_sensor nozzle_filament_0"] || {}).filament_detected
                var nozzle = (s["gcode_button nozzle_pla"] || {}).state === "PRESSED"
                var seen0 = inlet === true && nozzle
                state = inlet == null ? 4 : inlet ? (nozzle ? (isOut(0) && !(guesses && truth[0] === true) ? 1 : truth[0] === true || (t0Proved && truth[0] !== false) ? 2 : truth[0] === false ? 1 : seen.t0_fed == null || (seen.t0_fed === 1 && !t0Cut) || t0Kept === true ? 2 : t0Kept === false ? 1 : 4) : 1) : nozzle && !t0Bare ? 3 : 0
            } else {
                var feeder = !!switches[(channels[n] || n) - 1], at = emptied.indexOf(n) >= 0 && seen["t" + n] === 1 ? 0 : seen["t" + n]       // the printer keeps the old value after an unload
                state = at === 1 ? (feeder ? (truth[n] === false ? 1 : 2) : 3) : at === 0 ? (feeder ? 1 : 0) : 4
            }
            // Until it is ready a switch says "open", which is not true
            if (!known) state = 4
            if (headsBefore[n] != null && (state === 4 ? settling || !known : settling && (state === 0 || state === 3))) state = headsBefore[n]
            // There is filament, but nobody knows if it is loaded: show it as not loaded, so that Load can be used
            var unsure = known && !settling && state === 4 && (n ? !!switches[(channels[n] || n) - 1] : seen0)
            if (unsure) state = 1
            var tube = n && known && state === 1 ? tubes[n] || null : null
            list.push(withHeat(n, known, {
                piece: known && n === 0 && t0Bare && nozzle && inlet === false,       // empty, but the sensor in the head still sees something
                tube: tube, unsure: unsure, state: state, inside: known && !tube && (state === 1 || state === 4) && (n ? at === 1 : seen0 === true),
                frees: known && !tube && state === 1 && (n ? (filamentSteps.loose ? loose[n] === true : isOut(n) && endsOut) : !guesses && inlet === true && old0),
                inTool: known && n === 0 && nozzle === true,         // the sensor in toolhead 0 sees filament
                endIn: known && n === 0 && state === 1 && nozzle && old0,       // unloaded, and the old end is still in the toolhead
                pushes: known && n === 0 && state === 1 && !(guesses && nozzle),        // T0 has no feeder: each load needs a push by a person, whatever its sensors say
                fed: n ? !!switches[(channels[n] || n) - 1] : inlet === true,
                sure: sure,
                color: info.filament_color || "#ffffff", type: kinds.typeOf(n, info) || "PLA", kind: info.filament_type || "PLA", maker: makerOf(n, info)
            }))
        }
        return list
    }
    // filament_steps 12 guesses from all loads, unloads and runouts if T0 is loaded, and it feels during a load if the gear holds the filament.
    // So a load of T0 starts at once, and a person pushes only if the printer asks for it. Before 12 each load needs a push
    readonly property bool guesses: filamentSteps.version >= 12
    readonly property bool asksPush: { var o = filamentSteps.last; return guesses && !!o && o.head === 0 && o.needs === "push" && lastAt >= jobBegan && jobBegan > 0 }
    // Is T0 really loaded? Its sensors also see filament that a person put in. The printer knows it (t0_fed) only until
    // a restart, so the screen remembers it: true, false, or null if nobody knows
    property var t0Kept: null
    property int t0Fed: -1
    property bool t0Cut: false          // its load was cancelled
    // T0 also counts as loaded when it used filament in a print, or when a person extruded enough by hand.
    // Filament that a person put in must show more: its levers may be open, and then the motor turns without moving it
    property bool t0Proved: false
    property real t0Used: 0
    property real t0Mark: -1            // filament_used at the last look
    property real t0Hand: 0
    function proveT0(mm, hand) {
        if (!(mm > 0) || !heads[0].inside || isOut(0)) return
        if (hand) t0Hand += mm; else t0Used += mm
        if (t0Hand >= 60 || t0Used >= (t0Kept === false ? 500 : 50)) { t0Proved = true; t0Cut = false; keepT0(true) }
    }
    function watchT0() {
        var used = Number(stats.filament_used) || 0, now = phase === "printing" && !starting && activeHead === 0 && heads[0].target > 150 && heads[0].temperature > 150
        if (now && t0Mark >= 0 && !t0Proved) proveT0(used - t0Mark, false)
        t0Mark = now ? used : -1
    }
    function keepT0(v) { if (!v) { t0Proved = false; t0Used = 0; t0Hand = 0 }
        if (t0Kept === v) return; t0Kept = v; post("/server/database/item", { namespace: "m1d_screen", key: "t0_loaded", value: v }) }
    // The toolheads whose last job was a completed unload, kept in the printer.
    // outs: the end still lies at the sensor until a person pulls it out. For T0 only that ends it, or the person who says that
    // plastic comes out: without a push the gear turns and nothing moves, so no load, no extrusion and no at_nozzle is a proof. emptied: the printer still says that filament is in
    // the head (T1 to T6), and that ends only with a load. A load ends both
    property var outs: []
    property var emptied: []
    property bool outsRead: false
    readonly property bool endsOut: (filamentSteps.options || []).some(function(o) { return o.id === "end" && o.value === "out" })
    function isOut(n) { return outs.indexOf(n) >= 0 }
    function without(l, list) { return l.filter(function(n) { return list.indexOf(n) < 0 }) }
    function setOuts(l) { l.sort(); if (JSON.stringify(l) === JSON.stringify(outs)) return; outs = l; post("/server/database/item", { namespace: "m1d_screen", key: "unloaded", value: l }) }
    function setEmptied(l) { l.sort(); if (JSON.stringify(l) === JSON.stringify(emptied)) return; emptied = l; post("/server/database/item", { namespace: "m1d_screen", key: "head_empty", value: l }) }
    function setOut(list, on) { setOuts(without(outs, list).concat(on ? list : [])); setEmptied(without(emptied, list).concat(on ? list.filter(function(n) { return n > 0 }) : [])) }
    // A person pulled these out
    function pulled() { if (!ready || settling || !outsRead || busy) return; var f = s.auxiliary_feed || {}, l = f.switch_states; if (l) setOuts(outs.filter(function(n) { return n === 0 || !!l[((f.nozzle_to_channel || {})[n] || n) - 1] })) }
    // Filament that a person put into a feeder. The feeder takes one after another. filament_steps 10 tells it all in "tube";
    // before that the screen follows the feeder: { state: waiting, moving, in_tube or at_feeder, distance, total }, in mm
    property var inTube: ({})
    property var switchWas: null
    property real feederRests: 0        // since when it feeds nothing
    function followFeeder() {
        var a = s.auxiliary_feed || {}, f = filamentSteps.new_filament || null, l = a.switch_states, map = a.nozzle_to_channel || {}
        if (!ready || settling || !l) { switchWas = null; return }
        var was = switchWas, t = Object.assign({}, inTube), out = [], feeds = -1, time = Date.now() / 1000
        for (var n = 1; n < 7; n++) if (f ? f.head === n : a.prefeeding && (map[n] || n) === a.active_prefeed_channel) feeds = n
        if (feeds >= 0 || busy || printing) feederRests = 0; else if (!feederRests) feederRests = time
        for (n = 1; n < 7; n++) {
            var c = (map[n] || n) - 1, old = t[n]
            if (!l[c] || heads[n].state === 2 || loadsNow === n || (filamentSteps.active && filamentSteps.head === n)) delete t[n]
            else if (n === feeds) t[n] = !f && old && old.state === "moving" ? old : { state: "moving", distance: f ? (f.distance || 0) + 100 : null, total: f && f.total > 0 ? f.total + 100 : null }
            else if (old && old.state === "moving") t[n] = { state: old.distance > 100 ? "in_tube" : "at_feeder", distance: old.distance || 100, total: old.total }
            else if (was && !was[c]) t[n] = { state: "waiting", distance: 0, total: null }
            else if (old && old.state === "waiting" && feederRests && time - feederRests > 8) delete t[n]
            if (t[n] && isOut(n)) out.push(n)
        }
        switchWas = l.slice()
        if (out.length && outsRead) setOuts(without(outs, out))
        if (JSON.stringify(t) !== JSON.stringify(inTube)) inTube = t
    }
    // A job from another place, such as a web page, counts too: the add-on says how each job ended
    property var lastJob: undefined
    readonly property string lastSaid: filamentSteps.options === undefined && filamentSteps.last === undefined ? "" : JSON.stringify(filamentSteps.last || null)
    onLastSaidChanged: {
        if (lastSaid === "") { lastJob = undefined; return }
        var o = JSON.parse(lastSaid), first = lastJob === undefined
        lastJob = o
        lastAt = Date.now() / 1000
        if (!first && o && /^unload$/i.test(o.kind) && !o.stopped && !o.problem && o.head >= 0) setOut([o.head], true)
    }
    // Two loads in a row can end with the same words and the same seconds: then "last" does not change, but it is new
    readonly property bool stepsOn: filamentSteps.active === true
    onStepsOnChanged: if (!stepsOn) lastAt = Date.now() / 1000
    readonly property int loadsNow: busy && jobType === "Load" && !between ? jobHead : -1
    onLoadsNowChanged: if (loadsNow > 0) setOut([loadsNow], false)
    onHeadsChanged: {
        if (heads[0].sure) for (var n = 0; n < 7; n++) if (heads[n].state !== 4) headsBefore[n] = heads[n].state
        if (outsRead && ready && !settling) { var back = outs.concat(emptied).filter(function(n) { return (n > 0 || guesses) && (filamentSteps.at_nozzle || [])[n] === true }); if (back.length && !busy) Qt.callLater(setOut, back, false) }
    }
    property bool t0Bare: false         // pulled out after an unload
    // After an unload the old end stays in the toolhead. Out of the toolhead and in again is a new push by a person, also
    // when the runout sensor saw filament all the time
    property bool t0Away: false
    property bool t0Loose: false        // what filament_steps said before
    function lookT0() {
        var fed = (s["gcode_macro _HEAD_LOADED"] || {}).t0_fed, inlet = (s["filament_switch_sensor nozzle_filament_0"] || {}).filament_detected
        if (!ready || settling || fed == null || inlet == null) { t0Fed = -1; return }
        if (!inlet || (s["gcode_button nozzle_pla"] || {}).state !== "PRESSED" || (fed === 0 && t0Fed === 1) || t0Cut) keepT0(false)
        else if (fed === 1) keepT0(true)
        // After an unload the runout sensor alone tells it: off = the filament is out. Not while it prints: there it is a runout. In a pause it counts
        if (inlet) t0Bare = false
        else if (isOut(0) && phase !== "printing") { t0Bare = true; setOut([0], false) }
        var there = (s["gcode_button nozzle_pla"] || {}).state === "PRESSED", said = (filamentSteps.loose || [])[0] === true
        if (!isOut(0) && !said) t0Away = false
        else if (!(busy && jobHead === 0) && phase !== "printing" && outsRead && inlet) {
            if ((t0Away && there) || (t0Loose && !said)) { t0Away = false; setOut([0], false) }
            else if (!there) t0Away = true
        }
        t0Loose = said
        pulled()
        t0Fed = fed
    }
    property int selected: 0
    property var boards: []             // for the page with the printer stats

    function poll() {
        if (asking) return
        asking = true
        var q = ["webhooks", "print_stats", "display_status", "virtual_sdcard=progress", "toolhead=extruder,homed_axes,axis_maximum", "axis_limit",
                 "idle_timeout=state", "gcode_move=speed_factor,gcode_position,position", "gcode_macro%20_T_INNER=speed_hold,saved_speed_pct", "extruder=temperature,target",
                 "heater_bed=temperature,target", "gcode_macro%20_BED_FULL_POWER=real_target", "dual_carriage", "nozzle_changer=current_nozzle_id,has_nozzle_attached,plan_target_id,plan_grab_target,system_state", "save_variables=variables", "print_adjust", "nozzle_fans", "chamber_heat", "offset_runs", "offset_guard", "phase_correction=job,last_job,switch", "purge_place", "steady_zero", "test_run", "quick_change=selector_test,selector_speed,selector_found", "self_test", "flow_test", "align_print", "heat_in_time=on,problem,cool,pull,materials,wanted", "quick_light", "manual_stepper%20extruder_z_stepper=home_state", "manual_stepper%20tool_changer_stepper=home_state", "bed_check", "head_dock_check",
                 "auxiliary_feed=switch_states,nozzle_to_channel,unloading,prefeeding,active_prefeed_channel", "gcode_macro%20_HEAD_LOADED",
                 "filament_switch_sensor%20nozzle_filament_0", "gcode_button%20nozzle_pla", "quick_home", "head_care", "head_change_speed", "head_torture_test",
                 "skip_object", "spaghetti_watch", "vibration_test", "maintenance", "print_start", "everyday_options", "print_ahead", "file_heads", "speed_limit_test", "head_limit_test", "t0_feed_watch=warning", "upgrade_backup", "cold_pull", "load_steps", "filament_steps", "gcode_macro%20_BACKUP_SPOOL", "backup_match",
                 "fan_generic%20fan0=speed,rpm,speed_factor,use_speed_factor", "fan_generic%20fan1=speed,rpm,speed_factor,use_speed_factor"]
        if (stuckFan !== "") q.push(encodeURIComponent(stuckFan))
        if (hasChamber) q.push("fan_generic%20fan2=speed,rpm", "fan_generic%20fan3=speed,rpm")
        if (sub === "skip") q.push("exclude_object")
        if (sub === "printstats" || sub === "stats") q.push("head_change_stats")
        if (sub === "messages") q.push("configfile=save_config_pending", "x_rotation_distance_runtime")
        if (sub === "" && page === 23) {
            q.push("heater_fan%20extruder_fan")
            for (var f = 1; f < 7; f++) q.push("heater_fan%20Nozzle_fan_" + f)
        }
        if (sub === "stats") {
            boards.forEach(function(b) { q.push(encodeURIComponent(b) + "=last_stats") })
        }
        var stirred = sub === "working" || moving || feeding || stirs
        if (sub === "detail" || stirred) q.push("motion_report=live_extruder_velocity" + (sub === "detail" ? ",live_velocity" : "") + (stirred ? ",live_position" : ""))
        for (var n = 1; n < 7; n++) q.push("heater_generic%20Nozzle_" + n + "=temperature,target")
        get("/printer/objects/query?" + q.join("&"), function(r) {
            asking = false
            if (r && r.status) { take(r.status); misses = 0; lookT0(); watchT0(); followFeeder(); followFed(); updateLayer(); noteReached(); if (feeding) flow.note(s, pushes, asked, activeHead, jobThere && jobStep === 2, jobHead) } else misses++
            if (askNext) { askNext = false; poll() }
        })
    }
    function get(path, done) { request("GET", path, null, done) }
    function post(path, body, done) { request("POST", path, body, done || function() {}) }
    function request(way, path, body, done) {
        var x = new XMLHttpRequest(), over = false
        x.onreadystatechange = function() {
            if (x.readyState !== XMLHttpRequest.DONE || over) return
            over = true
            var r = null
            try { if (x.status === 200) r = JSON.parse(x.responseText).result } catch (e) {}
            done(r)
        }
        x.open(way, "http://127.0.0.1:7125" + path)
        if (body !== null) x.setRequestHeader("Content-Type", "application/json")
        x.send(body !== null ? JSON.stringify(body) : "")
    }
    Timer { interval: ui.scanStarted || ui.homingOn || ui.feeding || ui.pulls ? 500 : 1000; repeat: true; running: ui.visible; triggeredOnStart: true; onTriggered: ui.poll() }

    // The slicer sets the limit for the part fans. One from before would stay without a
    // page that shows it, so it goes back to 100% one time, when the screen starts
    property bool limitsSeen: false
    function dropLimits() {
        if (limitsSeen || !ready || printing || s["fan_generic fan0"] === undefined) return
        limitsSeen = true
        for (var i = 0; i < 2; i++) { var f = s["fan_generic fan" + i] || {}; if (f.use_speed_factor && f.speed_factor < 0.999) qmlWebSocketClient.sendGcode("SET_FAN_FACTOR FAN=fan" + i + " FACTOR=1.00") }
    }

    // Filament moves in a load or unload, or for Extrude and Retract: the drawing shows it
    property alias flow: flowState
    FlowState { id: flowState }
    readonly property int asked: /^Extruding/.test(doing) ? 1 : /^Retracting/.test(doing) ? -1 : 0
    readonly property bool feeding: busy || asked !== 0 || !!filamentSteps.active

    // Where the nozzle is right now, asked for only while a page shows it
    readonly property bool calibrating: !!calibration && calibration.start_calibration === true
    readonly property bool moving: calibrating || scanStarted || homingOn
    readonly property var position: (s.motion_report || {}).live_position || null
    // The X position of the carriage that moves, and which one it is. NaN: not known
    readonly property real carriageX: stirs && position && homedAxes.indexOf("x") >= 0 ? (!leftMoves && position[0] < 0 ? 369 : position[0]) : NaN      // for one answer after T0 the printer still gives the X of the left one
    readonly property bool leftMoves: activeHead === 0
    readonly property string positionText: position ? "X " + T.minus(Math.round(position[0])) + "  Y " + T.minus(Math.round(position[1])) + "  Z " + T.minus(position[2].toFixed(1)) : ""
    // The bed scan itself, and when the last one was made. Moonraker keeps that for us, with a few
    // of its heights, so that a time never shows next to another scan.
    property bool scanSeen: false       // read from the printer's lines by the calibration page
    readonly property bool scanStarted: scanSeen || message === "Scanning the bed" || (shaping && shapeRun.stage === "scan")
    property alias scan: scanState      // the points of the scan that runs, from the place of the head
    ScanState { id: scanState }
    // The bed shape at one or more temperatures: a job of the print start add-on (BED_SHAPE)
    readonly property bool hasShapes: (s.print_start || {}).bed_shape !== undefined
    readonly property var shapeRun: (s.print_start || {}).bed_shape || ({})
    readonly property bool shaping: online && ready && shapeRun.active === true
    property bool shapeStops: false
    property int shapeTemp: 0           // the bed temperature that the Bed Mesh page shows
    // The printer lifts the bed and stores the shape after the last part. The result waits until its command is complete
    property bool shapeTail: false
    Timer { id: tailEnd; interval: 30000; onTriggered: ui.noTail() }
    function noTail() { if (!shapeTail) return; shapeTail = false; tailEnd.stop(); if (online && ready && !cancelled) endShape() }
    onShapingChanged: {
        shapeStops = false
        if (shaping) { cancelled = false; shapeTail = false; tailEnd.stop() }
        else if (online && ready) { shapeTail = true; if (doing === "") noTail(); else tailEnd.restart() }
    }
    readonly property var shapeWords: ({ home: "Homing", heat: "Heating the bed", settle: "Bed heat stabilisation", level: "Levelling the bed", scan: "Full scan of the bed", height: "Measuring the height of T0" })
    function shapeList(run) {
        return (run.temps || []).map(function(t, i) {
            var f = (run.results || []).filter(function(x) { return x.bed === t })[0], now = !!run.active && i === run.at && !f
            return { bed: t, name: t > 0 ? t + "\u00b0" : "Now", state: f ? (f.ok === false ? "bad" : "done") : now ? "now" : "", side: f ? (f.ok === false ? "Failed" : f.range != null ? f.range.toFixed(2) + " mm" : "Level") : now ? "Now" : "" }
        })
    }
    function startShape(temps) { shapeStops = false; run("BED_SHAPE TEMPS=" + temps.join(",") + " LEVEL=" + (arguments[1] === false ? 0 : 1) + " SCAN=" + (arguments[2] === false ? 0 : 1), arguments[2] === false ? "Levelling the bed" : "Scanning the bed", 40000); open("working") }
    function stopShape() {
        ask.sure("Cancel?", (shapeRun.temps || []).length > 1 ? "The shapes that are complete stay stored. The bed heat goes off." : "The bed heat goes off.", "Cancel it", "Continue", function() {
            ui.shapeStops = true; ui.cancelled = true
            ui.post("/printer/print_start/bed_shape_stop", {}, function(r) { ui.poll(); if (!r) { ui.shapeStops = false; ui.cancelled = false; ask.show("It did not stop", "The printer did not accept the command. Try again.", "OK") } })
        }, function() { return ui.shaping })
    }
    function endShape() {
        var e = shapeRun
        if (!e.ended || e.ended === "stopped") return
        var many = (e.temps || []).length > 1, bad = e.ended === "failed", l = (e.results || []).filter(function(x) { return x.ok !== false }), one = l[0], scanned = l.some(function(x) { return x.range != null })
        var end = { title: many ? "Bed Mesh" : scanned ? "Full scan of the bed" : "Levelling the bed", line: bad ? "Failed" : "Finished", how: bad ? "bad" : "good", why: bad ? String(e.problem || "The printer gave no reason") : scanned ? "" : "The bed is level", list: [], figures: [], page: "shape", grid: many ? shapeList(e) : [] }
        if (many || bad || !scanned) { fullEnd = end; return }
        get("/printer/print_start/bed_map?bed:float=" + one.bed, function(m) { showMap(end, m && m.points ? m.points : [], one.bed) })
    }
    // The result of a scan, with its map
    function showMap(end, m, bedHeat) {
        var low = 1e9, high = -1e9
        m.forEach(function(l) { l.forEach(function(v) { low = Math.min(low, v); high = Math.max(high, v) }) })
        var kept = (s.print_start || {}).last_map
        if (m.length > 1 && kept && Date.now() / 1000 - kept.time < 60) end.why = kept.stored ? "This shape is stored for " + Math.round(kept.bed) + "\u00b0" : "This shape is not stored. " + (kept.why || "")
        if (m.length > 1) { end.map = m; end.figures = [[(high - low).toFixed(2) + " mm", "High to low"]].concat(bedHeat > 0 ? [[Math.round(bedHeat) + "\u00b0", "Bed Temperature"]] : [], [[String(m.length * m[0].length), "Points measured"]]) }
        fullEnd = end
    }
    property real scanBed: 0
    onScanStartedChanged: { scanBed = bed.temperature || 0; if (!scanStarted) keepScan.restart() }
    function scanMark(m) { var l = m[m.length - 1]; return [m.length, m[0][0], l[l.length - 1], m[Math.floor(m.length / 2)][Math.floor(l.length / 2)]] }
    function sameScan(a, b) { return !!a && a.length === b.length && a.every(function(v, i) { return Math.abs(v - b[i]) < 0.0002 }) }
    Timer {
        id: keepScan; interval: 2500
        onTriggered: ui.get("/printer/objects/query?bed_mesh=probed_matrix", function(r) {
            var m = (((r || {}).status || {}).bed_mesh || {}).probed_matrix
            // The quick check before a print measures only a few rows
            if (!m || m.length < 2 || (ui.s.print_start || {}).last_scan === "quick") return
            ui.post("/server/database/item", { namespace: "m1d_screen", key: "last_scan", value: { time: Date.now() / 1000, bed: ui.scanBed, mark: ui.scanMark(m) } })
        })
    }
    // The last levelling, from the printer's own console lines: the four corners at each round, how far
    // apart they were, and the limit. Moonraker keeps the result for us, also after a restart.
    property var lastLevel: null        // { time, bed, print, ok, tolerance, rounds: [{ range, corners }] }
    property var levelBegan: null       // the bed heat, and if it was for a print
    readonly property bool levelsNow: message === "Levelling the gantry" || doing === "Levelling the bed" || doing === "Scanning the bed"
    onLevelsNowChanged: if (levelsNow) levelBegan = { time: Date.now() / 1000, bed: Math.round(bed.temperature || 0), print: printing }; else keepLevel.restart()
    Timer { id: keepLevel; interval: 1500; onTriggered: ui.readLevel() }
    function levelOf(lines) {
        var run = null, corners = null, found = null
        lines.forEach(function(l) {
            var t = String(l.message).replace(/^\/\/ ?/gm, ""), m
            if (/^Gantry-relative probe points:/.test(t)) {
                var z = [0, 1, 2, 3].map(function(n) { var v = t.match(new RegExp("(?:^|\\s)" + n + ": (-?[\\d.]+)")); return v ? Number(v[1]) : NaN })
                corners = z.some(isNaN) ? null : z
            } else if ((m = t.match(/^Retries: (\d+)\/\d+ .*range: ([\d.]+) tolerance: ([\d.]+)/)) && corners) {
                if (m[1] === "0" || !run) run = { time: 0, ok: false, tolerance: Number(m[3]), rounds: [] }
                // The printer gives the height of the gantry over the bed, so a high bed is a low number
                var mean = (corners[0] + corners[1] + corners[2] + corners[3]) / 4
                run.rounds = run.rounds.concat([{ range: Number(m[2]), corners: corners.map(function(v) { return Math.round((mean - v) * 1000) / 1000 }) }])
                run.time = l.time; run.ok = Number(m[2]) <= run.tolerance; corners = null
                if (run.ok) found = run
            } else if (run && !run.ok && /^!!/.test(t)) { found = run; run = null }
        })
        return found
    }
    function readLevel() {
        get("/server/gcode_store?count=1000", function(r) {
            var v = levelOf((r || {}).gcode_store || []), b = levelBegan
            if (!v || (lastLevel && v.time <= lastLevel.time + 0.5)) return
            var known = b && v.time >= b.time && v.time - b.time < 900
            v.bed = known ? b.bed : 0; v.print = known ? b.print : false
            lastLevel = v
            post("/server/database/item", { namespace: "m1d_screen", key: "last_level", value: v })
        })
    }
    function whenScanned(m, done) {
        if (m.length < 2) return
        var mark = scanMark(m)
        get("/server/database/item?namespace=m1d_screen&key=last_scan", function(r) {
            var v = (r || {}).value
            if (v && sameScan(v.mark, mark)) done({ time: v.time, bed: v.bed })
        })
    }
    Timer { interval: 8000; repeat: true; running: ui.asking; onTriggered: { ui.asking = false; ui.misses++ } }

    // Words for the top of the Home page
    // While the printer software starts it gives no answer for up to half a minute. That is no fault yet.
    property real downSince: Date.now()
    readonly property bool wasReady: ready
    onWasReadyChanged: if (!wasReady) downSince = Date.now()
    readonly property bool silent: !online && clockNow * 1000 - downSince > 90000
    readonly property string notReady: ready ? "" : silent ? "The printer does not answer" : online && (klippy === "shutdown" || klippy === "error") ? "The printer has stopped" : "The printer is starting"
    readonly property string title: silent ? "No answer" : !ready ? (wasUp ? "The printer restarts" : "Starting") : busy ? jobTitle
        : test.running ? "Toolhead Change Test" : shaking ? "Input Shaping" : limitRunning ? "Speed Limit Test"
        : (s.idle_timeout || {}).state === "Printing" && message !== "" && !printing ? "Busy" : "Ready"
    readonly property color titleColor: silent ? T.hot : T.text
    readonly property string subtitle: silent ? "Cannot reach the printer. Trying again." : !ready ? "Wait until it is ready"
        : busy ? jobText : test.running ? (homingOn ? homingSays : test.state === "homing" ? "Homing" : test.done + " of " + test.count + " changes done")
        : trial ? trial.count || trial.line
        : limitRunning ? (homingOn ? homingSays : limit.state === "homing" ? "Homing" : limit.accel ? "Driving at " + limit.accel : "Getting ready") : shaking ? (homingOn ? homingSays : shake.measuring ? "Shaking " + shakeName(shake.measuring) : "Getting ready") : title === "Busy" ? message : backAgain ? "The printer restarted and is ready" : headSummary
    readonly property string headSummary: {
        var groups = [[1, "not loaded"], [3, "out at the AFS"], [0, "empty"], [4, settling ? "starting" : "not checked yet"]], out = []
        for (var g = 0; g < groups.length; g++) {
            var list = []
            for (var n = 0; n < 7; n++) if (heads[n].state === groups[g][0]) list.push("T" + n)
            if (list.length) out.push(T.names(list) + (list.length > 1 ? " are " : " is ") + groups[g][1])
        }
        return out.length ? out.join(", ") : "All seven toolheads are loaded"
    }
    // "-" as long as the printer did not tell a temperature: 0 is not true
    // One style on all pages: "60°" at its temperature or off, "42 / 60°" while it heats or cools
    function degrees(now, target, key) { target = aimOf(key, target); return now == null ? "-" : Math.round(now) + (target > 0 && !(key ? isWarm(key, target) : Math.abs(now - target) <= 2) ? " / " + Math.round(target) : "") + "°" }
    function heat(head) { return head.told ? degrees(head.temperature, head.target, keyOf(head)) : "-" }
    function keyOf(head) { var n = heads.indexOf(head); return n < 0 ? "" : "T" + n }
    // Beside a large set value: nothing more while the two are the same
    function heatBeside(key) { var h = heaters[key]; return isWarm(key, h[1]) ? "" : readingOf(key) }
    readonly property var bedNow: knows && s.heater_bed ? bed.temperature : null

    // Orange while it heats, blue while it cools down to its temperature, green at it. Green stays through small swings:
    // the bed is on within 1 degree and off beyond 1.5, a toolhead 3 and 4, the chamber 2 and 5
    property var atTemp: ({})             // heater: the target that it reached
    readonly property var heaters: {
        var out = { bed: [bed.temperature, bed.target], box: [chamber.current_temp, chamber.target_temp] }
        for (var n = 0; n < 7; n++) out["T" + n] = [heads[n].temperature, heads[n].target]
        return out
    }
    function nearOf(k) { return k === "bed" ? [1, 1.5] : k === "box" ? [2, 5] : [3, 4] }
    onHeatersChanged: {
        var next = {}
        for (var k in heaters) {
            var is = heaters[k][0] || 0, to = heaters[k][1] || 0
            var near = nearOf(k)
            if (to > 0 && Math.abs(is - to) <= near[atTemp[k] === to ? 1 : 0]) next[k] = to
        }
        if (JSON.stringify(next) !== JSON.stringify(atTemp)) atTemp = next
    }
    // A temperature that was just set counts at once, before the printer reports it. If the printer refuses it, the old one is back
    // Just-in-Time Preheat turns the heater down some seconds before a toolhead goes back to its dock. The print still uses the
    // old temperature, so the pages keep that one. A wait is never above 165 degrees: a
    // higher target is the choice of a person or of the file. -1: no toolhead is in these seconds
    readonly property int lastHead: {
        var n = activeHead, t = phase === "printing" && standby.on === true && n >= 0 ? heads[n].target : 0
        return t > 0 && t < 170 && Number((standby.wanted || [])[n]) > t ? n : -1
    }
    readonly property int lastHeat: lastHead < 0 ? 0 : Math.round(standby.wanted[lastHead])
    function aimOf(key, target) { var w = !key || wantsTick < 0 ? null : wants[key === "bed" ? "hotbed" : key === "box" ? "hotbox" : "hot" + key.charAt(1)]; return w ? w.value : lastHead >= 0 && key === "T" + lastHead ? lastHeat : target }
    function isWarm(key, target) { var aim = aimOf(key, target); return aim > 0 && (lastHead >= 0 && key === "T" + lastHead && aim === lastHeat || atTemp[key] === aim || (!!heaters[key] && heaters[key][1] !== aim && Math.abs(heaters[key][0] - aim) <= nearOf(key)[0])) }
    function cools(key, target) { var h = heaters[key]; target = aimOf(key, target); return !!h && !isWarm(key, target) && h[0] > target + (target > 0 ? 0 : 2) }
    function isCooling(key, target) { target = aimOf(key, target); return target > 0 && cools(key, target) }
    function isHeating(key, target) { target = aimOf(key, target); return target > 0 && !isWarm(key, target) && !cools(key, target) }
    function warmth(key, target, cold) { target = aimOf(key, target); return !(target > 0) ? cold : isWarm(key, target) ? T.ok : cools(key, target) ? T.coolTint : T.hot }

    // Moving between pages
    function go(bar, tag) {
        // Edit goes back to Toolheads through here, which must keep its own way back
        if (page !== tag && tag >= 20 && tag <= 23 && page !== 30) { var c = Object.assign({}, cameFrom); c[tag] = [host.navigaBarIndex, page, sub]; cameFrom = c }
        sub = ""; if (page !== tag) host.handlePageSwitch(bar, tag)
    }
    function sovol(bar, tag) { go(bar, tag) }
    // Back to the page that opened this one. Home has another number while it prints
    function leaveControl() { returnTo(cameFrom[page] || [2, 2, ""]) }
    function returnTo(c) {
        var to = c[1] === 1 || c[1] === 16 ? (printing ? 16 : 1) : c[1]
        after = c[2] === "adjust" && !printing ? "" : c[2]
        host.handlePageSwitch(c[0], to)
        if (page !== to) after = ""
    }
    // File Details
    function leaveFile() { if (fileFrom === 17) go(1, 17); else go(1, printing ? 16 : 1) }
    property string settingsAt: ""  // the group the settings open at
    property string settingsLine: ""
    property int settingsHome: 0    // goes up when the person touches Settings in the menu
    function openSettings(group, line) { settingsAt = group; settingsLine = line || ""; open("settings") }
    function setOption(o, value, waits) { change(o.key, o.title, value, String(o.command).replace("{value}", value), o.actual, waits) }
    property var printOptions: ({ src: -1, used: [], strict: false })       // see Prepare.qml
    function setMapping(on) {
        var v = qmlWebSocketParseProfiles.parseSaveVariablesProfile() || {}, m = v.map_nozzles || [], fresh = on && m.some(function(n, i) { return n !== i })
        if (pending("mapping")) return
        // As Sovol does: it starts with every head as itself
        change("mapping", "the choice of toolheads", on, "SAVE_VARIABLE VARIABLE=map_nozzles_enabled VALUE=" + (on ? "True" : "False") + (fresh ? "\nSAVE_VARIABLE VARIABLE=map_nozzles VALUE='\"0123456\"'" : ""), !!v.map_nozzles_enabled, printing)
        if (fresh && !printing) qmlWebSocketClient.setNozzlesMapList([0, 1, 2, 3, 4, 5, 6])
    }
    // "Options for This Print". The printer has one value for each of these, so the choice is made there, and the
    // value from before goes back after the print. The list is in Moonraker's database: a restart, a power cut or a
    // cancelled print cannot lose it. set: by key { was, now }. used: a print has started with it.
    property var once: ({ path: "", used: false, set: {} })
    readonly property bool onceAny: Object.keys(once.set).length > 0
    function keepOnce(o) { once = o; post("/server/database/item", { namespace: "m1d_screen", key: "once", value: o }) }
    function onceNow(key) {         // what the printer has, or undefined if it is not known yet
        var v = qmlWebSocketParseProfiles.parseSaveVariablesProfile() || {}, d = qmlWebSocketParseProfiles.parseDeviceStatesProfile() || {}, some = Object.keys(v).length > 0
        if (key === "timelapse") return d.timelapse_enabled === undefined ? undefined : !!d.timelapse_enabled
        if (key === "watch" && hasWatch) return String(watch.mode)
        if (key === "o:bed_scan") { var o = startOption("bed_scan"); return o ? String(o.actual) : undefined }
        return !some ? undefined : key === "mapping" ? !!v.map_nozzles_enabled : key === "backup" ? !!v.continue_printing_nozzle_enabled : !!v.spaghetti_detection
    }
    function onceSend(key, value) {
        if (key === "mapping") setMapping(value)
        else if (key === "o:bed_scan") { var o = startOption("bed_scan"); if (o) setOption(o, String(value), false) }
        else if (key === "timelapse") setTimelapse(value)
        else if (key === "watch" && hasWatch) setWatch(value)
        else if (key === "watch") flip("watch", "Spaghetti Detection", value, function(v) { qmlWebSocketClient.setSpaghettiDetectionSwitch(v); return "SPAGHETTI_MONITOR ENABLE=" + (v ? 1 : 0) })
        else if (key === "backup") {
            var n = value === false ? -1 : Number(value), c = "SAVE_VARIABLE VARIABLE=continue_printing_nozzle_"
            want("backup", "the backup spool", String(n), (n >= 0 ? c + "src VALUE=" + printOptions.src + "\n" + c + "tgt VALUE=" + n + "\n" : "") + c + "enabled VALUE=" + (n >= 0 ? "True" : "False"))
        }
    }
    function onceCopy() { var l = {}; for (var k in once.set) l[k] = once.set[k]; return l }
    function oneTime(key, value) {
        if (printing || (pending(key) && key !== "watch" && key !== "backup" && key !== "o:bed_scan")) return
        var l = onceCopy(), on = key === "backup" ? value !== "-1" : value
        // A backup spool belongs to one print, so without a choice there is none
        if (!l[key]) l[key] = { was: key === "backup" ? false : shown(key, onceNow(key)) }
        if (String(l[key].was) === String(on)) delete l[key]; else l[key] = { was: l[key].was, now: on }
        keepOnce({ path: String((qmlWebSocketParseProfiles.parseJobGcodeData() || {}).path || ""), used: false, set: l })
        onceSend(key, value)
    }
    // A change in Settings is for all prints
    function onceDrop(key) { if (once.set[key]) { var l = onceCopy(); delete l[key]; keepOnce({ path: once.path, used: once.used, set: l }) } }
    function onceHelp(key) {
        var r = once.set[key]
        if (!r) return ""
        var name = String(r.was) === "true" ? "On" : String(r.was) === "false" ? "Off" : ""
        if (key === "o:bed_scan") name = scanNames[r.was] || String(r.was)
        for (var i = 0; name === "" && i < 3; i++) if (watchChoices[i][0] === r.was) name = watchChoices[i][1]
        return "This choice is for one print. After that print: " + name
    }
    function onceUsed() { if (onceAny && !once.used) keepOnce({ path: once.path, used: true, set: once.set }) }
    // After a power cut Sovol's program sets the choice of toolheads and the backup again for the rest of the print
    function onceHold() {
        var l = onceCopy()
        if (!l.mapping && onceNow("mapping") !== undefined) l.mapping = { was: onceNow("mapping"), now: null }
        if (!l.backup) l.backup = { was: false, now: null }
        keepOnce({ path: once.path, used: true, set: l })
    }
    // Puts the values back. It tries again until the printer shows them
    property var onceTries: ({})
    function onceBack() {
        var l = onceCopy(), wait = false
        for (var k in once.set) {
            var a = onceNow(k), r = once.set[k]
            if (pending(k)) { wait = true; continue }
            if (a === undefined) { wait = true; continue }
            if (String(a) === String(r.was) || onceTries[k] > 4) { delete l[k]; continue }
            wait = true; onceTries[k] = (onceTries[k] || 0) + 1; onceSend(k, r.was)
        }
        if (Object.keys(l).length !== Object.keys(once.set).length) keepOnce({ path: once.path, used: once.used, set: l })
        if (!wait) onceTries = ({})
    }
    readonly property bool onceDue: onceAny && online && ready && phase !== "" && running === "" && free && waiting === "" && !powerCut.visible && (once.used || !(page >= 11 && page <= 14))
    property real onceSince: Date.now()     // when the printer came up: the question after a power cut comes first
    onOnceDueChanged: if (onceDue) { onceTries = ({}); onceTimer.interval = once.used ? Math.max(2000, onceSince + 20000 - Date.now()) : 300000; onceTimer.restart() } else onceTimer.stop()
    // Without a print the choices stay for 5 minutes, for a look at a head or a load from print set-up
    Timer { id: onceTimer; onTriggered: { if (!ui.onceDue) return; ui.onceBack(); if (ui.onceAny) { interval = 2000; restart() } } }
    function leaveEdit() { go(editFrom[0], editFrom[1]) }
    property string wifiSub: ""     // our page that it was opened from
    function leaveWifi() { var n = wifiSub; wifiSub = ""; if (wifiFrom[1] === 41) go(4, 4); else returnTo([wifiFrom[0], wifiFrom[1], n]) }
    function openWifi() { qmlWebSocketClient.fetchWiFiList(); host.lastPageMemory(); wifiSub = sub; go(4, 41) }
    function openHead(n) { if (!busy) selected = n; go(3, 3) }
    // From Home: its temperature and movement. In a print, a load, an unload or with a problem: the Filament page, which shows it
    function openFrom(n) { var p = page; openHead(n); fromSetup = p }      // here, because the page that asks closes at once
    property int fromSetup: 0       // The Filament page was opened from Print Setup: the arrow goes back to it
    function openTile(n) {
        if (!ready || busy || host.isError || phase === "printing" || heads[n].state === 3 || jobBad.indexOf(n) >= 0) { openHead(n); return }
        selected = n; go(2, 21)
    }
    // Makers. Sovol's program knows two and takes the temperatures from them, so it is told Generic
    // for every other one. The name itself is kept by the printer, with the type and colour it
    // belongs to: if those change somewhere else, the name goes too.
    readonly property var kept: (s.save_variables || {}).variables || ({})
    readonly property bool moreMakers: !!s.save_variables && (s.backup_match === undefined || s.backup_match === null || s.backup_match.makers === true)
    // Roughly by how much each one is used. A name that is stored with a toolhead must stay as it is here
    readonly property var makers: ["Bambu Lab", "SUNLU", "ELEGOO", "eSUN", "Polymaker", "Overture", "Creality", "Anycubic", "JAYO", "Hatchbox", "Prusament", "Eryone", "Inland", "Geeetech", "ZIRO", "Amolen", "Kingroon", "DEEPLEE", "TINMORRY", "QIDI Tech", "FLASHFORGE", "Duramic 3D", "Spectrum", "Devil Design", "3DJAKE", "colorFabb", "Fillamentum", "Fiberlogy", "Protopasta", "3DXTech"]
    property var firstMakes: []         // what the owner of this printer wants at the top: makes_first in the printer's database
    // The first ones, those of Sovol's program, all others, then the names that were typed here
    function makeList(sovols) {
        var out = [], seen = {}
        firstMakes.concat(sovols, moreMakers ? makers.concat(ownMakers) : []).forEach(function(m) { var k = String(m).toLowerCase(); if (!seen[k]) { seen[k] = true; out.push(m) } })
        return out
    }
    // A name that was typed, as the list writes it
    function makeNamed(name, sovols) { return makeList(sovols).filter(function(m) { return m.toLowerCase() === name.toLowerCase() })[0] || name }
    readonly property var ownMakers: String(kept.head_makers_own || "").split("/").filter(function(m) { return m !== "" })
    function plainColour(c) { return String(c || "").toLowerCase().replace("#", "").slice(-6) }
    function makerOf(n, info) {
        var sovol = info.filament_supplier || "", own = String(kept["head_maker_t" + n] || "").split("/")
        return sovol === "Generic" && own.length === 3 && own[0] !== "" && own[1] === info.filament_type && own[2] === plainColour(info.filament_color) ? own[0] : sovol
    }
    function keep(name, value) { qmlWebSocketClient.sendGcode("SAVE_VARIABLE VARIABLE=" + name + " VALUE='\"" + value + "\"'") }
    function keepMaker(n, maker, type, colour) { keep("head_maker_t" + n, maker === "" ? "" : maker + "/" + type + "/" + plainColour(colour)) }
    function cleanMaker(text) { return String(text).replace(/[^A-Za-z0-9 .+-]/g, " ").replace(/\s+/g, " ").trim().slice(0, 20) }
    // Custom colours, the newest first. The Device page in the slicer uses the same list, so it is read again before each change
    property var ownColours: []
    function readColours(then) {
        get("/server/database/item?namespace=m1d_screen&key=own_colours", function(r) {
            var v = (r || {}).value
            if (Array.isArray(v)) v = v.filter(function(c) { return /^#[0-9a-f]{6}$/.test(String(c)) }).slice(0, 12)
            if (Array.isArray(v) && JSON.stringify(v) !== JSON.stringify(ownColours)) ownColours = v
            if (then) then()
        })
    }
    function keepColours(l) { ownColours = l; post("/server/database/item", { namespace: "m1d_screen", key: "own_colours", value: l }) }
    function otherColours(c) { return ownColours.filter(function(x) { return x !== c }) }
    function addColour(c) { c = c.toLowerCase(); ownColours = [c].concat(otherColours(c)).slice(0, 12); readColours(function() { keepColours([c].concat(otherColours(c)).slice(0, 12)) }) }
    function dropColour(c) { c = c.toLowerCase(); ownColours = otherColours(c); readColours(function() { keepColours(otherColours(c)) }) }
    // My Filaments: { id, maker, type, colour, grams (null: not known), head (-1: not in the printer) }
    property var ownSpools: []
    property bool spoolsRead: false
    property var strangers: ({})        // a spool whose toolhead shows a different filament, seen one time
    function keepSpools(l) { ownSpools = l; post("/server/database/item", { namespace: "m1d_screen", key: "my_filaments", value: l }) }
    function changeSpools(change) { keepSpools(ownSpools.map(function(o) { return Object.assign({}, o, change(o) || {}) })) }
    // Quiet Hours: { on, from, to (hours), swap (the speed level), fans, was: what comes back after it, null outside of it }
    property var night: ({ on: false, from: 22, to: 7, swap: "middle", fans: true, was: null })
    readonly property bool nightNow: !!night.was
    readonly property var nightSpeeds: swapChoices.filter(function(l) { return l[0] !== "tuned" && l[0] !== "fast" && !(l[0] === "stock" && swap.stock_available === false) })
    function setNight(change) {
        // A new choice in the quiet hours counts now: the normal settings come back, then the check below sets the new ones
        if (night.was && (change.on === false || change.swap !== undefined || change.fans !== undefined)) endNight()
        night = Object.assign({}, night, change); post("/server/database/item", { namespace: "m1d_screen", key: "quiet_hours", value: night }); nightCheck.restart()
    }
    function endNight() {
        var w = night.was; if (!w) return
        // What the person changed in the quiet hours stays
        if (w.swap !== undefined && shown("swap", String(swap.level).toLowerCase()) === w.swapSet) setSwap(w.swap)
        if (w.fans === false && quiet) setQuiet(false)
        night = Object.assign({}, night, { was: null }); post("/server/database/item", { namespace: "m1d_screen", key: "quiet_hours", value: night })
    }
    function checkNight() {
        if (!spoolsRead || !online || !ready || !knows || (!night.on && !night.was) || once.set.swap || (trial && trial.moves)) return
        var h = T.local(new Date()).getUTCHours(), inside = night.on && (night.from < night.to ? h >= night.from && h < night.to : h >= night.from || h < night.to)
        if (!inside) { endNight(); return }
        if (night.was) return
        var w = {}, level = shown("swap", String(swap.level).toLowerCase()), t = swapSeconds(level), q = swapSeconds(night.swap)
        // Only to a slower speed
        if (hasSwap && t !== null && q !== null && q > t + 0.05) { w.swap = level; w.swapSet = night.swap; setSwap(night.swap) }
        if (night.fans && showQuiet && !quiet && !pending("quiet")) { w.fans = false; setQuiet(true) }
        night = Object.assign({}, night, { was: w }); post("/server/database/item", { namespace: "m1d_screen", key: "quiet_hours", value: night })
    }
    Timer { id: nightCheck; interval: 1500; onTriggered: ui.checkNight() }
    Timer { interval: 20000; repeat: true; running: ui.night.on || ui.nightNow; onTriggered: ui.checkNight() }
    // All values of the screen together: so an answer without a list means "no list yet", and no answer never empties the list
    function readSpools() {
        if (spoolsRead) return
        get("/server/database/item?namespace=m1d_screen", function(r) {
            // A new printer has nothing of this screen yet: then the answer is an error, and only the list of all names tells it from a lost answer
            if (r === null) get("/server/database/list", function(l) { if (l && Array.isArray(l.namespaces) && l.namespaces.indexOf("m1d_screen") < 0) ui.takeKept({}) })
            else ui.takeKept(r.value)
        })
    }
    function takeKept(all) {
            var v = (all || {}).my_filaments
            if (!all || typeof all !== "object" || ui.spoolsRead) return
            ui.sovolOff = all.sovol_updates === false
            if (Array.isArray(v)) ui.ownSpools = v.filter(function(o) { return o && o.id && o.type && /^#/.test(String(o.colour)) }).map(function(o) { return { id: String(o.id), maker: String(o.maker || ""), type: String(o.type), colour: String(o.colour), grams: typeof o.grams === "number" ? o.grams : null, head: o.head >= 0 && o.head < 7 ? o.head : -1 } })
            if (all.quiet_hours && all.quiet_hours.from >= 0) ui.night = Object.assign({}, ui.night, all.quiet_hours)
            if (Array.isArray(all.makes_first)) ui.firstMakes = all.makes_first.map(ui.cleanMaker).filter(String).map(function(m) { return ["Sovol", "Generic"].concat(ui.makers).filter(function(x) { return x.toLowerCase() === m.toLowerCase() })[0] || m })
            if (/^\d+\.\d+\.\d+$/.test(String(all.update_seen)) && newer(all.update_seen, ui.modSeen)) ui.modSeen = String(all.update_seen)
            kinds.read(all.own_types)
            ui.spoolsRead = true
            nightCheck.restart()
    }
    Timer { interval: 8000; repeat: true; running: ui.visible && ui.online && !ui.spoolsRead; onTriggered: ui.readSpools() }
    function spoolKey(o) { return [o.maker, o.type, plainColour(o.colour)].join("|") }
    function spoolIn(n) { for (var i = 0; i < ownSpools.length; i++) if (ownSpools[i].head === n) return ownSpools[i]; return null }
    function headGrams(n) { var g = gramsOf(n); return g === "" ? null : parseFloat(g) }
    function spoolGrams(o) { var g = o.head >= 0 && filamentId(o.head) === spoolKey(o) ? headGrams(o.head) : null; return g !== null ? g : o.grams }
    // The weight of the spools in the printer, and a spool that is not there any more. The printer can show a new filament some seconds late, so it leaves only the second time
    function noteSpools(now) {
        if (!spoolsRead || !knowsFilament || !ownSpools.length) return
        var differs = false, seen = {}
        var l = ownSpools.map(function(o) {
            if (o.head < 0) return o
            if (filamentId(o.head) !== spoolKey(o)) {
                if (now || !strangers[o.id]) { seen[o.id] = true; return o }
                differs = true; return Object.assign({}, o, { head: -1 })
            }
            var g = headGrams(o.head)
            if (g === null || (o.grams !== null && Math.abs(g - o.grams) < 10)) return o
            differs = true; return Object.assign({}, o, { grams: g })
        })
        if (!now) strangers = seen
        if (differs) keepSpools(l)
    }
    Timer { interval: 60000; repeat: true; running: ui.visible && ui.online && ui.ownSpools.length > 0; onTriggered: ui.noteSpools(false) }
    // Edit saves toolhead n. id: the spool that comes in, "" if the old one only leaves
    function changeSpool(n, id) {
        var g = headGrams(n)
        changeSpools(function(o) { return o.id === id ? { head: n } : o.head === n ? { head: -1, grams: g !== null ? g : o.grams } : null })
    }
    function addSpool(edit) {
        var v = edit.is, id = String(Date.now())
        keepSpools([{ id: id, maker: v.maker, type: v.type, colour: v.colour, grams: v.grams === "OFF" ? null : Number(v.grams), head: edit.moved ? -1 : edit.n }].concat(ownSpools))
        if (edit.moved) edit.spool = id
        return id
    }
    function dropSpool(id) { keepSpools(ownSpools.filter(function(o) { return o.id !== id })) }
    function addMaker(name) { if (makers.indexOf(name) < 0 && ownMakers.indexOf(name) < 0) keep("head_makers_own", ownMakers.concat([name]).slice(-40).join("/")) }
    function gramsOf(n) { var g = shown("spool" + n, (ahead.spools || [])[n]); return g === "OFF" ? "" : g == null ? "" : Math.round(g) + " g" }
    readonly property var amount: ({ show: askAmount })
    function setGrams(n, g) { want("spool" + n, "the filament amount of T" + n, g, "SPOOL_LEFT HEAD=" + n + " GRAMS=" + g) }
    // use: takes the number instead of the printer, for a page that saves later
    // The nozzle temperature for a load of an own type: only stored, nothing heats
    function askLoadHeat(now, use) {
        pad.show("Load Temperature", "", kinds.hottest, [210, 230, 250], use, { unit: "\u00b0", clears: false, first: now > 0 ? now : "", note: kinds.coldest + " to " + kinds.hottest + "\u00b0. The filament box shows it", verb: "Set", only: true })
    }
    function askChanges(now, most, lasts, use) {
        pad.show("Toolhead Changes", "", most, [10, 150, 1000].filter(function(n) { return n <= most }), function(v) { if (v > 0) use(v) },
                 { unit: "", clears: false, first: now > 0 ? now : "", note: "1 to " + most, tells: function(n) { return T.time(lasts(n)) }, verb: "Set" })
    }
    function askAmount(n, now, use) {
        var g = use ? now : gramsOf(n)
        pad.show("Filament on the T" + n + " spool", g, 9999, [1000, 750, 500, 250], use || function(v) { setGrams(n, v < 0 ? "OFF" : v) },
                 { unit: "g", clears: g !== "", first: g, note: "Printing subtracts what it uses", verb: use ? "Set" : "Save" })
    }
    function shareOf(n) { var g = shown("spool" + n, (ahead.spools || [])[n]); return g == null || g === "OFF" ? 1 : Math.min(1, g / 1000) }
    // Every nozzle heater off. The bed stays as it is.
    readonly property var warm: { var out = []; for (var n = 0; n < 7; n++) if (heads[n].target > 0) out.push(n); return out }
    function coolAll() {
        ask.show("Cool all toolheads?", "It sets the heaters of " + T.names(warm.map(function(n) { return "T" + n })) + " to off. The bed heater does not change.", "Cool all toolheads", "Cancel", function() {
            qmlWebSocketClient.sendGcode(ui.warm.map(function(n) { return "SET_HEATER_TEMPERATURE HEATER=" + (n ? "Nozzle_" + n : "extruder") + " TARGET=0" }).join("\n"))
        })
    }
    function pushMore(n) {
        var t = loadHeat(n) || 0
        if (t < 170 || t > 300) { ask.show("T" + n + " has no temperature", "Set the filament type of T" + n + " first.", "OK"); return }
        if (n === 0 && doing === "") byHand = 30
        run("PUSH_OUT_MORE HEAD=" + n + " TEMP=" + t + " MM=30", "Extruding more from T" + n, 600)
    }
    onDoingChanged: if (doing === "") {
        noTail()
        coolBed()
        if (backs) backWait.restart()
    }
    // A load of T0 that ended well is the proof: before it the old end was out, and a person pushed the new one in. So there is no question after it
    function zeroLoaded() {
        if (guesses && (asksPush || (filamentSteps.at_nozzle || [])[0] === false)) return      // Sovol's program calls each load that ran to its end a success
        if (isOut(0) || (s["gcode_button nozzle_pla"] || {}).state !== "PRESSED" || (s["filament_switch_sensor nozzle_filament_0"] || {}).filament_detected !== true) return
        t0Cut = false; keepT0(true); t0Proved = true
    }
    // New problems in the printer's messages, for the bell. Reading them sets the count to zero.
    property int problems: 0
    property real problemsSeen: -1
    function countProblems() {
        if (problemsSeen < 0) {
            get("/server/database/item?namespace=m1d_screen&key=messages_seen", function(r) {
                var v = Number((r || {}).value)
                if (v > 0) problemsSeen = v; else readProblems(Date.now() / 1000)
            })
            return
        }
        get("/server/gcode_store?count=300", function(r) {
            if (r && r.gcode_store) problems = r.gcode_store.filter(function(l) { return l.time > ui.problemsSeen && l.type !== "command" && T.news(l.message) }).length
        })
    }
    function readProblems(time) {
        problems = 0
        if (time <= problemsSeen) return
        problemsSeen = time
        post("/server/database/item", { namespace: "m1d_screen", key: "messages_seen", value: time })
    }
    Timer { interval: 8000; repeat: true; triggeredOnStart: true; running: ui.visible && ui.online && ui.sub === ""; onTriggered: ui.countProblems() }
    // The colours, and when each calibration was last done
    property string darkSet: "black"    // the dark colours to go back to from light mode
    function setColours(name) {
        T.set = name
        if (name !== "light" && name !== darkSet) { darkSet = name; post("/server/database/item", { namespace: "m1d_screen", key: "dark", value: name }) }
        post("/server/database/item", { namespace: "m1d_screen", key: "colours", value: name })
    }
    Binding { target: T; property: "zone"; value: Number((qmlWebSocketParseProfiles.parseSysConfigProfile() || {}).timezone_min) || 0 }
    property var calibrated: ({})
    // Flow and K factor belong to the filament (maker, type and colour), not to the head that printed the test.
    // fil: id -> { flow (start), use (for the K test), k, step, flowResult, kResult }, a result is { v, temp, head, time, guess }.
    // head: n -> { flowTest, flowId, kTest, kId (the filament of its last test), flowGuess, kGuess (it was noted after the start), mark, kmark, at, kat (what was noted) }
    property var flowKept: ({ fil: {}, head: {} })
    // A test without an answer is over when something else is printed: its print is gone from the bed. old: that test
    readonly property var flowRaw: (s.flow_test || {}).now || ({})
    function flowMark(t) { return [t.kind, t.step, t.head, t.start, t.temp, t.flow, (t.values || []).length].join() }
    readonly property bool flowGone: flowRaw.state === "pick" && !!flowKept.old && flowKept.old === flowMark(flowRaw)
    readonly property var flowNow: flowGone ? ({}) : flowRaw
    function setFlowOld(mark) { if ((flowKept.old || "") !== mark) { flowKept = Object.assign({}, flowKept, { old: mark }); flowSave.restart() } }
    function checkFlowOld() {
        if (!flowRead) return
        if (flowRaw.state === "making" || flowRaw.state === "printing") setFlowOld("")
        else if (flowRaw.state === "pick" && printing && file !== "" && testKind(file) === "") setFlowOld(flowMark(flowRaw))
    }
    function endFlowTest() { setFlowOld(flowMark(flowRaw)); qmlWebSocketClient.sendGcode("CALIBRATION_CLEAR") }
    property bool flowRead: false       // the kept values are here
    property string flowPhase: ""
    function filamentId(n) { var h = heads[n]; return [h.maker || "", h.type, plainColour(h.color)].join("|") }
    function filamentName(id) { var p = String(id).split("|"); return ((p[0] || "") + " " + (p[1] || "")).trim() }
    readonly property bool knowsFilament: heads[0].sure && !!s.save_variables && (qmlWebSocketParseProfiles.getPrinterHeatProfile("T0") || {}).filament_type !== undefined
    function keepIn(part, key, what) {
        var all = Object.assign({}, flowKept), group = Object.assign({}, all[part])
        group[key] = Object.assign({}, group[key] || {}, what); all[part] = group; flowKept = all; flowSave.restart()
    }
    // A make (at 0) or a type (at 1) has another name: its test results stay
    function renameFlow(at, old, name) {
        var out = {}, any = false
        for (var k in flowKept.fil) { var p = k.split("|"); if (p[at] === old) { p[at] = name; any = true } out[p.join("|")] = flowKept.fil[k] }
        if (any) { flowKept = Object.assign({}, flowKept, { fil: out }); flowSave.restart() }
    }
    function flowOf(n) { return flowKept.fil[filamentId(n)] || {} }
    function keepFlow(n, what) { keepIn("fil", filamentId(n), what) }
    Timer { id: flowSave; interval: 700; onTriggered: ui.post("/server/database/item", { namespace: "m1d_screen", key: "flow_by_filament", value: ui.flowKept }) }
    readonly property var flowNews: s.flow_test || null
    onFlowNewsChanged: { checkFlowOld(); noteFlow() }
    onFlowReadChanged: { checkFlowOld(); noteFlow() }
    onKnowsFilamentChanged: noteFlow()
    function noteFlow() {
        if (!flowRead || !flowNews || !knowsFilament) return
        var now = flowNews.now || {}, n = now.head, results = flowNews.results || {}, kind = now.kind
        var test = [kind, now.step, now.start, now.temp].join(), runs = now.state === "making" || now.state === "printing", was = flowPhase
        flowPhase = now.state || "idle"
        // The filament in the head when the test began. After a restart of the screen the noted one stays
        var tests = runs || now.state === "pick" || now.state === "picked", noted = (flowKept.head[n] || {})[kind + "Test"] === test
        if (tests && n != null && (!noted || (runs && was !== "making" && was !== "printing" && was !== ""))) {
            var begun = {}; begun[kind + "Test"] = test; begun[kind + "Id"] = filamentId(n); begun[kind + "Guess"] = !runs; begun[kind + "When"] = runs ? Math.round(Date.now() / 1000) : 0; keepIn("head", n, begun)
        }
        // What the printer kept for each choice. Without a noted test the filament is a guess: the one in the head now
        function note(h, k, r, time, what) {
            var own = flowKept.head[h] || {}, same = Number(h) === n && kind === k && own[k + "Test"] === test, sure = same && !own[k + "Guess"]
            what[k + "Result"] = { v: r.v, temp: r.temp, head: Number(h), time: time, guess: !sure }
            keepIn("fil", same ? own[k + "Id"] : filamentId(h), what)
        }
        for (var h in results) {
            var r = results[h]
            if (r.flow != null && (r.flow_time || 0) > ((flowKept.head[h] || {}).at || 0)) { note(h, "flow", { v: r.flow, temp: r.flow_temp }, r.flow_time, { flow: r.flow_next != null ? r.flow_next : r.flow, use: r.flow }); keepIn("head", h, { at: r.flow_time }) }
            if (r.k != null && (r.k_time || 0) > ((flowKept.head[h] || {}).kat || 0)) { note(h, "k", { v: r.k, temp: r.k_temp }, r.k_time, { k: r.k_next != null ? r.k_next : r.k }); keepIn("head", h, { kat: r.k_time }) }
        }
        // The choice of just now. The next test does not always start at the best one
        if (now.state !== "picked" || n == null || now.pick == null) return
        var mark = [now.step, now.start, now.pick, now.again].join(), old = flowKept.head[n] || {}, from = now.next != null ? now.next : now.pick, step = now.again ? now.step : "yolo"
        var time = (results[n] || {})[kind + "_time"] || Math.round(Date.now() / 1000), of = { v: now.pick, temp: now.temp }
        if (kind === "flow" && old.mark !== mark) { note(n, "flow", of, time, { flow: from, use: now.pick, step: step }); keepIn("head", n, { mark: mark }) }
        if (kind === "k" && old.kmark !== mark) { note(n, "k", of, time, { k: from }); keepIn("head", n, { kmark: mark }) }
    }
    // The region of the clock. The printer keeps only the minutes from UTC, so summer time is set here.
    property string region: "own"
    readonly property int zoneNow: Number((qmlWebSocketParseProfiles.parseSysConfigProfile() || {}).timezone_min) || 0
    function setZone(z, hold) { want("zone", "the time zone", z, function(v) { qmlWebSocketClient.setTimezone(v) }, hold || 0, function() { return ui.zoneNow }) }
    function setRegion(name) { region = name; post("/server/database/item", { namespace: "m1d_screen", key: "region", value: name }); checkZone() }
    function checkZone() { if (region === "own" || !online || pending("zone")) return; var z = T.offset(region, Date.now()); if (z !== zoneNow) setZone(z, 0) }
    Timer { interval: 60000; repeat: true; running: ui.visible && ui.region !== "own"; triggeredOnStart: true; onTriggered: ui.checkZone() }
    function readKept() {
        get("/server/database/item?namespace=m1d_screen&key=fan_test", function(r) { var v = (r || {}).value; if (v && v.heads && !ui.fanStopped(v.fault) && (!ui.fanResult || v.time > ui.fanResult.time)) ui.fanResult = v; ui.readFanResult() })
        get("/server/database/item?namespace=m1d_screen&key=last_level", function(r) { var v = (r || {}).value; if (v && v.rounds && v.rounds.length && (!ui.lastLevel || v.time > ui.lastLevel.time)) ui.lastLevel = v; ui.readLevel() })
        get("/server/database/item?namespace=m1d_screen&key=flow_by_filament", function(r) { var v = (r || {}).value; if (!ui.flowRead) { if (v && v.fil && v.head) ui.flowKept = v; ui.flowRead = true } })
        get("/server/database/item?namespace=m1d_screen&key=home_times", function(r) { var v = (r || {}).value; if (v && typeof v === "object") ui.homeTimes = v })
        get("/server/database/item?namespace=m1d_screen&key=job_times", function(r) { var v = (r || {}).value; if (v && typeof v === "object") ui.jobTimes = Object.assign({}, v, ui.jobTimes) })
        get("/server/database/item?namespace=m1d_screen&key=files_in_rows", function(r) { if ((r || {}).value === true) ui.filesInRows = true })
        get("/server/database/item?namespace=m1d_screen&key=restarted", function(r) { var v = (r || {}).value; if (v > ui.restartedAt) ui.restartedAt = v })
        get("/server/database/item?namespace=m1d_screen&key=region", function(r) { var v = (r || {}).value; if (typeof v === "string" && T.zones.some(function(z) { return z[0] === v })) ui.region = v })
        readSpools()
        readColours()
        get("/server/database/item?namespace=m1d_screen&key=quiet", function(r) { if ((r || {}).value === true) ui.quietKept = true })
        get("/server/database/item?namespace=m1d_screen&key=dark", function(r) { var v = (r || {}).value; if (v && v !== "light" && T.all[v]) ui.darkSet = v })
        get("/server/database/item?namespace=m1d_screen&key=colours", function(r) { var v = (r || {}).value; if (v && T.all[v]) { T.set = v; if (v !== "light") ui.darkSet = v } })
        get("/server/database/item?namespace=m1d_screen&key=later", function(r) { var v = (r || {}).value; if (v && v.clear) delete v.clear; if (v && typeof v === "object" && Object.keys(v).length) { ui.latersLost = ui.running === ""; ui.laters = v } })
        get("/server/database/item?namespace=m1d_screen&key=whys", function(r) { var v = (r || {}).value; if (Array.isArray(v) && !ui.whys.length) ui.whys = v })
        get("/server/database/item?namespace=m1d_screen&key=last_end", function(r) { var v = (r || {}).value; if (v && v.file && v.how && typeof v.percent === "number" && !ui.lastEnd) ui.lastEnd = v })
        get("/server/database/item?namespace=m1d_screen&key=next_speed", function(r) { var v = Number((r || {}).value); if (v >= 0.5 && v <= 1.5) ui.nextSpeed = v })
        get("/server/database/item?namespace=m1d_screen&key=once", function(r) { var v = (r || {}).value; if (v && v.set) delete v.set.clear; if (v && v.set && Object.keys(v.set).length && !ui.onceAny) { ui.once = v; if (ui.printing) ui.onceUsed() } })
        get("/server/database/item?namespace=m1d_screen&key=t0_loaded", function(r) { var v = (r || {}).value; if (typeof v === "boolean" && ui.t0Kept === null) ui.t0Kept = v })
        get("/server/database/item?namespace=m1d_screen&key=unloaded", function(r) { var v = (r || {}).value; if (Array.isArray(v) && !ui.outs.length) ui.outs = v.filter(function(n) { return n >= 0 && n < 7 }); ui.outsRead = true })
        get("/server/database/item?namespace=m1d_screen&key=head_empty", function(r) { var v = (r || {}).value; if (Array.isArray(v) && !ui.emptied.length) ui.emptied = v.filter(function(n) { return n > 0 && n < 7 }) })
        get("/server/database/item?namespace=m1d_screen&key=calibrated", function(r) { var v = (r || {}).value; if (v && typeof v === "object") ui.calibrated = v })
        get("/server/database/item?namespace=m1d_screen&key=calibration_run", function(r) { jobs.resume((r || {}).value) })
    }
    property real told: 0               // when our page told the end of a calibration
    function noteCalibrated(list) {
        var c = {}, now = Date.now() / 1000
        for (var k in calibrated) c[k] = calibrated[k]
        list.forEach(function(n) { c["step" + n] = now })
        calibrated = c
        post("/server/database/item", { namespace: "m1d_screen", key: "calibrated", value: c })
    }
    // The end of a file says how many grams each filament needs, and which toolhead prints it. direct: the commands
    // name the real toolheads (SovolSlicer sent it). false: they name the filaments. null: not known
    function readNeeds(path, done) {
        var name = String(path || "").replace(/^\/home\/sovol\/printer_data\/gcodes\//, ""), over = false
        function finish(v) { if (!over) { over = true; done(v) } }
        readPart(name, "-60000", function(t) {
            var g = /; filament used \[g\] = ([0-9., ]+)/.exec(t || ""), l = /; filament used \[mm\] = ([0-9., ]+)/.exec(t || ""), m = /; filament_map = ([0-9, ]+)/.exec(t || "")
            if (!g) { finish(null); return }
            var out = { grams: g[1].split(",").map(Number), mm: l ? l[1].split(",").map(Number) : [], map: m ? m[1].split(",").map(Number) : [], direct: null }
            var n = /; total layers count = (\d+)/.exec(t), h = /; layer_height = ([0-9.]+)/.exec(t)
            get("/server/files/metadata?filename=" + encodeURIComponent(name), function(r) {
                var from = Number((r || {}).gcode_start_byte) || 0
                out.layers = n ? Number(n[1]) : Number((r || {}).layer_count) || 0; out.layer = h ? Number(h[1]) : Number((r || {}).layer_height) || 0; out.high = Number((r || {}).object_height) || 0
                var folder = name.indexOf("/") >= 0 ? name.replace(/[^\/]*$/, "") : "", widest = 0
                ;((r || {}).thumbnails || []).forEach(function(p) { if (p.width === p.height && p.width > widest) { widest = p.width; out.picture = folder + p.relative_path } })
                readPart(name, from + "-" + (from + 40000), function(t) {
                    var first = /(?:^|\n)[ ]*(?:_T_INNER [^\n;]*?\bT=|T)[0-6](?![0-9A-Za-z_])([^\n;]*)/.exec(t || "")
                    if (first) out.direct = /MAP=0/.test(first[1])
                    finish(out)
                })
            })
        })
    }
    function readPart(name, range, done) {
        var x = new XMLHttpRequest(), over = false
        function finish(v) { if (!over) { over = true; done(v) } }
        function small() { var n = Number(x.getResponseHeader("Content-Length")); return x.status === 200 && n > 0 && n <= 65536 }
        x.onreadystatechange = function() {
            // 200 is the full file. That is good for a small file only: Moonraker sends it when the part is all of it
            if (x.readyState === XMLHttpRequest.HEADERS_RECEIVED && x.status !== 206 && !small()) { finish(null); Qt.callLater(function() { x.abort() }); return }       // not at once: abort() inside this function crashes Qt 5.12
            if (x.readyState === XMLHttpRequest.DONE) finish(x.status === 206 || small() ? x.responseText || "" : null)
        }
        x.open("GET", "http://127.0.0.1:7125/server/files/gcodes/" + name.split("/").map(encodeURIComponent).join("/"))
        x.setRequestHeader("Range", "bytes=" + range)
        x.send()
        reads = reads.filter(function(r) { return !r.over() }).concat([{ since: Date.now(), over: function() { return over }, stop: function() { finish(null); x.abort() } }])
    }
    // A read that gets no answer gives its connection back: there are only 6, for all that we ask
    property var reads: []
    Timer { interval: 1000; repeat: true; running: ui.reads.length > 0; onTriggered: ui.reads = ui.reads.filter(function(r) { if (!r.over() && Date.now() - r.since > 10000) r.stop(); return !r.over() }) }
    // The version of one of our add-ons, from the top of its file: 0 without the file, -1 when it is not known
    function partVersion(name, done) {
        var x = new XMLHttpRequest(), here = s[name] !== undefined
        x.onreadystatechange = function() {
            if (x.readyState !== XMLHttpRequest.DONE) return
            var m = /Version (\d+)/.exec(String(x.responseText || "").slice(0, 3000))
            done(m ? Number(m[1]) : here ? -1 : 0)
        }
        try { x.open("GET", "file:///home/sovol/klipper/klippy/extras/" + name + ".py"); x.send() } catch (e) { done(here ? -1 : 0) }
    }
    // Power. The printer may go before it answers.
    function power(way) {
        wait.show(way === "reboot" ? "Restarting the printer" : "Shutting down", way === "reboot" ? "This takes about 2 minutes" : "Wait 30 seconds. Then set the power switch to off")
        post("/machine/" + way, {})
        powerTimer.restart()
    }
    Timer { id: powerTimer; interval: 25000; onTriggered: if (ui.online && ui.ready) { wait.visible = false; ask.show("The printer did not do this", "It continues to operate. Use the power switch when the printer does not move.", "OK") } }
    readonly property bool hotNozzle: heads.some(function(h) { return h.temperature > 50 })
    // A running print still uses toolhead n. Its filament can only change in a pause. While the file is not read yet, each toolhead counts
    function inPrint(n) { return phase === "printing" && (!(ahead.needs || []).length || ahead.needs[n] > 0 || n === activeHead || n === swapHead) }
    function printHeats(n) { return inPrint(n) || (phase === "printing" && starting) }        // the start steps clean and measure with toolheads that the file does not use, too
    function editHead(n) { qmlWebSocketClient.setEditToolhead("T" + n); host.lastPageMemory(); go(3, 30) }

    // Settings
    // Type a temperature: 1 a head, 2 the bed, 3 the chamber
    // The temperature of a heater, null if not known, and the reading with its target
    function warmthOf(h) { var v = h === "bed" ? bedNow : h === "box" ? (knows ? chamber.current_temp : null) : heads[h.charAt(1)].told ? heads[h.charAt(1)].temperature : null; return v == null ? null : Number(v) }
    function readingOf(h) { return h === "bed" ? degrees(bedNow, bed.target, "bed") : h === "box" ? degrees(knows ? chamber.current_temp : null, chamber.target_temp, "box") : heat(heads[h.charAt(1)]) }
    // The temperature that a heater must have now, 0 if it is off
    function goalOf(h) { return Math.round((h === "bed" ? shown("hotbed", bed.target) : h === "box" ? shown("hotbox", chamber.target_temp) : hotNow("hot" + h.charAt(1), heads[h.charAt(1)].target)) || 0) }
    function askBed() { pad.show("Bed Temperature", degrees(bedNow, bed.target, "bed"), topBed(), [55, 60, 80], function(v) { ui.setBed(v, 0) }, null, "bed") }
    function askChamber() { pad.show("Chamber Temperature", degrees(knows ? chamber.current_temp : null, chamber.target_temp, "box"), Math.min(chamber.max_temp || 60, chamberHeat.max_target || 60), [40, 50, 60], function(v) { ui.setBox(v, 0) }, null, "box") }
    function askHead(n) { pad.show("T" + n + " Temperature", heat(heads[n]), topHead(n), [hotFor(n) - 20, hotFor(n), Math.min(topHead(n), hotFor(n) + 20)], function(v) { ui.setHead(n, v, 0) }, null, "T" + n) }
    function askPercent(kind, n) { percents.show(kind, n) }       // the speed, or the part fan of T0 (0) or of the others (1)
    function topBed() { return (qmlWebSocketParseProfiles.parseHeaterBedProfile() || {}).max_temp || 100 }
    function loadHeat(n) { return kinds.heatOf(n) || Number((qmlWebSocketParseProfiles.getPrinterHeatProfile("T" + n) || {}).temperature_max) }
    // The temperature for a load, an unload, Extrude and Retract: Sovol's program keeps it with the filament type of the toolhead
    function hotFor(n) { var type = heads[n].type, t = loadHeat(n); return Math.min(topHead(n), t >= 170 && t <= 300 ? t : T.hotOf(type)) }
    function topHead(n) { return (qmlWebSocketParseProfiles.getToolheadProfile("T" + n) || {}).max_temp || 280 }
    // Through Sovol's own functions, in steps too. The value shows until the printer has it.
    function hotNow(key, actual) { return Math.round(shown(key, lastHead >= 0 && key === "hot" + lastHead ? lastHeat : Math.round(actual || 0))) }
    function setHead(n, v, wait) { if (warmed === n) warmed = -1; want("hot" + n, "the temperature of T" + n, v, function(x) { qmlWebSocketClient.setExtruderTemp(String(n), x) }, wait, function() { return Math.round(ui.heads[n].target) }) }
    // Heat the bed first, wait until the heat is even, then do a job on it. This runs in the screen, not
    // in the printer's queue, so Stop works at once. { goal, was, commands, name, seconds, began, even }
    property var bedJob: null
    property int coolGoal: 0        // the bed heat that this job switched on
    readonly property int warmWait: 60
    readonly property int warmLeft: bedJob && bedJob.even ? Math.max(0, Math.ceil(warmWait - (clockNow - bedJob.even))) : warmWait
    readonly property int bedUsual: {
        var t = Math.round(((lastPrint || {}).metadata || {}).first_layer_bed_temp || 0)
        return t >= 40 ? Math.min(t, topBed()) : 60
    }
    readonly property bool bedWarm: (bed.target || 0) >= 40 && Math.abs((bed.temperature || 0) - bed.target) < 3
    function warmThen(commands, name, seconds) {
        clockNow = Date.now() / 1000
        bedJob = { goal: bedUsual, was: Math.round(bed.target || 0), commands: commands, name: name, seconds: seconds, began: clockNow, even: 0 }
        setBed(bedUsual, 0)
    }
    function stopWarm() { cancelled = true; var w = bedJob; bedJob = null; if (w && ready && !printing) setBed(w.was, 0) }
    function coolBed() { var g = coolGoal; coolGoal = 0; if (g > 0 && ready && !printing && Math.round(bed.target || 0) === g) setBed(0, 0) }
    Timer {
        interval: 1000; repeat: true; running: ui.bedJob !== null
        onTriggered: {
            var w = ui.bedJob, t = Math.round(ui.bed.target || 0)
            ui.clockNow = Date.now() / 1000
            // A print, a restart or another bed temperature ends it
            if (!ui.ready || ui.printing || ui.trial || (t !== w.goal && !ui.pending("hotbed"))) { ui.bedJob = null; return }
            if (ui.clockNow - w.began > 1500) { ui.stopWarm(); ask.show("The bed did not get warm", "It did not reach " + w.goal + "° in 25 minutes. " + (w.was ? "The bed goes back to " + w.was + "°." : "The bed heat is off."), "OK"); return }
            if (!w.even) { if (ui.bed.temperature >= w.goal - 1) ui.bedJob = Object.assign({}, w, { even: ui.clockNow }) }
            else if (ui.warmLeft <= 0) { ui.bedJob = null; ui.coolGoal = w.was ? 0 : w.goal; ui.run(w.commands, w.name, w.seconds) }
        }
    }
    function setBed(v, wait) { want("hotbed", "the bed temperature", v, function(x) { qmlWebSocketClient.setHeaterBedTemp(x) }, wait, function() { return Math.round(ui.bed.target || 0) }) }
    function setBox(v, wait) { want("hotbox", "the chamber temperature", v, function(x) { qmlWebSocketClient.setCavityTemp(x) }, wait, function() { return Math.round(ui.chamber.target_temp || 0) }) }
    function stepped(now, d, low, first, top) {
        if (now <= 0) return d > 0 ? first : 0
        var v = d > 0 ? Math.floor(now / 5) * 5 + 5 : Math.ceil(now / 5) * 5 - 5
        return v < low ? (d < 0 ? 0 : first) : Math.min(top, v)
    }
    function stepHead(n, d) { setHead(n, stepped(hotNow("hot" + n, heads[n].target), d, 150, 200, topHead(n)), 600) }
    function stepBed(d) { setBed(stepped(hotNow("hotbed", bed.target), d, 30, 50, topBed()), 600) }
    function stepBox(d) { setBox(stepped(hotNow("hotbox", chamber.target_temp), d, 30, 40, Math.min(chamber.max_temp || 60, chamberHeat.max_target || 60)), 600) }
    property alias kinds: typeBook
    property alias finder: nameFinder
    property alias keys: board      // the keyboard, the head picker and the colour mixer, for the pages
    property alias pickHead: picker
    property alias pickColour: colourPicker
    property alias checkPrint: printChecker
    property alias meshFull: fullMesh
    property alias wait: wait
    property alias mixer: mix
    // Sovol's message boxes
    property var boxes: []
    property string stuckFan: ""            // a window says that this fan does not turn
    function buttonsIn(o, out) {
        for (var i = 0; i < o.children.length; i++) { var c = o.children[i]; if (c.fontText !== undefined && c.clicked) out.push(c); else buttonsIn(c, out) }
        return out
    }
    function dressUp() {
        var known = ["DialogBox", "DialogText", "DialogTopTip", "DialogPrintingTip", "DialogPrintingWarning", "DialogOTAUpgrade"]
        for (var i = 0; i < host.data.length; i++) {
            var o = host.data[i], m = /^(\w+?)_QMLTYPE/.exec(String(o))
            if (!m || known.indexOf(m[1]) < 0 || !o.contentItem || !o.contentItem.children.length) continue
            var room = o.contentItem.children[0], under = []
            for (var j = 0; j < room.children.length; j++) under.push(room.children[j])
            var press = buttonsIn(room, []), need = { DialogBox: 3, DialogPrintingTip: 0, DialogOTAUpgrade: 2 }[m[1]] || 0
            if (press.length < need) continue           // not the box we know: leave it as it is
            dressing.createObject(room, { box: o, kind: m[1], under: under, pressable: press })
            boxes.push(o)
        }
    }
    Component { id: dressing; Dress { } }
    // Close a box of Sovol's when our own page already says the same: by its words, or null for
    // any message with only an OK button
    function hush(words) { Qt.callLater(function() { for (var i = 0; i < boxes.length; i++) { var b = boxes[i]; if (b.visible && (words ? words.test(b.tipText || "") : b.btnModel === 1 && b.jobModel === 0)) b.close() } }) }
    // The warning that T0 lays no plastic ends by itself. The printer can open Sovol's box for it but not close it
    readonly property var feedWatch: s.t0_feed_watch || null
    property bool feedWarned: false
    onFeedWatchChanged: {
        if (!feedWatch) return          // the older part, or the printer software starts
        if (feedWatch.warning) feedWarned = true
        else if (feedWarned) { feedWarned = false; hush(/^\W*T0 may not be laying plastic/) }
    }
    Connections {
        target: qmlWebSocketClient
        ignoreUnknownSignals: true
        onPromptMessageDialog: (msg) => { if (T.note(msg) !== "" || ui.notOurs(msg)) { ui.hush(new RegExp("^\\s*(## ?)?" + String(msg).replace(/^\s*## ?/, "").slice(0, 24).replace(/[^A-Za-z0-9 ]/g, "."))); ui.countProblems() } else if (ui.sub === "trouble" && F.explain(T.plain(msg), F.pauses).title === ui.troubleShort) ui.hush(null) }
    }
    // An error of a command that did not come from this screen opens no window: it goes to the bell. A print, a job of ours,
    // new filament and Sovol's own pages keep their window, and so does a person who has just touched the screen
    property real touchedAt: 0
    property real elseAt: 0
    onElsewhereChanged: if (!elsewhere) elseAt = Date.now() / 1000
    // A stop, a heater, a temperature, a control board, a stopped nozzle fan, or toolheads out of their docks: always a window, whoever started the job
    readonly property var alarms: /shut ?down|emergency|\bM112\b|lost communication|disconnect|\bmcu\b|communication (timeout|error)|timer too close|not heating|verify_heater|\bheater\b|thermistor|thermocouple|\bADC\b|overheat|too hot|temperature (reading|sensor|fault|out of|above|exceed)|\bhalt(ed)?\b|\bfire\b|short circuit|over ?current|\bRPM ?= ?0\b|fan .*(is not|isn.t) turning|hotends? (still )?dropped|put (the )?hotend back|FAULT state|state abnormal|no reliably attached|out of its dock|more than one dock is empty|head changes are locked|which head is on the carriage|should be on the carriage|no head was found/i
    function notOurs(msg) {
        if (alarms.test(String(msg))) return false
        var t = Date.now() / 1000
        return ready && ours && !printing && !paused && !ownJob && oursAt === 0 && !pullNow && !pullHeld && trouble === "" && (elsewhere || t - elseAt < 5 || t - touchedAt > 20)
    }
    // Sovol's box sets its download page up, then asks. We asked already.
    function installUpdate() {
        if (sovolOff || !spoolsRead) return
        host.getDialogOpen({ layout: 10, data: {} })
        for (var i = 0; i < boxes.length; i++) if (boxes[i].visible && boxes[i].otaType === 0) buttonsIn(boxes[i].contentItem.children[0], [])[0].clicked()
    }
    // A change shows at once. Until the printer has done it, the control says so. If the printer
    // refuses it, the old value comes back, with the reason. Quick changes of one number go out as one.
    property var wants: ({})        // by key: { key, name, value, send, hold, read, touched, since, sent, done, dirty }
    property int wantsTick: 0
    function shown(key, actual) { return wantsTick >= 0 && wants[key] ? wants[key].value : laters[key] ? laters[key].value : actual }
    function pending(key) { return wantsTick >= 0 && !!wants[key] }
    // Why a change is not there yet, if that takes longer than a moment. No word like "Changing": the new value shows at once, in orange
    function changing(key, brief) {
        if (wantsTick < 0 || !wants[key]) return laters[key] ? (brief ? "Later" : "Changes when " + laters[key].until + " ends") : ""
        if (brief || Date.now() - wants[key].since < 1500) return ""
        var why = trial ? (trial.id === "torture" || trial.id === "fastest" ? "this toolhead change" : "the test") : busy ? "the filament" : doing !== "" ? "the movement"
                : printing && starting ? "this start step" : (s.idle_timeout || {}).state === "Printing" && !printing ? "the printer" : ""
        return why === "" ? "" : why === "the filament" || why === "the printer" ? "Waits until " + why + " is ready" : "Waits for the end of " + why
    }
    // send: a command, or a function that gives one or that does it in Sovol's own way (then read says when it is done)
    function want(key, name, value, send, hold, read) {
        if (key === "speed" && !speedOwn) { speedGoal = 0; if (Math.abs(nextSpeed - 1) > 0.001) keepSpeed(1) }      // the person chose another one
        var w = wants[key], now = Date.now()
        if (!w) w = wants[key] = { key: key, name: / [A-Z][a-z]/.test(name) ? name : name.replace(/^(The|[A-Z](?=[a-z])[a-z]+)( |$)/, function(x) { return x.charAt(0).toLowerCase() + x.slice(1) }), since: now, sent: false, done: 0 }
        w.value = value; w.send = send; w.hold = hold || 0; w.read = read || null; w.touched = now; w.dirty = true
        if (!w.sent && !w.hold) launch(w)
        wantsTick++
    }
    // A change that must not come in the middle of what runs is kept, and done when that has ended. The
    // printer's own queue isn't used for this. Nothing that moves or heats is ever kept.
    property var laters: ({})       // by key: { name, value, script, until }
    property bool latersLost: false // the printer stopped before they were done
    readonly property string running: trial ? "the test" : printing ? "the print" : busy ? "the filament job" : doing !== "" ? "the movement" : ""
    function change(key, name, value, script, actual, waits) {
        if (!waits) { if (laters[key]) dropLater(key); want(key, name, value, script); return }
        var l = {}
        for (var k in laters) if (k !== key) l[k] = laters[k]
        if (String(value) !== String(actual)) l[key] = { name: name, value: value, script: script, until: running || "this" }
        keepLaters(l)
    }
    function dropLater(key) { var l = {}; for (var k in laters) if (k !== key) l[k] = laters[k]; keepLaters(l) }
    function keepLaters(l) { laters = l; post("/server/database/item", { namespace: "m1d_screen", key: "later", value: l }) }
    function doLaters() {
        var l = laters
        latersLost = false
        keepLaters({})
        for (var k in l) want(k, l[k].name, l[k].value, l[k].script)
    }
    readonly property bool laterNow: Object.keys(laters).length > 0 && online && ready && phase !== "" && running === "" && free
    onLaterNowChanged: if (laterNow) laterTimer.restart(); else laterTimer.stop()
    Timer {
        id: laterTimer; interval: 3000
        onTriggered: {
            if (!ui.laterNow) return
            if (!ui.latersLost) { ui.doLaters(); return }
            if (ask.visible) { restart(); return }
            var names = Object.keys(ui.laters).map(function(k) { return ui.laters[k].name })
            ask.show(names.length === 1 ? "One change is not made" : names.length + " changes are not made", "The printer stopped too early: " + names.join(", ") + ".", "Change now", "Forget", ui.doLaters)
            ask.other = function() { ui.latersLost = false; ui.keepLaters({}) }
        }
    }
    // Why something is off now, for its line
    readonly property string noStart: whyNot.replace(/^Not /, "You cannot start this ")
    readonly property string whyNot: !ready ? notReady : printing ? "Not during a print" : trial ? "Not during a test" : busy ? "Not while filament moves" : bedJob ? "Not while the bed gets warm" : elsewhere || !free || calibrating ? operating : ""
    readonly property string operating: "Unavailable while printer is operating"        // the same words on each page
    // For on and off: a second touch while it waits does nothing
    function flip(key, name, value, send, read) { if (!pending(key)) want(key, name, value, send, 0, read) }
    function launch(w) {
        w.dirty = false; w.sent = true; w.done = 0
        var c = typeof w.send === "function" ? w.send(w.value) : w.send
        if (typeof c !== "string") { w.own = true; w.sent = false; w.done = Date.now(); return }
        w.own = false
        if (c === "") { w.sent = false; w.done = Date.now(); return }
        command(c, function(ok, why) {
            if (wants[w.key] !== w) return
            w.sent = false; w.done = Date.now()
            if (!ok && !w.dirty) refused(w, why); else poll()
        })
    }
    function refused(w, why) {
        delete wants[w.key]; wantsTick++
        if (why === "" && printing && /^hot/.test(w.key)) return       // the print file has set another temperature since
        if (ready && !ask.visible) ask.show("The printer did not change " + w.name, why || "The printer did not answer. Try again.", "OK")
    }
    function command(script, done) {
        var x = new XMLHttpRequest()
        x.onreadystatechange = function() {
            if (x.readyState !== XMLHttpRequest.DONE) return
            if (x.status === 200) { done(true, ""); return }
            var why = ""
            try { why = String((JSON.parse(x.responseText).error || {}).message || "") } catch (e) {}
            var inside = /'message': (['"])([\s\S]*?)\1\}?$/.exec(why)
            done(false, T.plain(inside ? inside[2] : why))
        }
        x.open("POST", "http://127.0.0.1:7125/printer/gcode/script")
        x.setRequestHeader("Content-Type", "application/json")
        x.send(JSON.stringify({ script: script }))
    }
    Timer {
        interval: 300; repeat: true; running: ui.wantsTick >= 0 && Object.keys(ui.wants).length > 0
        onTriggered: {
            var now = Date.now(), all = Object.keys(ui.wants)
            for (var i = 0; i < all.length; i++) {
                var w = ui.wants[all[i]]
                if (w.sent) continue
                if (w.dirty) { if (now - w.touched >= w.hold) ui.launch(w); continue }
                // In a print, a fan changes only after the moves that wait before it: some seconds. Until then the slider stays where the person set it
                if (/^speedfan[0-3]$/.test(w.key)) {
                    var k = Number(w.key.charAt(8)), is = k < 2 ? ui.blower(k).given : (ui.s["fan_generic fan" + k] || {}).speed
                    if (now - w.done > (Math.abs(is - w.value) < 0.006 ? 400 : 8000)) delete ui.wants[w.key]
                    continue
                }
                if (w.read && String(w.read()) === String(w.value) && now - w.done > 400) delete ui.wants[w.key]
                else if (w.own && w.read && now - w.done > (ui.running !== "" || (ui.s.idle_timeout || {}).state === "Printing" ? 90000 : 8000)) ui.refused(w, "")
                else if (!(w.own && w.read) && now - w.done > 2500) delete ui.wants[w.key]
            }
            ui.wantsTick++
        }
    }
    // Straight to the printer's software if it can, so it doesn't wait behind a test or a head change
    readonly property bool quickLight: (s.quick_light || {}).available === true
    function setLight(on) {
        flip("light", "the light", on, function(v) {
            if (!ui.quickLight) { qmlWebSocketClient.setLed(v ? 1 : 0); return }
            ui.post("/printer/quick_light/set", { on: v }, function(r) {
                if (r) { ui.poll(); return }
                // The camera needs the light as it is while it looks at the bed
                else qmlWebSocketClient.setLed(v ? 1 : 0)
            })
        }, function() { return ui.lightNow })
    }
    // Motor Noise Cancellation: the printer keeps the choice over a restart, and says in "switch" why some motors are off. null: a version without it
    readonly property var noise: { var w = (s.phase_correction || {})["switch"]; return w && typeof w.on === "boolean" ? w : null }
    readonly property bool noiseLess: noise !== null && (noise.state === "partly" || noise.state === "fault")
    readonly property bool noiseTest: noiseLess && (noise.text !== undefined ? !!noise.command : /PHASE_CORRECTION_CALIBRATE/.test(noise.fix))       // a calibration corrects it
    // Which motors are off, why, and what to do. From version 10 the printer sends the finished sentences in "text"
    readonly property string noiseWhy: !noiseLess ? "" : noise.text ? T.plain(noise.text)
        : (noise.state === "partly" && noise.parts ? noise.parts + ". " : "") + String(noise.reason || "").replace(/ \([^)]*\)/g, "").replace(/^(It has a fault):.*$/, "The program has a fault.") + " " + T.plain(noise.fix).replace(/\.$/, "")
    property string noiseSeen: ""       // the bell counts it until its page was open
    readonly property int bell: problems + (noiseWhy !== "" && noiseWhy !== noiseSeen ? 1 : 0)
    function setQuiet(on) {
        if (pending("quiet")) return
        flip("quiet", "Quiet Mode", on, "PARKED_FANS FACTOR=" + (on ? "0.7" : "1"), function() { return ui.quietNow })
        keepQuiet(on)
    }
    function keepQuiet(on) { if (on !== quietKept) post("/server/database/item", { namespace: "m1d_screen", key: "quiet", value: on }); quietKept = on }
    onQuietNowChanged: if (quietNow && !pending("quiet")) keepQuiet(true)       // switched on in another place
    // The printer forgets Quiet mode each time its software restarts. So it is sent again then.
    property bool quietKept: false
    property bool quietDue: true
    readonly property bool quietAgain: quietDue && quietKept && ready && hasQuiet
    onQuietAgainChanged: if (quietAgain) quietTimer.restart()
    Timer {
        id: quietTimer; interval: 2000
        onTriggered: { if (!ui.quietAgain) return; if (ui.quietNow) ui.quietDue = false; else ui.command("PARKED_FANS FACTOR=0.7", function(ok) { if (ok) ui.poll(); quietSet.restart() }) }
    }
    Timer { id: quietSet; interval: 1500; onTriggered: ui.quietDue = false }
    // Pages for add-ons, shown only when the printer has them
    readonly property var swap: s.head_change_speed || ({})
    readonly property bool hasSwap: swap.level != null
    // What the printer offers. Without a list from the printer, the standard levels count.
    // From slow to fast. "tuned" holds the values that a person set, or that the Toolchange Swap Speed Test found
    readonly property var swapLevels: [["stock", "Standard", 14.3], ["steady", "Extra Gentle", 11.6], ["middle", "Gentle", 6.2], ["fast", "Fast", 4.6], ["tuned", "Custom", 0]]
    readonly property var swapChoices: {
        var have = Array.isArray(swap.levels) && swap.levels.length ? swap.levels.map(function(l) { return String(l).toLowerCase() }) : ["fast", "middle", "stock"]
        return swapLevels.filter(function(l) { return have.indexOf(l[0]) >= 0 || l[0] === "stock" })
    }
    // The seconds for one toolhead change: one of T1 to T6 goes back and another one is fetched. T0 is fixed, so a change with it is shorter.
    // The printer's own figures count only T1 to T6 from version 6 of head_change_speed. Without it, the ones above count
    function swapSeconds(level) {
        if (level === "stock") return swapLevels[0][2]
        var told = (swap.seconds_real || {})[level]
        if (told > 0) return Number(told)
        if (level === "tuned") return swap.tuned ? swapTime(swap.tuned) : null
        for (var i = 0; i < swapLevels.length; i++) if (swapLevels[i][0] === level) return swapLevels[i][2] || null
        return null
    }
    // In words. The original speed is a whole number, so it never says too much
    function swapSays(level) { var t = swapSeconds(level); return t === null ? "" : (level === "stock" ? Math.floor(t) : t.toFixed(1)) + " s" }
    // The same for speeds that are not in use yet. The printer gives the figures for it
    function swapTime(v) {
        var e = swap.estimate
        if (!e || !(e.base > 0) || !v) return null
        var fast = (swap.seconds || {}).fast, base = e.base_real > 0 ? e.base_real : e.base + (fast > 0 ? swapLevels[3][2] - fast : 0)
        return base + (e.travel || 0) / v.travel_speed + (e.accel || 0) / v.swap_accel + (e.dock || 0) / v.dock_speed
    }
    readonly property var changeStats: s.head_change_stats || ({})
    readonly property bool hasChangeStats: s.head_change_stats != null
    // A calibration can leave a value that only SAVE_CONFIG keeps. The new step of the X motors is not in save_config_pending
    readonly property bool unsaved: (s.configfile || {}).save_config_pending === true || (s.x_rotation_distance_runtime || {}).pending_primary != null || (s.x_rotation_distance_runtime || {}).pending_dual != null
    // The real toolhead changes of a print: one of T1 to T6 goes back and another one is fetched. A change to T0 or back from it is none:
    // T0 is fixed, and the last toolhead stays on the carriage. Prints from before version 2 of head_change_stats do not tell them apart
    function realChanges(p) {
        var r = (p || {}).real
        return !r ? { changes: 0, timed: 0, average: 0, fastest: 0, slowest: 0, per: {} }
            : { changes: r.changes || 0, timed: r.timed || 0, average: r.average || 0, fastest: r.fastest || 0, fastest_from: r.fastest_from, fastest_to: r.fastest_to, slowest: r.slowest || 0, slowest_from: r.slowest_from, slowest_to: r.slowest_to, retries: r.retries || 0, per: r.per_head || {}, seconds: r.seconds_by_head || null }
    }
    readonly property string swapName: { for (var i = 0; i < swapChoices.length; i++) if (swapChoices[i][0] === String(swap.level).toLowerCase()) return swapChoices[i][1]; return "" }
    readonly property var test: s.head_torture_test || ({})
    readonly property bool hasTest: test.state != null
    readonly property bool hasSkip: (s.skip_object || {}).fits === true
    readonly property var watch: s.spaghetti_watch || ({})
    readonly property bool hasWatch: watch.available === true
    readonly property var watchChoices: [["off", "Off", "Only when you switch it on for a print"], ["record", "Save pictures only", "Watches every print and never pauses it"], ["pause", "Pause the print", "Pauses this print if it sees spaghetti"]]
    // It sees something, but the print continues: [short, for Home and Details]
    readonly property string watchNote: {
        var n = printing ? String(watch.notice || "") : ""
        return n === "" ? "" : /find the bed/.test(n) ? "The camera cannot see the bed" : /looks like spaghetti/.test(n) ? "Look at the print: loose filament?" : /no results/.test(n) ? "The camera watch does not work" : n
    }
    readonly property string watchName: { for (var i = 0; i < 3; i++) if (watchChoices[i][0] === shown("watch", watch.mode)) return watchChoices[i][1]; return "" }
    readonly property var shake: s.vibration_test || ({})
    readonly property bool hasShake: shake.state != null
    readonly property bool shaking: shake.state === "measuring"
    readonly property var care: s.maintenance || ({})
    readonly property bool hasCare: !!care.jobs
    // The same order as the printer's: nearest to due first, switched off last
    readonly property var careJobs: {
        var out = []
        for (var id in care.jobs || {}) { var j = care.jobs[id]; if (j) out.push({ id: id, job: j, rank: j.state === "off" ? -1 : j.state === "due" ? 101 : j.percent_used || 0 }) }
        return out.sort(function(a, b) { return b.rank - a.rank || (a.id < b.id ? -1 : 1) })
    }
    readonly property int careDue: careJobs.filter(function(o) { return o.job.state === "due" && !o.job.postponed }).length
    property string careJob: ""
    // Each length of a snooze needs maintenance 2 or later. An older one has its own length only
    function askSnooze(name, use, whileTrue) { if (care.can_snooze === true) snoozer.show(name, use, whileTrue); else use(0) }
    function careLeft(j) {
        if (j.state === "off") return "No reminder"
        var left = [], over = [], h = j.hours_left, d = j.days_left       // "Due in 484h / ~26 Days"
        if (typeof h === "number") (h > 0 ? left : over).push(Math.abs(Math.round(h)) + "h")
        if (typeof d === "number") { var n = Math.abs(Math.round(d)); (d > 0 ? left : over).push("~" + n + (n === 1 ? " Day" : " Days")) }
        if (j.state === "due" && j.postponed && j.postponed_until > 0) return "Snoozed until " + Qt.formatDate(new Date(j.postponed_until * 1000), "d MMMM")
        if (j.state === "due") return (j.postponed ? "Snoozed" : "Due") + (over.length ? "    " + over.join(" / ") + " over" : "")
        return left.length ? "Due in " + left.join(" / ") : "Waiting for the date"
    }
    // Backup spool: one switch, when the printer can do it. It finds the toolhead with the same make, type and colour. Before that: the page with pairs
    readonly property bool spoolSwitch: (s.backup_match || {}).can_switch === true
    readonly property bool hasSpools: !!s["gcode_macro _BACKUP_SPOOL"]
    readonly property var spoolGroups: ((s.save_variables || {}).variables || {}).backup_spool_groups || []
    readonly property var spoolMatch: s.backup_match || ({})
    // Options that an add-on describes itself: id, title, help, value, choices [[value, name]], command
    function listed(object) { return ((object || {}).options || []).filter(function(o) { return !!o && !!o.title && Array.isArray(o.choices) && !!o.command }).map(function(o) {
        return { key: "o:" + (o.id || o.title), id: String(o.id || ""), actual: o.value, title: o.title, help: o.help, choices: o.choices, command: o.command, value: shown("o:" + (o.id || o.title), o.value) } }) }
    readonly property var startOptions: listed(s.print_start)
    function startOption(id) { for (var i = 0; i < startOptions.length; i++) if (startOptions[i].id === id) return startOptions[i]; return null }
    readonly property var scanNames: ({ full: "Full Scan", quick: "Quick Scan", area: "Adaptive Scan" })
    // A wait of 10 minutes is no longer a choice: a printer that has it gets 5, when nothing runs
    readonly property bool longWait: online && ready && phase !== "" && running === "" && free && startOptions.some(function(o) { return o.id === "settle" && String(o.actual) === "10" })
    Timer { interval: 1500; running: ui.longWait; onTriggered: ui.startOptions.forEach(function(o) { if (o.id === "settle") ui.setOption(o, "5", false) }) }
    readonly property var dailyOptions: listed(s.everyday_options)
    readonly property var purgeOptions: (s.purge_place || {}).cool === undefined ? [] : listed({ options: [{ id: "purge_cool", title: "Cool the purged filament", value: String(s.purge_place.cool), command: "PURGE_PLACE_SET COOL={value}", choices: [["0", "Off"], ["2", "2 seconds"], ["3", "3 seconds"], ["5", "5 seconds"]] }] })
    // How the nozzles purge and wipe. The printer keeps the choice, a change in a print waits for its end
    readonly property var purgePlace: s.purge_place || ({})
    readonly property bool wipeWaits: purgePlace.waiting === true
    readonly property bool ownWipe: String(purgePlace.routine || "") === "optimised"
    readonly property var wipeOptions: !purgePlace.routine || purgePlace.on === false ? [] : listed({ options: [{ id: "purge_routine", title: "Purge and Wipe", value: String(purgePlace.routine), command: "PURGE_PLACE_SET ROUTINE={value}", choices: [["original", "Standard"], ["optimised", "Optimised"]] }] })
    readonly property var loadOptions: listed(s.filament_steps).concat(purgeOptions)
    readonly property var fanOptions: listed(s.nozzle_fans)
    readonly property string fanTest: String((s.nozzle_fans || {}).testing || "")       // text while the test runs
    readonly property bool hasFanTest: (s.nozzle_fans || {}).lowest != null
    // Nozzle height and flow, and more filament after a load
    readonly property bool hasAdjust: (s.print_adjust || {}).height != null
    readonly property var adjust: s.print_adjust || ({})
    readonly property bool hasTidy: (s.everyday_options || {}).tidy != null
    readonly property var tidy: hasTidy ? s.everyday_options.tidy : ({})
    // The file, read ahead: the layer, the end, the next head and the filament still needed
    readonly property bool hasAhead: s.print_ahead != null
    readonly property var standby: s.heat_in_time || ({})      // how toolheads heat and wait in a print
    readonly property bool hasStandby: s.heat_in_time != null
    readonly property bool weighed: { if (hasAhead) for (var n = 0; n < 7; n++) if (gramsOf(n) !== "") return true; return false }     // a person entered at least one weight
    readonly property var ahead: s.print_ahead || ({})
    readonly property bool aheadReady: ahead.state === "ready"
    readonly property bool hasLimit: s.speed_limit_test != null
    readonly property var limit: s.speed_limit_test || ({})
    readonly property bool limitRunning: !!limit.running
    readonly property string coming: {
        if (!aheadReady || !printing) return ""
        var low = ahead.low || []
        if (low.length) return T.names(low.map(function(n) { return "T" + n })) + " may run out before the end"
        if (ahead.pause_at) return "Pauses before layer " + ahead.pause_at
        return nextHead === "" || starting || paused ? "" : nextHead + " next" + (nextIn === "" ? "" : " " + nextIn)
    }
    readonly property string nextHead: aheadReady && !finishing && ahead.next_head != null && !oneHead && !(ahead.next_head === activeHead && !starting) ? "T" + ahead.next_head : ""
    // A print with one head has no head changes. The file still selects that head once
    readonly property bool oneHead: {
        if (testHead !== "") return true
        var needs = (ahead.needs || []).filter(function(g) { return g > 0 }).length
        return needs > 0 ? needs === 1 : starting && ahead.changes_left != null && ahead.changes_left <= 1
    }
    readonly property string changesLeft: finishing ? "0" : ahead.changes_left == null ? "Not known" : String(Math.max(0, ahead.changes_left - (starting || !(ahead.layer > 0) ? 1 : 0)))
    readonly property string nextIn: ahead.next_in == null ? "" : ahead.next_in < 15 ? "in a moment" : "in about " + (ahead.next_in < 100 ? Math.round(ahead.next_in / 10) * 10 + " s" : T.time(ahead.next_in))
    readonly property bool timelapseNow: !!(qmlWebSocketParseProfiles.parseDeviceStatesProfile() || {}).timelapse_enabled
    readonly property bool timelapse: shown("timelapse", timelapseNow)
    function setTimelapse(on) { flip("timelapse", "the time-lapse", on, function(v) { qmlWebSocketClient.setTimelapseEnable(v) }, function() { return ui.timelapseNow }) }
    readonly property var motorChoices: [["NEVER", "1 min"], ["30", "30 min"], ["60", "1 hour"], ["120", "2 hours"], ["ALWAYS", "Never"]]
    function motorName(key) {
        for (var i = 0; i < motorChoices.length; i++) if (motorChoices[i][0] === key) return motorChoices[i][1]
        return key
    }
    function setWatch(value) { change("watch", "Spaghetti Detection", value, "SPAGHETTI_WATCH MODE=" + value.toUpperCase(), watch.mode, shaking) }
    // A faster toolhead change can wear the parts faster, so the screen says that before it goes up to one, and which test to do
    function swapRank(value) { for (var i = 0; i < swapLevels.length; i++) if (swapLevels[i][0] === String(value).toLowerCase()) return i; return -1 }
    readonly property string swapCare: "Faster changes can wear the parts faster. " + (printing ? "After this print, do" : "Do") + " the Toolhead Change Test with 50 changes, then with 500. Stay beside the printer, ready to press Emergency stop."
    property int testCount: 50          // and with this number of changes
    property bool testNew: false        // the test page opens with the choices, not with the last result: that was at another speed
    // Custom can be slower than Gentle: the time decides, if the printer tells it
    function swapWears(value) { var t = swapSeconds(value), g = swapSeconds("middle"); return value !== "tuned" || t === null || g === null ? swapRank(value) >= 3 : t < g - 0.05 }
    function warnSwap(value, name, more, then) {
        // Back to the speed that the printer still uses is no step up
        var was = [shown("swap", String(swap.level).toLowerCase()), String(swap.level).toLowerCase()], t = swapSeconds(value)
        var up = swapWears(value) && was.every(function(w) { var u = swapSeconds(w); return (value === "tuned" || w === "tuned") && t !== null && u !== null ? t < u - 0.05 : swapRank(value) > swapRank(w) })
        if (!up && more === "") { then(); return }
        if (up && hasTest && !printing) ask.choose("Use " + name + "?", swapCare + (more === "" ? "" : " " + more), "Use and test", function() { then(); testNew = true; open("torture") }, "Use " + name, then, "Cancel")
        else ask.show("Use " + name + "?", (up ? swapCare + " " : "") + more, "Use " + name, "Cancel", then)
    }
    function setSwap(value) { change("swap", "the toolhead change speed", value, "HEAD_CHANGE_SPEED LEVEL=" + value.toUpperCase(), String(swap.level).toLowerCase(), !!trial && trial.moves) }
    function setMotors(key) { want("motors", "the motor time", key, "MOTOR_TIME TIME=" + key) }
    function askSovol() {
        ask.show("Use the original screen?", "The new pages stay hidden until the printer is switched off and on again.", "Use original", "Cancel",
                 function() { sub = ""; host.handlePageSwitch(1, printing ? 16 : 1); off = true })
    }

    // Moves by hand. "doing" says what is running until the printer answers that it is done.
    readonly property string homedAxes: (s.toolhead || {}).homed_axes || ""
    readonly property bool homed: homedAxes.indexOf("x") >= 0 && homedAxes.indexOf("y") >= 0 && homedAxes.indexOf("z") >= 0
    readonly property real topZ: ((s.toolhead || {}).axis_maximum || [0, 0, 350])[2]
    readonly property string headInUse: activeHead >= 0 ? "T" + activeHead + " selected" : "None selected"
    property string doing: ""
    property int doingId: -1
    // The printer does something that this screen did not start, such as commands from a web page. A command of ours would cut into it.
    // Our own movements and jobs end a moment before the printer says so: until then it is not a different job
    readonly property bool ownJob: doing !== "" || busy || !!trial || printing || bedJob !== null || shaping || calibrating || test.running || shaking || limitRunning || fastestOn
    property real oursAt: 0
    onOwnJobChanged: if (!ownJob) markOurs()
    function markOurs() { oursAt = Date.now() / 1000 }
    function checkOurs() { var gone = Date.now() / 1000 - oursAt; if (oursAt > 0 && (gone > 30 || (gone > 2.5 && (s.idle_timeout || {}).state !== "Printing"))) oursAt = 0 }
    readonly property bool elsewhere: stirs && !ownJob && oursAt === 0 && !pullNow && !pullHeld
    readonly property bool free: freeOfOurs && !elsewhere
    readonly property bool freeOfOurs: !coldOn && doing === "" && bedJob === null && !shaping && !test.running && !shaking && !limitRunning && !fastestOn      // nothing of ours is moving the printer
    // ONE rule for all buttons that move the axes or change the toolhead, on Move, Toolheads and Control.
    // In a pause the axes and the toolheads can move: the print goes back to its place and its toolhead when it continues
    readonly property bool moveJob: ready && phase !== "printing" && (!free || homesNow || busy || !!trial || calibrating || selectorFirst || !!pulls || suite.running === true || calNow !== null || fanTest !== ""
        || (paused && oursAt === 0 && (s.idle_timeout || {}).state === "Printing"))
    readonly property bool canMove: ready && phase !== "printing" && !moveJob       // toolheads: a change homes first if it must
    readonly property bool canStep: canMove && homed
    readonly property bool canHome: canMove && !printing                            // homing and motors off: never in a print that waits
    // What runs then, for the top of these pages
    readonly property var moveWork: !moveJob ? null : busy ? { title: jobTitle, line: jobNow, share: -1, homing: false } : trial ? { title: trial.name, line: trial.line || "", share: trial.percent >= 0 ? trial.percent / 100 : -1, homing: false }
        : work ? work : calNow ? { title: calNow.title || "Calibration", line: calNow.line || "", share: -1, homing: false } : { title: unknownWork, line: "", share: -1, homing: false }
    readonly property string moveWhy: !ready ? notReady : phase === "printing" ? "Not during a print" : moveJob ? operating : ""
    // What is really going on: homing first if it has to, then the job itself. A line that was
    // already there when it started, such as the list of loaded heads, isn't about this job.
    property bool doingHomes: false
    property string doingFrom: ""       // the axes whose position was known when it started
    property string messageBefore: ""
    // Homing, whoever asked for it. The step comes from the printer if it can tell: start, y, x, next, z.
    readonly property bool knowsHoming: (s.quick_home || {}).homing !== undefined
    readonly property string homeStep: String((s.quick_home || {}).homing || "")
    readonly property bool homingOn: online && ready && (homeStep !== "" || doing === "Homing" || (!knowsHoming && homingNow && (s.idle_timeout || {}).state === "Printing"))
    property var homeSeen: []           // [{ id, from, to }]
    property real homeBegan: 0
    property bool homeCold: true        // the position was not known when it began
    property bool homedBefore: false
    property var homeTimes: ({})        // how long the last whole ones took: cold, warm, and each step in "steps"
    property var homePlan: []           // all the steps of this homing, known from its first second
    property real homeShare: 0          // never goes back
    // The program of a homing ends some seconds before the last movement: that is its last step, "Finishing"
    property bool homeTail: false
    property real tailBegan: 0
    readonly property bool homesNow: homingOn || homeTail || homeEnds
    property bool homeEnds: false       // between the two: the last value is there and the others follow. Else the time began again
    readonly property bool tailMay: /^(Homing.*|Loaded: .*|)$/.test(message) && online && ready && doing === "" && !homingOn && !printing && !busy && !trial && !calibrating && !scanStarted && !levelling && full === null && bedJob === null
    onTailMayChanged: if (!tailMay) homeTail = false
    onHomeTailChanged: if (!homeTail && homeSeen.length && !homeSeen[homeSeen.length - 1].to) closeHome()
    function endHome() { closeOrTail(); homeEnds = false }
    function closeOrTail() {
        if (homingOn || !homeSeen.length || homeSeen[homeSeen.length - 1].to) return
        if (tailMay && (s.idle_timeout || {}).state === "Printing") { tailBegan = Date.now() / 1000; homeTail = true; pushHome("end", tailBegan) }
        else closeHome()
    }
    function closeHome() {
        var l = homeSeen.slice(), end = l[l.length - 1], t = Date.now() / 1000
        l[l.length - 1] = Object.assign({}, end, { to: t })
        homeSeen = l
        // The last step is learned as the others, if nothing else came after it
        if (end.id === "end" && fetchFor < 0 && !atHeat.length && t - end.from > 1 && t - end.from < 25 && (s.idle_timeout || {}).state !== "Printing") homeTimes = Object.assign({}, homeTimes, { steps: Object.assign({}, homeTimes.steps || {}, { end: Math.round(t - end.from) }) })
    }
    readonly property var homeStepTimes: ({ y: 7, x: 5, t0: 14, z: 20, sel: 3, end: 3 })
    function homeStepTime(id) { return (homeTimes.steps || {})[id] || homeStepTimes[id] || 5 }
    function motorOut(name) { var m = s["manual_stepper " + name]; return m && m.home_state !== undefined ? !m.home_state : homeCold }
    function planHome(first) {
        if (first === "x" || first === "z") return [first, "end"]
        return ["y", "x"].concat(motorOut("extruder_z_stepper") ? ["t0"] : []).concat(["z"]).concat(motorOut("tool_changer_stepper") ? ["sel"] : []).concat(["end"])
    }
    readonly property real homeLeft: {
        var at = homePlan.indexOf(homeAt), sum = 0, first = (homeTimes.steps || {}).start || 3, ran = clockNow - homeBegan
        if (homeAt === "") sum = Math.max(ran * 0.1, first - ran)      // before the first axis
        for (var i = Math.max(0, at); i < homePlan.length; i++) sum += homeStepTime(homePlan[i])
        if (at >= 0) { var gone = clockNow - homeSeen[homeSeen.length - 1].from; sum += Math.max(gone * 0.1, homeStepTime(homeAt) - gone) - homeStepTime(homeAt) }
        return sum
    }
    function homeCount() {
        if (!homesNow || !homePlan.length) return
        var gone = Math.max(0, clockNow - homeBegan)
        homeShare = Math.max(homeShare, Math.min(0.99, gone / Math.max(1, gone + homeLeft)))
        if (homeTail && (clockNow - tailBegan > 30 || (oursAt === 0 && (fetchFor > 0 || atHeat.length > 0)) || (clockNow - tailBegan > 1 && (s.idle_timeout || {}).state !== "Printing"))) homeTail = false
    }
    property real clockNow: Date.now() / 1000
    Timer { interval: 500; repeat: true; running: ui.visible && (ui.homesNow || ui.full !== null || ui.work !== null || ui.busy || !ui.ready || ui.restarting || ui.bedJob !== null); triggeredOnStart: true; onRunningChanged: if (!running) { ui.countKey = ""; ui.countLeft = -1 }      // else the next job begins with the end of the last time
         onTriggered: { ui.clockNow = Date.now() / 1000; ui.homeCount(); ui.count(); ui.holdEnd() } }
    onHomedChanged: if (!homingOn) homedBefore = homed
    onHomingOnChanged: {
        var t = Date.now() / 1000
        clockNow = t
        noteBed()
        if (homingOn) { homeTail = false; homeCold = !homedBefore; homeBegan = t; homeSeen = []; homeShare = 0; homePlan = planHome(""); noteHome(); return }
        var whole = homeSeen.some(function(x) { return x.id === "z" }) && homeSeen.some(function(x) { return x.id === "y" })
        if (whole && homed && t - homeBegan > 10 && t - homeBegan < 200) {
            var h = { cold: homeTimes.cold, warm: homeTimes.warm, steps: Object.assign({}, homeTimes.steps || {}) }
            var ready = homeSeen[0].from - homeBegan        // longer: it waited for a different job
            if (ready > 1 && ready < 7) h.steps.start = Math.round(ready)
            homeSeen.forEach(function(x) { if (x.id !== "end" && (x.to || t) - x.from > 1) h.steps[x.id] = Math.round((x.to || t) - x.from) })
            h[homeCold ? "cold" : "warm"] = Math.round(t - homeBegan)
            homeTimes = h
            post("/server/database/item", { namespace: "m1d_screen", key: "home_times", value: h })
        }
        homedBefore = homed
        homeEnds = true
        Qt.callLater(endHome)       // the other values follow a moment later
    }
    onHomeStepChanged: noteHome()
    function noteHome() {
        if (!homingOn) return
        var end = homeSeen.length ? homeSeen[homeSeen.length - 1] : null, t = Date.now() / 1000
        if (!end && (homeStep === "x" || homeStep === "z")) homePlan = planHome(homeStep)
        // Between two steps it says "next": after X that is the height motor of T0, after Z the filament selector
        var id = homeStep === "next" || (homeStep === "" && end) ? (!end ? "" : end.id === "x" ? "t0" : end.id === "z" ? "sel" : homeStep === "" && end.id === "sel" ? "end" : "") : ["y", "x", "z"].indexOf(homeStep) < 0 ? "" : homeStep
        if (id === "sel" && homePlan.indexOf("sel") < 0) id = "end"
        if (id === "" || (end && end.id === id) || homePlan.indexOf(id) < 0 && id === "t0") return
        if (homePlan.indexOf(id) < 0) homePlan = planHome("")
        pushHome(id, t)
    }
    function pushHome(id, t) {
        var l = homeSeen.slice(), end = l.length ? l[l.length - 1] : null
        if (end && end.id === id) return
        if (end && !end.to) l[l.length - 1] = Object.assign({}, end, { to: t })
        l.push({ id: id, from: t, to: 0 })
        homeSeen = l
    }
    readonly property string homeAt: homeSeen.length ? homeSeen[homeSeen.length - 1].id : ""
    readonly property string homeWords: ({ y: "Homing front to back (Y)", x: "Homing left to right (X)", t0: "Homing the height motor of T0", z: "Homing the bed (Z)", sel: "Homing the filament selector", end: "Finishing" })[homeAt] || "Getting ready"
    // For a job that homes on its way: the step that runs, "" if it does not home. The text "Homing" of the printer can stay after the end
    readonly property string homingSays: !homingOn ? "" : knowsHoming && homeAt !== "" ? homeWords : "Homing"
    readonly property var homeNames: ({ y: "Front to back (Y)", x: "Left to right (X)", t0: "T0 height motor", z: "Bed (Z)", sel: "Filament Selector", end: "Finishing" })
    readonly property var homeList: {
        if (!knowsHoming) return []
        var names = homeNames, at = homePlan.indexOf(homeAt)
        return homePlan.map(function(id, i) {
            var x = homeSeen.filter(function(o) { return o.id === id })[0], now = homesNow && i === at
            return { name: names[id], state: now ? "now" : i < at || (at >= 0 && !homesNow) ? "done" : "", side: now ? "Now" : x && x.to ? T.shortTime(Math.max(1, x.to - x.from)) : "" }
        })
    }
    readonly property real homeExpected: {
        if (homingOn) return Math.max(0, clockNow - homeBegan) + homeLeft
        return planHome("").reduce(function(a, id) { return a + homeStepTime(id) }, 0)
    }
    // The parts of a scan or a levelling that ran until now: it can level the bed and home again by itself
    property var bedSeen: []            // [{ id: "home", "level" or "scan", from, to }]
    readonly property bool levelling: message === "Levelling the gantry"
    readonly property string bedPart: scanStarted ? "scan" : homingOn || homingNow ? "home" : levelling ? "level" : ""
    onBedPartChanged: noteBed()
    function noteBed() {
        var l = bedSeen.slice(), end = l[l.length - 1], t = Date.now() / 1000
        if (bedPart === "" || (end && end.id === bedPart)) return
        if (end) end.to = t
        l.push({ id: bedPart, from: t, to: 0 })
        bedSeen = l
    }
    function bedList(name) {
        var words = { home: "Homing", level: "Levelling the bed", scan: "Full scan of the bed" }, last = /^Scan/.test(name) ? "scan" : "level"
        var l = bedSeen.filter(function(x) { return x.from >= bedBegan - 1 }), end = l[l.length - 1]
        var out = l.map(function(x) { var now = x === end && bedPart === x.id; return { name: words[x.id], state: now ? "now" : "done", side: now ? "Now" : T.shortTime(Math.max(1, (x.to || clockNow) - x.from)) } })
        if (!l.length) out.push({ name: "Getting ready", state: "now", side: "Now" })
        if (!l.some(function(x) { return x.id === last })) out.push({ name: words[last], state: bedPart === "" && l.length ? "now" : "", side: bedPart === "" && l.length ? "Now" : "" })
        return out.slice(-5)
    }
    property real bedBegan: 0           // when that command went to the printer

    // THE TIME THAT IS LEFT, for every job that is not a print. Best first: what the printer says, how far it is,
    // and how long the same job took last time. It never goes up, so that it reads as a countdown.
    property var jobTimes: ({})         // { name: seconds }, from the last time that each job went well
    readonly property var firstTimes: ({ "d:Scanning the bed": 150, "d:Levelling the bed": 100, "d:Fetching T": 12, "d:Selecting T": 6, "d:Putting T back": 14, "d:Docking T": 14, "d:Extruding": 6, "d:Retracting": 6,
        "d:Extruding after heating": 70, "d:Retracting after heating": 70, "l:Load": 85, "l:Load next": 72, "l:Load short": 45, "l:Load next short": 47, "l:Load T0": 67, "l:Unload": 130, "l:Unload next": 93, "l:Unload T0": 70, "m:Full scan of the bed": 45, "m:Levelling the bed": 60, "m:Changing to T": 8, "m:Putting T back": 14, "m:Measuring the T height": 15, "m:X Carriage Alignment": 475, "m:Input Shaping": 180, "m:Bed Sensor": 70, "m:Axis Homing": 40, "f:fans": 100 })
    // The name of this job among the times. The first homing makes the same job longer
    readonly property string timeName: {
        if (full) return full.guide || full.id === "suite" || full.id === "plan" ? "" : "f:" + full.id + ":" + full.title
        if (busy) return ""             // each head has its own time: headTime
        if (!work || shaping || shapeTail) return ""
        if (work.outer) return work.title === "Vibration Test" || work.runs ? "" : "m:" + work.title + (outer && outer.id === "tips" && tipMore > 0 ? " +" + tipMore : "")       // it homes on the way
        if (bedJob) return "d:" + bedJob.name
        if (doing !== "" && doing !== "Homing") return "d:" + doing.replace(/T\d/g, "T") + (doingHomes && doingFrom.length < 3 ? " (homes)" : "")
        // Nobody knows what an unknown job is, so its last time says nothing about this one
        if (work.loose && /^Fetching T/.test(work.title)) return "d:Fetching T"
        return homingOn || work.pull || work.loose || work.title === unknownWork ? "" : "m:" + work.title.replace(/T\d/g, "T")
    }
    function usual(name) { return jobTimes[name] || (/^m:Toolhead Offsets/.test(name) ? tipAll : 0) || firstTimes[name] || (/^f:/.test(name) ? firstTimes[name.split(":").slice(0, 2).join(":")] : 0) || (/ \(homes\)$/.test(name) ? (usual(name.slice(0, -8)) || -61) + 60 : 0) }
    property string countKey: ""
    property real countBegan: 0
    property real countLeft: -1         // seconds, below 0 if not known
    property real countAt: 0
    // How much of the time is over, 0 to 1. For each job, from the first second, and it never goes back
    readonly property real countShare: shapeTail ? 0.99 : work && (work.pull || work.runs) ? Math.min(0.99, work.share) : shaping && shapeRun.share != null ? shapeRun.share : countLeft < 0 || countKey === "" ? -1 : Math.min(0.99, (clockNow - countFrom) / Math.max(1, clockNow - countFrom + countLeft))
    property real countFrom: 0
    // When the job is ready, by the clock. A difference of less than 45 s does not change it, so it stays calm
    property real countEnd: 0
    readonly property string readyText: countEnd > 0 && countKey !== "" && countAll >= 120 && countLeft >= 3 && !shapeTail ? endText(countEnd) : ""
    function endText(at) { var d = new Date(at * 1000), day = T.dayAhead(d); return (day === "" ? "Finishes at " : "Ends " + day + " ") + T.clock(d) }
    function holdEnd() { var e = countLeft > 0 ? clockNow + countLeft : 0; if (e === 0 || Math.abs(e - countEnd) > 45) countEnd = e }
    readonly property string countText: shapeTail || (work && work.pull && pulls && pulls.over) ? "Almost ready" : countLeft < 0 || countKey === "" ? "" : countLeft < 3 ? (clockNow - countZero > 10 ? "Longer than usual" : "Almost ready") : about(countLeft)
    function leftNow() {                // null if there is no way to know
        var gone = clockNow - countBegan, u = usual(timeName), own = u > 0 ? u - gone : null
        if (full) return full.left > 0 ? full.left : full.guide ? null : own
        if (busy) return stopping ? null : jobHead >= 0 || jobWaits.length ? jobLeft() : null
        if (shapeTail) return 0
        if (shaping) return shapeRun.seconds_left > 0 ? shapeRun.seconds_left : null
        if (bedJob) return (bedJob.even ? warmLeft : warmWait + Math.max(0, bedJob.goal - (bed.temperature || 0)) * bedPace) + Math.max(0, u)
        if (scanStarted && !(work && work.outer) && scan.share > 0.08) return (clockNow - scan.began) * (1 - scan.share) / scan.share + 2
        if (homesNow && !(work && work.outer) && (doing === "" || doing === "Homing")) return homeLeft
        if (work && work.runs) return work.left
        if (work && work.pull) return pulls && pulls.total > 0 && !pulls.over ? (pulls.total - pulls.distance) / 33 + 2 : null      // 20 pushes of 50 mm in 30 s
        if (work && work.heats && work.heats.length && !work.cools) return work.heats.reduce(function(a, n) { return Math.max(a, warmTime(heads[n].temperature, heads[n].target)) }, 0)
        if (work && work.cools && work.heats.length) return coolTime(work.heats[0], coolWas)
        return work ? own : null
    }
    readonly property real bedPace: 2.8          // seconds for each degree of the bed
    function count() {
        var key = full ? "full:" + full.id + (full.again ? ":again" : "") : busy ? "load:" + jobType : shaping || shapeTail ? "shape" + (shapeRun.temps || []).join() : bedJob ? "bed:" + bedJob.name : doing !== "" ? "bed:" + doing : work ? "work:" + (work.heats && work.heats.length ? work.cools ? "cool" : "heat" : work.title) : "", t = clockNow
        if (key === "") { countKey = ""; countLeft = -1; coolWas = null; return }
        // After the heating the job itself begins, and its own time counts from there
        if (key !== countKey || (!bedJob && countHeats)) countBegan = t
        countHeats = bedJob !== null
        if (key !== countKey) { countKey = key; countLeft = -1; countAt = t; countFrom = t; quick = false; quickKnown = busy; countAll = -1 }
        var now = leftNow(), gone = t - countAt
        // A load and an unload always keep the number
        if (countAll < 0 && now !== null) countAll = t - countFrom + now
        // Nothing runs while the printer waits for an answer: the time and the percentage stand still
        if ((bedAsks || trial && trial.waits === true) && countLeft >= 0) { countFrom += gone; if (fullBegan > 0) { fullBegan += gone; fullFrom += gone } countAt = t; return }
        if (!quickKnown && now !== null) { quickKnown = true; quick = isShort(t - countFrom + now) }
        countAt = t
        if (busy && homingOn) headHomed += gone
        if (countLeft < 0 || countLeft >= 3) countZero = t
        if (now === null) { if (countLeft > 0) countLeft = Math.max(0, countLeft - gone); return }
        // The next toolhead begins to heat: that is a new time
        if (key === "work:heat" && countLeft >= 0 && now > countLeft + 8) { countLeft = now; countFrom = t; return }
        if (countLeft < 0) { if (now > 0) countLeft = now; return }
        // A run of several jobs: the sum of what is still to come counts, also if it is higher. Not for a wrong number of a moment
        if (key === "full:plan" && now > countLeft + 60) { if (countLow === 0) countLow = t; if (t - countLow > 3) { countLeft = now; countLow = 0; holdEnd() }; return }
        countLow = 0
        // A better number that is much lower does not make it jump
        if (now < countLeft) countLeft = Math.max(0, now, countLeft - Math.max(gone, (countLeft - now) * 0.3))
    }
    property bool countHeats: false
    property real countLow: 0
    // By the kind of job and not by this run: else one homing has a number and the next has none
    function isShort(all) {
        if (full || shaping || shapeTail) return all < 60
        if ((homesNow && !(work && work.outer) && (doing === "" || doing === "Homing")) || (work && (work.heats || []).length)) return true
        var name = timeName.replace(" (homes)", "")
        return (firstTimes[name] || all) < 60
    }
    // The expected total is below a minute: no percentage, which would only run past. Decided one time at the start of the job
    property bool quick: false
    property bool quickKnown: false
    property real countAll: -1          // the seconds for the whole job, as first known
    property real countZero: 0          // when the usual time was over
    function keepTime(name, seconds) {
        if (name === "" || !(seconds > 2) || seconds > 7200) return
        var l = Object.assign({}, jobTimes)
        l[name] = Math.round(seconds)
        jobTimes = l
        post("/server/database/item", { namespace: "m1d_screen", key: "job_times", value: l })
    }

    // The end of a job that is not a print, a test or a calibration: did it go well, and what is the result
    property var workOver: null         // { title, ok, why }: the page of the job shows it until OK
    property var workWas: null          // { title, name, began, kind }
    Timer { id: workEnd; interval: 700; onTriggered: ui.endWork() }
    function noteWork() {
        if (work && !full) {
            workEnd.stop()
            if (!workWas) { workOver = null; cancelled = false }
            var kind = shaping || shapeTail || (workWas && workWas.kind === "shape") ? "shape" : bedJob ? "" : /^Scan/.test(doing) || scanStarted ? "scan" : /^Levelling the bed/.test(doing) || (doing === "" && levelling) ? "level" : ""
            var w = workWas || { began: Date.now() / 1000, kind: "" }
            // The heating of the bed is not a part of the time of the job after it
            if (w.heated && !bedJob) w.began = Date.now() / 1000
            workWas = { title: work.title, name: timeName, began: w.began, heated: bedJob !== null, kind: kind || w.kind }
        } else if (workWas && !workEnd.running) workEnd.restart()
    }
    function endWork() {
        var w = workWas, t = Date.now() / 1000 - 0.7
        workWas = null
        if (!w || !online || !ready || printing || busy || full || halting || cancelled || w.kind === "shape" || w.heated) return
        get("/server/gcode_store?count=100", function(r) {
            var why = ""
            ;((r || {}).gcode_store || []).forEach(function(l) { if (l.time > w.began - 0.5 && l.type !== "command" && T.fault(l.message) && why === "") why = T.note(l.message) || T.plain(String(l.message)) })
            if (why === "") ui.keepTime(w.name, t - w.began)
            if (why !== "" || w.kind === "") { ui.workOver = { title: w.title, ok: why === "", why: why }; return }
            if (w.kind === "scan") get("/printer/objects/query?bed_mesh=probed_matrix", function(b) {
                var m = (((b || {}).status || {}).bed_mesh || {}).probed_matrix || []
                if (m.length > 1) ui.showMap({ title: "Full scan of the bed", line: "Finished", how: "good", why: "", list: [], figures: [], page: "" }, m, ui.scanBed)
                else ui.workOver = { title: w.title, ok: true, why: "" }
            })
            else levelShow.restart()
        })
    }
    Timer { id: levelShow; interval: 1600; onTriggered: {
        var v = ui.lastLevel, new_ = v && Date.now() / 1000 - v.time < 60
        if (!new_) { ui.workOver = { title: "Levelling the bed", ok: true, why: "" }; return }
        ui.fullEnd = { title: "Levelling the bed", line: v.ok ? "Finished" : "Failed", how: v.ok ? "good" : "bad", why: v.ok ? "The bed is level" : "The difference is too large. Level the bed again", list: [], page: "shape",
            figures: [[v.rounds[v.rounds.length - 1].range.toFixed(2) + " mm", "Difference    Limit " + v.tolerance.toFixed(2) + " mm"]].concat(v.bed > 0 ? [[v.bed + "\u00b0", "Bed Temperature"]] : []) }
    } }

    // Everything else the printer does that is not a print, a test or a filament job. It takes the large card of Home.
    readonly property bool stirs: online && ready && !printing && !busy && !trial && !calibrating && (s.idle_timeout || {}).state === "Printing" && !selectorFirst
    property bool stirring: false       // for more than a moment
    // Somebody put filament into a feeder: it pulls 100 mm in, and then (filament_steps, insert=far) goes on along the tube,
    // to a place before the head. No command starts it. head -1: not known. distance and total in mm, null in the first part
    readonly property var pullNow: {
        var a = s.auxiliary_feed || {}, f = filamentSteps.new_filament || null
        if (!online || !ready || printing || busy || trial || calibrating || (!f && !a.prefeeding)) return null
        var head = f ? f.head : -1, map = a.nozzle_to_channel || {}
        if (!f) for (var n in map) if (map[n] === a.active_prefeed_channel) head = Number(n)
        return { head: head, distance: f && f.total > 0 ? f.distance + 100 : null, total: f && f.total > 0 ? f.total + 100 : null, over: false }
    }
    property var pullHeld: null         // the selector goes back after it, for some seconds
    readonly property var pulls: pullNow || (stirs ? pullHeld : null)
    readonly property real pullPart: !pulls ? 0 : pulls.over ? 1 : pulls.total > 0 ? Math.min(1, pulls.distance / pulls.total) : 0.05
    onPullNowChanged: { if (pullNow) { pullHeld = Object.assign({}, pullNow, { over: true }); pullEnd.stop() } else if (pullHeld) pullEnd.restart() }
    readonly property bool pullsFar: (filamentSteps.options || []).some(function(o) { return o.id === "insert" && o.value === "far" })     // new filament goes on to the head
    Timer { id: pullEnd; interval: 8000; onTriggered: ui.pullHeld = null }
    onStirsChanged: { stirring = false; if (stirs) stirTimer.restart(); else { stirTimer.stop(); if (!pullNow) pullHeld = null } }
    Timer { id: stirTimer; interval: 1500; onTriggered: ui.stirring = ui.stirs }
    property real workBegan: 0
    onWorkChanged: { if (work && workBegan === 0) workBegan = Date.now() / 1000; else if (!work) workBegan = 0; Qt.callLater(noteWork); if (work) Qt.callLater(count) }
    // A long job of an add-on that tells about itself: { title, line, part, picture, step, steps, parts, share, seconds_left, speed, stop, stopping }
    readonly property var job: (s.phase_correction || {}).job || null
    // An empty head fades. LoadMark.qml shows loaded and not loaded
    function fadeOf(head) { return head.state === 0 || head.state === 4 ? 0.22 : 1 }       // spool, feeder and nozzle
    function isEmpty(head) { return ready && head.state === 0 && !head.inside && !head.unsure && !head.tube && !head.frees && !head.piece && !head.endIn }     // the name in the printer is that of the last filament
    function dimOf(head) { return head.state === 0 || head.state === 4 ? 0.5 : 1 }         // the words
    property int artLook: 2             // how the motors are drawn: see Art.qml
    function shortPart(n) { return String(n).replace(/ motors?(,|$)/, "$1").replace(/, (T\d.*)$/, " ($1)") }      // for the narrow list
    function jobList(j) { return (j.parts || []).map(function(n, i) { return { name: shortPart(n), state: i + 1 < j.step ? "done" : i + 1 === j.step ? "now" : "", side: i + 1 === j.step ? "Now" : "" } }) }
    // { title, line, list, share }, and if known: under (below the title), step, left (seconds), art (the moving picture), still, moves
    // halts: there is a Cancel. Not for a head change, heating or the time-lapse: they are short, or an emergency stop does more harm than good
    readonly property var work: {
        if (!online || !ready || printing || busy || trial || calibrating) return null
        if (job && full) return { halts: !!full.cancel, title: full.title, under: "", line: full.line, step: full.step, share: full.percent / 100, left: full.left, list: full.list, homing: false, art: full.art, still: full.still }
        if (shaping || shapeTail) {
            var b = shapeRun, words = shapeWords[b.stage] || "Getting ready", several = (b.temps || []).length > 1, title = T.workOf(doing)
            // The parts for one temperature, in their order
            var order = /^Level/.test(doing) ? ["home", "heat", "settle", "level"] : ["home", "heat", "settle", "level", "height", "scan"], at = order.indexOf(b.stage)
            return { halts: shaping, title: several ? "Bed Mesh" : title ? title[0] : "Measuring the bed", under: "The bed must be empty", line: shapeTail ? "Finishing" : b.stage === "scan" && scan.points > 0 ? scan.points + " of " + scan.all + " points" : words,
                     step: several ? "Temperature " + (b.at + 1) + " of " + b.temps.length : "", share: b.share == null ? -1 : b.share, list: several ? [] : order.map(function(x, i) { return { name: x === "settle" ? "Bed heat stabilisation" : x === "height" ? "T0 height" : shapeWords[x], state: i < at ? "done" : i === at ? "now" : "", side: i === at ? "Now" : "" } }), grid: several ? shapeList(b) : [],
                     homing: false, dots: b.stage === "scan" && !shapeTail, art: { home: "home", heat: "warm", settle: "warm", level: "bed", scan: "scan", height: "ruler" }[b.stage] || "bed" }
        }
        if (bedJob) return { halts: true, art: "warm", title: T.workOf(bedJob.name) ? T.workOf(bedJob.name)[0] : bedJob.name, line: bedJob.even ? "Bed heat stabilisation" : "Heating the bed", under: "It continues by itself", share: -1,
                           list: [{ name: "Heating the bed", state: bedJob.even ? "done" : "now", side: bedJob.even ? "" : "Now" }, { name: "Bed heat stabilisation", state: bedJob.even ? "now" : "", side: bedJob.even ? "Now" : "1 min" }, { name: T.workOf(bedJob.name) ? T.workOf(bedJob.name)[0] : bedJob.name, state: "", side: "" }], homing: false }
        if (pulls && doing === "" && !homingOn) return { title: pulls.head < 0 ? "New filament" : "New filament for T" + pulls.head, under: "It stops before the toolhead. Then touch Load", share: pulls.total > 0 ? pullPart : -1, list: [], homing: false, art: "pull", pull: true,
            line: pulls.over ? "Finishing" : pulls.total > 0 ? "Feeding " + Math.round(pulls.distance) + " of " + Math.round(pulls.total) + " mm" : "The AFS pulls it in" }
        if (runsWork && doing === "") return runsWork
        if (outer && doing === "") return outerWork
        if (doing === "" && !homesNow && !(stirring && stirs)) return null       // stirs too: stirring changes a moment later
        var own = doing !== "" && doing !== "Homing"
        var known = own ? T.workOf(doing) : null
        // A scan or a levelling, whoever started it: its own parts, and one title from the start to the end
        var bedDoes = own ? (/^Scanning the bed/.test(doing) ? "Scanning the bed" : /^Levelling the bed/.test(doing) ? "Levelling the bed" : "") : scanStarted ? "Scanning the bed" : levelling || /^Levell?ing the bed/.test(message) ? "Levelling the bed" : ""
        if (bedDoes !== "") return { halts: true, title: T.workOf(bedDoes)[0], under: "The bed must be empty", line: scanStarted ? scan.points > 0 ? scan.points + " of " + scan.all + " points" : "Scanning" : homingOn ? homeWords : levelling ? "Levelling the bed" : "Getting ready", dots: scanStarted,
                                     share: own ? -1 : scan.share, list: bedList(bedDoes), homing: false, art: scanStarted ? "scan" : homingOn ? "home" : "bed" }
        if (homesNow) return { halts: true, title: own ? known ? known[0] : doing : "Homing", under: own ? "Homing first" : "The printer finds its position", line: homeWords, share: homeShare, list: homeList.concat(own ? [{ name: doing, state: "", side: "" }] : []), homing: true, step: homePlan.length > 1 && homeAt !== "" ? "Step " + Math.max(1, homePlan.indexOf(homeAt) + 1) + " of " + homePlan.length : "",
                               art: { y: "y", x: "x0", t0: "bed", z: "bed", sel: "selector", end: "wait" }[homeAt] || "wait" }
        if (own) return { title: known ? known[0] : doing, art: known ? known[1] : "wait", line: doingText !== doing ? T.workOf(doingText) ? T.workOf(doingText)[0] : doingText : "", share: -1, list: homeList.length && homeSeen.length && doingHomes && homeBegan > workBegan - 3 ? homeList.concat([{ name: doing, state: "now", side: "Now" }]) : [], homing: false }
        return loose || looseNow
    }
    // A calibration that a computer started: the printer's own lines say which one it is and how far. null: not known.
    // One title from the start to the end, although it homes and levels the bed on the way. No Cancel: the printer finishes a command that it has begun
    property var outer: null            // { id, name, art, line, at, step }
    property real outerFrom: 0
    property bool outerReads: false
    // Toolhead Offsets, seconds: the preparation, the first look at T6 and at T0, T0 to T6, the check of the results
    // These are the times at the level Fast. Each fetch of T1 to T6 is at the end of the part before it: seven fetches
    // A disabled toolhead takes no time. The first look is at T6, or at the first active one if T6 is disabled, and that toolhead stays on the
    // carriage: no fetch before its own part. The last part has no fetch at its end. 5 s of each part is the fetch at the level Fast
    readonly property var tipTimes: {
        var use = [1, 2, 3, 4, 5, 6].filter(function(n) { return !knows || active(n) }), first = use.indexOf(6) >= 0 ? 6 : use.length ? use[0] : 0, last = use.length ? use[use.length - 1] : 0
        return [124, 29, 28, 104, 90, 90, 89, 89, 88, 81, 11].map(function(n, i) {
            var t = i - 3
            if (t > 0 && t < 7 && use.indexOf(t) < 0) return 0
            if (t === 6) return n
            if (i === 0) return n + (first ? tipMore : 0)
            if (t < 0 || t > 6) return n
            return t === last || t === 0 && use[0] === first ? n - 5 : n + tipMore
        })
    }
    // From version 7 of head_change_speed ("calibrating" is in its status) a calibration always uses the standard speed. Before that it used the choice
    readonly property int tipMore: Math.round(Math.max(0, (swapSeconds(!hasSwap || swap.calibrating !== undefined ? "stock" : String(swap.level).toLowerCase()) || 4.6) - 4.6))
    readonly property int tipHomes: 107         // seconds of the preparation that are for homing and levelling
    readonly property int tipAll: tipTimes.reduce(function(a, n) { return a + n }, 0)
    // Toolhead Offsets in several runs (offset_runs): each more run is shorter, as it does not home and measures no scale
    readonly property var offsetRuns: s.offset_runs || null
    readonly property var offsetGuard: s.offset_guard || null
    readonly property int runsWanted: offsetRuns ? Number(shown("offsetruns", String(offsetRuns.count || 1))) : 1
    readonly property real runHeadTime: ((offsetRuns || {}).run_seconds || 329) / 7      // one toolhead in one more run
    function runsTime(n) { return tipAll + (n - 1) * runHeadTime * 7 }
    readonly property var runsChoices: ((offsetRuns || {}).counts || []).map(function(n) { return [String(n), n === 1 ? "1 Run" : n + " Runs", n === 1 ? "Measures each nozzle one time" : n === 3 ? "Uses the middle value, and shows if a run is different" : "The most careful choice", T.time(runsTime(n))] })
    function setRuns(n) { want("offsetruns", "Toolhead Offsets Runs", String(n), "OFFSET_RUNS COUNT=" + n) }
    readonly property var tipParts: ["Prepare", "Measure T0", "Measure T1", "Measure T2", "Measure T3", "Measure T4", "Measure T5", "Measure T6"]
    readonly property var outerWork: !outer ? null : { title: outer.name, under: "Started from another place", line: outer.line, share: outer.all > 0 ? outer.at / outer.all : -1, homing: false, art: homingOn ? "home" : outer.art, outer: true, nth: outer.nth === undefined ? -1 : outer.nth, early: outer.part === 0,
        step: "", list: (outer.parts || []).map(function(n, i) { return { name: n, state: i < outer.part ? "done" : i === outer.part ? "now" : "", side: i === outer.part ? "Now" : "" } }) }
    // Several runs of Toolhead Offsets without our own list: the printer's part says the run and the toolhead
    readonly property var runsWork: {
        var o = offsetRuns || {}, n = o.toolhead
        if (o.state !== "measuring") return null
        var l = jobs.redo.length ? [0].concat(jobs.redo.filter(function(x) { return x > 0 })) : [0, 1, 2, 3, 4, 5, 6].filter(function(x) { return !x || active(x) }), i = l.indexOf(n)
        // In the first run the part does not name the toolhead. The printer's lines do
        var first = o.run === 1 && i < 0 && !jobs.redo.length ? outer && outer.id === "tips" ? outer : { at: 0, line: "Getting ready", art: "any" } : null, more = (o.runs - 1) * l.length * runHeadTime
        if (first) return { runs: true, title: "Toolhead Offsets", under: "Started from another place", line: first.line, step: "Run 1 of " + o.runs, share: first.at / (tipAll + more), left: Math.max(5, tipAll - first.at) + more, homing: false, art: first.art, outer: true, nth: first.nth === undefined ? -1 : first.nth, early: first.part === 0,
            list: (first.parts || tipParts).map(function(x, k) { return { name: x, state: k < (first.part || 0) ? "done" : k === (first.part || 0) ? "now" : "", side: k === (first.part || 0) ? "Now" : "" } }) }
        var all = l.length * o.runs, at = l.length * (o.run - 1) + Math.max(0, i)
        return { runs: true, title: "Toolhead Offsets", under: "Started from another place", line: i < 0 ? "Getting ready" : "Measuring T" + n, step: "Run " + o.run + " of " + o.runs, share: jobs.redo.length ? at / all : Math.max(0, 1 - (all - at) * runHeadTime / (tipAll + more)), left: (all - at) * runHeadTime + (at ? 0 : tipHomes), homing: false, art: i < 0 ? "any" : "tips", outer: true, nth: i < 0 ? -1 : n,
            list: l.map(function(x, k) { return { name: "Toolhead " + x, state: k < i ? "done" : k === i ? "now" : "", side: k === i ? "Now" : "" } }) }
    }
    readonly property var outerParts: ["Homing and levelling", "Photos of T0", "Measure T0", "Photos of T1 to T6", "Measure T1 to T6"]
    function outerOf(lines, from, now) {
        var o = null, other = 0, last = 0
        function be(id, name, art) { if (!o || o.id !== id) o = { id: id, name: name, art: art, line: "", at: 0, all: 0, part: 0, parts: [] } }
        function step(at, part, line) { be("motors", "X Carriage Alignment", "camera"); o.all = 9; o.parts = outerParts; o.at = at; o.part = part; o.line = line }
        // Toolhead by toolhead, with the seconds of tipTimes. n: -1 it prepares, 7 it checks the results
        function until(i) { return tipTimes.slice(0, i).reduce(function(a, x) { return a + x }, 0) }
        function tip(n) { be("tips", "Toolhead Offsets", "tips"); o.art = "tips"; o.all = until(11); o.parts = tipParts; o.part = n + 1; o.at = n < 0 ? 0 : until(n + 3); o.line = n < 0 ? "Getting ready" : n > 6 ? "Checking the results" : "Measuring T" + n; o.nth = n > 6 ? -1 : n; if (o.nth < 0) o.art = "any" }
        function look(t, command, time) {
            var m
            if (command) {
                if (/^_?AUTO_CALC_X_ROT\b/i.test(t)) step(0, 0, "Homing and levelling")
                else if (/^(_?INPUT_SHAPER|SHAPER_CALIBRATE)\b/i.test(t)) be("shaper", "Input Shaping", "shake")
                else if (/^TEST_RESONANCES\b/i.test(t)) be("resonance", "Vibration Test", "shake")          // it measures only, and nobody knows how long
                else if (/^_?TOOL_LOCATE(_XYZ)?\b/i.test(t)) { tip(-1); o.scaled = false }
                else if (/^_EDDY_CALIBRATION\b/i.test(t)) be("sensor", "Bed Sensor", "sensor")
                else if (/^_AXIS_CALIBRATION\b/i.test(t)) be("axes", "Axis Homing", "home")
                else { if (!/^(M105|M114|M115|M117|M118|STATUS|QUERY_\w+|GET_\w+|LIGHT_\w+)\b/i.test(t)) other = other || time; return }          // a command in the middle of a job waits until the job ends
            }
            else if (/AUTO X rotation_distance calib start/.test(t)) step(0, 0, "Homing and levelling")
            else if (m = /T([01]) measure unit/.exec(t)) step(m[1] === "0" ? 1 : 5, m[1] === "0" ? 1 : 3, "First photos of " + (m[1] === "0" ? "T0" : "T1 to T6"))
            else if (m = /T([01]) forward AC (\d)/.exec(t)) step((m[1] === "0" ? 2 : 6) + Math.min(2, Number(m[2])), m[1] === "0" ? 2 : 4, "Measurement " + (Number(m[2]) + 1) + " of 3")
            else if (/^VISION T0 Y mm_per_px/.test(t)) { if (!o || o.id !== "tips") tip(0); o.scaled = true }       // T0 and the size of the photo are known
            else if (/^VISION:? t0_x:/.test(t)) { tip(0); o.scaled = true }
            else if (m = /X_Y_MOVE_CAPT\w+:index:([0-6]),/.exec(t)) {
                // From the start command on, it first looks at one toolhead of T1 to T6 and then at T0. If the start is not in the list, T6 and T0 are not sure
                var n = Number(m[1]), known = !!o && o.id === "tips" ? o.scaled : undefined
                if (known === false && (n === 0 || !o.eyed || o.eyed === n && !o.eyed0)) { var a = o.eyed; tip(-1); o.eyed = n || a; o.eyed0 = n === 0; o.art = "tips"; o.nth = n; o.at = until(n ? 1 : 2); o.line = "First look at T" + n }
                else if (o && o.id === "tips" && o.part > 7) o.line = "Measuring T" + n + " again"
                else { var sure = known !== undefined || n > 0 && n < 6; tip(sure ? n : 0); if (sure) o.scaled = true }
            }
            else if (o && o.id === "tips" && /regrabbing T\d and retrying|no retry required|comparison skipped|calibration retry completed/.test(t)) { tip(7); o.scaled = true }
            else if (m = /^Testing frequency (\d+)/.exec(t)) { if (!o || o.id !== "resonance") be("shaper", "Input Shaping", "shake"); o.line = "Shaking " + m[1] + " times a second" }
            else return
            other = 0
        }
        lines.forEach(function(l) {
            if (l.time < from) return
            last = l.time
            String(l.message).split("\n").forEach(function(x) { look(x.replace(/^\/\/ ?/, "").trim(), l.type === "command", l.time) })
        })
        if (o && other > 0 && (now || last) - other > 240) o = null         // a different command, and no line of the job for 4 min: the job is over
        return o
    }
    readonly property bool outerAsks: visible && elsewhere && !paused
    onOuterAsksChanged: if (outerAsks) { outerGone.stop(); if (!outer) outerFrom = Date.now() / 1000 - 5; readOuter() } else outerGone.restart()
    Timer { id: outerGone; interval: 2500; onTriggered: if (!ui.outerAsks) { ui.noteOuter(ui.outer, ui.outerFrom); ui.outer = null } }
    // A calibration from a computer that ended without an error has its date too. Its number in "calibrated", and the seconds that it needs at least
    readonly property var outerSteps: ({ sensor: [0, 30], axes: [2, 20], shaper: [3, 60], motors: [4, 240], tips: [5, 400] })
    // Some save their result and restart the printer software: the date waits for it, 5 minutes at most
    property var outerDone: null        // { step, from, to }
    function noteOuter(o, from) {
        var k = o ? outerSteps[o.id] : null, now = Date.now() / 1000
        if (!k || now - from < k[1] || printing || o.id === "tips" && (offsetRuns || {}).state === "choose") return
        // The last step was reached: only then is a restart of the printer software the normal end. undefined: this job has no steps that tell it
        outerDone = { step: k[0], id: o.id, from: from, to: now, full: o.id === "motors" ? o.at >= 8 : o.id === "tips" ? o.part >= 7 : undefined }; dateOuter()
    }
    // Did it end without a problem? The save of a result restarts the printer software too, so a restart alone is no problem
    function outerGood(d, lines) {
        var cut = false, asked = false, told = false, bad = false
        lines.forEach(function(l) {
            var t = String(l.message)
            if (!(l.time > d.from)) return
            if (l.type === "command") { if (!cut && /^\s*(FIRMWARE_)?RESTART\b/i.test(t)) asked = true; return }
            if (T.news(t) || /Klipper state: Shutdown/i.test(t)) bad = true
            if (/Klipper state: Disconnect/i.test(t)) cut = true
            if (!cut && /Recommended shaper_type_y/i.test(t)) told = true
        })
        return !bad && !asked && !(cut && (d.full === false || d.id === "axes" || d.id === "shaper" && !told))
    }
    function dateOuter() {
        var d = outerDone
        if (!d || !online || !ready) return
        get("/server/gcode_store?count=200", function(r) {
            if (!r || !r.gcode_store || ui.outerDone !== d) return
            ui.outerDone = null
            if (ui.outerGood(d, r.gcode_store)) ui.noteCalibrated([d.step])
        })
    }
    Timer { interval: 2000; repeat: true; running: ui.outerDone !== null; onTriggered: if (Date.now() / 1000 - ui.outerDone.to > 300) ui.outerDone = null; else ui.dateOuter() }
    Timer { interval: 2000; repeat: true; running: ui.outerAsks && !ui.dark; onTriggered: ui.readOuter() }
    function readOuter() {
        if (outerReads) return
        outerReads = true
        get("/server/gcode_store?count=200", function(r) {
            ui.outerReads = false
            if (!r || !r.gcode_store || !ui.outerAsks) return
            var o = ui.outerOf(r.gcode_store, ui.outerFrom, Date.now() / 1000)
            if (!o && ui.outer && r.gcode_store.length && r.gcode_store[0].time > ui.outerFrom) return      // its start is no longer in the list
            if (JSON.stringify(o) !== JSON.stringify(ui.outer)) ui.outer = o
        })
    }
    // What a command does that is not a job of ours. Each picture stays for a moment, so that a value near its limit does not change it each second
    readonly property bool looseOn: online && ready && !printing && !busy && !trial && !calibrating && doing === "" && !homesNow && stirring && stirs
    property var loose: null
    property real looseAt: 0            // when this one came
    property real looseSeen: 0          // when it was last true
    // Unknown commands have ONE title until they end. What they do at the moment is a line below it
    readonly property string unknownWork: "Running Commands"
    property bool oneName: false
    onLooseOnChanged: if (!looseOn) { loose = null; oneName = false }
    function settle() {
        if (!looseOn || !looseNow) return
        var t = Date.now() / 1000, next = looseNow
        if (loose && loose.title !== next.title && (t - looseAt < (/^Fetching/.test(next.title) ? 1.5 : 3) || (next.quiet && t - looseSeen < 3))) return
        if (!loose || loose.title !== next.title) looseAt = t
        looseSeen = t
        loose = next
        if (next.title === unknownWork) oneName = true
    }
    readonly property var looseNow: {
        if (!looseOn) return null
        // A message that isn't known never becomes the title. The details page shows it
        var said = homingNow ? null : T.workOf(message)
        var does = homingNow ? null : said ? (/^(Heating|Cooling) toolhead/i.test(T.wide(said[0])) ? busyWith : null) : busyWith
        if (!said && !homingNow && (oneName || !does || does.title === "Moving"))
            return { halts: false, title: unknownWork, under: "Started from another place", line: does ? does.title : "Waiting", share: -1, list: [], homing: false, art: does ? does.art : "wait", raw: message, loose: true, quiet: !does, facts: true, hot: !!does && does.hot === true, heats: does && does.heats || [], cools: !!does && does.art === "cool" }
        if (does) return { halts: false, title: said ? said[0] : does.title, under: does.under, line: "", share: -1, list: [], homing: false, art: said ? said[1] : does.art, raw: "", loose: !said, hot: does.hot === true, heats: does.heats || [], cools: does.art === "cool" }
        return { halts: homingNow, title: said ? said[0] : unknownWork, line: "", share: -1, list: [], homing: false, art: said ? said[1] : "wait", raw: said || homingNow ? "" : message, loose: !said, quiet: !said && !homingNow, heats: [], cools: false }
    }
    // A command that is not a job of ours, and no message says what it is: what the values of the printer show. null = not known
    property var placeWas: null
    property int movedAt: -9            // the answers in which the axes last moved, and the toolhead last changed
    property int changedAt: -9
    onOnCarriageChanged: changedAt = answers
    // The toolhead that the printer goes to fetch, from its own plan. -1: none. The plan stays there after the change, so only a new one counts
    readonly property var swapPlan: s.nozzle_changer || ({})
    property int fetchFor: -1
    property int fetched: -1            // it is there now, and the change ends
    // The toolhead that a job fetches or puts back, for the pictures. -1: not known
    readonly property int swapHead: {
        if (busy) return jobHead
        if (trial) return trial.next >= 0 ? trial.next : -1
        var m = /^(?:Fetching|Picking up|Changing to|Selecting|Getting|Docking|Putting) T(\d)/.exec(doing || (work || {}).title || "")
        return m ? Number(m[1]) : -1
    }
    // The toolheads that heat or cool: { head, way }. It ends at 2 degrees and begins again only at 5, as the colour of the tiles.
    // Cooling only after a lower target, or from far above it: a heater goes a little above its target each time
    property var atHeat: []
    property var targetsWas: []
    function noteHeads() {
        if (stirs && fetchFor > 0 && onCarriage === fetchFor) fetched = fetchFor
        if (!stirs) fetched = -1
        if (!stirs || onCarriage === fetchFor) fetchFor = -1
        if (stirs && swapPlan.system_state === "READY" && swapPlan.plan_grab_target === true && swapPlan.plan_target_id > 0 && swapPlan.plan_target_id !== onCarriage) fetchFor = swapPlan.plan_target_id
        var l = []
        for (var i = 0; i < 7 && stirs; i++) {
            var h = heads[i], off = h.told && h.target > 0 ? h.temperature - h.target : 0, was = atHeat.filter(function(w) { return w.head === i })[0]
            var before = targetsWas[i] === undefined ? h.target : targetsWas[i]
            if (was && off * was.way > 2) l.push(was)
            else if (off < (h.target > before ? -2 : -5)) l.push({ head: i, way: -1 })
            else if (off > (h.target < before ? 2 : 15)) l.push({ head: i, way: 1 })
        }
        targetsWas = heads.map(function(h) { return h.target })
        if (JSON.stringify(l) !== JSON.stringify(atHeat)) atHeat = l
    }
    onAnswersChanged: {
        followHead()
        checkOurs()
        dropLimits()
        var p = stirs && position ? position.slice(0, 3) : null
        if (p && placeWas && p.some(function(v, i) { return Math.abs(v - placeWas[i]) > 0.02 })) movedAt = answers
        placeWas = p
        noteHeads()
        settle()
    }
    readonly property var busyWith: {
        if (!stirs || homingOn || doing !== "") return null
        if (fetchFor > 0) return { title: "Fetching T" + fetchFor, under: "", art: "heads" }
        if (answers - changedAt < 3) return { title: fetched > 0 && fetched === onCarriage ? "Fetching T" + fetched : "Changing toolhead", under: "", art: "heads" }
        var push = pushes, n = Math.max(0, activeHead)
        if (Math.abs(push) > 0.05 && answers - movedAt > 2) return { title: (push > 0 ? "Extruding from" : "Retracting in") + " toolhead " + n, under: heat(heads[n]), art: push > 0 ? "in" : "out" }
        for (var way = -1; way < 2; way += 2) {
            var l = atHeat.filter(function(w) { return w.way === way }).map(function(w) { return w.head })
            if (l.length) return { title: (way < 0 ? "Heating" : "Cooling") + (l.length > 1 ? " toolheads" : " toolhead " + l[0]), under: "", hot: true, art: way < 0 ? "heat" : "cool", heats: l }
        }
        if (bed.target > 0 && bed.temperature < bed.target - 2) return { title: "Heating the bed", under: readingOf("bed"), art: "warm" }
        if (answers - movedAt < 4) return { title: "Moving", under: "", art: "any" }
        return null
    }
    readonly property bool hasMaps: (s.print_start || {}).maps !== undefined
    // The time that is left: what the job says, or worked out from how far it is
    readonly property string workLeft: countText
    readonly property bool homingNow: /^Homing/.test(message) && message !== "Homing the filament selector"     // the selector homes at each start and moves no axis
    readonly property string doingText: doing === "" ? "" : doing === "Homing" || message === "Homing the filament selector" ? (message.indexOf("Homing") === 0 ? message : doing)
        : homingNow || (doingHomes && !homed) ? homingThen(doing)
        : message !== "" && message !== messageBefore && !/^(Loaded: |Print )/.test(message) ? message : flow.way !== 0 ? doing.replace(" after heating", "") : doing
    onMessageChanged: if (message !== messageBefore) messageBefore = ""
    function homingThen(text) { return "Homing first, then " + text.charAt(0).toLowerCase() + text.slice(1) }
    function run(commands, text, seconds) {
        if (doing !== "") return
        if (elsewhere) { ask.show(operating, "This would stop it. Wait until it is finished.", "OK"); return }
        doing = text
        doingFrom = homedAxes
        doingHomes = /_T_INNER|G28|QUAD_GANTRY|BED_MESH/.test(commands)
        messageBefore = message
        bedBegan = Date.now() / 1000; bedSeen = []
        Qt.callLater(noteBed)
        doingLimit.interval = (seconds + 5) * 1000
        doingLimit.restart()
        doingId = qmlWebSocketClient.sendGcodeP2P(commands, seconds)
        if (doingId < 0) { byHand = 0; doneDoing() }
    }
    function doneDoing() { if (byHand > 0) { if (heads[0].temperature > 170 && heads[0].target > 150) proveT0(byHand, true); byHand = 0 }
        if (doing !== "" && paused) markOurs()
        doing = ""; doingId = -1; doingLimit.stop() }
    Timer { id: doingLimit; onTriggered: ui.doneDoing() }
    property int warmed: -1         // the head that moving filament has heated
    // T0, or the head on the carriage: no head change is needed to use it
    function near(n) { return n === 0 || onCarriage === n }
    // "Fetch" for a head that comes from its dock, "Select" for one that is there
    function useWord(n) { return (near(n) ? "Select toolhead " : "Fetch toolhead ") + n }
    // A job that measures the bed: the heat of the selected head must stay
    readonly property bool measures: work !== null && ["scan", "bed", "ruler"].indexOf(work.art) >= 0
    // What to wait for, in place of a button that is off
    readonly property string waitFor: ready && phase === "printing" ? "To do this, pause the print first" : !ready ? "Wait until the printer is ready" : homingOn ? "Wait until homing is complete" : busy ? "Wait until the filament job is complete"
        : trial ? "Wait until the test is complete" : work && work.art === "scan" ? "Wait until the bed scan is complete" : measures ? "Wait until the bed measurement is complete" : "Wait until the printer stops"
    // One word for each head, the same on all pages
    function place(n) { return !active(n) ? "Disabled" : missing(n) ? "Missing" : n === 0 ? "Fixed" : activeHead === n ? "Selected" : onCarriage === n ? "On carriage" : "Docked" }
    // A touch on a head. A head that is there is used at once, a head change asks first
    function touchHead(n) {
        if (n === activeHead || !active(n)) return
        if (missing(n)) { ask.show("Toolhead " + n + " is not in its dock", "Put it back. Then try again.", "OK"); return }
        if (near(n) && homed) { useHead(n); return }
        ask.show(useWord(n) + "?", (homed ? "" : "The printer homes first. ") + (near(n) ? "Then you can move T" + n + "." : (onCarriage > 0 ? "The printer puts T" + onCarriage + " in its dock and fetches T" + n + "." : "The printer fetches T" + n + ".")), useWord(n), "Cancel",
                 function() { if (ui.canMove) ui.useHead(n) })
    }
    function useHead(n) {
        // Sovol's page also cools the head it heated for moving filament
        var cool = warmed >= 0 && warmed !== n ? "M104 T" + warmed + " S0 MAP=0\n" : ""
        if (cool !== "") warmed = -1
        qmlWebSocketClient.switchToolhead("T" + n)
        run(cool + "_T_INNER T=" + n + " MAP=0", n && onCarriage !== n ? "Fetching T" + n : "Selecting T" + n, 600)
    }
    // The head has to be selected before it can be put back: that homes, moves T0 away and
    // tells Klipper which heater it has, which it doesn't know after a restart. Sovol's
    // nozzle cleaning does it in this order too. Then T0 again, if it was selected.
    function putBack(n) {
        run("_T_INNER T=" + n + " MAP=0\nPLACE_NOZZLE NOZZLE_N=" + n + (activeHead === 0 ? "\n_T_INNER T=0 MAP=0" : ""), "Docking T" + n, 600)
    }
    function feed(n, mm) {
        if (mm > 0 && !(homedAxes.indexOf("x") >= 0 && homedAxes.indexOf("z") >= 0)) {
            ask.show("Is there room under the nozzle?", "The printer is not homed, so it cannot move clear of the bed by itself. Check that nothing is under T" + n + ".",
                     "Extrude", "Cancel", function() { feedNow(n, mm, false) })
        } else feedNow(n, mm, mm > 0)
    }
    // The same commands as Sovol's page: clear of the bed and the sides, hot enough, then the filament
    function feedNow(n, mm, clear) {
        if (!canMove) return
        var c = "", at = (qmlWebSocketParseProfiles.parseGcodeMoveProfile() || {}).gcode_move || {}
        if ((qmlWebSocketParseProfiles.parseToolChangerProfile() || {}).tool_number < 0) c += "ACTIVATE_EXTRUDER EXTRUDER=extruder\n"
        c += "SAVE_GCODE_STATE NAME=_ui_extrude\n"
        if (clear && (at.gcode_x < 10 || at.gcode_x > 350 || at.gcode_z < 20)) {
            c += "G90\n"
            if (at.gcode_z < 20) c += "G0 Z20\n"
            if (at.gcode_x < 10) c += "G0 X10\n"
            else if (at.gcode_x > 350) c += "G0 X350\n"
            c += "M400\n"
        }
        var need = loadHeat(n)
        if (!(need > 0)) { ask.show("What filament is in T" + n + "?", "Set its type first, so the printer knows how hot to make it.", "Set filament", "Cancel", function() { editHead(n) }); return }
        if (heads[n].temperature < need - 1) { c += "M109 T" + n + " S" + need + " MAP=0\n"; warmed = n }
        c += "M83\nG1 E" + mm + " F300\nRESTORE_GCODE_STATE NAME=_ui_extrude\n"
        if (n === 0 && mm > 0 && doing === "") byHand = mm
        run(c, (mm > 0 ? "Extruding" : "Retracting") + (heads[n].temperature < need - 1 ? " after heating" : ""), 600)
    }
    property real byHand: 0             // extruded from T0 by the command that runs now

    // A file goes to Sovol's print set-up, in the same way as from its own list
    // Asks first, then Files shows its list again at the same place
    function deleteFile(path, name) {
        ask.sure("Delete this file?", name + "\n\nYou cannot undo this.", "Delete", "Cancel", function() { qmlWebSocketClient.gcodeFileRemove(path); ui.go(1, 17) })
    }
    // The toolhead that moves is hot: only then its nozzle is orange in a picture
    readonly property bool headHot: { var h = heads[swapHead > 0 ? swapHead : activeHead]; return !!h && h.temperature >= 50 }
    property int setups: 0          // counts the opened files, so that Print Setup starts again for each one
    // While the printer works, a file only shows its details (FileLook.qml)
    readonly property bool onlyLooks: printing || ownJob || !free || !!pullNow
    property var looked: null
    function openFile(f) {
        if (onlyLooks) { looked = f; open("filelook"); return }
        if (onceAny && !printing && (once.used || once.path !== f.path)) {       // the choices were for another print
            keepOnce({ path: once.path, used: true, set: once.set }); onceBack()
            onceTimer.interval = 2000; onceTimer.restart()
        }
        var c = qmlWebSocketClient
        c.updateJobGcodeData(f.name, f.path, f.png_path, f.time, f.weight)
        c.updateJobGcodeNozzleData(f.print_mode, f.mode_head, f.filament_used_mm, f.filament_type, f.filament_color, f.nozzle_diameter, f.models_range)
        var v = qmlWebSocketParseProfiles.parseSaveVariablesProfile() || {}
        if (v.map_nozzles) for (var i = 0; i < 7; i++) if (v.map_nozzles[i] !== i) {
            c.sendGcode("SAVE_VARIABLE VARIABLE=map_nozzles VALUE='\"0123456\"'")
            c.setNozzlesMapList([0, 1, 2, 3, 4, 5, 6])
            break
        }
        setups++
        go(1, { MIRROR_PRINT: 12, COPY_PRINT: 11, SINGLE_NOZZLE_PRINT: 13 }[f.print_mode] || 14)
    }

    // Loading and unloading, through the same functions as Sovol's page
    readonly property bool jobRuns: !!(qmlWebSocketParseProfiles.parseMaterialChangedStateProfile() || {}).start_material_changed
    readonly property bool busy: jobRuns || queue.length > 0 || between
    // From the end of one run (T0) to the start of the next (T1 to T6). Sovol's program sends a Stop after every run
    // that ended well, up to 0.2 s after it: here that Stop does not end the job
    property bool between: false
    onJobRunsChanged: if (jobRuns && !next.running) between = false
    Timer { id: betweenEnd; interval: 6000; onTriggered: if (!next.running) ui.between = false }        // the next run did not start
    property var queue: []
    property var jobRun: []             // the heads in this run, and those it has got to
    property var jobSeen: []
    property string jobType: "Load"
    // A job that a web page or the slicer started: the add-on tells if it loads or unloads
    readonly property string jobKind: filamentSteps.active === true ? String(filamentSteps.kind || "") : ""
    onJobKindChanged: if (!mine && !queue.length && (jobKind === "load" || jobKind === "unload")) jobType = jobKind === "load" ? "Load" : "Unload"
    property bool mine: false
    property bool stopping: false
    readonly property var jobState: (jobType === "Load" ? qmlWebSocketParseProfiles.parseMaterialInProfile() : qmlWebSocketParseProfiles.parseMaterialOutProfile()) || {}
    readonly property int jobHead: { var m = /^T(\d)$/.exec(jobState.current_toolhead || ""); return m ? Number(m[1]) : -1 }
    readonly property int sovolStep: jobState.cool_toolhead ? 3 : jobState.waiting_heating ? 2 : jobState.switch_toolhead ? 1 : 0
    readonly property string jobTitle: (jobType === "Load" ? "Loading " : "Unloading ") + (jobHead < 0 ? "filament" : "T" + jobHead)
    readonly property string headStep: jobHead < 0 ? "Fetching the toolhead" : jobHead === 0 ? "Heating" : jobHead > 0 && jobHead !== onCarriage ? "Fetching T" + jobHead : "Selecting T" + jobHead
    // The step comes from the printer's own readings, because Sovol's marks for it turn up late.
    // An add-on that knows more can say it itself: load_steps {active, stage 0-3, text, percent}
    readonly property var said: (s.load_steps || {}).active && !t0Turns ? s.load_steps : null
    // T0 is fixed on its carriage and never changes, but the add-on has these stages for it too. Before the heat they count as
    // the heat, and after it as the end
    readonly property bool t0Turns: jobHead === 0 && !/^Putting T[1-6]/.test(filamentSteps.text || "") && ["change", "dock", "return"].indexOf(filamentSteps.active ? String(filamentSteps.stage || "") : "") >= 0
    readonly property string fillStage: { var id = filamentSteps.active ? String(filamentSteps.stage || "") : ""; if (id === "shape" && pastCool) return "pull"; return jobHead !== 0 || ["change", "dock", "return"].indexOf(id) < 0 || /^Putting T[1-6]/.test(filamentSteps.text || "") ? id : id === "change" && !pastHeat ? "heat" : "finish" }       // all from one status, so that the step is right
    readonly property var jobHeat: jobHead < 0 ? ({ temperature: 0, target: 0 }) : heads[jobHead]
    readonly property bool jobAxes: busy && !homingNow && homed
    readonly property bool jobThere: jobAxes && jobHead >= 0 && (jobHead === 0 ? activeHead === 0 : onCarriage === jobHead)
    readonly property bool jobCold: jobThere && jobHeat.target > 0 && jobHeat.temperature < jobHeat.target - 5
    readonly property bool jobHot: jobThere && jobHeat.target > 0 && !jobCold
    readonly property bool jobCooling: jobHot && jobType !== "Load" && jobHeat.temperature > jobHeat.target + 6
    property bool wasThere: false       // what this head has been through in this job
    property bool wasHot: false
    property bool wasCooled: false
    // The time of a job with several heads: the present one, and all that wait. The heads after the first are quicker,
    // because they heat before their turn. T0 has a time of its own, and the homing is counted by itself
    property real headBegan: 0
    property real headHomed: 0
    property bool headFirst: true
    function headStarts(n) { jobSure = false; jobLast = n; headBegan = Date.now() / 1000; headHomed = 0; headFirst = feederFresh() }
    function feederFresh() { return !jobEnded.concat(jobBad).some(function(n) { return n > 0 }) }      // no head with a feeder is ready yet in this job
    function headTime(n, first) { return "l:" + jobType + (n === 0 ? " T0" : first ? "" : " next") + (jobType === "Load" && n > 0 && ways[n] ? " short" : "") }
    // Loads with a short way: the filament already lies far along the tube. Known before the job, or from the way that the add-on tells
    property var ways: ({})
    function setWay(n, short_) { if (ways[n] === short_) return; var w = Object.assign({}, ways); w[n] = short_; ways = w }
    readonly property real jobMm: busy && jobType === "Load" && jobHead > 0 && filamentSteps.head === jobHead && ["heat", "feed"].indexOf(filamentSteps.stage) >= 0 ? filamentSteps.total || 0 : 0
    onJobMmChanged: if (jobMm > 0) setWay(jobHead, jobMm < 700)
    // How far the filament is on its way to the head, 0 to 1. It only grows: the add-on can say a wrong number for a moment
    property real fedPart: 0
    property int fedHead: -1
    property int fedLess: 0
    function followFed() {
        var f = filamentSteps
        if (!(jobMm > 0) || typeof f.distance !== "number") { fedPart = 0; fedHead = -1; fedLess = 0; return }
        var p = Math.max(0, Math.min(1, f.distance / jobMm))
        if (fedHead !== jobHead) { fedHead = jobHead; fedPart = p; return }
        fedLess = p < fedPart ? fedLess + 1 : 0
        fedPart = p >= fedPart ? Math.min(p, fedPart + 120 / jobMm) : fedLess > 12 ? p : fedPart
    }
    // The same for the drawing, where the start of the line is the feeder: a short way starts far along the tube
    readonly property real jobWay: { var from = jobMm > 0 && jobMm < 700 ? 1 - jobMm / 1400 : 0; return from + (1 - from) * jobPart }
    // How far filament that waits lies along the tube, 0 to 1. 1 is just before the head
    function alongOf(head) {
        var t = head.tube
        return !t || t.state === "waiting" ? 0 : (t.state === "in_tube" || t.state === "moving" || t.state === "back") && t.total > 0 ? Math.max(0.1, Math.min(1, t.distance / t.total)) : 0.1
    }
    readonly property var jobWaits: { var l = mine ? jobRun.filter(function(n) { return n !== jobHead && jobSeen.indexOf(n) < 0 }) : (filamentSteps.waiting || []).slice(); queue.forEach(function(r) { l = l.concat(r) }); return l }
    readonly property int jobSize: !busy ? 0 : jobWaits.length + (mine ? Math.max(jobLoaded.length - jobWaits.length, jobHead >= 0 ? 1 : 0) : 1)
    readonly property string jobPlace: jobSize > 1 ? Math.max(1, jobSize - jobWaits.length) + " of " + jobSize : ""        // "2 of 7"
    function jobLeft() {
        var now = headBegan > 0 && jobHead >= 0 && jobLast === jobHead, home = homingOn ? Math.max(0, homeExpected - (clockNow - homeBegan)) : homed ? 0 : homeExpected
        var left = now ? Math.max(0, usual(headTime(jobHead, headFirst)) - (clockNow - headBegan - headHomed)) : 0
        if (now && plan && plan.head === jobHead) { left = stepsLeft(jobHead, plan); home = 0 }
        else if (now && filamentSteps.seconds_left > left) left = filamentSteps.seconds_left
        var fresh = feederFresh() && !(now && jobHead > 0)
        jobWaits.slice().sort().forEach(function(n) { left += usual(headTime(n, fresh)); if (n > 0) fresh = false })
        return left + home
    }
    function newJob() { wasThere = jobThere; wasHot = jobHot; wasCooled = jobCooling }
    onJobThereChanged: if (jobThere) wasThere = true
    onJobHotChanged: if (jobHot) wasHot = true
    onJobCoolingChanged: if (jobCooling) wasCooled = true
    onJobHeadChanged: { newJob(); headEnds(); if (jobHead >= 0) { jobSeen = jobSeen.concat([jobHead]); if (busy) headStarts(jobHead) } }
    readonly property bool winding: jobType !== "Load" && !!(s.auxiliary_feed || {}).unloading
    readonly property int jobStep: t0Turns ? (fillStage === "heat" ? 1 : 3) : said ? said.stage || 0 : jobType !== "Load" && winding ? 2 : !jobAxes ? (wasThere ? 3 : 0) : !jobThere ? (wasThere ? 3 : jobHead === 0 ? 1 : 0)
        : jobCold && !wasCooled ? 1 : jobCooling ? 1 : jobHeat.target <= 0 ? (wasHot ? 3 : 1) : sovolStep === 3 && jobType === "Load" ? 3 : 2
    // The filament add-on: a Stop that passes the printer's queue, every step, and what is wrong
    readonly property var filamentSteps: s.filament_steps || ({})
    readonly property bool hasSteps: s.filament_steps != null
    readonly property string jobProblem: String(filamentSteps.problem || "").replace("didn't", "did not")
    property string lastProblem: ""
    onJobProblemChanged: if (jobProblem !== "") { lastProblem = jobProblem; if (jobHead >= 0) jobBad = jobBad.concat([jobHead]) }
    // The steps of one toolhead: the same list from the first moment to the result, and a step that is done stays done.
    // The add-on's own list grows during the job, and an unload shapes the tip again after the cooling
    property var plan: null             // { head, ids, at, from, took }
    readonly property bool pastHeat: plan && plan.head === jobHead && plan.job === jobBegan ? plan.at > plan.ids.indexOf("heat") : hasSteps ? false : wasHot
    readonly property bool pastCool: !!plan && plan.head === jobHead && plan.ids.indexOf("cool") >= 0 && plan.at >= plan.ids.indexOf("cool")
    readonly property var stepNames: ({ home: "Homing", change: "Fetching toolhead", heat: "Heating", shape: "Extrude and retract", cool: "Cooling the tip", pull: "Retracting filament", rewind: "Winding back", feed: "Feeding filament", purge: "Extruding", finish: "Finishing", dock: "Docking toolhead" })
    readonly property bool stageMine: !filamentSteps.active || filamentSteps.head == null || filamentSteps.head === jobHead       // at a change of toolhead the stage can still be of the one before
    readonly property string planKey: busy && hasSteps && jobHead >= 0 ? jobHead + " " + jobType + " " + (homingOn || homingNow || fillStage === "home" ? "home" : !stageMine ? "" : fillStage === "dock" || fillStage === "return" ? (jobHead === 0 ? "finish" : "dock")
        : fillStage === "heat" && jobType === "Load" && jobHead > 0 && filamentSteps.feeding === true && jobHeat.target > 0 && jobHeat.temperature >= jobHeat.target - 1 ? "feed" : fillStage) : ""
    onPlanKeyChanged: Qt.callLater(followPlan)          // when all values of this status are in
    function planOf(n) {
        return n === 0 ? (jobType === "Load" ? ["heat", "purge", "finish"] : ["heat", "shape", "cool", "pull", "finish"])
            : ["change", "heat"].concat(jobType === "Load" ? ["feed", "purge"] : ["shape", "cool", "pull", "rewind"], ["finish", "dock"])
    }
    // Toolhead 0 gets more filament when no plastic came out after the usual length: up to 14 s more
    readonly property bool allFed: guesses && jobHead === 0 && jobType === "Load" && filamentSteps.stage === "purge" && filamentSteps.percent >= 99
    property real allFedFrom: 0
    onAllFedChanged: allFedFrom = allFed ? Date.now() / 1000 : 0
    readonly property bool feedsMore: filamentSteps.pushing_more === true || allFed && allFedFrom > 0 && clockNow - allFedFrom > 3
    // The time that is left for one toolhead: the sum of its steps. Each step has its last time, or at first the time of a measured job
    readonly property var stepTimes: ({ home: 48, change: 6, shape: 9, cool: 20, pull: 10, rewind: 41, feed: 10, purge: 22, finish: 4, dock: 6, purge0: 14, pull0: 12, finish0: 3 })
    function stepKey(n, id) { return id === "home" ? "s:home" : "s:" + jobType + (n === 0 ? " T0:" : ":") + id + (id === "feed" && ways[n] === false ? " long" : "") }
    function stepTime(n, id) { return jobTimes[stepKey(n, id)] || (n === 0 && stepTimes[id + "0"]) || stepTimes[id] + (id === "feed" && ways[n] === false ? 13 : 0) }
    function heatLeft(n, homes) {   // 48 s from 18 to 220 degrees, and the last degrees are the slowest. During the homing it heats to 140
        var h = heads[n], to = h.target > 150 ? h.target : hotFor(n), now = homes ? Math.max(140, h.temperature) : h.temperature
        return warmTime(now, to)
    }
    // It cools to the room: how fast shows after some seconds
    property var coolWas: null           // { head, from, at }: where the cooling began
    function coolTime(n, was) {
        var h = heads[n]
        if (!was || was.head !== n || was.to !== h.target) { coolWas = { head: n, to: h.target, from: h.temperature, at: clockNow }; return null }
        var gone = clockNow - was.at, fell = Math.log((was.from - 20) / Math.max(1, h.temperature - 20))
        return gone < 4 || !(fell > 0.01) || h.target < 30 ? null : Math.max(0, Math.log((h.temperature - 20) / (h.target - 20)) * gone / fell)
    }
    function warmTime(now, to) { return to - now < 1.5 ? 0 : 48 * Math.pow((to - now) / 202, 0.72) * Math.max(1, to / 220) }
    function stepsLeft(n, p) {      // p: its plan, null before it begins
        var ids = p ? p.ids : (homed && !homingOn ? [] : ["home"]).concat(planOf(n)), sum = 0, gone = p ? clockNow - p.from : 0, homes = 0
        for (var i = p ? p.at : 0; i < ids.length; i++) {
            var id = ids[i], u = id === "dock" && jobWaits.length ? 0 : id === "heat" ? Math.max(0, heatLeft(n, homes > 0) - (sum - homes)) : stepTime(n, id)
            sum += p && i === p.at && id === "purge" && feedsMore ? Math.max(1, 15 - (clockNow - allFedFrom)) : p && i === p.at && id !== "heat" ? Math.max(0, u - gone) : u
            if (id === "home") homes = sum
        }
        return sum
    }
    function followPlan() {
        if (planKey === "") return
        var t = Date.now() / 1000, id = planKey.split(" ")[2] || "", p = plan && plan.head === jobHead && plan.type === jobType && plan.job === jobBegan ? plan : null
        if (!p) p = { head: jobHead, type: jobType, job: jobBegan, at: 0, from: t, took: {}, ids: (jobAxes ? [] : ["home"]).concat(planOf(jobHead)) }
        else p = Object.assign({}, p)
        if (id === "home" && p.ids[0] !== "home" && p.at === 0) p.ids = ["home"].concat(p.ids)
        if (id === "" && !filamentSteps.active && p.at >= p.ids.indexOf("heat") + 1) id = "finish"
        var i = p.ids.indexOf(id)
        if (i > p.at) { var k = Object.assign({}, p.took); k[p.ids[p.at]] = t - p.from; p.took = k; if (i === p.at + 1 && p.ids[p.at] !== "heat" && !stopping && jobProblem === "" && !feedsMore) keepTime(stepKey(jobHead, p.ids[p.at]), t - p.from); p.at = i; p.from = t }
        plan = p
    }
    readonly property string planStep: plan && busy && plan.head === jobHead ? (feedsMore ? "Extruding more filament" : stepNames[plan.ids[plan.at]]) : ""       // the same words as in the list
    // The usual time of a whole job, for its first second
    function jobWhole(l) {
        var fresh = feederFresh(), sum = hasSteps || (homed && !homingOn) ? 0 : homeExpected
        l.forEach(function(n, i) { sum += i === 0 && hasSteps ? stepsLeft(n, null) : usual(headTime(n, fresh)); if (n > 0) fresh = false })
        return sum
    }
    property real jobBegan: 0
    readonly property var jobSteps: {
        if (plan && busy && plan.head === jobHead) return plan.ids.map(function(id, i) { return { name: i === plan.at && feedsMore ? planStep : T.action(stepNames[id]), state: i < plan.at ? "done" : i === plan.at ? "now" : "", side: i === plan.at ? "Now" : plan.took[id] >= 0.5 ? T.shortTime(plan.took[id]) : "" } })
        if (hasSteps && busy) return []             // the toolhead comes in a moment, and with it the full list
        var out = [], own = filamentSteps.active ? (filamentSteps.steps || []).filter(function(o) { return jobHead !== 0 || ["change", "dock", "return"].indexOf(o.id) < 0 }) : []
        if (own.length) {
            for (var i = 0; i < own.length; i++) out.push({ name: T.action(own[i].title), state: own[i].id === filamentSteps.stage ? "now" : own[i].seconds != null ? "done" : "", side: own[i].id === filamentSteps.stage ? "Now" : own[i].seconds > 0 ? T.shortTime(own[i].seconds) : "" })
            return out
        }
        var names = [jobHead === 0 ? "Homing" : jobHead > 0 && jobHead !== onCarriage ? "Fetching the toolhead" : "Selecting the toolhead", "Heating", jobType === "Load" ? "Feeding filament" : "Taking filament out", "Finishing"]
        for (var k = 0; k < 4; k++) out.push({ name: names[k], state: k < jobStep ? "done" : k === jobStep ? "now" : "", side: k === jobStep ? "Now" : "" })
        return out
    }
    readonly property string jobText: stopping && !said ? "Stopping after this step"
        : said && pastCool && fillStage === "pull" ? stepNames.pull
        : said && fillStage === "purge" ? (feedsMore ? planStep : stepNames.purge)            // the wipe comes in the last step
        : said ? T.action(said.text) + (said.percent != null ? " " + Math.round(fillStage === "feed" && jobMm > 0 && fedHead === jobHead ? 100 * fedPart : said.percent) + "%" : "")
        : message === "Homing the filament selector" ? message
        : t0Turns && !homingOn && !homingNow ? (fillStage === "heat" ? headHeats : "Finishing")
        : !jobAxes ? (wasThere ? "Homing" : homingThen(headStep)) : winding ? "Winding the filament back"
        : !jobThere ? (wasThere ? "Finishing" : headStep)
        : jobStep === 1 ? (jobHeat.target <= 0 ? (jobHead === 0 ? "Heating" : "Getting T" + jobHead + " ready") : jobCooling ? "Cooling the tip " + degrees(jobHeat.temperature, jobHeat.target) : "Heating " + degrees(jobHeat.temperature, jobHeat.target))
        : jobStep === 3 ? "Finishing" : jobType === "Load" ? "Feeding filament to the nozzle" : wasCooled ? "Retracting the filament" : "Extrude and retract"

    // The moving picture for this step
    readonly property string headHeats: jobHeat.target > 0 ? "Heating " + degrees(jobHeat.temperature, jobHeat.target) : "Heating"
    // The toolhead that heats or cools now, -1: not known
    readonly property int artHead: { if (busy) return jobHead; var w = work || {}, m = /(?:T|toolhead )(\d)/i.exec((w.line || "") + " " + (w.title || "")); return m && /heat|cool/i.test((w.line || "") + (w.title || "")) ? Number(m[1]) : -1 }
    readonly property string jobArt: { var id = fillStage
        if (homingOn || homingNow) return "x0"
        if (id !== "") return ({ home: "x0", change: "heads", dock: "heads", heat: "heat", feed: "in", purge: "in", shape: "in", cool: "cool", pull: "out", rewind: "out" })[id] || (jobHead === 0 ? "heat" : "heads")
        return jobStep === 1 ? (jobCooling ? "cool" : "heat") : jobStep === 2 ? (jobType === "Load" ? "in" : "out") : jobHead === 0 ? "heat" : "heads" }
    function active(n) { return (qmlWebSocketParseProfiles.parseNozzleChangerProfile() || {})["active_nozzle_" + n] === 1 }
    // Only while nothing prints, or in a pause. Not in the print start, a calibration or a test
    readonly property bool loadable: ready && free && phase !== "printing" && !busy && !suite.running && !calNow && fanTest === "" && ["making", "printing"].indexOf(flowTest) < 0
    // The AFS still takes this filament in: Load and Unload wait until it is ready. If nothing moves for 20 s they come back
    readonly property string feedNews: heads.map(function(h) { return h.tube ? h.tube.state + h.tube.distance : "" }).join()
    property bool feedStill: false
    onFeedNewsChanged: { feedStill = false; feedStops.restart() }
    Timer { id: feedStops; interval: 20000; onTriggered: ui.feedStill = true }
    function takesIn(n) { return n > 0 && !feedStill && !!heads[n].tube && ["waiting", "moving", "back"].indexOf(heads[n].tube.state) >= 0 }
    function canLoad(n) { return loadable && active(n) && !takesIn(n) && (heads[n].state !== 0 || n === 0) && !heads[n].frees && heads[n].state !== 2 && heads[n].state !== 3 }     // 2: it is loaded. After an unload the end must come out first
    function canUnload(n) { return loadable && active(n) && heads[n].state !== 0 && (heads[n].state !== 1 || heads[n].inside || heads[n].unsure || (n > 0 && !takesIn(n))) && !heads[n].frees && !heads[n].endIn }     // it also winds back filament that is only in the tube
    // Why a button is grey, in one short line for a touch on it. First what runs, then the filament of this toolhead
    readonly property string lockWhy: !ready ? notReady + ". Wait until it is ready" : phase === "printing" ? "Pause the print first" : moveJob ? operating : ""
    function loadWhy(n) {
        var h = heads[n]
        return lockWhy !== "" ? lockWhy : !active(n) ? "T" + n + " is disabled in Settings > Advanced" : h.frees ? "Pull the old filament out of T" + n + " first" : takesIn(n) ? "The AFS takes in the filament for T" + n + ". Wait until it is ready"
            : h.state === 2 ? "T" + n + " is loaded" : h.state === 3 ? "Unload the old filament of T" + n + " first" : h.state === 0 ? "Put filament into the AFS for T" + n + " first" : "You cannot load T" + n + " now"
    }
    function unloadWhy(n) {
        var h = heads[n]
        return lockWhy !== "" ? lockWhy : !active(n) ? "T" + n + " is disabled in Settings > Advanced" : takesIn(n) ? "The AFS takes in the filament for T" + n + ". Wait until it is ready"
            : h.frees || h.endIn ? "Pull the old filament out of T" + n + " first" : "T" + n + " has no filament to unload"
    }
    function where(n) {
        if (!active(n)) return "Disabled in Settings > Advanced"
        if (heads[n].frees) return n ? "Unloaded. Pull the filament out" : heads[0].inTool ? "Pull the filament out of the toolhead" : "Push the filament into the toolhead"
        var tube = heads[n].tube
        if (tube) return tube.state === "waiting" ? "Waiting for the AFS" : tube.state === "back" ? "Winding the filament back" : tube.state === "moving" ? "Feeding into the AFS" + (tube.total > 0 ? "    " + Math.min(100, Math.round(100 * tube.distance / tube.total)) + "%" : "")
            : tube.state === "stuck" ? "The filament does not move. Check the spool" : "Ready to load"
        if (heads[n].piece) return "Check T0 for a piece of filament"
        if (n === 0 && heads[0].pushes && !heads[0].unsure) return "Push the filament into the toolhead"
        if (guesses && heads[n].endIn) return "Unloaded. The end is still in the toolhead"
        if (heads[n].unsure || heads[n].inside) return heads[n].state === 1 && !heads[n].unsure ? "The filament is not loaded yet" : "The filament may not be loaded"
        if (n === 0 && heads[0].state < 2) return heads[0].state ? "Push the filament into the toolhead" : "Put filament into the sensor"
        return ["Push filament into the AFS, then touch Load", "The filament is in the AFS",
                "Loaded to the nozzle",
                "The AFS is empty for this toolhead. Some filament is still in the toolhead", "Not picked up yet, so not checked"][heads[n].state]
    }
    function startJob(list, type) {
        if (phase === "printing") {
            ask.show("The print is running", "Pause or stop it first, then load or unload.", "OK")
            return
        }
        for (var i = 0; i < list.length; i++) if (type === "Load" && heads[list[i]].type === "N/A") {
            ask.show("What filament is in T" + list[i] + "?", "Set its type first, so the printer knows how hot to make it.", "Set filament", "Cancel", function() { editHead(list[i]) })
            return
        }
        // Filament that is only in the tube goes back without heat and without a head, before the others
        var wound = type === "Unload" ? list.filter(canBack) : []
        if (wound.length) { startBack(wound, without(list, wound)); return }
        // T0 loads on its own path, so it never shares a run with the others
        var rest = list.filter(function(n) { return n !== 0 }), runs = []
        if (list.indexOf(0) >= 0) runs.push([0])
        if (rest.length) { if (type === "Load") runs.unshift(rest); else runs.push(rest) }      // a load of T0 can need a person, so it comes last
        jobType = type
        jobLoaded = list.slice().sort()
        var far = {}; list.forEach(function(n) { var t = heads[n].tube; if (t) far[n] = t.state === "in_tube" && t.distance > 600 }); ways = far
        queue = runs
        runsDone = []
        nextRun()
    }
    // Unload without heat, from filament_steps 10: { heads, at, rest, good, bad, took, began, from (mm at the start), headFrom, stopping }
    property var backs: null
    function canBack(n) { return n > 0 && (filamentSteps.commands || []).indexOf("FILAMENT_BACK") >= 0 && (filamentSteps.can_go_back || [])[n] === true && (s.auxiliary_feed || {}).selector_homed !== false }
    readonly property int backHead: backs ? backs.heads[backs.at] : -1
    readonly property var backNow: { if (!backs) return null; var t = heads[backHead].tube || {}; return { head: backHead, distance: Math.min(backs.from, typeof t.distance === "number" ? t.distance : backs.from), total: Math.max(t.total || 0, backs.from, 200), over: false } }
    readonly property real backShare: backs ? (backs.at + Math.max(0, Math.min(1, 1 - backNow.distance / backs.from))) / backs.heads.length : 0
    readonly property real backTime: backs ? backs.heads.length * (backs.from / 32 + 5) : 0        // seconds, from the simulation: 24 s for 600 mm, 35 s for 1050 mm
    readonly property real backMore: backs ? backs.rest.length * (usual("l:Unload next") || 95) : 0     // the others follow with heat
    function setBack(o) { backs = Object.assign({}, backs, o) }
    function startBack(list, rest) {
        backs = { heads: list, at: 0, rest: rest, good: [], bad: {}, took: {}, began: Date.now() / 1000, headFrom: 0, from: 1, stopping: false }
        nextBack()
    }
    function nextBack() {
        var t = heads[backHead].tube || {}
        setBack({ headFrom: Date.now() / 1000, from: Math.max(100, t.distance || 0) })
        run("FILAMENT_BACK HEAD=" + backHead, "Winding back T" + backHead, 180)
        if (doing === "") backs = null
    }
    Timer { id: backWait; interval: 1200; onTriggered: ui.backEnds() }       // the printer needs a moment to tell the new state
    function backEnds() {
        if (!backs) return
        var n = backHead, b = backs, tube = (filamentSteps.tube || [])[n], good = b.good, bad = Object.assign({}, b.bad), took = Object.assign({}, b.took)
        if (!heads[n].fed || heads[n].frees || (filamentSteps.loose || [])[n] === true) { good = good.concat([n]); took[n] = Date.now() / 1000 - b.headFrom }
        else if (b.stopping) { backs = null; return }
        else bad[n] = tube && tube.why ? T.tools(tube.why.charAt(0).toUpperCase() + tube.why.slice(1)) : "The filament did not come back. Check the spool and the AFS"
        if (b.stopping) { backs = null; return }
        setBack({ good: good, bad: bad, took: took })
        if (b.at + 1 < b.heads.length) { setBack({ at: b.at + 1 }); nextBack(); return }
        b = backs; backs = null
        if (b.rest.length) { jobAll.before = b; startJob(b.rest, "Unload") } else jobAll.show(b)
    }
    function askStopBack() {
        ask.sure("Cancel unloading?", "The filament stays part of the way in the tube. You can load or unload it again.", "Cancel it", "Continue",
                 function() { if (!ui.backs) return; ui.setBack({ stopping: true }); ui.post("/printer/filament_steps/stop", {}) }, function() { return ui.backs !== null && !ui.backs.stopping })
    }
    property var jobLoaded: []      // every head of this job, for the question after it
    function nextRun() {
        var run = queue[0]
        queue = queue.slice(1)
        if (!run) { between = false; mine = false; return }
        jobRun = run
        jobSeen = []
        jobSure = false
        qmlWebSocketClient.updateMaterialChangedStateData(false)
        qmlWebSocketClient.setMaterialActionArea(run[0] === 0 ? "L" : "R")
        qmlWebSocketClient.setMaterialActionType(jobType)
        // This asks for the filament itself if a feeder is empty
        if (jobType === "Load" && !qmlWebSocketClient.checkAllFilamentSwitch(run)) { queue = []; between = false; mine = false; return }
        mine = true
        stopping = false
        lastProblem = ""
        // So that the add-on can warm the heads that come next
        // An own type has its own temperature: the add-on uses it in place of the one that Sovol's program sends
        var mineToo = run.some(function(n) { return kinds.heatOf(n) > 0 })
        if (hasSteps && (run.length > 1 || mineToo)) {
            var temps = run.map(function(n) { return loadHeat(n) || (mineToo ? T.hotOf(heads[n].type) : 0) })
            if (temps.every(function(t) { return t >= 150 && t <= 300 })) qmlWebSocketClient.sendGcode("FILAMENT_BATCH HEADS=" + run.join(",") + " TEMPS=" + temps.join(",") + (mineToo ? " OWN=1" : ""))
        }
        if (between) betweenEnd.restart()
        if (jobType === "Load") setOut(run.filter(function(n) { return n > 0 || guesses }), false)
        if (run[0] === 0) { t0Cut = false; if (jobType === "Unload") keepT0(false) }
        // The printer skips the push of filament for a head that it thinks is loaded. The person asked for it, so not now
        if (jobType === "Load") guardOff(run, "1000000000.0")
        qmlWebSocketClient.startFilamentChange(run, jobType)
    }
    property var unguarded: []
    function guardOff(list, until) {
        if ((s["gcode_macro _HEAD_LOADED"] || {}).again_t0 === undefined) return
        list.forEach(function(n) { qmlWebSocketClient.sendGcode("SET_GCODE_VARIABLE MACRO=_HEAD_LOADED VARIABLE=again_t" + n + " VALUE=" + until) })
        unguarded = until === "0.0" ? [] : unguarded.concat(list)
    }
    // Loads these heads. Load is grey for a head that is loaded, and with several heads the loaded ones are left out
    function askLoad(list) {
        list = list.filter(function(n) { return heads[n].state !== 2 })
        if (!list.length) return
        pushLast = false
        // Toolhead 0 needs a push by a person. The others do not wait for it: they load first, and the page for the push comes after them
        var others = list.filter(function(n) { return n !== 0 })
        if (guesses && (heads[0].inTool || others.length === list.length)) { startJob(list, "Load"); return }
        if (others.length < list.length && others.length) { pushLast = true; startJob(others, "Load"); if (!mine) pushLast = false }
        else if (list.indexOf(0) >= 0) pushIn.open(list); else startJob(list, "Load")
    }
    property bool pushLast: false       // toolhead 0 follows after this load
    property int pushAsks: 0            // how many loads of T0 in a row asked for a push
    function pushNow(again) { pushLast = false; pushAsks = again === true ? pushAsks + 1 : 0; pushIn.open([0], again === true) }
    function pushLeft(good) {           // the person did not push: the result of the others. good: the person says that toolhead 0 is loaded
        var b = jobAll.before
        if (good === true && b && b.heads.length) b = Object.assign({}, b, { heads: b.heads.concat([0]), good: b.good.concat([0]) })
        jobAll.before = null; if (b && b.heads.length) jobAll.show(b, "Load")
    }
    // The small moving picture in the tile of a head during a load or an unload: see JobPath.qml. "": no job for this head
    property var jobEnded: []           // the heads that this job finished well. They show a tick for some seconds after it
    property var jobBad: []             // the heads that had a problem
    Timer { id: ticksOff; interval: 6000; onTriggered: ui.jobEnded = [] }
    property int jobLast: -1
    // Did the printer say that this toolhead is ready? Without that a job that a warning or a web page stopped is not complete
    property bool jobSure: false
    property real lastAt: 0             // when filament_steps.last changed
    function endedWell(n) { var o = filamentSteps.last; return jobSure || (!!o && o.head === n && !o.stopped && !o.problem && lastAt >= jobBegan && jobBegan > 0) }
    Timer { id: lateEnd; interval: 1300; onTriggered: { if (ui.busy) return; if (ui.jobLast >= 0 && ui.endedWell(ui.jobLast)) ui.headEnds(); ui.jobLast = -1 } }
    function headEnds() {
        if (jobLast >= 0 && !stopping && jobBad.indexOf(jobLast) < 0 && jobEnded.indexOf(jobLast) < 0) {
            jobEnded = jobEnded.concat([jobLast])
            if (jobType === "Unload") setOut([jobLast], true); else if (jobLast === 0) zeroLoaded()
            if (headBegan > 0) keepTime(headTime(jobLast, headFirst), Date.now() / 1000 - headBegan - headHomed)
        }
        jobLast = -1; headBegan = 0
    }
    readonly property bool problemAtHead: !/feeder|\bAFS\b|spool|selector|did not come out/i.test(jobProblem)
    readonly property string jobNow: {
        var f = filamentSteps, id = fillStage
        if (jobProblem !== "") return "problem"
        if (homingOn || homingNow || id === "home") return "home"
        if (id === "heat" && jobType === "Load" && f.total > 0) return f.distance < f.total && f.feeding !== false ? "heatfeed" : "tube"
        if (id !== "") return ({ change: "change", dock: "change", "return": "change", heat: jobCooling ? "cool" : "heat", shape: "shape", cool: "cool", pull: "pull", rewind: "rewind", feed: "feed", purge: "purge" })[id] || "wait"
        return !jobThere ? (jobHead !== 0 ? "change" : wasThere ? "wait" : "heat") : jobStep === 1 ? (jobCooling ? "cool" : "heat") : jobStep === 2 ? (jobType === "Load" ? "purge" : wasCooled ? "pull" : "shape") : "wait"
    }
    readonly property real jobWarm: jobHeat.target > 0 ? Math.max(0, Math.min(1, (jobHeat.temperature - 25) / Math.max(1, jobHeat.target - 25))) : 0
    readonly property real jobPart: {
        var h = jobHeat, f = filamentSteps
        if (jobNow === "heat") return jobWarm
        if (jobNow === "cool") return h.target > 0 ? Math.min(1, 0.15 + (h.temperature - h.target) / 60) : 0.5
        if (fedHead === jobHead && jobMm > 0) return fedPart
        return f.total > 0 && typeof f.distance === "number" ? Math.max(0, Math.min(1, f.distance / f.total)) : 0
    }
    function jobPic(n) {
        if (busy && jobHead === n && !between) return jobNow
        if (jobEnded.indexOf(n) >= 0) return "done"
        if (pulls && pulls.head === n) return "feed"
        return !busy ? "" : filamentSteps.active && filamentSteps.feeding_next === n ? "feed" : doingTo(n) === "Waiting" ? "queue" : ""
    }
    // What a load or unload is doing to this head, for its badge
    function doingTo(n) {
        if (!busy) return ""
        if (jobHead === n && !between) return jobType === "Load" ? "Loading" : "Unloading"
        if (filamentSteps.active && filamentSteps.feeding_next === n) return "Feeding"       // beside the purge of the head before it
        return mine && jobRun.indexOf(n) >= 0 && jobSeen.indexOf(n) < 0 || queue.some(function(run) { return run.indexOf(n) >= 0 }) ? "Waiting" : ""
    }
    function askStopJob() {
        var n = jobHead, verb = jobType === "Load" ? "loading" : "unloading"
        if (jobAll.several) {
            ask.sure("Cancel " + verb + " of all toolheads?", "The toolhead in work can keep filament part of the way. The toolheads that wait do not change.", "Cancel it", "Continue", stopJob, function() { return ui.busy && !ui.stopping })
            return
        }
        ask.sure("Cancel " + verb + (n < 0 ? "" : " T" + n) + "?", "Filament may be left part of the way. You can load or unload it again.", "Cancel it", "Continue",
                 stopJob, function() { return ui.busy && !ui.stopping && (n < 0 || ui.jobHead === n) })
    }
    function stopJob() {
        queue = []; stopping = true
        if (next.running || runEnds.running) { next.stop(); runEnds.stop(); between = false; mine = false }      // between two runs: nothing runs that must stop
        if (jobType === "Load" && jobHead === 0) { t0Cut = true; keepT0(false) }       // the printer may still say that it is loaded
        // The add-on's own stop acts at once. Sovol's always follows, and still works if the first one fails.
        if (hasSteps) post("/printer/filament_steps/stop", {})
        qmlWebSocketClient.stopFilamentChangeProcess()
    }
    function jobFault() { if (mine) { queue = []; if (next.running || runEnds.running) { next.stop(); runEnds.stop(); between = false; mine = false }; if (!jobState.waiting_heating) qmlWebSocketClient.stopFilamentChangeProcess() } }
    function jobGone() { if (mine) { queue = []; next.stop(); runEnds.stop(); between = false; mine = false; qmlWebSocketClient.urgencyStopFilamentChangeProcess() } }
    onBusyChanged: {
        if (busy) { lateEnd.stop(); jobSure = false; jobBegan = Date.now() / 1000; plan = null; trialOver = null; ticksOff.stop(); jobEnded = []; jobBad = []; if (jobHead >= 0) headStarts(jobHead); Qt.callLater(followPlan) }
        newJob()
        if (busy) return
        if (endedWell(jobLast)) headEnds(); else lateEnd.restart()       // the word of the printer can come a moment later
        ticksOff.restart()
        if (stopping && unguarded.length) guardOff(unguarded, "0.0")
        unguarded = []
        stopping = false
        lastProblem = ""         // JobAll.qml shows it with the result
    }
    Timer { id: next; interval: 1000; onTriggered: ui.nextRun() }
    // A run of the batch is over: the others follow at once, whatever a person still has to do
    property var runsDone: []           // the toolheads of the runs that ended well
    function goOn() { runEnds.stop(); between = true; headEnds(); next.restart() }
    Timer {                             // a Stop came first: the success, or the word of the add-on, follows in a moment
        id: runEnds
        property int tries: 0
        interval: 400; repeat: true
        onTriggered: {
            if (!ui.between || next.running) { stop(); return }
            var n = ui.jobRun[ui.jobRun.length - 1]
            if (ui.stopping) { stop(); ui.queue = []; ui.between = false; ui.mine = false }
            else if (ui.jobBad.indexOf(n) < 0 && ui.endedWell(n)) { ui.runsDone = ui.runsDone.concat(ui.jobRun); ui.goOn() }
            else if (++tries >= 8) { stop(); ui.queue = []; ui.between = false; ui.mine = false }
        }
    }

    // The print
    readonly property string fileName: shortName(stats.filename)
    // The head of a flow or K factor test that prints now, "Toolhead 0". The file keeps its own name
    readonly property string testHead: { var n = (s.flow_test || {}).now || {}; return printing && n.head != null && testKind(stats.filename) !== "" && testKind(stats.filename) === n.kind ? "Toolhead " + n.head : "" }
    readonly property string picture: {
        var p = (qmlWebSocketParseProfiles.parseJobGcodeData() || {}).png_path || ""
        return p === "" || !qmlWebSocketClient.isFile(p) ? "" : p.charAt(0) === "/" ? "file://" + p : p
    }
    // Until the slicer's first M73, Klipper gives the place in the file here. The start of a file holds much text, so
    // that is no progress. Files without M73 count from their first command, once they surely print
    readonly property var sdShare: (s.virtual_sdcard || {}).progress
    // What the slicer says now, 0 to 1, or -1 while Klipper gives the place in the file. That also occurs again after
    // the M73 P0 of the start, and after a pause. Until the next M73, the last value of the slicer counts
    readonly property real says: { var d = s.display_status, v = s.virtual_sdcard || {}, p = d === undefined ? 0 : Number(d.progress) || 0; return printing && d !== undefined && (v.progress === undefined || Math.abs(p - v.progress) > 0.0005) ? p : -1 }      // both of one answer
    property real given: -1
    onSaysChanged: if (says >= 0 && !starting) given = says
    readonly property real fileShare: { var all = info.size || 0, a = info.gcode_start_byte || 0, b = info.gcode_end_byte || all; return !(all > 0) || b <= a ? sdShare || 0 : Math.max(0, Math.min(1, ((sdShare || 0) * all - a) / (b - a))) }
    readonly property bool surelyPrints: testHead !== "" || (aheadReady && ahead.layer > 1) || layerNow > 1 || (stats.print_duration || 0) > 600
    readonly property int percent: starting || pausedInStart || firstHeat !== "" ? 0 : Math.min(100, Math.floor(100 * (says >= 0 ? says : given > 0 ? given : surelyPrints ? fileShare : 0) + 1e-6))
    readonly property string now: waiting === "Starting" ? "Starting the print"
        : !paused && (s.print_start || {}).stage ? s.print_start.stage
        : phase === "printing" && s.nozzle_changer != null && activeHead < 0 && /^Printing with/.test(message) ? "Fetching the toolhead"        // the printer's message comes a second later
        : message !== "" ? message : paused ? "Paused" : "Printing"
    readonly property real elapsed: stats.total_duration || 0
    readonly property bool finishing: phase === "printing" && message === "Finishing the print"       // all layers are done, the heads park
    // The print start lasts until the add-on says that it has ended. The start uses some filament itself, so
    // filament alone proves nothing. It only counts without the add-on, or until the first step
    readonly property string startStage: String((s.print_start || {}).stage || "")
    readonly property int startOpen: startSteps.filter(function(x) { return x.seconds == null }).length
    property bool startSeen: false          // the add-on's steps are the ones of this print
    onStartStageChanged: if (startStage !== "" && printing) startSeen = true
    onPrintingChanged: { chamberTook = -1; skipsHeat = false; if (!printing) speedGoal = 0; if (printing) { onceUsed(); reportPage = ""; firstPage = "" } checkFlowOld(); startSeen = printing && startStage !== ""; given = says; if (printing) { steps = []; heatedFirst = ""; stepsDone = false; heights = []; layerNow = 0 } }      // also for the same file again
    readonly property bool starting: phase === "printing" && (startStage !== "" || (startSeen && startSteps.length ? startOpen > 0 : !(stats.filament_used > 0)))
    onStartingChanged: given = starting ? -1 : says      // what the start says about the progress is not the print
    property var info: ({})
    readonly property real secondsLeft: {
        if (testRun.left != null && !((starting || firstHeat !== "") && leftWithStart)) return testRun.left
        if (aheadReady && ahead.time_left != null) return ahead.time_left
        if (testHead !== "" && s.flow_test.now.seconds > 0) return s.flow_test.now.seconds * (1 - ((s.virtual_sdcard || {}).progress || 0))      // our own files hold no times
        var est = info.estimated_time || 0, dur = stats.print_duration || 0, p = (s.virtual_sdcard || {}).progress || 0
        var bySlicer = est > 0 ? Math.max(0, est - dur) : -1, byFile = p > 0.02 ? dur / p - dur : -1
        return bySlicer < 0 ? byFile : byFile < 0 ? bySlicer : bySlicer * (1 - p) + byFile * p
    }
    readonly property bool leftWithStart: aheadReady && ahead.time_left != null      // it holds the start steps too
    readonly property string timeLeft: secondsLeft < 0 || finishing || (starting && !leftWithStart && (testHead !== "" || ahead.state === "reading")) ? "" : about(Math.max(1, secondsLeft))
    readonly property string finishText: secondsLeft < 60 || paused || finishing || (starting && !leftWithStart) ? "" : endText(Date.now() / 1000 + secondsLeft)
    readonly property string finishDay: (starting && !leftWithStart) || finishing || secondsLeft < 0 ? "" : T.dayAhead(new Date(Date.now() + secondsLeft * 1000))
    readonly property string finish: paused ? "Paused" : starting && !leftWithStart ? "Not yet" : finishing ? "Now" : secondsLeft < 0 ? "Not known" : T.clock(new Date(Date.now() + secondsLeft * 1000))

    // The layer comes from the height. Heads lift between moves, so the lowest of the last few readings counts.
    property var heights: []
    property int layerNow: 0
    // The alignment print has no layers: one toolhead after the other prints its part
    readonly property var alignRun: printing && testKind(stats.filename) === "alignment" ? (s.align_print || {}).progress || null : null
    readonly property string layerWord: alignRun ? "Step" : "Layer"
    readonly property var testRun: alignRun ? { layer: alignRun.part, layers: alignRun.parts, left: alignRun.left } : testHead !== "" ? (s.flow_test || {}).progress || ({}) : ({})        // { layer, layers, left }
    readonly property int layers: testRun.layers || (aheadReady ? ahead.layers : 0) || info.layer_count || (stats.info || {}).total_layer || 0
    readonly property string layerShort: testRun.layer > 0 && testRun.layers > 0 ? testRun.layer + " of " + testRun.layers : aheadReady && ahead.layer > 0 && ahead.layers > 0 ? ahead.layer + " of " + ahead.layers : layerNow > 0 && layers > 0 ? layerNow + " of " + layers : ""
    readonly property string layerText: starting || layerShort === "" ? "" : layerWord + " " + layerShort
    function updateLayer() {
        var i = stats.info || {}
        if (!printing) { heights = []; layerNow = 0; return }
        if (i.current_layer) { layerNow = i.current_layer; return }
        // The printer counts the layers itself. Before the first one the nozzle waits high above the bed, so its height says nothing
        if (i.current_layer === 0 || (aheadReady && ahead.layers > 0)) { heights = []; layerNow = 0; return }
        if (phase !== "printing" || starting || !info.layer_height) return
        heights = heights.concat([((s.gcode_move || {}).gcode_position || [0, 0, 0])[2]]).slice(-6)
        if (heights.length < 3) return
        var z = Math.min.apply(null, heights), first = info.first_layer_height || info.layer_height
        layerNow = Math.max(1, Math.min(layers || 99999, Math.round((z - first) / info.layer_height) + 1))
    }
    readonly property string file: stats.filename || ""
    onFileChanged: {
        checkFlowOld()
        info = {}; given = says; steps = []; heatedFirst = ""; stepsDone = false; heights = []; layerNow = 0
        if (file !== "") get("/server/files/metadata?filename=" + encodeURIComponent(file), function(r) { info = r || {} })
    }

    // Stages of the print start, read from the lines the printer writes in its console
    property var steps: []
    property bool stepsDone: false
    readonly property var expected: ["Homing", "Cleaning T0", "Levelling the gantry", "Measuring T0's height", "Scanning the bed"]
    function readSteps() {
        if (!printing || stepsDone) return
        get("/server/gcode_store?count=1000", function(r) {
            if (!r || !r.gcode_store || !printing) return
            var from = Date.now() / 1000 - elapsed - 3, list = [], done = false
            for (var i = 0; i < r.gcode_store.length && !done; i++) {
                var l = r.gcode_store[i], name = T.stage(l.message)
                if (l.time < from) continue
                done = name === "Print start finished"
                if (!done && !T.isStage(name)) continue
                if (list.length) list[list.length - 1].end = l.time
                if (!done && !(list.length && list[list.length - 1].name === name)) list.push({ name: name, start: l.time, end: 0 })
            }
            // Temperature lines push old ones out of the printer's list, so keep what was seen before
            var kept = list.length ? steps.filter(function(x) { return x.start < list[0].start - 0.5 && x.name !== list[0].name }) : steps
            if (kept.length && list.length && !kept[kept.length - 1].end) kept[kept.length - 1].end = list[0].start
            steps = kept.concat(list)
            stepsDone = done || !starting
        })
    }
    Timer { interval: 3000; repeat: true; running: ui.visible && ui.printing && !ui.stepsDone; triggeredOnStart: true; onTriggered: ui.readSteps() }
    readonly property var startSteps: (s.print_start || {}).steps || []
    // From version 5 the add-on's list ends with the heating of the first head, so the step below is not needed
    readonly property bool listHeats: startSteps.some(function(x) { return x.id === "heat" })
    readonly property bool pausedInStart: paused && listHeats && startOpen > 0
    // The wait for a warm chamber comes before all steps of the print start
    readonly property var stages: chamberTook < 0 ? stagesOwn : chamberWaits ? [{ name: "Heating the chamber", state: "now", side: "" }, { name: "Starting the print", state: "", side: "" }, { name: "Printing", state: "", side: "" }, { name: "Parking and cooling", state: "", side: "" }]
        : [{ name: "Heating the chamber", state: "done", side: chamberTook >= 60 ? Math.round(chamberTook / 60) + " min" : chamberTook > 0 ? chamberTook + " s" : "" }].concat(stagesOwn)
    readonly property var stagesOwn: {
        var out = [], seen = {}, t = Date.now() / 1000, tick = s
        // The print start add-on lists its own steps with their times. It is a fresh list
        // only once this print has begun its start, so until then the lines above count.
        var own = startSteps
        if (own.length && (startSeen || (!starting && startOpen === 0))) {
            for (var k = 0, met = false; k < own.length; k++) {
                var isNow = own[k].seconds == null && !met
                met = met || isNow
                out.push({ name: T.action(isNow && starting && startStage !== "" ? startStage.replace(/^\d+ of \d+: /, "") : own[k].title || ""), state: own[k].seconds != null ? "done" : isNow ? "now" : "", side: own[k].seconds == null ? (isNow && paused ? "Paused" : "") : own[k].seconds > 0 ? T.shortTime(own[k].seconds) : "Skipped" })
            }
            return out.concat(lastStages)
        }
        // The add-on makes its list just before homing. Until then there is no list to show. Without a list from it, the
        // steps that the printer names after homing prove that none comes
        var i, plans = !!s.print_start && s.print_start.on !== false && s.print_start.steps !== undefined      // on: from version 4
        if (starting && plans && (s.print_start.on === true || !steps.some(function(x) { return !/^(Homing|Starting|Heating|Cooling|Cleaning)/.test(x.name) })))
            return [{ name: "Starting the print", state: "now", side: "" }].concat(lastStages)
        for (i = 0; i < steps.length; i++) {
            var last = i === steps.length - 1 && starting
            if (!starting && !steps[i].end) steps[i].end = steps[i].start
            seen[steps[i].name] = true
            var took = Math.round((last ? t : steps[i].end) - steps[i].start)
            out.push({ name: steps[i].name, state: last ? "now" : "done", side: took > 0 ? T.shortTime(took) : "" })
        }
        if (starting) {
            if (!out.length) out.push({ name: "Starting", state: "now", side: "" })
            for (i = 0; i < expected.length && !plans; i++) if (!seen[expected[i]]) out.push({ name: expected[i], state: "", side: "" })
        } else if (!out.length) out.push({ name: "Print start", state: "done", side: "" })
        return out.concat(lastStages)
    }
    // Seconds of the start steps together, or 0 when they are not known
    readonly property int startTook: {
        if (startSteps.length && (startSeen || (!starting && startOpen === 0))) return startSteps.reduce(function(a, x) { return a + Math.max(0, x.seconds || 0) }, 0)
        return Math.round(steps.reduce(function(a, x) { return a + (x.end ? Math.max(0, x.end - x.start) : 0) }, 0))
    }
    // After the start the first head still heats: that is no printing yet
    readonly property string firstHeat: {
        if (!printing || starting || paused || finishing || !aheadReady || listHeats || ahead.layer > 0) return ""
        var m = /^Heating (T\d)/.exec(message)
        if (m) return "Heating " + m[1]
        // The cleaning before and after it belongs to the same step
        return ahead.layers > 0 && message !== "" && !/[Ll]ayer/.test(message) && activeHead >= 0 ? "Heating T" + activeHead : ""
    }
    property string heatedFirst: ""          // that step, for the rest of this print
    property real heatFrom: 0
    property real heatTook: 0
    onFirstHeatChanged: { var t = Date.now() / 1000; if (firstHeat !== "") { if (heatedFirst === "") heatFrom = t; heatedFirst = firstHeat } else if (heatedFirst !== "") heatTook = t - heatFrom }
    readonly property var lastStages: (firstHeat !== "" ? [{ name: firstHeat, state: "now", side: "" }] : heatedFirst !== "" && !starting ? [{ name: heatedFirst, state: "done", side: heatTook >= 1 ? T.shortTime(Math.round(heatTook)) : "" }] : []).concat([{ name: paused && !pausedInStart ? "Paused" : "Printing", state: starting || pausedInStart || firstHeat !== "" ? "" : finishing ? "done" : "now", side: starting || pausedInStart || finishing || firstHeat !== "" ? "" : percent + "%" },
                                       { name: "Parking and cooling", state: finishing ? "now" : "", side: "" }])
    // The list of a print that has ended: all is done, or it stops where the print stopped
    function endStages(list, how) {
        var met = false
        return list.map(function(x) {
            if (how === "complete") return { name: x.name === "Paused" ? "Printing" : x.name, state: "done", side: x.state === "now" ? "" : x.side }
            var here = x.state === "now"
            met = met || here
            return here ? { name: x.name === "Paused" ? "Printing" : x.name, state: "ended", side: how === "error" ? "Error" : "Cancelled" } : x
        })
    }
    readonly property int stageNow: { for (var i = 0; i < stages.length; i++) if (stages[i].state === "now") return i; return 0 }

    // Sovol's "Printing completed" pop-up gives way to Home, which says so. If it can't be found, it just shows.
    property var donePopup: null
    Connections {
        target: ui.donePopup
        ignoreUnknownSignals: true
        onOpened: {
            if (!ui.visible) return
            if (ui.page === 16 && ["", "detail", "adjust", "skip", "layer", "left"].indexOf(ui.sub) >= 0) ui.go(1, 1)
            ui.donePopup.close()
        }
    }

    // How the print goes, in one line
    function stepNamed(text) {
        var t = T.action(String(text || "").replace(/^\d+ of \d+: /, ""))
        return T.noHeat(t)      // the temperature has a place of its own on each page
    }
    // A head that reached its temperature cleans itself, although the step is still the heating one
    readonly property string afterHeat: { var m = /^Heating T(\d)$/.exec(String(startStage || firstHeat).replace(/^\d+ of \d+: /, "")), h = m ? heads[m[1]] : null; return h && h.target > 0 && h.temperature >= h.target - 1 && message !== "" && !/^(Heating|Printing)/.test(message) ? message : "" }
    readonly property string printStatus: waiting === "Stopping" && starting && !chamberWaits ? "Stopping after the start steps" : waiting !== "" ? waiting
        : trouble !== "" ? "Error: " + troubleShort : solving !== "" ? solving : paused ? "Paused" : finishing ? "Finishing the print"
        : chamberWaits ? "Heating the chamber" : afterHeat !== "" ? afterHeat : !starting ? (firstHeat || "Printing") : stepNamed((s.print_start || {}).stage || message || (stages[stageNow] || {}).name || "Starting")
    // A test that runs, for Home to show like a print: null, or { id, name, page, moves, percent (-1 when it
    // isn't known), left, line, head, next, figures [[value, name]], stop, stopping, ask }
    readonly property bool fastestOn: !!(s.head_limit_test || {}).running
    readonly property var shakeOrder: { var out = [], l = shakeHeads.length ? shakeHeads : [0, onCarriage > 0 ? onCarriage : 1]; l.forEach(function(n) { out.push("T" + n + " X", "T" + n + " Y") }); return out }
    readonly property var shakeSteps: (homingOn ? [{ name: "Homing", state: "now", side: "Now" }] : []).concat(shakeOrder.map(function(x, i) { var at = shakeOrder.indexOf(shake.measuring); return { name: shakeName(x), state: i < at ? "done" : i === at ? "now" : "", side: i === at ? "Now" : "" } }))
    readonly property real shakeTime: { var m = /^(\d+)-(\d+)-(\d+) (\d+):(\d+)/.exec(String(shake.when || "")); return m && (shake.results || []).length ? new Date(m[1], m[2] - 1, m[3], m[4], m[5]).getTime() / 1000 : 0 }
    function shakeName(x) { return String(x || "").replace(/ X$/, " left to right").replace(/ Y$/, " front to back") }
    property var shakeHeads: []     // the heads chosen on this screen
    // Grams in one mm of 1.75 mm filament, by its type. 0: the type is not known, or the types of the list are different
    readonly property var densities: ({ PLA: 1.24, "PLA-SILK": 1.27, "PLA-CF": 1.22, "PETG-CF": 1.25, "ABS-GF": 1.08, "ASA-CF": 1.02, "PA-CF": 1.09, "PA-GF": 1.14, "PET-CF": 1.29, BVOH: 1.13, PP: 0.93, PETG: 1.27, PCTG: 1.23, PET: 1.27, ABS: 1.04, ASA: 1.07, TPU: 1.21, PC: 1.2, PA: 1.14, NYLON: 1.14, PVA: 1.23, HIPS: 1.04 })
    function gramsPerMm(types) {
        var d = 0, l = String(types || "").replace(/[\[\]"]/g, "").split(/[;,]/)
        for (var i = 0; i < l.length; i++) {
            var t = l[i].trim().toUpperCase().replace(/(\+|[ -](PLUS|BASIC|MATTE|HS|HIGH SPEED|RAPID|[6-9]\dA))$/, "").replace("PLA SILK", "PLA-SILK"), v = densities[t] || 0
            if (t === "") continue
            if (!v || d && d !== v) return 0
            d = v
        }
        return d * 0.00240528
    }
    // The weight of a print of the printer's own list, for the part that was printed: from the slicer, or from the length and the type. -1: not known
    function jobGrams(j) {
        var m = j.metadata || {}, used = Number(j.filament_used) || 0, all = Number(m.filament_total) || 0, w = Number(m.filament_weight_total) || 0
        if (used <= 0) return 0
        if (all > 0 && w > 0) return used * w / all
        var g = gramsPerMm(m.filament_type)
        return g > 0 ? used * g : -1
    }
    function metres(mm) { var v = mm / 1000; return v >= 99.95 ? thousands(v) + " m" : v.toFixed(1) + " m" }
    function thousands(n) { return String(Math.round(n)).replace(/(\d)(?=(\d{3})+$)/g, "$1,") }
    function figure(v, unit) { return v ? v.toFixed(1) + unit : "-" }
    // Several tests in one run. While it goes on, Home shows the run, with the words of the test that runs now
    // The stop goes to /printer/test_run/stop, because a command would wait until the present test ends
    readonly property bool hasSuite: s.test_run != null
    readonly property var suite: s.test_run || ({})
    readonly property int suiteAt: { var l = suite.run || []; for (var i = 0; i < l.length; i++) if (l[i].state === "running") return i; return -1 }
    // Only the test with toolhead changes has the emergency stop
    readonly property bool suiteMoves: suiteAt >= 0 && suite.run[suiteAt].id === "heads"         // the few changes of the first test need no emergency stop
    readonly property var suiteNames: ({ fans: "Nozzle Fan Speed", noise: "Motor Noise Cancellation", heads: "Toolhead Change Test", shake: "Input Shaping", selector: "Filament Selector Test", object: "Object Detection Test", system: "System Test", spin: "Fan Test", travel: "Axis Movement Test", height: "Bed Sensor Test", heaters: "Heater Test", limits: "Heater limits", home: "Homing", each: "Each toolhead" })      // where our words differ from the add-on's
    // self_test: { active, line, part, steps, question, results }. Its tests run as a part of test_run
    readonly property var selfTest: s.self_test || ({})
    // The parts of the System Test, while it runs. Alone, it has them as its list. In a run of several tests the list stays as it is, and the picture shows them: { name, state: running, waiting or the result }
    readonly property var partNames: ["Boards", "Sensors", "Storage and Network", "Camera and Light"]
    // The printer sends no parts just before and just after the test. The list stays then, so that the page does not jump
    readonly property bool systemAlone: jobs.plan ? jobs.plan.ids.length === 1 && jobs.plan.ids[0] === "system" : suite.running === true && suite.run.length === 1 && suite.run[0].id === "system"
    property var lastParts: []
    onSystemAloneChanged: lastParts = []
    onSelfTestChanged: if (selfTest.active === "system" && selfTest.steps && selfTest.steps.length) lastParts = selfTest.steps
    readonly property var testParts: (selfTest.active && selfTest.steps && selfTest.steps.length ? selfTest.steps : !systemAlone ? [] : lastParts.length ? lastParts : partNames.map(function(n) { return { name: n, state: "waiting" } })).map(function(x) { return partLine(x) })
    function partLine(x) { return { name: x.name, state: x.state === "running" ? "now" : x.state === "passed" ? "done" : "", side: { check: "Look", failed: "Failed" }[x.state] || "", tint: x.state === "failed" ? T.bad : x.state === "check" ? T.hot : "" } }
    function suiteTest(id) { var o = (suite.tests || []).filter(function(x) { return x.id === id })[0]; return o ? Object.assign({}, o, { title: suiteNames[id] || o.title }) : { title: "", seconds: 0, moves: true } }
    readonly property real suiteShare: {
        var l = suite.run || [], all = 0, done = 0
        for (var i = 0; i < l.length; i++) { var n = suiteTest(l[i].id).seconds; all += n; if (l[i].state === "running") done += selfTest.active ? n * (selfTest.part || 0) : trialOne && trialOne.percent > 0 ? n * trialOne.percent / 100 : 0; else if (l[i].state !== "waiting") done += n }
        return all ? Math.min(1, done / all) : 0
    }
    readonly property var trial: {
        if (!suite.running || !online || !ready) return trialOne
        var o = trialOne, now = suiteAt < 0 ? null : suite.run[suiteAt], d = now ? suiteTest(now.id) : { title: "Getting ready", moves: true }
        return { id: "suite", name: d.title, page: "check", moves: d.moves, percent: 100 * suiteShare, left: suite.seconds_left || 0, line: selfTest.active && selfTest.line ? selfTest.line : o ? o.line : job ? job.part || job.line : now && now.text ? now.text : "Getting ready", next: o ? o.next : -1,
                 count: now ? "Test " + (suiteAt + 1) + " of " + suite.run.length : "", figures: o ? o.figures : [], stop: "TEST_RUN_STOP", stopping: !!suite.stopping, after: "Stopping", ask: "The present test ends as soon as it can. The tests after it do not start." }
    }
    // What the last run found
    readonly property var suiteEnd: suiteEnds(suite.run)
    function suiteEnds(run) {
        var l = run || [], of = function(k) { return l.filter(function(x) { return x.state === k }) }, bad = of("failed"), look = of("check"), names = function(x) { return x.map(function(y) { return suiteTest(y.id).title }).join(", ") }
        return { state: bad.length ? "failed" : look.length ? "check" : of("passed").length === l.length ? "passed" : "stopped", problem: bad.length ? names(bad) + " failed" : look.length ? "Look at " + names(look) : of("stopped").length ? String(of("stopped")[0].text || "") : "", count: of("passed").length + " of " + l.length + " tests passed" }
    }

    // Guided cold pull (cold_pull): its page is ColdPull.qml, its run covers the screen like the calibrations
    readonly property var cold: s.cold_pull || ({})
    readonly property bool hasCold: s.cold_pull != null
    readonly property bool coldOn: online && ready && cold.active === true
    property bool coldAsked: false
    property real coldEnd: 0            // when it ends. The printer gives no time while it fetches the toolhead and winds the filament back
    onColdChanged: if (coldOn && cold.total_left != null) coldEnd = Date.now() / 1000 + cold.total_left
    onColdOnChanged: {
        coldAsked = false
        if (coldOn) { coldEnd = 0; if (sub === "coldpull") sub = ""; return }
        var l = cold.last
        if (!online || !ready || !l || cancelled || l.result === "stopped") return
        var good = l.result === "out", bad = l.result === "stuck" || l.result === "failed"
        fullEnd = { title: "Cold Pull", line: good ? "Finished" : l.result === "hot" ? "The nozzle is not clean" : l.result === "not_taken" ? "Not complete" : "Failed", how: good ? "good" : bad ? "bad" : "hot", list: [], figures: [], page: "",
            why: good ? (l.head > 0 ? "Pull the filament out of the AFS and cut its end off. " : "Cut the end of the filament off. ") + "If the end is dirty, load again and do one more cold pull."
                : l.result === "hot" ? "The filament came out hot, so the dirt stayed in the nozzle. Load again and try one more time."
                : l.result === "not_taken" ? "The filament is still in the toolhead. Toolhead 0 is cold now. Unload it."
                : T.wide(l.problem || "The cold pull did not work") }
    }
    function startCold(n, type) {
        coldAsked = true; coldLimit.restart()
        command("COLD_PULL HEAD=" + n + " TYPE=" + type, function(ok, why) { ui.poll(); if (ok || !ui.coldAsked) return; ui.coldAsked = false; ask.show("The cold pull did not start", why || "Try again.", "OK") })
    }
    Timer { id: coldLimit; interval: 20000; onTriggered: ui.coldAsked = false }
    function askStopCold() {
        var out = ["pull", "back", "take_out"].indexOf(cold.stage) >= 0
        ask.sure("Cancel the cold pull?", out ? "The filament still comes all the way out." : "The nozzle stays as it is. The filament stays in the toolhead.", "Cancel it", "Continue", function() { if (!ui.coldOn) return; ui.cancelled = true; ui.post("/printer/filament_steps/stop", {}, function() { ui.poll() }) }, function() { return ui.coldOn && ui.cold.stopping !== true })
    }
    readonly property var coldWords: ({ fetch: "Fetching toolhead", heat: "Heating", cool: "Cooling", warm: "Warming", pull: cold.head === 0 ? "Pulling the filament up" : "Pulling the filament out", back: "Winding back", take_out: "Pull the filament out" })
    function coldName(o) {
        var d = /(\d+)\s*\u00b0/.exec(o.title || "")
        return d && ["heat", "cool", "warm"].indexOf(o.id) >= 0 ? { heat: "Heat to ", cool: "Cool to ", warm: "Warm to " }[o.id] + d[1] + "\u00b0" : { fetch: "Fetching toolhead", pull: cold.head === 0 ? "Pulling up" : "Pulling out", back: "Winding back", take_out: "Pull out" }[o.id] || o.title
    }
    readonly property var coldJob: {
        var c = cold, you = c.needs === "take_out", gone = Math.max(0, clockNow - fullBegan), left = you || coldEnd === 0 ? 0 : Math.max(1, coldEnd - clockNow)
        return { id: "cold", title: "Cold pull, toolhead " + c.head, line: you ? "Pull the filament out at the top" : coldWords[c.stage] || c.text, you: you, step: c.try > 1 && !you ? "Try " + c.try + " of 3" : you ? "It stays warm for 10 minutes" : "",
            percent: left > 0 && fullBegan > 0 ? Math.min(99, 100 * gone / (gone + left)) : -1, left: left, art: "cold", nth: c.head == null ? -1 : c.head, still: false,
            list: (c.steps || []).map(function(o) { return { name: ui.coldName(o), state: o.state === "now" ? (you ? "you" : "now") : o.state === "done" ? "done" : "", side: "" } }),
            figures: [], risky: false, stopping: c.stopping === true, after: "Stopping", cancel: askStopCold }
    }
    // Calibrations and tests cover the whole screen, whoever started them (Overlay.qml). One shape for all:
    // { title, line, step, percent (-1 if not known), left (seconds), art, still, list, figures, risky, cancel (a function), stopping, after }
    property var calNow: null           // Sovol's calibration, from Calibrate.qml
    readonly property var full: {
        if (ownGuide) return ownGuide
        if (jobs.full) return jobs.full
        if (jobs.plan && jobs.plan.stage !== "sovol") return null
        if (calNow && ["shutdown", "error"].indexOf((s.webhooks || {}).state) < 0) return calNow
        if (!online || !ready) return null
        if (coldOn) return coldJob
        if (backs) return { id: "back", title: "Unloading " + (backs.heads.length + backs.rest.length > 1 ? backs.heads.length + backs.rest.length + " toolheads" : "toolhead " + backHead), line: (backs.heads.length > 1 ? "T" + backHead + ": winding" : "Winding") + " the filament back", step: "", percent: 100 * backShare * backTime / (backTime + backMore), left: Math.max(1, (1 - backShare) * backTime + backMore), art: "pull", still: false,
            list: backs.heads.length + backs.rest.length > 1 ? backs.heads.concat(backs.rest).map(function(n, i) { return { name: "T" + n, state: backs.bad[n] ? "" : i < backs.at ? "done" : i === backs.at ? "now" : "", side: backs.bad[n] ? "Problem" : i === backs.at ? "Now" : "" } }) : [],
            figures: [[Math.round(backNow.distance) + " mm", "In the tube"]], risky: false, stopping: backs.stopping, after: "Stopping", cancel: askStopBack }
        if (guide) { var g = guide; return { id: "guide", guide: true, title: g.title, line: g.steps[g.step - 1] || "", step: "Step " + g.step + " of " + g.steps.length, percent: -1, left: g.seconds_left || 0, art: g.picture, still: false, text: g.text, heats: g.picture === "heat",
            list: g.steps.map(function(n, i) { return { name: n, state: i + 1 < g.step ? "done" : i + 1 === g.step ? "now" : "", side: "" } }), figures: [], risky: false, stopping: cancelled, after: "It stops after this step", buttons: cancelled ? [] : g.buttons || [], press: guideAnswer, cancel: askGuide } }
        if (printing) return null
        if (trial) { var t = trial, suited = t.id === "suite"; return { id: t.id, title: suited ? "Self-Test" : t.name, line: (suited && suiteAt >= 0 && t.name !== t.line ? t.name + ": " + t.line.charAt(0).toLowerCase() + t.line.slice(1) : t.line).replace(/: t(\d)/, ": T$1"), boxes: t.boxes || [], step: t.id === "fastest" ? "" : t.count, percent: t.percent, left: t.left > 0 ? t.left : leftOf(t.percent / 100), art: homingOn ? "home" : trialArt, still: false,
            list: suited ? (suite.run.length > 1 ? suiteList : trialOne && trialOne.id === "selector" ? trialOne.list : testParts) : t.id === "shake" ? shakeSteps : t.list || [], about: t.about || "",
            waits: t.waits === true, figures: suited ? [] : t.figures, risky: (["torture", "fastest", "limit"].indexOf(t.id) >= 0 && !(suiteAt >= 0 && suite.run[suiteAt].id === "each")) || (suited && suiteMoves), stopping: t.stopping, after: t.after,
            cancel: t.stop || suite.stops_any ? askStopTrial : askHalt } }
        if (job) return { id: "job", title: noiseName(job.line === "Saving" && longSeen ? longSeen : job), line: homingOn ? homingSays : job.part ? (/^Check/.test(job.line) ? "Checking: " : "") + job.part : job.line, step: job.steps > 1 ? "Step " + job.step + " of " + job.steps : "", percent: job.share == null ? -1 : 100 * job.share, left: job.seconds_left || 0,
            art: job.picture || (homingOn || homingNow ? "home" : "x1"), still: !job.picture && !homingOn && !homingNow, list: jobList(job), figures: [], risky: false, stopping: !!job.stopping, after: "Stopping", cancel: job.stop ? askStopJobOf : askHalt }
        return null
    }
    readonly property var suiteList: suiteRows(suite.run)
    function suiteRows(run) { return (run || []).map(function(r) {
        var now = r.state === "running", wait = r.state === "waiting"
        return { name: suiteTest(r.id).title, state: now ? "now" : r.state === "passed" ? "done" : "", side: now ? "Now" : wait ? (suite.stopping ? "Left out" : T.time(suiteTest(r.id).seconds)) : { passed: "Passed", check: "Look", failed: "Failed", stopped: "Stopped", left: "Not done" }[r.state] || "",
                 tint: r.state === "failed" ? T.bad : r.state === "check" ? T.hot : "" }
    }) }
    // Steps for a person, with a picture for each: from the T0 height check, or our own before Sovol's calibration
    readonly property var guide: (s.steady_zero || {}).guide || null
    property var ownGuide: null
    property var guideSeen: null
    onGuideChanged: {
        if (guide) { guideSeen = guide; return }
        var g = guideSeen, l = (s.steady_zero || {}).last_guide || {}
        guideSeen = null
        if (g && !g.in_print && !cancelled && online && ready && l.text) fullEnd = { title: g.title, line: l.ok ? "Finished" : "Failed", how: l.ok ? "good" : "bad", why: l.text, list: [], figures: [], page: "" }
    }
    function guideAnswer(id) { ui.post("/printer/steady_zero/answer", guide && guide.question != null ? { answer: id, question: guide.question } : { answer: id }, function(r) { ui.poll(); if (!r && id === "cancel") ui.cancelled = false; if (!r) ask.show("It did not work", "The printer did not accept the answer. Try again.", "OK") }) }
    function askGuide() {
        var p = !!guide && guide.in_print
        ask.sure("Cancel?", p ? "This cancels the print too, because the height of T0 is not known." : "The height of T0 stays unknown. The next print start measures it again.", p ? "Cancel the print" : "Cancel it", "Continue", function() { ui.cancelled = true; ui.guideAnswer("cancel") }, function() { return !!ui.guide })
    }
    // The result stays until OK: { title, line, how: "good", "bad" or "hot", why, list, figures, page }
    property var fullEnd: null
    onFullEndChanged: if (fullEnd && fullEnd.how === "good" && fullName !== "" && fullFrom > 0) keepTime(fullName, Date.now() / 1000 - fullFrom)
    property string fullName: ""        // for the time of this job
    property real fullFrom: 0
    property bool cancelled: false      // by Cancel: then no result shows, because the person knows it
    property real fullBegan: 0
    onFullChanged: Qt.callLater(turnFull)       // later, because full itself uses fullBegan
    function turnFull() {
        if (!full) { fullBegan = 0; Qt.callLater(function() { if (!ui.full) nameOff.restart() }); return }
        if (fullEnd) fullEnd = null
        nameOff.stop()
        if (timeName !== "") fullName = timeName
        if (fullBegan === 0) fullFrom = Date.now() / 1000
        if (fullBegan === 0) { fullBegan = Date.now() / 1000; cancelled = false; wake() }
    }
    Timer { id: nameOff; interval: 4000; onTriggered: { ui.fullName = ""; ui.fullFrom = 0 } }
    function leftOf(share) { var gone = clockNow - fullBegan; return share > 0.08 && fullBegan > 0 && gone > 8 ? gone * (1 - share) / share : 0 }
    function askHalt() {
        ask.sure("Cancel with an emergency stop?", "This job has no other stop. All motors and heaters stop immediately, and the printer loses its position. Then it must restart and home again.", "Emergency stop", "Continue", function() { ui.cancelled = true; ui.halt() }, function() { return !!ui.full || !!ui.work })
    }
    function askStopJobOf() {
        var j = job
        if (j) ask.sure("Cancel?", "What was measured until now is not used.", "Cancel it", "Continue", function() { ui.cancelled = true; if (j.stop.indexOf("/") >= 0) ui.post(j.stop.indexOf("/printer/") === 0 ? j.stop : "/printer/" + j.stop, {}); else qmlWebSocketClient.sendGcode(j.stop) }, function() { return !!ui.job })
    }
    // A calibration, the check after it and the driver test: the printer gives all three one title, so its line tells them apart
    function noiseName(j) { var t = String(j.title); return !/^Motor noise cancelling$/i.test(t) ? t : /^Checking the result/.test(j.line) ? "Noise Cancellation Check" : /motor drivers/.test(j.line) ? "Motor Driver Test" : "Motor Noise Cancellation" }
    property var longSeen: null
    onJobChanged: {
        if (job) { longSeen = longSeen && job.line === "Saving" ? Object.assign({}, job, { line: longSeen.line }) : job; return }
        var j = longSeen, l = (s.phase_correction || {}).last_job || {}
        longSeen = null
        if (jobs.plan || suite.running || !j || !online || !ready || l.stopped || cancelled) return
        var check = noiseName(j) === "Noise Cancellation Check", saved = noiseName(j) === "Motor Noise Cancellation" && !/old values stay/.test(l.text || "")
        fullEnd = { title: noiseName(j), check: check, line: l.ok === false ? "Failed" : check ? "Finished. Values not changed" : saved ? "Finished. New values saved" : "Finished", how: l.ok === false ? "bad" : "good", why: String((l.ok === false ? l.reason : "") || l.text || ""), list: (j.parts || []).map(function(n) { return { name: shortPart(n), state: l.ok === false ? "" : "done", side: "" } }), figures: [], page: "",
                    parts: l.ok === false ? [] : (l.parts || []).map(function(x) { return { name: shortPart(x.part), less: x.less } }), took: l.seconds || 0 }
    }
    // The time that is left, worked out from how far a job is
    function workLeftOf(share) { var gone = clockNow - workBegan; return share > 0.08 && workBegan > 0 && gone > 10 ? gone * (1 - share) / share : 0 }
    // The time that is left, in the same words on every page, also in a print
    function about(n) { return !(n > 0) ? "" : n < 60 ? "Under 1 min left" : T.time(n) + " left" }
    // The filament selector: the speed that toolhead changes use, and a faster one that its test found
    readonly property real selectorUses: (s.quick_change || {}).selector_speed || 0
    readonly property real selectorFound: (s.quick_change || {}).selector_found || 0
    readonly property bool selectorBetter: selectorFound > selectorUses + 0.1 && selectorUses > 0
    function selectorWords(r) { return r.state === "failed" ? ((r.rows || []).some(function(x) { return x.state === "limit" }) ? "The selector lost its position at 30 mm/s. Check that it moves freely." : T.wide(r.text || "")) : selectorBetter ? "Your selector is good up to " + Math.round(selectorFound) + " mm/s. It uses " + Math.round(selectorUses) + " mm/s now." : "The selector uses " + Math.round(selectorUses) + " mm/s in toolhead changes." }
    function useSelector() { command("SELECTOR_SPEED USE=1", function(ok, why) { ui.poll(); if (!ok) ask.show("It did not work", why || "Try again.", "OK") }) }
    // The moving picture for a test that has no figures to show
    readonly property string trialArt: { if (!trial) return ""; var id = trial.id === "suite" ? (suiteAt < 0 ? "" : suite.run[suiteAt].id) : trial.id; return { torture: "heads", heads: "heads", fastest: "heads", shake: "shake", fans: "fan", camera: "camera", selector: "selector", noise: "x1", object: "camera", system: "system", spin: "fan", travel: "home", height: "sensor", heaters: "warm", limits: "warm", home: "home", each: "heads" }[id] || "any" }
    // What a test still finishes after Stop
    function stopSays(t, part) { return "Stopping after " + (homingSays || t.state === "homing" ? "the homing" : t.state === "checking" ? "the check" : "this " + part) }
    readonly property var trialOne: {
        if (!online || !ready) return null
        var t, first = homingSays
        // The Filament Selector Test: one line for each speed
        if ((s.quick_change || {}).selector_test) { t = s.quick_change.selector_test; return { id: "selector", name: "Filament Selector Test", page: "check", moves: false, percent: 100 * (t.share || 0), left: 0,
            line: !(t.speed > 0) || t.phase === "homing" ? "Homing" : t.phase === "checking" ? "Checking the position" : (t.final ? "Final check at " : "Moves at ") + Math.round(t.speed) + " mm/s", next: -1, count: "",
            list: (t.steps || []).map(function(x) { var now = Math.round(x.speed) === Math.round(t.speed || 0) && x.state !== "limit"; return { name: Math.round(x.speed) + " mm/s", state: now ? "now" : x.state === "passed" ? "done" : "", side: now ? "" : x.state === "limit" ? "Too fast" : "", tint: x.state === "limit" ? T.hot : "" } }),
            figures: [], stop: suite.running ? "TEST_RUN_STOP" : "", stopping: false, after: "Stopping", ask: "It ends after this speed." } }
        if (test.running) { t = test; return { id: "torture", name: "Toolhead Change Test", page: "torture", moves: true, percent: t.count ? 100 * t.done / t.count : 0, left: t.seconds_left || 0,
            line: first || { homing: "Homing", checking: "Checking the position" }[t.state] || (t.from == null || t.to == null ? "Getting ready" : "Toolhead " + t.from + " to toolhead " + t.to), next: t.to == null ? -1 : t.to,
            count: t.done + " of " + t.count + " changes", figures: [[figure(t.average, " s"), "Average"], [figure(t.slowest, " s"), "Slowest"], [String(t.retries || 0), "Extra tries"]],
            stop: "HEAD_TORTURE_STOP", stopping: !!t.stopping, after: stopSays(t, "change"), ask: "It finishes the change it is on first." } }
        if (limitRunning) { t = limit; var n = (t.levels || []).length, d = (t.rounds || []).length; return { id: "limit", name: "Speed Limit Test", page: "limit", moves: true, percent: n ? 100 * d / n : 0, left: t.seconds_left || 0,
            line: first || { homing: "Homing", checking: "Checking the position" }[t.state] || (t.accel ? "Driving at " + thousands(t.accel) : "Getting ready"), next: -1,
            count: "Round " + Math.min(d + 1, n) + " of " + n, figures: [[t.best ? thousands(t.best) : "-", "Best so far"], [t.accel ? thousands(t.accel) : "-", "Now"]],
            stop: "SPEED_LIMIT_STOP", stopping: !!t.stopping, after: stopSays(t, "round"), ask: "It cannot continue from here later." } }
        if (fastestOn) { t = s.head_limit_test; var checks = t.state === "checking", part = fastestPart(t); return { id: "fastest", name: "Toolchange Swap Speed Test", page: "fastest", moves: true, percent: t.share != null ? 100 * t.share : -1, left: t.stopping ? 0 : t.seconds_left || 0,
            line: part >= 0 && checks ? (part === 3 ? "Final check: " + t.done + " of " + t.count + " changes done" : settingName(t.setting) + " " + settingValue(t.setting, t.value)) : checks ? "Homing to check the position" : first || (part === 3 ? (t.to == null || t.from == null ? "Final check" : "Random change " + Math.min(t.done + 1, t.count) + " of " + t.count + ": T" + t.from + " to T" + t.to) : part >= 0 && t.value != null ? settingName(t.setting) + " " + settingValue(t.setting, t.value) : "Getting ready"), next: t.to == null ? -1 : t.to,
            boxes: part >= 0 ? fastestBoxes(t, part) : [], count: "", list: fastestList(t, part),
            about: checks || t.stopping ? "Homing now, to see if a motor skipped steps." : part >= 0 ? (limitNow(t) ? "A motor skipped here, so this is the limit." : ["Hard starts and stops.", "Fast moves.", "Faster docking.", (t.count || "") + " toolhead changes in random order, at the speed that passed."][part] + (part === 3 ? "" : " A skip shows as 0.8 mm or more.")) : "The first step is at the Standard speed.",
            figures: t.average ? [[figure(t.average, " s"), "Average"], [String(t.retries || 0), "Extra tries"]] : [],
            stop: "HEAD_LIMIT_STOP", stopping: !!t.stopping, after: checks || part < 0 ? "Stopping after this homing" : "Stopping. It homes one last time", ask: "The printer homes one last time. Then the test stops." } }
        if (shaking) { var at = shakeOrder.indexOf(shake.measuring); return { id: "shake", name: "Input Shaping", page: "shake", moves: true, percent: at < 0 ? -1 : 100 * at / shakeOrder.length, left: at < 0 ? shakeOrder.length * 115 + 30 : (shakeOrder.length - at) * 115,
            line: first || (shake.measuring ? "Shaking " + shakeName(shake.measuring) : "Getting ready"), next: -1, count: at < 0 ? "" : (at + 1) + " of " + shakeOrder.length + " measurements", figures: [], stop: "", stopping: shake.stopping === true || cancelled, after: first || at < 0 ? "Stopping after the homing" : "Stopping after this measurement", ask: "It finishes the present measurement first." } }
        if (fanTest !== "") return { id: "fans", name: "Nozzle Fan Speed", page: "fantest", moves: false, waits: /^Waiting/.test(fanTest), percent: /^Waiting/.test(fanTest) ? -1 : s.nozzle_fans.test_part != null ? 100 * s.nozzle_fans.test_part : -1, left: 0, line: fanTest.replace(/(\d) C\b/g, "$1\u00b0"), next: -1, count: "", figures: [], stop: "", stopping: false, after: "", ask: "" }
        return null
    }
    // The parts of the speed test: what it does now, and how far each part is
    function fastestPart(t) { return t.phase === "confirm" ? 3 : t.phase ? ["swap_accel", "travel_speed", "dock_speed"].indexOf(t.setting) : -1 }
    function fastestList(t, part) {
        return ["swap_accel", "travel_speed", "dock_speed"].map(function(k, i) {
            var l = (t.ladder || {})[k] || [], at = l.indexOf(t.value) + 1, best = null, bad = false
            ;(t.steps || []).forEach(function(x) { if (x.setting === k) { if (x.passed) best = x.value; else bad = true } })
            return { name: settingName(k), state: part > i ? "done" : part === i ? "now" : "", side: part === i && at > 0 ? at + " of " + l.length : part > i && best !== null ? (bad ? "Limit " : "Up to ") + settingValue(k, best).split(" ")[0] : "", tint: part > i ? bad ? T.hot : T.ok : undefined }
        }).concat([{ name: "Final check", state: part === 3 ? "now" : "", side: part === 3 && t.count ? t.done + " of " + t.count : part < 3 ? "Random" : "" }])
    }
    // One box for each step of the part that runs, for StepBoxes.qml. A motor that skips is off by at least 0.8 mm
    function limitNow(t) { var l = t.steps || [], x = l[l.length - 1]; return !!x && !x.passed && x.setting === t.setting && x.value === t.value }
    function fastestBoxes(t, part) {
        var kind = ["swap_accel", "travel_speed", "dock_speed"][part]
        if (part === 3) return [14, 28, 42].map(function(n) { return Math.min(n, t.count || 42) }).filter(function(n, i, l) { return l.indexOf(n) === i }).map(function(n, i) { var at = t.done - (t.state === "checking" ? 1 : 0); return { name: n + " changes", state: at >= n ? "good" : at >= n - 14 || i === 0 ? "now" : "", off: null } })
        return ((t.ladder || {})[kind] || []).map(function(v) {
            var x = (t.steps || []).filter(function(y) { return y.setting === kind && y.value === v })[0]
            return { name: settingValue(kind, v).split(" ")[0], state: x ? (x.passed ? "good" : "limit") : v === t.value ? "now" : "", off: x ? x.error : null }
        })
    }
    // A flow or K test is a usual print. When it is done, its page asks for the best patch
    readonly property string flowTest: String(flowNow.state || "")
    property bool flowPrinted: false
    onFlowTestChanged: {
        if (flowTest === "printing") flowPrinted = true
        else if (flowTest !== "") { if (flowTest === "pick" && flowPrinted && sub === "") open("flow"); flowPrinted = false }
    }
    // The alignment test is a usual print too. When it is done, its page asks for the lines
    readonly property string alignTest: String(((s.align_print || {}).now || {}).state || "")
    property bool alignPrinted: false
    onAlignTestChanged: {
        if (alignTest === "printing") alignPrinted = true
        else if (alignTest !== "") { if (alignTest === "read" && alignPrinted && sub === "") open("align"); alignPrinted = false }
    }
    readonly property bool hasFastest: s.head_limit_test != null
    readonly property var fastest: s.head_limit_test || ({})
    function settingName(k) { return { swap_accel: "Acceleration", travel_speed: "Travel speed", dock_speed: "Docking speed", seat_speed: "Seating speed" }[k] || String(k || "") }
    function settingValue(k, v) { return v == null ? "" : k === "swap_accel" ? thousands(v) + " mm/s\u00b2" : Math.round(v / 60) + " mm/s" }
    // A test found a limit, and waits until a person has looked at the printer: CheckStep.qml
    property real checkLeft: 0          // the person touched Cancel for this one
    property real checkWant: 0          // and Continue on the page of the test brings it back
    // A print that starts is a Cancel too: after it, a part is on the bed. Continue on the page of the test stays
    readonly property real checkPast: printing && ((s.head_limit_test || {}).last || {}).state === "check" ? s.head_limit_test.last.finished : 0
    onCheckPastChanged: if (checkPast > 0) { checkLeft = checkPast; checkWant = 0 }
    readonly property var checkNow: {
        if (!online || !ready || printing) return null
        if (suite.running && suite.check && !suite.stopping) return suiteCheck
        var t = s.head_limit_test || {}, l = t.last || {}, a = l.ask
        if (l.state !== "check" || !t.can_continue || !a || l.finished !== checkWant && (t.state !== "check" || l.finished === checkLeft)) return null
        var limit = settingName(l.setting) + " " + settingValue(l.setting, l.value), next = (a.next || {})[l.setting]
        return { title: "Toolchange Swap Speed Test", line: limit + ": " + T.wide(T.tools(l.problem)).replace(/^T(?=oolhead)/, "t"), picture: a.picture, head: a.head, look: a.look || [],
            next: "Motors and heaters are off. The bed must be empty. Continue homes the printer" + (next ? ", then tests " + settingValue(l.setting, next) + "." : " and goes on."),
            go: function(done) { bedSaid(); command("HEAD_LIMIT_TEST BED=EMPTY CONTINUE=1", function(ok, why) { if (!ok) done(why.replace(/^.*can't start: /, "") || "The printer did not take it. Try again") }) },
            leave: function() { checkLeft = l.finished; checkWant = 0; open("fastest") } }
    }
    // The same page in a run of several tests: test_run waits, and sends what to check
    readonly property var suiteCheck: {
        var c = suite.check || {}, p = jobs.plan, rest = (suite.run || []).filter(function(x) { return x.state === "waiting" })[0]
        return { title: p && p.first ? "M1D Unleashed Initial Test" : "Self-Test", line: c.still ? T.wide(T.tools(c.still)) : suiteTest(c.test).title + ": " + T.wide(T.tools(c.text)).replace(/^T(?=oolhead)/, "t"), picture: c.picture, head: c.head, look: c.look || [], looks: c.looks || 0,
            next: "The motors and the heaters are off. Continue homes the printer" + (rest ? ", then starts: " + suiteTest(rest.id).title + "." : "."),
            go: function(done) { post("/printer/test_run/continue", { clear: 1 }, function(r) { ui.poll(); if (!r) done("The printer did not take it. Try again") }) },
            leave: function() { ask.sure("Cancel the tests?", "The tests after this one are not done. The results until now stay.", "Cancel it", "Go back", function() { if (jobs.plan) jobs.halt(); else post("/printer/test_run/stop", {}) }, function() { return ui.checkNow !== null }) } }
    }
    // What a test found for this printer, for ValueRow.qml: { name, value, label of the button ("" = in use), go }
    function ownValue(kind) {
        if (kind === "selector") {
            var q = s.quick_change || {}, best = Number(q.selector_found) || 0
            return best > 0 ? { name: "AFS selector, your best speed", value: Math.round(best) + " mm/s", label: best > Number(q.selector_speed) + 0.1 ? "Use " + Math.round(best) + " mm/s" : "", waits: true, go: function() { useSelector() } } : null
        }
        if (kind === "shake") return (shake.can_use || []).length > 0 ? { name: "Input Shaping", value: "Better settings found", label: "See them", go: function() { var e = fullEnd; fullEnd = null; if (e && e.leave) e.leave(); open("shake") } } : null
        return null
    }
    // The result of the speed test: which speed has these values, if it is in use, and how to use it
    readonly property var fastestLast: ((s.head_limit_test || {}).last || {}).result ? s.head_limit_test.last : null
    readonly property bool fastestIsFast: fastestLast !== null && ["swap_accel", "travel_speed", "dock_speed"].every(function(k) { return Number(fastestLast.result[k]) === Number((swap.fast || { travel_speed: 30000, swap_accel: 10000, dock_speed: 2400 })[k]) })
    readonly property bool fastestUsed: fastestLast !== null && (fastestIsFast ? String(swap.level).toLowerCase() === "fast" : String(swap.level).toLowerCase() === "tuned" && !!swap.tuned && ["swap_accel", "travel_speed", "dock_speed"].every(function(k) { return Number(fastestLast.result[k]) === Number(swap.tuned[k]) }))
    function useFastest() {
        var name = fastestIsFast ? "Fast" : "Custom", use = function() { want("swap", "the toolhead change speed", fastestIsFast ? "fast" : "tuned", fastestIsFast ? "HEAD_CHANGE_SPEED LEVEL=FAST" : "HEAD_LIMIT_SAVE") }
        ask.choose("Use " + name + "?", "Then test 50 toolhead changes before you print. That test also checks for lost steps.", "Use and test", function() { fullEnd = null; use(); testNew = true; open("torture") }, "Use it", function() { fullEnd = null; use() }, "Cancel")
    }
    function askStopTrial() {
        var t = trial
        if (t) ask.sure(t.id === "suite" ? "Cancel the tests?" : "Cancel the test?", t.ask || "It ends as soon as it can.", "Cancel it", "Continue", function() { ui.cancelled = true; if (t.id === "suite" || ui.suite.stops_any) ui.post("/printer/test_run/stop", {}); else qmlWebSocketClient.sendGcode(t.stop) }, function() { return !!ui.trial && ui.trial.id === t.id && !ui.trial.stopping })
    }
    // A good result, or a test that a person stopped, is on the test's own page, and Home goes back to normal.
    // A test that failed stays on Home until OK.
    property var trialSeen: null
    property var trialOver: null        // { id, name, page, percent, line, good, count, figures }
    onTrialChanged: {
        // The last test of a run can seem to go on for a moment after the run: it is still the run that ends
        if (trial) { if (!trialSeen || trialSeen.id !== "suite" || trial.id === "suite") trialSeen = trial; if (trialOver) trialOver = null; if (ended) ended = null; return }
        if (!trialSeen || !online || !ready) return
        var t = trialSeen
        trialSeen = null
        if (t.id === "suite") fanLater.restart()        // the fan page shows its new result too
        if (jobs.plan) return
        if (printing) return
        if (t.id === "fans") { fanResultDue = true; fanLater.restart(); return }
        var l = (t.id === "torture" ? test.last : t.id === "limit" ? limit.last : t.id === "fastest" ? (s.head_limit_test || {}).last : t.id === "shake" ? shake : t.id === "suite" ? suiteEnds((s.test_run || {}).run) : { state: "done" }) || {}      // suiteEnd can still be the one before
        if (t.id === "fastest" && l.state === "check") return         // it only waits: CheckStep.qml
        var good = ["passed", "done", "limit"].indexOf(l.state) >= 0
        var line = { passed: "Passed", done: "Finished", limit: "Found the limit", check: "Finished, but not cleanly", failed: "Failed", stopped: "Stopped" }[l.state] || "Finished"
        if (l.state === "stopped" && /^$|by hand|you stopped/i.test(String(l.problem || "")) || /^Bed check: stopped/.test(String(l.problem || ""))) return
        // The speed test has a result to use: OK opens it
        var gives = t.id === "fastest" && good && !!l.result
        if (gives) line = Object.keys(l.failed || {}).length > 0 ? "Found the limit. Custom uses the last step that passed" : "All steps passed. Recommended speed: " + (l.verdict === "same" ? "Fast" : "Custom")
        var changed = t.id === "torture" && (l.state === "passed" || l.state === "check") && !!l.per_head
        if (changed) line = l.state === "passed" ? l.done + " toolhead changes passed" : l.done + " changes finished, but " + (l.retries > 0 ? T.names(Object.keys(l.retries_by_head || {}).filter(function(h) { return l.retries_by_head[h] > 0 })) + " needed extra tries" : "the test found a weak point")
        endTrial({ id: t.id, speeds: gives ? l : null, changes: changed ? l : null, result: gives, name: t.id === "suite" ? "Self-Test" : t.name, page: t.page, percent: good || l.state === "check" ? 100 : t.id === "torture" && l.count ? 100 * l.done / l.count : t.percent, line: line, how: good ? "good" : l.state === "failed" ? "bad" : l.state === "check" ? "hot" : "",
                      why: gives ? "Recommended speed: " + (l.verdict === "same" ? "Fast" : "Custom") + ". Touch OK to see it." : String(l.problem || "").replace(/^[a-z]/, function(c) { return c.toUpperCase() }), count: t.id === "torture" ? l.done + " of " + l.count + " changes" : t.id === "suite" ? l.count : t.count,
                      figures: t.id === "torture" ? [[figure(l.average, " s"), "Average"], [figure(l.slowest, " s"), "Slowest"], [String(l.retries || 0), "Extra tries"]]
                             : t.id === "limit" ? [[l.best ? thousands(l.best) : "-", "Best"], [l.advice ? thousands(l.advice) : "-", "Advice"]] : t.id === "suite" ? [] : t.figures })
    }
    function endTrial(o) {
        if (cancelled) return
        var more = o.result === true || o.id === "shake" && (shake.can_use || []).length > 0       // the person has something to choose
        fullEnd = { title: o.name, speeds: o.speeds || null, changes: o.changes || null, line: o.line, how: o.how, why: o.why || (more ? "Better settings are ready. Touch OK to see them." : o.count), more: more, list: o.id === "suite" ? suiteRows((s.test_run || {}).run) : [], figures: o.figures, page: o.page }
    }
    // The result of the nozzle fan test is only in the printer's console lines: one line for each head
    property var fanResult: null        // { time, fault, heads: [{ ok, rpm, low, why }] }
    property bool fanResultDue: false   // it ended just now, so Home shows a bad one
    Timer { id: fanLater; interval: 1200; onTriggered: ui.readFanResult() }
    property real fanBegan: 0
    onFanTestChanged: if (fanTest !== "" && fanBegan === 0) fanBegan = Date.now() / 1000
    // A test that somebody or something stopped found nothing: the earlier result stays, and nothing failed
    function fanStopped(t) { return /^(Fan test stopped|The fan test (was )?stopped(?! by a fault)|No fan test:)/.test(String(t || "")) }
    function fanResultOf(t, time) {
        if (fanStopped(t)) return null
        if (/^(Fan test stopped|The fan test stopped|No fan test:|The fan test measured nothing)/.test(t)) return { time: time, fault: t.replace(/\s+/g, " ").trim(), heads: [] }
        if (!/^(Fan test done|The fan test is done)/.test(t)) return null
        var heads = []
        t.split("\n").forEach(function(x) {
            var m = /^T(\d): (.+)$/.exec(x), g = m ? /^(\d+) RPM at 100%, lowest speed (\d+)%/.exec(m[2]) : null
            if (m) heads[Number(m[1])] = { ok: g !== null, rpm: g ? Number(g[1]) : 0, low: g ? Number(g[2]) : 0, why: g ? "" : /signal/.test(m[2]) ? "No good signal" : /\bstart\b/.test(m[2]) ? "Weak start" : m[2] }
        })
        return { time: time, fault: "", heads: heads }
    }
    function readFanResult() {
        get("/server/gcode_store?count=1000", function(r) {
            var v = null, own = (s.nozzle_fans || {}).result, stopped = own && own.ok === false && fanStopped(own.text) ? own.text : ""
            ;((r || {}).gcode_store || []).forEach(function(l) {
                var m = String(l.message).replace(/^\/\/ ?/gm, "")
                v = fanResultOf(m, l.time) || v
                if (l.time >= fanBegan - 1 && fanStopped(m)) stopped = m
            })
            if (fanResultDue && v && v.time < fanBegan - 1) v = null       // of an earlier test
            // Newer versions of the add-on also keep the text in their status
            if (fanResultDue && !v && stopped === "" && own && own.ok != null) v = fanResultOf(own.text, Date.now() / 1000) || { time: Date.now() / 1000, fault: own.ok ? "" : String(own.text), heads: [] }
            var due = fanResultDue
            fanResultDue = false
            if (fanTest === "") fanBegan = 0
            if (v && (!fanResult || v.time > fanResult.time + 0.5)) { fanResult = v; post("/server/database/item", { namespace: "m1d_screen", key: "fan_test", value: v }) }
            if (!due || printing || trial || busy) return
            if (!v && stopped !== "") {         // not a failure. If a person stopped it, there is nothing to say
                if (!/^The fan test was stopped/.test(stopped)) endTrial({ id: "fans", name: "Nozzle Fan Speed", page: "fantest", how: "", figures: [], count: "", line: "Stopped", why: stopped.replace(/\s+/g, " ").trim() })
                return
            }
            var bad = v ? v.heads.map(function(h, i) { return h && !h.ok ? "T" + i : "" }).filter(function(x) { return x !== "" }) : []
            if (v && v.fault === "" && !bad.length) { endTrial({ id: "fans", name: "Nozzle Fan Speed", page: "fantest", how: "good", line: "Passed", why: "All fans turn well at a low speed", figures: [] }); return }
            var all = v && bad.length === v.heads.length
            endTrial({ id: "fans", name: "Nozzle Fan Speed", page: "fantest", percent: -1, how: "bad", figures: [], count: "", line: "Failed",
                          why: !v ? "The printer gave no result" : v.fault || (all ? "No fan gave a good result. They keep their normal speed." : T.names(bad) + (bad.length === 1 ? " keeps its" : " keep their") + " normal speed.") })
        })
    }
    // Emergency stop, only in a test. Moonraker gives it to the printer's software directly, past every queue.
    property bool halting: false
    property var halted: null           // what it stopped, for the page after it
    function halt() {
        if (halting) return
        halting = true
        halted = trial || trialSeen || { name: work ? work.title : "", next: -1 }
        haltedHeads = [activeHead, halted.next].filter(function(n, i, l) { return n > 0 && l.indexOf(n) === i })
        trialSeen = null
        post("/printer/emergency_stop", {})
        haltTimer.tries = 0; haltTimer.restart()
    }
    property var haltedHeads: []
    Timer {     // again, in case the first one got lost
        id: haltTimer; property int tries: 0; interval: 1000; repeat: true
        onTriggered: { if (!ui.ready || ++tries > 5) { stop(); ui.halting = false; return } ui.post("/printer/emergency_stop", {}) }
    }
    readonly property bool homeIsFile: homeTitle !== "" && (printing && homeTitle === fileName || !!result && homeTitle === result.name)      // the name of a file stays as it is
    readonly property string homeTitle: restarting && ready ? "The printer restarts" : busy ? jobTitle : trial ? trial.name : work ? work.title : online && ready && !printing && trialOver ? trialOver.name : !online || !ready ? title : printing ? fileName : ended ? ended.name : title === "Ready" && !backAgain && result ? result.name : title
    readonly property string homeSubtitle: restarting ? "Wait until it is ready" : watchNote !== "" ? watchNote : work ? work.under || (work.hot ? "" : bedJob ? "It continues by itself" : "Wait until it is ready") : busy ? (jobPlace !== "" ? "Toolhead " + jobPlace : jobRun.length > 1 ? T.names(jobRun.map(function(n) { return "T" + n })) : "")
        : !online || !ready ? subtitle : printing && !trial ? withHead(layerText || (layers > 0 ? layers + (layers === 1 ? " layer" : " layers") : "")) : ended && !trial ? ended.layer : trial ? (trial.moves ? "The toolheads move" : "The toolheads do not move") : trialOver ? trialOver.count : title === "Ready" ? (backAgain ? "The printer restarted and is ready" : result ? result.layer || "Last print" : "Nothing is printing") : subtitle

    // An error that paused the print. The printer's message then says "Paused." and why. It stays
    // until the print goes on, although loading filament puts other words there.
    property string trouble: ""
    readonly property string troubleShort: F.explain(trouble, F.pauses).title
    readonly property string troubleSeen: { var m = paused ? /^Paused\.\s+(.+)/.exec(message) || /^Print (?=paused before )(.+)/.exec(message) || /^Print (?:paused|waiting): (.+)/.exec(message) : null; return m && solving === "" && !/paused for 30 minutes|already paused|detected while paused/.test(m[1]) ? m[1].charAt(0).toUpperCase() + m[1].slice(1) : "" }
    // A pause that the printer ends by itself is no error
    readonly property string solving: {
        if (!paused) return ""
        var m = /T(\d) (?:has run out|ran out)\. T(\d) is taking over/.exec(message) || /RUNOUT on T(\d): continue printing on T(\d)/.exec(message)
        if (m) return "T" + m[2] + " takes over from T" + m[1]
        m = /Feeder (\d)'s filament stopped moving\. Checking/.exec(message)
        return m ? "Looking for a blocked nozzle in T" + m[1] : ""
    }
    onTroubleSeenChanged: if (troubleSeen !== "" && troubleSeen !== trouble) { trouble = troubleSeen; showTrouble() }
    // The filament is in again: this is a usual pause now. The state must have been different first,
    // because the message can come before the sensors show that the filament is out
    readonly property int dryHead: { var m = /^T(\d) has no more filament/.exec(troubleShort); return paused && trouble !== "" && m ? Number(m[1]) : -1 }
    readonly property int dryState: dryHead < 0 ? -1 : heads[dryHead].state
    property bool wasDry: false
    onDryStateChanged: { if (dryState === 0 || dryState === 1 || dryState === 3) wasDry = true; else if (dryState < 0) wasDry = false }
    readonly property bool refilled: wasDry && dryState === 2 && !busy
    onRefilledChanged: if (refilled) Qt.callLater(function() { if (!ui.refilled) return; ui.trouble = ""; if (ui.sub === "trouble") ui.sub = "" })
    function showTrouble() { wake(); if (sub !== "trouble") open("trouble"); hush(null) }
    // The same as a touch does while the screen is dark
    // From here, because the page that asks for it may be gone by then
    function restartSoon() { restartTimer.sovols = false; restartTimer.interval = 400; restartTimer.restart() }
    // Sovol's hidden pages restart the printer themselves after some saves. This does it if they didn't.
    function restartUnless() { restartTimer.sovols = true; restartTimer.interval = 3000; restartTimer.restart() }
    Timer { id: restartTimer; property bool sovols: false; onTriggered: if (!sovols || (ui.ready && !wait.went)) qmlWebSocketClient.sendGcode("FIRMWARE_RESTART") }
    // The screen is off (Sovol's black cover lies on all pages): nothing below it has to move
    readonly property bool dark: { try { return screenSleepArea.visible } catch (e) { return false } }
    function wake() { try { timerAutoSleep.restart(); if (screenSleepArea.visible) { qmlWebSocketClient.requestSetBacklight(1); screenSleepArea.visible = false } } catch (e) {} }

    // What the print had reached when it ended. The printer clears its own figures.
    function withHead(text) { return testHead === "" ? text : text === "" ? testHead : testHead + ": " + text.charAt(0).toLowerCase() + text.slice(1) }
    property var ended: null            // stays until the next print starts: { how: complete, cancelled or error, name, file, picture, percent, layer, time, cause }
    property var endedBefore: null      // what it was when a restart began
    property var reached: null
    property bool stopped: false        // Stop was pressed here
    property string stopCause: ""       // why Klipper stopped, in its words. After a restart nothing else tells it
    function noteReached() {
        if (printing) reached = { name: fileName, file: file, picture: picture, percent: percent, layer: withHead(layerText), part: starting ? "" : layerShort, stages: stages, time: elapsed }
        else if (reached !== null && phase !== "" && ready) {
            var e = reached
            reached = null
            e.how = phase === "complete" ? "complete" : phase === "error" ? "error" : phase === "cancelled" || stopped ? "cancelled" : e.percent >= 99 ? "complete" : "error"
            e.cause = e.how !== "error" ? "" : phase === "error" ? T.plain(stats.message) : stopCause || "The printer restarted"
            stopCause = ""
            e.stages = endStages(e.stages || [], e.how)
            if (e.how === "complete") {
                e.percent = 100
                var all = Number((/ of (\d+)$/.exec(e.part) || [])[1]) || layers, own = /^Toolhead \d, /.exec(e.layer)
                if (all > 0) { e.part = all + " of " + all; e.layer = (own ? own[0] + "layer " : "Layer ") + e.part }
            }
            stopped = false
            ended = e
            lastEnd = { file: e.file, how: e.how, percent: e.percent, layer: e.layer, time: e.time, cause: e.cause, at: Date.now() / 1000 }
            post("/server/database/item", { namespace: "m1d_screen", key: "last_end", value: lastEnd })
            if (e.cause) { whys = [{ file: e.file, at: lastEnd.at, cause: e.cause }].concat(whys).slice(0, 30); post("/server/database/item", { namespace: "m1d_screen", key: "whys", value: whys }) }
            readLast()
            if (phase === "error") showTrouble()
        }
    }
    // The last print looks the same after a restart. The printer's own list has the file, the time and how it ended. How far it came
    // is only in what we kept (lastEnd). Without that, percent is -1 and the layer is empty, and Home leaves them out
    property var lastEnd: null
    // Why prints failed, the newest first, for the history on Files: the printer's own list does not have it
    property var whys: []
    function whyEnded(j) { if (j.status === "completed" || j.status === "cancelled") return ""; for (var i = 0; i < whys.length; i++) if (whys[i].file === j.filename && Math.abs(whys[i].at - (j.end_time || 0)) < 120) return String(whys[i].cause); return "" }
    readonly property var result: {
        if (ended) return ended
        var j = lastPrint, k = lastEnd
        if (!j) return null
        var how = j.status === "completed" ? "complete" : j.status === "cancelled" ? "cancelled" : "error", all = Number((j.metadata || {}).layer_count) || 0
        var out = { old: true, how: how, name: shortName(j.filename), file: j.filename, picture: jobPicture(j), percent: how === "complete" ? 100 : j.print_duration === 0 ? 0 : -1,
                    layer: how === "complete" && all > 0 ? "Layer " + all + " of " + all : "", time: j.total_duration || 0, cause: "" }
        if (k && k.file === j.filename && Math.abs(k.at - (j.end_time || 0)) < 120) {
            out.how = k.how; out.percent = k.percent; out.layer = k.layer; out.time = k.time; out.cause = k.cause || ""
        }
        return out
    }
    property bool listRead: false       // the printer gave its list of prints
    property var lastPrint: null        // from the printer's own list
    function readLast() { get("/server/history/list?limit=5&order=desc", function(r) { var l = r && r.jobs ? r.jobs.filter(function(j) { return j.status !== "in_progress" }) : []; lastPrint = l.length ? l[0] : null; if (r && r.jobs) listRead = true }) }
    onReadyChanged: {
        if (!ready) backs = null
        if (ready) onceSince = Date.now()
        if (ready) {
            // The result of a print stays until the next print, or until a restart. Only an error stays longer
            if (ended && ended === endedBefore && ended.how !== "error") ended = null
            if (wasUp) { backAgain = true; restartedAt = Date.now() / 1000; post("/server/database/item", { namespace: "m1d_screen", key: "restarted", value: restartedAt }) }
            wasUp = true
        } else endedBefore = ended
        if (ready) { quietDue = true; readLast(); halting = false; halted = null }
        else { settling = true; if (Object.keys(laters).length) latersLost = true }
    }
    readonly property var localFiles: { try { return JSON.parse(qmlWebSocketClient.gcodeDataMap.gcodes).local_gcode || [] } catch (e) { return [] } }
    // The same file in the list of files. Its place counts, not only its name.
    function fileOf(path) {
        var name = String(path || "").replace(/^.*m1d-changed\//, "")          // a copy with other toolheads: the file itself
        for (var i = 0; i < localFiles.length && name !== ""; i++) { var p = String(localFiles[i].path || ""); if (p.indexOf("/m1d-changed/") >= 0) continue; if (p === name || p.slice(-name.length - 1) === "/" + name) return localFiles[i] }
        return null
    }
    // The name to show. The files that flow_test.py writes, m1d-flow-test and m1d-k-test, get plain names
    function testKind(path) { var m = /(?:^|\/)m1d-(flow|k|alignment)-test(?:\.gcode)?$/i.exec(String(path || "")); return m ? m[1].toLowerCase() : "" }
    function nameOf(path) { var k = testKind(path); return k === "flow" ? "Flow Calibration" : k === "k" ? "K Factor Calibration" : k === "alignment" ? "Toolhead Alignment Test" : String(path || "").replace(/^.*\//, "").replace(/\.gcode$/i, "") }
    // Without what the slicer puts around the name: "Sovol M1D_" and "_PLA_0.2_5m38s_Single_Nozzle0.4mm"
    function shortName(path) { var n = nameOf(path), t = n.replace(/^Sovol M1D_/i, "").replace(/_[A-Za-z][A-Za-z0-9+-]*_0\.\d+_(?:\d+d)?(?:\d+h)?(?:\d+m)?(?:\d+s)?(?:_.*)?$/, ""); return t.replace(/[_\s]+/g, "") === "" ? n : t }
    function fileIcon(path) { var k = testKind(path); return T.icon(k === "flow" ? "droplet-m" : k === "k" ? "gauge-m" : k === "alignment" ? "ruler-m" : "box-m") }     // in place of a picture
    function howEnded(job) { return job.status === "completed" ? "Complete" : job.status === "cancelled" ? "Cancelled" : "Error" }
    property var pictureKept: ({})      // file and its size: the address that was used first. A second address for the same picture would load it again, and the page would show the sign of a file meanwhile
    function jobPicture(job) {
        var key = String(job.filename || "") + "|" + ((job.metadata || {}).size || ""), k = pictureKept[key]
        if (k && job.exists !== false) return k
        k = pictureOf(job)
        if (k !== "") pictureKept[key] = k
        return k
    }
    function forgetPicture(url) { for (var k in pictureKept) if (pictureKept[k] === String(url)) delete pictureKept[k] }      // it did not load: another address can be better later
    function pictureOf(job) {
        // The same picture as on Files. Else the tallest one of Moonraker, and of two with the same height the narrow one:
        // SovolSlicer also puts a 400 x 300 picture in the file, and that is the 300 x 300 one, pulled wide
        var f = fileOf(job.filename), p = f ? String(f.png_path || "") : ""
        if (p !== "" && qmlWebSocketClient.isFile(p)) return p.charAt(0) === "/" ? "file://" + p : p
        var t = (job.metadata || {}).thumbnails || [], best = null, folder = String(job.filename || "").replace(/[^\/]*$/, "")
        for (var i = 0; i < t.length; i++) if (t[i].relative_path && (!best || t[i].height > best.height || (t[i].height === best.height && t[i].width < best.width))) best = t[i]
        return best && job.exists ? "http://127.0.0.1:7125/server/files/gcodes/" + (folder + best.relative_path).split("/").map(encodeURIComponent).join("/") : ""
    }

    property string waiting: ""     // what a pause, resume or stop is waiting for
    onPhaseChanged: {
        if (waiting === "Stopping") stopped = true
        waiting = ""
        // By phase itself: paused and printing may still hold their old values here
        var runs = phase === "printing" || phase === "paused"
        if (phase !== "paused") trouble = ""
        if (runs) { ended = null; trialOver = null; stopped = false; stopCause = "" }
        if (phase === "printing" && sub === "trouble") sub = ""
        if (!runs && sub === "adjust" && phase !== "") sub = ""
    }
    Timer { id: notResumed; interval: 3000; onTriggered: if (ui.waiting === "Resuming") ui.waiting = "" }
    // The printer finishes its start steps before it stops
    Timer { interval: ui.starting ? 600000 : 120000; running: ui.waiting !== ""; onTriggered: ui.waiting = "" }
    function startPrint() {
        waiting = "Starting"
        qmlWebSocketClient.startPrint()
        go(1, 16)
        host.setShowPrintPageFlag()
    }
    function pauseOrResume() {
        if (paused) { waiting = "Resuming"; qmlWebSocketClient.resumePrint() }
        else { waiting = "Pausing"; qmlWebSocketClient.pausePrint() }
    }
    function askStop() {
        ask.sure("Stop this print?", (starting && !chamberWaits ? "The printer finishes its start steps first. " : "") + "It cannot continue later. You can start it again from Files.", "Stop print", "Keep printing",
                 function() { waiting = "Stopping"; qmlWebSocketClient.cancelPrint(); if (ui.chamberWaits) ui.post("/printer/chamber_heat/skip", {}, function() {}) }, function() { return ui.printing })
    }

    function showGuide() { inserting.open() }
    // Skip Objects: the button on Home and the one on Adjust. Where a skip cannot work, it says why
    readonly property var skips: s.skip_object || ({})
    readonly property int skipObjects: (skips.left || 0) + (skips.skipped || 0)
    readonly property bool canOpenSkip: hasSkip && ready && printing && !starting && !finishing
    function openSkip() {
        if (!canOpenSkip) return
        if (!skips.labelled) { skipGuide.open(); return }
        if (skipObjects < 2) { ask.show("Only one object", "This print has one object, so there is nothing to skip. Use Stop to end the print.", "OK"); return }
        partVersion("skip_object", function(v) {
            // A skip together with a pause needs version 3
            if (v >= 0 && v < 3) ask.show("Skip needs an upgrade", "Install the newest printer upgrade first. With the old one, a pause and a skip can stop the print.", "OK")
            else ui.open("skip")
        })
    }

    Connections {
        target: qmlWebSocketClient
        onFilamentProcessSucceed: {
            ui.jobSure = true
            ui.runsDone = ui.runsDone.concat(ui.jobRun)
            if (!ui.busy) ui.headEnds()
            if (!ui.queue.length) jobAll.sure = true
            if (!ui.mine) return
            if (ui.queue.length) { ui.goOn(); return }
            ui.between = false
            ui.mine = false
            if (ui.jobType !== "Load") return
            if (ui.sub === "working") ui.back()
        }
        // The program sends a Stop after every run, before or after its success. It ends the batch only if this run did not end well
        onFilamentProcessStop: {
            if (ui.between && !ui.stopping) return
            if (ui.mine && ui.queue.length && !ui.stopping) { ui.between = true; runEnds.tries = 0; runEnds.restart(); return }
            ui.queue = []; ui.between = false; ui.mine = false
        }
        onWarningMessageDialog: ui.jobFault()
        onPromptMessageDialog: ui.jobFault()
        onKlipperIsErrorShutdown: { ui.jobGone(); ui.doneDoing() }
        onMsgTransmitToQml: (id) => { if (id === ui.doingId) ui.doneDoing() }
        onResumePrintResult: if (ui.waiting === "Resuming") notResumed.restart()        // the new state comes with the next poll
        onDeviceStatesDataMapChanged: if ((qmlWebSocketParseProfiles.parseDeviceStatesProfile() || {}).klippy_status === 1) { ui.jobGone(); ui.doneDoing() }
    }

    // Fonts come with these pages
    FontLoader { id: f400; source: "fonts/barlow-400.ttf" }
    FontLoader { id: f500; source: "fonts/barlow-500.ttf" }
    FontLoader { id: f600; source: "fonts/barlow-600.ttf" }
    function fontName(w) { return w === 600 ? f600.name : w === 500 ? f500.name : f400.name }

    // Menu. It covers Sovol's own menu, which is 100 wide.
    Rectangle {
        width: 100; height: parent.height; color: T.menu
        MouseArea { anchors.fill: parent }
        Column {
            x: 8; y: 8; spacing: 4
            Repeater {
                model: [["house", "Home", 1], ["disc-3", "Filament", 3], ["sliders-horizontal", "Control", 2], ["wrench", "Tools", 6], ["settings", "Settings", 4]]
                Rectangle {
                    readonly property int bar: modelData[2]
                    readonly property bool on: ui.inTools ? bar === 6
                        : ui.page === 42 && ui.calibrationFrom === "tools" ? bar === 6 : ui.host.navigaBarIndex === bar
                    // Sovol locks its menu while it calibrates. While filament loads, only pages that move nothing open.
                    enabled: !ui.locked && !(ui.busy && (bar === 2 || bar === 6 || bar === 4)) && !(ui.host.isError && (bar === 2 || bar === 3))
                    opacity: enabled ? 1 : T.faint
                    width: 84; height: 89.6; radius: 12
                    color: nav.pressed ? T.pressed : on ? T.menuOn : "transparent"
                    Image {
                        source: "icons/" + modelData[0] + ((parent.on && !nav.pressed) !== T.lit ? "-d" : "") + ".png"
                        anchors.centerIn: parent; width: 42; height: 42; smooth: true; mipmap: true      // the title of the page gives the name
                    }
                    Rectangle { visible: parent.bar === 4 && ui.newMod !== ""; x: 56; y: 16; width: 16; height: 16; radius: 8; color: T.updateTint; border.width: 2; border.color: parent.on ? T.menuOn : T.menu }      // a new version
                    MouseArea {
                        id: nav; anchors.fill: parent
                        onClicked: (ui.sub === "left" ? leftPage : extra.item && extra.item.leaving ? extra.item : editPage).leaving(open)
                        function open() {
                            if (parent.bar === 6) ui.sub = "tools"
                            else if (parent.bar === 1) ui.go(1, ui.host.isError ? 18 : ui.printing ? 16 : 1)
                            else { if (parent.bar === 4) ui.settingsHome++; ui.go(parent.bar, parent.bar) }
                        }
                    }
                }
            }
        }
    }
    // Sovol's own menu says when the printer must not be disturbed
    property var bar: null
    property bool locked: !!bar && !bar.enabled && !busy
    // Proof in the log that these pages, not Sovol's, are on the screen
    Timer {
        interval: 5000; running: true
        onTriggered: console.warn(ui.visible ? "m1d-screen: the new pages are showing"
                                             : "m1d-screen: the new pages are loaded but hidden")
    }

    Component.onCompleted: {
        readKept(); T.box = hasChamber
        dressUp()
        for (var d = 0; d < host.data.length; d++) {
            var o = host.data[d]
            if (o && typeof o.formatSeconds === "function" && typeof o.close === "function") { donePopup = o; break }
        }
        for (var i = 0; i < host.children.length && !bar; i++) {
            var c = host.children[i].children
            for (var j = 0; j < c.length; j++) if (c[j].width === 100 && c[j].radius === 16) { bar = c[j]; break }
        }
    }

    Rectangle {
        visible: ui.ours
        x: 100; width: parent.width - 100; height: parent.height; color: T.bg
        MouseArea { anchors.fill: parent }
        Item {
            x: 8; y: 12; width: 738; height: 456
            Home { anchors.fill: parent; visible: ui.sub === "" && (ui.page === 1 || ui.page === 16) }
            Filament { id: filamentPage; anchors.fill: parent; visible: ui.sub === "" && ui.page === 3 }
            Details { anchors.fill: parent; visible: ui.sub === "detail" }
            Adjust { anchors.fill: parent; visible: ui.sub === "adjust" }
            Tools { anchors.fill: parent; visible: ui.sub === "tools" }
            Files { anchors.fill: parent; visible: ui.sub === "" && ui.page === 17 }
            Control { anchors.fill: parent; visible: ui.sub === "" && ui.page === 2 }
            Move { anchors.fill: parent; visible: ui.sub === "" && ui.page === 20 }
            Heads { anchors.fill: parent; visible: ui.sub === "" && ui.page === 21 }
            Adjust { anchors.fill: parent; visible: ui.sub === "" && ui.page === 22 }
            Fans { anchors.fill: parent; visible: ui.sub === "" && ui.page === 23 }
            Settings { anchors.fill: parent; visible: (ui.sub === "" && ui.page === 4) || ui.sub === "settings" }
            Torture { anchors.fill: parent; visible: ui.sub === "torture" }
            Shake { anchors.fill: parent; visible: ui.sub === "shake" }
            Care { anchors.fill: parent; visible: ui.sub === "care" }
            Job { anchors.fill: parent; visible: ui.sub === "job" }
            Layer { anchors.fill: parent; visible: ui.sub === "layer" }
            Spools { anchors.fill: parent; visible: ui.sub === "spools" }
            Limit { anchors.fill: parent; visible: ui.sub === "limit" }
            FanTest { anchors.fill: parent; visible: ui.sub === "fantest" }
            JobPick { anchors.fill: parent; visible: ui.sub === "calibrate" }
            JobPick { cal: false; anchors.fill: parent; visible: ui.sub === "check" }
            JobInfo { anchors.fill: parent; visible: ui.sub === "jobinfo" }
            Maps { anchors.fill: parent; visible: ui.sub === "maps" }
            AlignTest { anchors.fill: parent; visible: ui.sub === "align" }
            FlowTest { anchors.fill: parent; visible: ui.sub === "flow" }      // not named Flow: QtQuick has a Flow of its own
            Skip { anchors.fill: parent; visible: ui.sub === "skip" }
            Left { id: leftPage; anchors.fill: parent; visible: ui.sub === "left" }
            Edit { id: editPage; anchors.fill: parent; visible: ui.sub === "" && ui.page === 30 }
            Setup { anchors.fill: parent; visible: ui.sub === "" && ui.page >= 11 && ui.page <= 14 }
            Wifi { anchors.fill: parent; visible: ui.sub === "" && ui.page === 41 }
            Calibrate { id: runner; anchors.fill: parent; visible: ui.sub === "" && ui.page === 42 && ui.calibration !== null }
            // Pages that are seldom used. Each exists only while it is open, which saves memory, and
            // a fault in one can't hide the others.
            Loader {
                id: extra
                readonly property var files: ({ storage: "Storage", sendlogs: "SendLogs", quiethours: "QuietHours", standby: "Standby", standbyheat: "StandbyHeat", coldpull: "ColdPull", about: "About", account: "Account", policy: "Policy", updates: "Updates", blocked: "Blocked", places: "Places", docks: "Docks",
                                                printing: "Prepare", messages: "Console", stats: "Stats", shape: "Shape", working: "Working", trouble: "Trouble", fastest: "Fastest", swaplimits: "SwapLimits", printstats: "PrintStats", backup: "Backup", filelook: "FileLook", bedlook: "BedLook" })
                // the bed check asks above everything, see below
                anchors.fill: parent; active: files[ui.sub] !== undefined; source: active ? files[ui.sub] + ".qml" : ""
                onLoaded: if (item.start) item.start()
                onStatusChanged: if (status === Loader.Error) { ui.back(); ask.show("This page cannot open", "The rest of the screen still works.", "OK") }
            }
            Stopped { anchors.fill: parent; visible: ui.sub === "" && ui.page === 18 }
        }
    }
    // Sovol's question after a power cut gives way to our page. If ours can't show, Sovol's stays.
    PowerCut { id: powerCut; anchors.fill: parent }
    Nozzles { id: nozzles; anchors.fill: parent }
    OffsetRuns { anchors.fill: parent }
    OffsetGuard { anchors.fill: parent }
    Jobs { id: jobs }
    JobAll { id: jobAll; anchors.fill: parent }
    Push { id: pushIn; anchors.fill: parent }
    Guide { id: inserting; anchors.fill: parent }
    SkipGuide { id: skipGuide; anchors.fill: parent }
    Loader { source: "Upgrade.qml" }        // by itself: without it Sovol's update page shows
    Timer { id: cutTimer; interval: 100; onTriggered: { powerCut.open(); if (powerCut.visible) ui.host.getDialogOpen({ layout: -1, data: {} }) } }
    Connections {
        target: qmlWebSocketClient
        ignoreUnknownSignals: true
        onDetectedPlrPrint: if (ui.visible) cutTimer.restart()
    }
    // The bed check waits for an answer. Its page covers all others until it has one.
    readonly property var bedCheck: s.bed_check || ({})
    readonly property var dockCheck: s.head_dock_check || ({})      // which heads are really in their docks
    readonly property bool hasDockCheck: dockCheck.enabled !== undefined
    function missing(n) { return dockCheck.enabled === true && (dockCheck.missing || []).indexOf(n) >= 0 }
    // Foreign Object Detection, version 2 of bed_check: the camera looks at the bed before a print and asks if it is clear, until it has learned enough
    readonly property bool hasBedCheck: Number(bedCheck.version) >= 2
    readonly property bool bedOn: shown("bedlook", (bedCheck.learning || {}).mode !== undefined && bedCheck.learning.mode !== "off" ? "On" : "Off") === "On"
    readonly property string bedState: online && ready && hasBedCheck ? String(bedCheck.state || "") : ""
    // A person said on a question of the screen that the bed is empty. The camera still looks, and asks only if it sees something
    function bedSaid(prints) { if (bedState !== "" && bedCheck.said_clear !== undefined) qmlWebSocketClient.sendGcode("BED_IS_CLEAR" + (prints ? " PRINT=1" : "")) }
    // Nothing runs while it waits: a test ends at once, and not after its homing. First the test hears it, then the question
    function bedStop(question, done) {
        cancelled = true
        var answer = function() { post("/printer/bed_check/answer", { answer: "stop", question: question }, function(r) { poll(); if (done) done(r) }) }
        if (jobs.plan && !jobs.plan.stop) jobs.halt()
        if (trial && !trial.stopping && suite.stops_any) post("/printer/test_run/stop", {}, answer); else answer()
    }
    // Somebody cancelled the test while the camera still looked at the bed: then no question is necessary
    readonly property bool bedEnds: bedState === "asking" && !printing && selfTest.active !== "object" && bedCheck.question != null && (!!trial && trial.stopping === true || !!jobs.plan && jobs.plan.stop === true || !!job && !!job.stopping)
    onBedEndsChanged: if (bedEnds) bedStop(bedCheck.question, null)
    property bool bedAsks: false        // the question stays while the camera looks again after "Done"
    // Not the question of the Object Detection Test, which is a "step" and has its own page. A new question can follow another one without a change of the state
    // All three from one answer of the printer: bedState could still be the one before
    readonly property string bedTurn: { var b = s.bed_check || {}; return !online || !ready || !(Number(b.version) >= 2) ? "||" : [b.state || "", b.kind || "", b.question || ""].join("|") }
    onBedTurnChanged: { var t = bedTurn.split("|"); bedAsks = t[1] !== "step" && (t[0] === "asking" || t[0] === "looking" && bedAsks) }
    property bool bedIntro: false
    onHasBedCheckChanged: if (!hasBedCheck) bedIntro = false
    function setBedCheck(on) { want("bedlook", "Foreign Object Detection", on ? "On" : "Off", "FOREIGN_OBJECT_DETECTION ENABLE=" + (on ? 1 : 0)) }
    function trainBed() { command("FOREIGN_OBJECT_DETECTION CALIBRATE=1", function(ok, why) { poll(); if (!ok) ask.show("The training did not start", why || "Try again.", "OK") }) }
    function bedPhoto(p) {
        var f = p && typeof p === "object" ? p.path : p
        if (!f) return ""
        f = String(f).replace(/^\/?(server\/files\/logs\/)?/, "")
        return "http://127.0.0.1:7125/server/files/logs/" + f.split("/").map(encodeURIComponent).join("/")
    }
    // Version 1 has no pages here, so it stays off. Someone can
    // still have switched it on, before or with a command: it goes off as soon as nothing prints.
    readonly property bool bedLooks: online && ready && !hasBedCheck && phase !== "" && !printing && !!((s.save_variables || {}).variables || {}).ai_detection_enabled
    Timer { interval: 1500; running: ui.bedLooks; repeat: true; onTriggered: { interval = Math.min(interval * 2, 60000); ui.command("FOREIGN_OBJECT_DETECTION ENABLE=0", function() { ui.poll() }) } onRunningChanged: if (!running) interval = 1500 }
    // A question from version 1 has no page here. Off means: go on
    Timer { interval: 800; running: ui.online && !ui.hasBedCheck && ui.bedCheck.state === "asking"; repeat: true; triggeredOnStart: true; onTriggered: ui.post("/printer/bed_check/answer", { answer: "continue", question: ui.bedCheck.question }, function() { ui.poll() }) }
    // Each page exists only while it is needed
    Loader { anchors.fill: parent; active: ui.bedIntro; source: active ? "BedIntro.qml" : "" }
    Loader { anchors.fill: parent; active: ui.bedState === "calibrating"; source: active ? "BedTrain.qml" : "" }
    Overlay { anchors.fill: parent }
    Loader { anchors.fill: parent; active: ui.checkNow !== null; source: active ? "CheckStep.qml" : "" }
    // Over the page of the run
    Loader { anchors.fill: parent; active: ui.online && ui.ready && ui.selfTest.active === "object" && ui.selfTest.question != null; source: active ? "TestAsk.qml" : "" }
    Loader { anchors.fill: parent; active: ui.firstPage !== ""; source: active ? "FirstTest.qml" : "" }
    Loader { anchors.fill: parent; active: ui.reportPage !== ""; source: active ? "ReportAsk.qml" : "" }
    MeshFull { id: fullMesh; anchors.fill: parent }
    PickHead { id: picker; anchors.fill: parent }
    PickColour { id: colourPicker; anchors.fill: parent }
    CheckPrint { id: printChecker; anchors.fill: parent }
    Mix { id: mix; anchors.fill: parent }
    Keypad { id: pad; anchors.fill: parent }
    Snooze { id: snoozer; anchors.fill: parent }
    Percent { id: percents; anchors.fill: parent }
    Kinds { id: typeBook }
    Finder { id: nameFinder; anchors.fill: parent }
    Keyboard { id: board; anchors.fill: parent }
    Nudge { id: nudge; anchors.fill: parent }
    // A question that the printer waits for is over all pages, also over a test, a calibration and the keyboard: nothing moves before the answer
    Loader { anchors.fill: parent; active: ui.bedAsks && ui.selfTest.active !== "object"; source: active ? "BedAsk.qml" : "" }
    Loader { anchors.fill: parent; active: ui.online && ui.dockCheck.state === "asking"; source: active ? "HeadAsk.qml" : "" }
    Ask { id: ask; anchors.fill: parent }
    Wait { id: wait; anchors.fill: parent }
    // While an update runs, the printer's software and this screen restart. That is a part of it, so no window comes over its page.
    // The page itself says if the update fails, and what stays wrong after it shows on the pages
    readonly property bool modRuns: !!mod && !!mod.run && mod.run.state === "working"
    property real modRan: Date.now()        // when it ended, or when this screen started
    onModRunsChanged: modRan = Date.now()
    function modNoise(words) { return modRuns || Date.now() - modRan < 60000 && /^\W*(Moonraker failed to connect|Klipper (is not|not) (ready|connected)|(lost|no) connection to (klipper|moonraker)|printer is not ready|Klippy Host not connected|(Klipper|Klippy) .*(disconnect|shutdown))/i.test(String(words || "")) }
    // Updates of the added upgrades. null: the printer does not have that part
    property var mod: null
    // The upgrades can come back by themselves after a firmware update by Sovol
    readonly property bool modBack: !!mod && mod.byHand !== true && !!mod.firmware
    // Our version for the firmware that Sovol offers, or ""
    function firmCode(t) { var m = String(t || "").match(/(\d+)\.(\d+)\.(\d+)/); if (m) return m[1] + m[2] + m[3]; m = String(t || "").match(/\d{3,6}/); return m ? m[0] : "" }
    // The owner can switch the updates of Sovol's firmware off (Settings, System, Advanced). Then no page offers one, and nothing here starts one.
    // The same until the setting is read: spoolsRead
    // Out of reach of this screen: a firmware file on a USB stick that installs without a question, and the original pages
    property bool sovolOff: false
    readonly property bool sovolNew: !sovolOff && spoolsRead && !!(qmlWebSocketParseProfiles.parseOtaInfoProfile() || {}).have_latest
    function setSovol(on) {
        sovolOff = !on
        post("/server/database/item", { namespace: "m1d_screen", key: "sovol_updates", value: on }, function(r) {
            if (r !== null || sovolOff === on) return
            sovolOff = on
            ask.show("The setting did not change", "The printer did not save it. Try again.", "OK")
        })
    }
    function askSovolOff() {
        ask.sure("Switch off Sovol firmware updates?", "\u2022 This screen then updates only M1D Unleashed.\n\u2022 You do not get new functions and corrections from Sovol.\n\u2022 A later version of M1D Unleashed can need newer Sovol firmware. It does not install until you update that.\n\u2022 A USB stick can still install Sovol firmware without a question, if the name of its file starts with \u201csovol_force_V\u201d.\n\u2022 The original screen can still install it, also after you remove M1D Unleashed.", "Switch off", "Cancel", function() { ui.setSovol(false) })
    }
    readonly property string modFirm: { var o = qmlWebSocketParseProfiles.parseOtaInfoProfile() || {}; return sovolNew ? firmCode(o.latest_version) : "" }
    readonly property string modFits: modBack && modFirm !== "" ? String((mod.firmware.fits || {})[modFirm] || "") : ""
    readonly property bool modComes: modBack && (mod.auto === true || mod.firmware.plan === true)
    // A new version: a dot on Settings and a line under the bell until it is installed, and one window when the printer has nothing to do.
    // No answer from the printer or from GitHub changes nothing here: the last good answer stays
    readonly property string newMod: !!mod && mod.fresh === true && mod.byHand !== true && !(mod.run && mod.run.state === "working") ? String(mod.newest || "") : ""
    property string modSeen: ""         // the newest version whose window was closed, or whose page was open
    property bool modKeeps: false       // it is not in the printer yet
    function newer(a, b) {
        var x = String(a).split("."), y = String(b).split(".")
        for (var i = 0; i < 3; i++) if (Number(x[i] || 0) !== Number(y[i] || 0)) return Number(x[i] || 0) > Number(y[i] || 0)
        return false
    }
    function seeMod(v) { if (v !== "" && newer(v, modSeen)) { modSeen = v; keepSeen() } }
    function keepSeen() { modKeeps = true; var v = modSeen; post("/server/database/item", { namespace: "m1d_screen", key: "update_seen", value: v }, function(r) { if (r !== null && v === ui.modSeen) ui.modKeeps = false }) }
    Timer { interval: 30000; repeat: true; running: ui.modKeeps; onTriggered: ui.keepSeen() }
    // On Home, and the printer is idle. A version whose installation failed gets no window: the update page has the reason
    // Home shows and the printer has nothing to do
    readonly property bool rests: calm && sub === "" && (page === 1 || page === 16)
    // The printer has nothing to do and no question is open, on any page
    readonly property bool calm: visible && ours && online && ready && !printing && free && !busy && !moving && trouble === "" && fullEnd === null && checkNow === null
        && (bedState === "" || bedState === "idle") && !bedIntro && dockCheck.state !== "asking" && !powerCut.visible && !wait.visible && !pad.visible && !percents.visible && !board.visible && !nudge.visible && !mix.visible
    readonly property bool modTime: newMod !== "" && spoolsRead && newer(newMod, modSeen) && !(mod.run && mod.run.state) && !(mod.soon > 0) && !mod.autoNote && String(mod.why || "") === "" && rests
    property int modWaits: 0            // how many times 10 s it is idle now
    readonly property int modEnough: ended !== null ? 60 : 6        // the result of a print stays free for 10 minutes
    onModTimeChanged: modWaits = 0
    Timer {
        interval: 10000; repeat: true; running: ui.modTime && !ask.visible
        onTriggered: {
            ui.modWaits = Date.now() / 1000 - ui.touchedAt < 60 ? 0 : ui.modWaits + 1
            if (ui.modWaits === ui.modEnough) ui.lookMod()         // is it still there, and may it be installed now
            else if (ui.modWaits > ui.modEnough) ui.showMod()
        }
    }
    function showMod() {
        var v = newMod
        ask.show("M1D Unleashed " + v + " is available", "On the printer: " + (mod.installed || "not known") + ".\n" + (mod.auto === true ? "The printer installs it automatically when it is idle. You can also install it now." : "You can install it now, or later in Settings, System, Firmware Updates."),
            "View Update", "Later", function() { ui.seeMod(v); ui.open("updates") })
        ask.other = function() { ui.seeMod(v) }
        ask.still = function() { return ui.modTime && ui.newMod === v }
    }
    function lookMod() { if (modRun.item) modRun.item.look() }
    // Reports about faults and use (m1d_report): off until the owner says yes. null: the printer does not have that part.
    // The question comes only after OK on the page of an update that is complete. The printer's own "asked" counts, so without an
    // answer (a print started) it comes again after the next update. Settings, System always has it too
    property var reports: null
    readonly property bool reportFits: online && ready
    onReportFitsChanged: if (!reportFits) reportPage = ""       // the page must not cover a problem
    property string reportPage: ""      // "ask": it opened by itself
    property bool reportDone: false     // answered here, or left after the printer did not take the answer: not again until the screen or an update restarts it
    property bool reportNext: false     // the page of an update was closed just now
    // Only this opens the question: a person touched OK on the page of an update that is complete
    function askReports() { reportDone = false; reportNext = true; lookReports() }
    function lookReports() { get("/server/m1d_report/status", function(r) { if (r !== null && r.sending !== undefined) { ui.reports = r; if (r.asked === true) ui.reportNext = false } else ui.reportTries++ }) }
    property int reportTries: 0
    // Send Logs is in m1d_report from version 9
    property bool hasLogs: false
    Timer { interval: 7000; running: ui.visible && ui.online && ui.reports !== null && !ui.hasLogs && ui.logTries < 5; repeat: true; triggeredOnStart: true
        onTriggered: { ui.logTries++; ui.get("/server/m1d_report/logs", function(r) { if (r && r.sending === true) ui.hasLogs = true }) } }
    property int logTries: 0
    Timer { interval: 5000; running: ui.visible && ui.online && ui.reports === null && ui.reportTries < 12; repeat: true; onTriggered: ui.lookReports() }
    // The question is open, and nothing is more important
    readonly property bool reportTime: reports !== null && reports.sending === true && reports.asked === false && !reportDone && calm && !modRuns
    onReportTimeChanged: { if (reportTime) reportShut.stop(); else if (reportPage === "ask") { if (elsewhere && !reportStops) reportShut.restart(); else reportPage = "" } }
    readonly property bool reportStops: !(bedState === "" || bedState === "idle") || dockCheck.state === "asking" || trouble !== "" || fullEnd !== null
    onReportStopsChanged: if (reportStops) { reportPage = ""; firstPage = "" }       // another question or a problem: at once
    // The light that comes back at a touch is a command too, and looks like work for a second: the page stays. Real work closes it
    Timer { id: reportShut; interval: 4000; onTriggered: if (!ui.reportTime && ui.reportPage === "ask") ui.reportPage = "" }
    readonly property bool reportOpens: reportNext && reportTime && !ask.visible
    onReportOpensChanged: if (reportOpens) Qt.callLater(function() { if (ui.reportOpens) { ui.reportNext = false; ui.reportPage = "ask" } })
    // The light after OK can take a second. After that the question waits for the next update
    Timer { interval: 4000; running: ui.reportNext; onTriggered: ui.reportNext = false }
    // The First Test after an install (test_run, version 4): the printer keeps the offer until a person starts or skips it.
    // A printer that had the upgrades before gets no offer. Tools, Self-Test always has the test
    readonly property var first: suite.first || ({ waiting: false, tests: [], seconds: 0 })
    readonly property bool hasFirst: first.tests.length > 1
    property string firstPage: ""       // "offer": it opened by itself. "open": from Self-Test
    property bool firstDone: false      // answered here: the printer can need a moment to know it
    readonly property bool firstFits: calm && !modRuns && reportPage === "" && !bedIntro && !reportStops
    onFirstFitsChanged: if (!firstFits && firstPage !== "") firstShut.restart(); else firstShut.stop()
    Timer { id: firstShut; interval: 4000; onTriggered: if (!ui.firstFits) ui.firstPage = "" }       // the light that comes back at a touch looks like work for a second
    Timer { interval: 2500; running: ui.first.waiting === true && !ui.firstDone && ui.firstPage === "" && ui.firstFits && ui.sub === "" && !ask.visible && !jobs.plan; onTriggered: { ui.firstPage = "offer"; ui.wake() } }
    function endFirst(start) {
        if (firstPage === "") return
        var offered = firstPage === "offer"
        firstPage = ""
        if (start) { jobs.runFirst(); firstDone = jobs.plan !== null }        // not started: the offer comes again
        else if (offered) { firstDone = true; qmlWebSocketClient.sendGcode("TEST_RUN FIRST=SKIP"); tell("You find it in Tools, Self-Test") }
    }
    Loader { id: modRun; anchors.fill: parent; source: "ModRun.qml" }        // by itself: a fault in it can't hide the pages
    Tip { id: tip }
    function tell(words) { tip.show(words) }
    MouseArea { anchors.fill: parent; onPressed: { mouse.accepted = false; ui.touchedAt = Date.now() / 1000 } }
    // The light went off by itself: the first touch brings it back, and still does what it does
    readonly property bool lightSlept: !!(s.everyday_options || {}).light_off
    property bool lightAsked: false
    onLightSleptChanged: lightAsked = false
    MouseArea {
        anchors.fill: parent; enabled: ui.lightSlept && !ui.lightAsked && ui.ready
        onPressed: { mouse.accepted = false; ui.lightAsked = true; qmlWebSocketClient.sendGcode("LIGHT_ON") }
    }
}
