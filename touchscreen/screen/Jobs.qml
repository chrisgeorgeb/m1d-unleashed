import QtQuick 2.12

// All calibrations (the printer uses the value) and checks (only a result), and the run of several of them.
// A run has two parts: Sovol's calibrations, which run in Sovol's own page (Calibrate.qml), and the jobs of the add-on
// test_run. Sovol's part ends with a restart of the printer software. The run is kept in the printer, so it goes on after it.
Item {
    id: jobs
    readonly property bool known: !!(qmlWebSocketParseProfiles.parseDeviceStatesProfile() || {}).probe_is_calibrated
    readonly property bool cameras: { var c = qmlWebSocketParseProfiles.parseSysConfigProfile() || {}; return !!c.cam1_connected && !!c.cam2_connected }
    property string open1: ""               // the job whose page is open
    readonly property var suite: ui.suite
    function suited(id) { return (suite.tests || []).filter(function(x) { return x.id === id })[0] || null }
    function lasts(n) { return n < 45 ? Math.round(n) + " s" : T.time(n) }
    function low(t) { return String(t).replace(/^(Today|Yesterday)/, function(x) { return x.toLowerCase() }) }

    // sovol: its number in Sovol's list, step: in Sovol's flow. join: it can be a part of a run. page: it has a page of its own
    // help: what it does and when a person needs it. last: its last result, "" if the printer has no date
    // due: a real reason to do it now, or "": a setting changed after it, another calibration made it wrong, or the printer
    // has no value and needs one. Never done is no reason: the printer then uses a good standard value. New shaper values are no
    // reason for Input Shaping: the vibration of the printer is the same
    readonly property var calibrations: {
        var c = ui.calibrated, noise = (ui.s.phase_correction || {}).last_job || {}, fan = ui.fanResult, fast = (ui.s.head_limit_test || {}).last || {}, sh = ui.shake
        var fanBad = !!fan && (fan.fault !== "" || fan.heads.some(function(h) { return h && !h.ok }))
        var shTime = ui.shakeTime, noiseGood = noise.time > 0 && noise.ok !== false && !noise.stopped && !(noise.check === true)
        function own(step) { return c["step" + step] > 0 ? T.when(c["step" + step]) : "" }
        return [
            { id: "sensor", name: "Bed Sensor", help: "Measures the distance between the bed and its sensor. Do this after you change the bed or the sensor", icon: "locate-fixed", seconds: 70, sovol: 0, step: 0, last: own(0), due: known ? "" : "The printer has no value",
              why: "Measures the distance from the sensor to the bed. The first layer needs this value.", again: "After you change the bed, the sensor or toolhead 0." },
            { id: "axes", name: "Axis Homing", help: "Finds the ends of the X, Y and Z axes. Do this after work on the belts or the frame", icon: "house", seconds: 40, sovol: 1, step: 2, last: own(2),
              why: "Finds the ends of X, Y and Z. All positions start from there.", again: "After you work on the belts or the frame." },
            { id: "motors", name: "X Carriage Alignment", help: "Matches the two X carriages, so that copies have the same size. Do this after you change an X belt", icon: "move", seconds: 475, sovol: 3, step: 4, last: own(4), off: cameras ? "" : "Needs both small cameras",
              why: "Measures the travel of both carriages. Copies then have the same size.", again: "After you change an X belt or an X motor.", note: ui.s.phase_correction ? "\"Motor Noise Cancellation\" is due after it." : "" },
            { id: "tips", name: "Toolhead Offsets", help: "Measures the position of each nozzle, so that colours line up. Do this after you change a nozzle", icon: "ruler", seconds: ui.runsTime(ui.runsWanted), sovol: 4, step: 5, last: own(5),
              why: "Measures the position of each nozzle. The colours then meet exactly.", again: "After you change a nozzle or a toolhead.", note: "First you clean the nozzles. The screen shows you how." },
            ui.s.align_print == null ? null : { id: "align", name: "Toolhead Alignment Test", help: "Prints two scales with each toolhead. They show if the colours line up", icon: "layers", seconds: 900, page: "align", alone: true, last: alignLast(), busy: ["read", "making", "printing"].indexOf(ui.alignTest) >= 0 },
            ui.hasShake ? { id: "shake", name: "Input Shaping", help: "Reduces ripples near the corners of a print. Do this after you change a belt or a toolhead", icon: "activity", seconds: (suited("shake") || {}).seconds || 540, page: "shake", last: shTime > 0 ? T.when(shTime) : "", bad: sh.state === "failed" ? "Failed" : "" }
              : { id: "shake", name: "Input Shaping", help: "Reduces ripples near the corners of a print. Do this after you change a belt or a toolhead", icon: "activity", seconds: 180, sovol: 2, step: 3, last: own(3), why: "Measures how the toolheads shake. Prints then have fewer ripples.", again: "After you change a belt, a fan or a toolhead." },
            !ui.s.phase_correction ? null : { id: "noise", name: "Motor Noise Cancellation", help: "Makes the X and Y motors quieter. Do this after X Carriage Alignment", icon: "refresh-cw", seconds: Math.max(240, noise.check !== true && noise.seconds || 0), last: noise.time > 0 ? T.when(noise.time) : "", bad: noise.time > 0 && noise.ok === false ? "Failed" : "",
              due: ui.noiseTest ? "A motor setting changed" : noise.time > 0 && c.step4 > noise.time && (ui.noise || {}).text === undefined ? "\"X Carriage Alignment\" ran after it" : "",
              why: "Measures the vibration of the X and Y motors and cancels it. Slow moves then make less noise.", again: "After \"X Carriage Alignment\", or after a change of the motor current.", command: "G28\nPHASE_CORRECTION_CALIBRATE QUICK=1" },
            !ui.hasFanTest ? null : { id: "fans", name: "Nozzle Fan Speed", help: "Keeps the fan noise low. Finds the lowest speed at which each nozzle fan turns", icon: "fan", seconds: 80, page: "fantest", last: fan ? (fanBad ? "Failed " : "") + (fanBad ? low(T.when(fan.time)) : T.when(fan.time)) : "", bad: fanBad ? "Failed " + low(T.when(fan.time)) : "" },
            !ui.hasFastest ? null : { id: "fastest", name: "Toolchange Swap Speed Test", help: "Finds the fastest safe speed for toolhead changes", icon: "gauge", seconds: 1500, page: "fastest", alone: true, last: fast.finished > 0 ? T.when(fast.finished) : "" },
            !ui.hasTest ? null : { id: "changes", name: "Toolhead Change Test", help: "Checks many toolhead changes at your speed. You choose how many", icon: "arrow-down-up", seconds: 970, page: "torture", alone: true, last: (ui.test.last || {}).finished > 0 ? T.when(ui.test.last.finished) : "", bad: (ui.test.last || {}).state === "failed" ? "Failed" : "" },
            ui.s.flow_test == null ? null : { id: "flow", name: "Flow and K Factor", help: "Prints a pattern to find the best values for a filament. Do this for each new filament", icon: "droplet", seconds: 1500, page: "flow", slicer: true, last: flowLast(), busy: ["pick", "making", "printing"].indexOf(ui.flowTest) >= 0 }
        ].filter(function(x) { return x !== null }).map(full1)
    }
    readonly property var checks: {
        var h = ui.test.last || {}, sel = result("selector"), heads = result("heads")
        // The few changes of the First Test are no Toolhead Change Test
        if (h.finished > 0 && !(heads.time > h.finished + 5) && Math.abs(result("each").time - h.finished) > 20) heads = { time: h.finished, state: h.state, text: "" }
        var sensors = [
            { id: "object", name: "Object Detection Test", help: "You put an object on the bed. The camera must see it", icon: "scan-search", why: "Tests if the printer sees an object on the bed. If it misses the object, the object goes in its model.", again: "After you move the camera or change the bed.", facts: [["eye", "You put an object on the bed"], ["info", "It can learn from a miss"]] },
            { id: "system", name: "System Test", help: "Boards, sensors, storage, network and camera", icon: "cpu", why: "Checks all parts that need no movement. A loose cable or a wrong sensor shows here first.", again: "After a stop in a print, or after work on the printer.", still: true, facts: [["move", "Nothing moves"]] },
            { id: "spin", name: "Fan Test", help: "Turns each fan and measures its speed", icon: "fan", why: "Finds a fan that is stopped or slow. A slow nozzle fan can block a nozzle.", again: "After a new noise, or after you clean a fan.", still: true },
            { id: "travel", name: "Axis Movement Test", help: "Moves X, Y and Z to their ends and checks for lost steps", icon: "move", why: "Moves each axis to its ends and homes again. The difference shows lost steps.", again: "After a layer shift, or after work on a belt." },
            { id: "height", name: "Bed Sensor Test", help: "Measures one point ten times", icon: "locate-fixed", why: "Ten measurements of one point must agree. The first layer needs this.", again: "After a bad first layer." }]
        var heat = { id: "heaters", name: "Heater Test", help: "Heats the bed and each nozzle and measures how fast", icon: "heater", why: "A slow heater can have a loose cable. This finds it before a print fails.", again: "After you change a nozzle, or after a heating error.", still: true, facts: [["thermometer", "The nozzles get hot"]] }
        // The order of the add-on: a person is needed at the start, and the nozzles are hot at the end
        return sensors.concat([
            !suited("selector") ? null : { id: "selector", name: "Filament Selector Test", help: "Finds the fastest safe speed of the filament selector", icon: "disc-3", seconds: 180, r: sel, why: "Moves to each AFS inlet, faster in each step. Toolhead changes can then use the last good speed.", again: "After a problem with a load.", still: true, facts: [["info", "Sets the speed of the selector only"]] },
            !ui.hasFirst ? null : { id: "first", name: "M1D Unleashed Initial Test", help: "A short check of the heater limits, homing, the filament selector and each toolhead", icon: "play", seconds: ui.first.seconds, alone: true, r: firstResult() },
            !ui.hasTest ? null : { id: "heads", name: "Toolhead Change Test", help: "Fetches and docks each toolhead", icon: "arrow-down-up", seconds: (suited("heads") || {}).seconds || 300, page: "torture", r: heads }, heat
        ]).filter(function(x) { return x !== null && (x.r !== undefined || suited(x.id) !== null) }).map(function(x) {
            if (x.r === undefined) { x.r = result(x.id); x.seconds = suited(x.id).seconds }
            var r = x.r, w = { passed: "Passed", check: "Look at this", failed: "Failed", stopped: "Stopped" }[r.state]
            x.last = r.time > 0 && w ? w + (r.state === "check" ? ", " : " ") + low(T.day(r.time)) : ""; x.when = x.last
            x.good = r.state === "passed"; x.bad = r.state === "failed" ? x.last : ""
            return full1(x)
        })
    }
    // The First Test after an install: ui.first.tests says which of these the printer has, in its order
    readonly property var firsts: !ui.hasFirst ? [] : [{ id: "limits", name: "Heater limits", need: "The printer must stop a heater that gets too hot" }, { id: "home", name: "Homing", need: "It must know where the toolhead and the bed are" }, { id: "selector", name: "Filament selector", need: "It must reach the filament of each toolhead" }, { id: "each", name: "Each toolhead", page: "torture", need: "Each one must lock on, and go back to its dock" }]
        .filter(function(x) { return ui.first.tests.indexOf(x.id) >= 0 }).map(function(x) { return full1(Object.assign({ seconds: (suited(x.id) || {}).seconds || 60, last: "" }, x)) })
    function firstResult() {
        var l = firsts.map(function(x) { return result(x.id) }).filter(function(r) { return r.time > 0 }), t = Math.max.apply(null, [0].concat(l.map(function(r) { return r.time })))
        if (!(result("each").time > 0) && !l.some(function(r) { return r.state === "failed" })) return { time: 0, state: "", text: "" }        // the selector test alone is no First Test
        return { time: t, state: ["failed", "check", "stopped"].filter(function(s) { return l.some(function(r) { return r.state === s }) })[0] || "passed", text: "" }
    }
    function runFirst() {
        if (ui.whyNot !== "" || plan || !firsts.length) return
        var keep = {}
        firsts.forEach(function(o) { keep[o.id] = { name: o.name, seconds: o.seconds } })
        put({ ids: firsts.map(function(o) { return o.id }), jobs: keep, many: false, cal: false, first: true, done: {}, stop: false })
        stageTo("tests")
    }
    function full1(x) { if (x.when === undefined) x.when = x.last && !x.busy && !x.bad ? "Done " + low(x.last) : ""; x.due = x.due || ""; x.bad = x.bad || ""; x.off = x.off || ""; x.page = x.page || ""; x.join = !x.alone && !x.slicer && !(x.off) && (x.sovol !== undefined || suited(x.id) !== null); return x }
    // The last result of a test of test_run. Version 2 of the add-on keeps one for each test, version 1 only the last run
    function result(id) {
        var own = ((ui.s.self_test || {}).results || {})[id], l = (suite.last || {})[id]
        if (own && !(l && l.time > own.time + 5)) return fitted(id, own)
        if (l) return fitted(id, l)
        var r = (suite.run || []).filter(function(x) { return x.id === id && x.state !== "left" && x.state !== "waiting" && x.state !== "running" })[0]
        return r ? fitted(id, { time: suite.finished || 0, state: r.state, text: r.text }) : { time: 0, state: "", text: "" }
    }
    // The two optional fans of the Fan Test. They have their own names only with a chamber heater. A fan that is not fitted is no result without one
    function fitted(id, r) {
        if (id !== "spin") return r
        var say = function(t) { return String(t || "").replace(/(auxiliary|exhaust) fan/gi, function(w, k) { var up = w.charAt(0) < "a", n = !ui.hasChamber ? "optional fan" : k.toLowerCase() === "exhaust" ? "exhaust fan" : "chamber fan"; return up ? n.charAt(0).toUpperCase() + n.slice(1) : n }) }
        var o = Object.assign({}, r, { text: say(r.text) })
        if (r.rows) o.rows = r.rows.filter(function(x) { return ui.hasChamber || x.value !== "Not fitted" }).map(function(x) { return Object.assign({}, x, { name: say(x.name) }) })
        return o
    }
    function alignLast() { return ui.alignTest === "read" ? ((ui.s.align_print.rows || []).length > 0 && ui.s.align_print.rows.every(function(r) { return r.read }) ? "Your result is ready" : "Take a photo of the print") : ui.alignTest === "making" || ui.alignTest === "printing" ? "The test prints now" : ((ui.s.align_print || {}).last || {}).time > 0 ? T.when(ui.s.align_print.last.time) : "" }
    function flowLast() {
        if (ui.flowTest === "pick") return "Touch the best " + (ui.flowNow.kind === "flow" ? "disc" : ui.flowNow.shape === "lines" ? "line" : "corner") + " of T" + ui.flowNow.head
        if (ui.flowTest === "making" || ui.flowTest === "printing") return "The pattern prints now"
        var f = null, k = null
        for (var i in ui.flowKept.fil) { var o = ui.flowKept.fil[i] || {}; if (o.flowResult && !(f && f.time >= o.flowResult.time)) f = o.flowResult; if (o.kResult && !(k && k.time >= o.kResult.time)) k = o.kResult }
        if (!f && !k) return ""
        return T.day(Math.max(f ? f.time : 0, k ? k.time : 0)) + ": " + (f ? "flow " + Number(f.v).toFixed(2) : "") + (f && k ? "    " : "") + (k ? "K " + Number(k.v).toFixed(3) : "")
    }
    // The values that the calibrations of Sovol found. The printer keeps only the newest ones, so the ones before them are kept here:
    // { motors, tips, sensor: { now: [numbers], old: [numbers] } }
    property var values: ({})
    property var curve: []                  // of the bed sensor, for its result
    property bool asks: false
    function readValues() {
        if (asks || !ui.ready) return
        asks = true
        ui.get("/server/database/item?namespace=m1d_screen", function(d) {
            var before = ((d || {}).value || {}).job_values || ({})
            ui.get("/printer/objects/query?configfile=settings", function(r) {
                asks = false
                var all = (((r || {}).status || {}).configfile || {}).settings
                if (!all) return
                var low = {}, now = {}, out = {}, news = false
                for (var k in all) low[k.toLowerCase()] = all[k]
                var x = low.stepper_x, y = low.dual_carriage, e = low["probe_eddy_current eddy"], h = low["temperature_probe eddy"], p = low.input_shaper
                if (x && y && x.rotation_distance > 0 && y.rotation_distance > 0) now.motors = [x.rotation_distance, y.rotation_distance]
                var t = []
                for (var n = 1; n < 7; n++) { var o = low["tool t" + n] || {}; t.push(o.gcode_x_offset, o.gcode_y_offset, o.gcode_z_offset) }
                if (t.every(function(v) { return typeof v === "number" })) now.tips = t
                var c = String((e || {}).calibrate || "").split(",").map(function(q) { return parseFloat(q) }).filter(function(q) { return !isNaN(q) })
                // The frequency falls with the height. The bars show how much of its change is left at 32 heights
                var w = String((e || {}).calibrate || "").split(",").map(function(q) { return q.split(":").map(Number) }).filter(function(q) { return q.length === 2 && q[0] >= 0 && q[1] > 0 })
                if (w.length > 1) { var a = w[0][1], z = w[w.length - 1][1], m = Math.min(32, w.length); curve = Array.apply(null, { length: m }).map(function(q, i) { var f = w[Math.round(i * (w.length - 1) / Math.max(1, m - 1))]; return { x: i / m, y: a === z ? 0 : Math.max(0, Math.min(1, (f[1] - z) / (a - z))) } }) } else curve = []
                if (c.length > 1) now.sensor = [c[0], c[c.length - 1], c.length, (h || {}).calibration_temp || 0]
                for (var i in now) {
                    var b = before[i] || {}, same = Array.isArray(b.now) && b.now.length === now[i].length && b.now.every(function(v, j) { return Math.abs(v - now[i][j]) < 0.00005 })
                    out[i] = same ? b : { now: now[i], old: b.now || null }
                    if (!same) news = true
                }
                if (p) out.shaper = { now: [p.shaper_type_x, p.shaper_freq_x, p.shaper_type_y, p.shaper_freq_y], old: null }
                values = out
                if (news && d) { var s = {}; for (var j in now) s[j] = out[j]; ui.post("/server/database/item", { namespace: "m1d_screen", key: "job_values", value: s }) }
            })
        })
    }
    Timer { interval: 12000; running: ui.ready && !ui.printing; onTriggered: jobs.readValues() }
    function sign(v, n, unit) { var t = Math.abs(v).toFixed(n); return (Number(t) === 0 ? "" : v > 0 ? "+" : "\u2212") + t + unit }
    // The rows of a self-test, the faults first. In the System Test each row has the name of its part, its group
    function sorted(l) { return ["failed", "check", ""].reduce(function(all, s) { return all.concat(l.filter(function(x) { return (x.state === "failed" || x.state === "check" ? x.state : "") === s })) }, []) }
    function groupsOf(rows) {
        var out = []
        rows.forEach(function(x) {
            var g = out.filter(function(y) { return y.name === (x.group || "") })[0]
            if (!g) { g = { name: x.group || "", rows: [], state: "passed" }; out.push(g) }
            g.rows.push(x)
            if (x.state === "failed" || (x.state === "check" && g.state !== "failed")) g.state = x.state
        })
        return out
    }
    // A stopped System Test: the last part that has values is not complete, and the parts after it were not done
    function halted(l) {
        var last = l[l.length - 1]
        if (last.state === "passed") last.state = "stopped"
        return ui.partNames.map(function(n) { return l.filter(function(g) { return g.name === n })[0] || { name: n, rows: [], state: "left" } })
    }
    // The last result of a job without a page of its own, for Results.qml. Null: the printer has none
    function shown(id) {
        var o = of(id), v = values[id], r = result(id), l
        if (!o) return null
        if (id === "motors" && v) {
            var off = function(d) { return 100 * (d - 39) / 39 }
            var most = Math.max.apply(null, [0.1].concat(v.now, v.old || []).map(function(d, i) { return i ? Math.abs(off(d)) : d }))
            most = Math.ceil(most * 10) / 10
            l = [["Carriage of toolhead 0", 0], ["Carriage of toolheads 1 to 6", 1]].map(function(x) { var d = v.now[x[1]]; return { name: x[0], sub: v.old ? "Before: " + sign(off(v.old[x[1]]), 2, "%") : "", share: off(d) / most, wide: true, mark: v.old ? off(v.old[x[1]]) / most : null, value: sign(off(d), 2, "%") } })
            var gap = 100 * Math.abs(v.now[0] - v.now[1]) / 39
            return { head: "Correction of the travel", side: "Bars: \u00b1" + most.toFixed(1) + "%", rows: l.concat([{ name: "Difference", share: gap / (2 * most), value: gap.toFixed(2) + "%" }]), foot: "Without this correction, copies differ by " + gap.toFixed(2) + " mm for each 100 mm." }
        }
        if (id === "tips" && v) {
            var far = Math.ceil(Math.max.apply(null, [0.5].concat(v.now, v.old || []).map(Math.abs)) * 2) / 2
            // The last result of several runs: how far they were apart
            // A newer calibration with one run, or a correction by hand, does not change that result: then it does not count
            var many = ((ui.offsetRuns || {}).last || {}), each = many.toolheads || {}
            var fits = many.runs > 1 && [1, 2, 3, 4, 5, 6].every(function(n) { var r = each["T" + n]; return !r || !r.value || [0, 1, 2].every(function(k) { return Math.abs(r.value[k] - v.now[n * 3 - 3 + k]) < 0.002 }) }), apart = fits ? each : {}
            return { head: fits ? "Middle of " + many.runs + " runs, distance from toolhead 0 in mm" : "Distance from toolhead 0 in mm", side: (v.old ? "Thin line: before    " : "") + "Bars: \u00b1" + far + " mm", foot: "",
                rows: [0, 1, 2, 3, 4, 5].map(function(i) { return { name: "Toolhead " + (i + 1), sub: apart["T" + (i + 1)] ? "Runs: \u00b1" + (Math.max.apply(null, apart["T" + (i + 1)].spread) / 2).toFixed(2) : "", cells: [0, 1, 2].map(function(k) { var d = v.now[i * 3 + k]; return { share: d / far, wide: true, mark: v.old ? v.old[i * 3 + k] / far : null, value: ["X ", "Y ", "Z "][k] + sign(d, 2, "") } }) } }) }
        }
        if (id === "sensor" && v) return { head: "Signal of the bed sensor at each height", curve: curve, ends: [v.now[0].toFixed(2) + " mm from the bed", v.now[1].toFixed(2) + " mm"], rows: [{ name: "Heights measured", value: v.now[2] + "" }].concat(v.now[3] > 0 ? [{ name: "Temperature of the sensor", value: Math.round(v.now[3]) + "\u00b0" }] : []), foot: "The printer uses this result for the first layer and the bed mesh." }
        if (id === "shake" && values.shaper) { var s = values.shaper.now; return { head: "The setting that the printer uses", rows: [{ name: "Left to right", sub: String(s[0] || "").toUpperCase(), value: Number(s[1]).toFixed(1) + " Hz" }, { name: "Front to back", sub: String(s[2] || "").toUpperCase(), value: Number(s[3]).toFixed(1) + " Hz" }], foot: "" } }
        if (id === "noise") {
            var j = (ui.s.phase_correction || {}).last_job || {}
            if (!(j.time > 0)) return null
            l = (j.parts || []).map(function(x) { return { name: x.part, share: Math.max(0, x.less) / 100, value: x.less == null ? "" : Math.abs(x.less) + "%", note: x.less > 0 ? "Less" : x.less < 0 ? "More" : "The same", tint: x.less > 0 ? T.ok : T.hot } })
            return { head: "Vibration of the motors", side: "Longer is better", rows: l.length ? l : [{ name: "Result", value: j.stopped ? "Stopped" : j.ok === false ? "Failed" : "Finished" }], foot: String(j.reason || j.text || ""), bad: j.ok === false }
        }
        if (id === "axes" && o.last !== "") return { head: "", rows: ["X axis", "Y axis", "Z axis"].map(function(x) { return { name: x, good: true, value: "Passed" } }), foot: "The printer keeps no number for this calibration." }
        // Each speed of the test, and which one the printer now uses
        if (id === "selector" && (r.state === "passed" || r.state === "failed") && (r.rows || []).length) return { head: "Position after 31 moves at each speed", rows: r.rows.map(function(x) { return { name: x.name, good: x.state === "passed", value: x.value, tint: x.state === "limit" ? (r.state === "failed" ? T.bad : T.hot) : x.state === "left" ? T.muted : undefined } }), foot: ui.selectorWords(r), bad: r.state === "failed" }
        if (id === "selector" && r.state === "passed") return { head: "Position of each AFS inlet", rows: [1, 2, 3, 4, 5, 6].map(function(n) { return { name: "Inlet " + n, good: true, value: "Correct" } }), foot: "" }
        if (r.time > 0 && r.rows && r.rows.length) return { head: "What the test found", foot: r.state === "passed" ? "" : T.sentence(r.text), bad: r.state === "failed", groups: id === "system" && r.state === "stopped" ? halted(groupsOf(r.rows)) : groupsOf(r.rows) }
        if (r.time > 0) return { head: "", rows: [{ name: "Result", value: { passed: "Passed", check: "Look at this", failed: "Failed", stopped: "Stopped" }[r.state] || "Finished" }], foot: r.text ? r.text + (/[.!]$/.test(r.text) ? "" : ".") : "", bad: r.state === "failed" }
        return null
    }
    readonly property var pictures: ({ sensor: "sensor", axes: "home", motors: "ruler", tips: "tips", shake: "shake", noise: "x1", selector: "selector", object: "camera", system: "system", spin: "fan", travel: "home", height: "sensor", heaters: "warm" })
    readonly property var dues: calibrations.filter(function(x) { return x.due !== "" })
    function of(id) { return firsts.filter(function(x) { return plan && plan.first && x.id === id })[0] || calibrations.concat(checks).filter(function(x) { return x.id === id })[0] || null }
    function show(x) { if (x.id === "first") { ui.firstPage = "open"; return } ui.detail = true; if (x.page) ui.open(x.page); else { open1 = x.id; ui.open("jobinfo") } }
    // Toolhead Offsets after another calibration: the axes are homed and the bed is level already
    // Several runs come after a restart of the printer software: then it homes again
    function soon(ids) { return ui.runsWanted < 2 && ids.indexOf("tips") >= 0 && (ids.indexOf("axes") >= 0 || ids.indexOf("motors") >= 0) ? ui.tipHomes : 0 }
    function sum(l) { var n = -soon(l.map(function(x) { return x.id })); l.forEach(function(x) { n += x.seconds }); return n }
    // The fan test waits until all nozzles are below 55 degrees. Measured: about 3.5 min from 220 degrees, for toolhead 0 and for a docked one
    function coolFrom(t) { return t > 55 ? Math.round(120 * Math.log((t - 22) / 33)) : 0 }
    readonly property real hottest: Math.max.apply(null, [0].concat(ui.heads.map(function(h) { return h.temperature || 0 })))
    function cools(ids) { return ids.indexOf("fans") < 0 || ids.indexOf("tips") >= 0 ? 0 : coolFrom(hottest) }     // the offsets take longer than the nozzles need to cool down
    function total(l) { return sum(l) + cools(l.map(function(x) { return x.id })) }

    // ---- The run: { ids, cal, stage: "sovol", "restart" or "tests", done: { id: { state, text } }, stop, time }
    property var plan: null
    property bool launched: false           // Sovol's part got its list
    property bool began: false              // it moves
    property bool down: false               // the restart was seen
    property bool sent: false
    property bool seen: false               // test_run has started
    property bool cooling: false
    property bool hold: false               // the screen program restarted, so a person must say that the bed is empty
    property bool back: false               // it restarted while the tests ran
    property string step1: ""               // the step of Sovol that runs, or ran last
    property int ticks: 0
    readonly property var sovols: plan ? plan.ids.filter(function(i) { var o = kept(i); return !!o && o.sovol !== undefined && !(plan.many && i === "tips") }) : []
    readonly property var others: plan ? plan.ids.filter(function(i) { return sovols.indexOf(i) < 0 && !(plan.many && i === "tips") }) : []
    // Toolhead Offsets in several runs is a stage of its own, "runs": the printer's part does it, and not Sovol's list of steps
    readonly property bool runsOn: !!plan && plan.stage === "runs" && sent && (ui.offsetRuns || {}).state !== "choose"
    property var redo: []                   // the toolheads that are measured again
    property bool oldStay: false            // a person kept the offsets from before
    readonly property bool runsLeft: !!plan && plan.many === true && !plan.done.tips
    // As it was at the start: while the printer software restarts, the add-ons and their times are not there
    function kept(i) { return (plan && plan.jobs || {})[i] || of(i) }
    readonly property int restartTime: 32       // seconds, from the save until the first test
    function put(o) { plan = o ? Object.assign({}, plan || {}, o, { time: Date.now() / 1000 }) : null; Qt.callLater(save) }
    // One message for all changes of a moment, as two can arrive in the wrong order
    function save() { ui.post("/server/database/item", { namespace: "m1d_screen", key: "calibration_run", value: plan || ({}) }) }
    function stageTo(n) { ticks = 0; down = false; sent = false; seen = false; cooling = false; back = false; hold = false; put({ stage: n, sent: 0 }) }
    function run(list) {
        var ids = list.map(function(x) { return x.id }), cal = calibrations.some(function(x) { return x.id === ids[0] }), own = list.some(function(x) { return x.sovol !== undefined })
        // The bed sensor comes first if it was never measured
        if (own && !known && ids.indexOf("sensor") < 0) { ids = ["sensor"].concat(ids); list = [of("sensor")].concat(list) }
        // The printer keeps its own order: first Sovol's steps, then the order of test_run
        var order = (suite.tests || []).map(function(x) { return x.id }), place = function(i) { return of(i).sovol !== undefined ? of(i).sovol : 100 + order.indexOf(i) }
        ids.sort(function(a, b) { return place(a) - place(b) })
        var go = function() {
            if (ui.whyNot !== "") return
            // A job that test_run does not know runs alone, with its own command
            if (!own && !list[0].join) { qmlWebSocketClient.sendGcode(list[0].command); return }
            jobs.launched = false; jobs.began = false; jobs.step1 = ""
            jobs.plan = null
            var keep = {}
            ids.forEach(function(i) { var o = of(i); keep[i] = { name: o.name, seconds: o.seconds - (i === "tips" ? soon(ids) : 0) }; if (o.sovol !== undefined) keep[i].sovol = o.sovol })
            jobs.put({ ids: ids, jobs: keep, many: ids.indexOf("tips") >= 0 && ui.runsWanted > 1, cal: cal, done: {}, stop: false }); jobs.oldStay = false; jobs.redo = []
            jobs.stageTo(!own ? "tests" : jobs.sovols.length ? "sovol" : "runs")
            if (own) { ui.calibrationFrom = "tools"; ui.go(4, 42) }
        }
        if (ids.indexOf("tips") >= 0) { go(); return }         // the page about the nozzles asks
        var moves = ids.some(function(i) { return i !== "fans" && !of(i).still }), heats = ids.indexOf("heaters") >= 0, person = ids.indexOf("object") >= 0
        ask.show(moves ? "Is the bed empty?" : "Start?", (moves ? "The printer moves for about " : ids.every(function(i) { return i === "fans" || i === "spin" }) ? "The fans go fast and slow for about " : "This takes about ") + lasts(total(list)) + ". " + (person ? "Stay here at the start. " : "") + (heats ? "The nozzles get hot. " : "") + (ids.indexOf("shake") >= 0 || ids.indexOf("noise") >= 0 ? "This is loud. " : "") + (cal ? "The printer then uses the new values." : "No setting changes."), "Start", "Cancel", go)
    }
    // After a restart of the screen program
    function resume(v) {
        if (plan || !v || !v.ids || !v.ids.length || !(Date.now() / 1000 - v.time < 1800)) return
        if (v.stage !== "restart" && v.stage !== "tests") return
        plan = v; down = v.stage === "restart"; sent = seen = back = v.stage === "tests" && v.sent > 0; hold = !sent && !v.stop
    }
    // Sovol says that all its steps are done. It saves now, and restarts the printer software
    function sovolDone(skipped) {
        var d = Object.assign({}, plan.done)
        sovols.forEach(function(i) { d[i] = { state: skipped.indexOf(kept(i).name) >= 0 ? "left" : "passed", text: "" } })
        put({ done: d })
        if ((others.length || runsLeft) && !plan.stop) stageTo("restart")
        else end("The printer software restarts now to save the result")
    }
    // A print or an error ended the run: the result page tells what was done when the printer is free again
    property var broke: null
    function whatIsDone() {
        var p = plan, d = Object.assign({}, p.done)
        if (p.stage === "sovol") ((ui.calNow || {}).list || []).forEach(function(x) { var i = sovols.filter(function(k) { return kept(k).name === x.name })[0]; if (i && x.state === "done") d[i] = { state: "passed", text: "" } })
        else if (p.stage === "tests" && seen && (!back || suite.running || suite.finished > p.sent)) (suite.run || []).forEach(function(x) { if (others.indexOf(x.id) >= 0 && ["passed", "check", "failed"].indexOf(x.state) >= 0) d[x.id] = { state: x.state, text: x.text } })
        return Object.assign({}, p, { done: d })
    }
    Timer {
        interval: 1000; repeat: true; running: jobs.broke !== null
        onTriggered: {
            if (jobs.plan) { jobs.broke = null; return }          // a new run began
            if (!jobs.quiet || ask.visible || ui.fullEnd) return
            var b = jobs.broke
            jobs.broke = null; jobs.plan = b.plan; jobs.end(b.why)
        }
    }
    function drop() { put(null); leave() }
    // Cancel on the page about the nozzles: nothing has started yet
    function quits() { if (plan && (plan.stage === "sovol" && !began || plan.stage === "runs" && !sent) && launched) drop() }
    function leave() { if (ui.page === 42) ui.toTools("calibrate"); else if (ui.sub === "") ui.open("tools") }
    function end(why, bad) {
        if (!plan) return
        var p = plan, d = Object.assign({}, p.done), page = "", names = [], look = [], go = function() { if (!p.first) jobs.leave() }        // the First Test started on the page that is still there
        // Cancel on the page of a test itself, for example "Put An Object On The Bed", is a Cancel too
        if (p.stage === "tests" && !p.stop && suite.finished > p.sent && suite.why === "you stopped it") p = Object.assign({}, p, { stop: true })
        p.ids.forEach(function(i) { if (!d[i]) { d[i] = { state: bad && bad !== true ? (i === bad ? "failed" : "left") : "left", text: "" } } })
        p.ids.forEach(function(i) { var o = of(i); if (!o) return; if (d[i].state === "failed") names.push(o.name); if (d[i].state === "check") look.push(o.name) })
        // The text and the page are of the same test: of the first one that failed, else of the first one to look at
        var worst = ["failed", "check"].map(function(w) { return p.ids.filter(function(i) { return d[i].state === w && of(i) })[0] }).filter(function(i) { return i })[0] || ""
        if (worst) page = of(worst).page || ""
        var failed = names.length > 0 || !!bad, cal = p.cal, one = p.ids.length === 1 ? of(p.ids[0]) : null
        var text = worst ? d[worst].text || "" : ""
        var lines = p.ids.map(function(i) { return line(i, d[i], cal) })
        // A test that was left out says why: the first one is enough
        var out = p.ids.filter(function(i) { return d[i].state === "left" && /^Left out, /.test(d[i].text || "") && of(i) })
        if (out.length && text) text += ". " + (out.length === 1 ? of(out[0]).name : out.length + " tests") + (out.length === 1 ? " was" : " were") + " left out" + (worst === "home" || worst === "limits" ? " for this reason" : d[out[0]].text.slice(8))
        put(null)
        // Nobody cancelled it here, but not all of it was done
        var short1 = !failed && !p.stop && p.ids.some(function(i) { return d[i].state === "left" || d[i].state === "stopped" })
        // What ended it, when nobody touched Cancel: for example a question without an answer
        var ender = short1 ? p.ids.map(function(i) { return d[i] }).filter(function(x) { return x.state === "stopped" && x.text && !/^you stopped/i.test(x.text) })[0] : null
        if (p.stop && !failed && !look.length && !p.ids.some(function(i) { return d[i].state === "passed" })) { go(); return }
        // The speeds of the selector test, and a button for a faster one
        var sel = d.selector && p.ids.indexOf("selector") >= 0 && (d.selector.state === "passed" || d.selector.state === "failed") ? d.selector : null, speeds = sel && one ? result("selector").rows || [] : []
        if (speeds.length) { lines = speeds.map(function(x) { return { name: x.name, state: x.state === "passed" ? "done" : "", side: x.state === "limit" ? (sel.state === "failed" ? "Failed" : "Too fast") : x.state === "left" ? "Not tested" : "", tint: x.state === "limit" ? (sel.state === "failed" ? T.bad : T.hot) : "" } }); text = ui.selectorWords({ state: sel.state, text: sel.text, rows: speeds }) }
        ui.fullEnd = { offer: !!one && !!sel && !failed && !look.length && !short1, title: p.first ? "M1D Unleashed Initial Test" : one ? one.name : cal ? "Calibrate" : "Self-Test", line: failed ? "Failed" : look.length ? "Look at " + look.join(", ") : p.stop ? "Cancelled" : short1 ? "Not finished" : cal ? "Finished" : "Passed", how: failed ? "bad" : look.length || short1 ? "hot" : p.stop ? "" : "good",
            why: text && p.first && page ? text + ". Touch OK to see what to do." : text || (failed && names.length && !why ? names.join(", ") + " failed" : "") || why || (p.stop && !failed ? "The rest was not done" : short1 ? (ender ? ender.text : "Not all of it was done") + ". You can start it again." : "") || (p.first ? "Your printer is ready. Print something small first, and stay beside it." : cal ? "The printer uses the new values" : one && d[p.ids[0]].text || "No problem found"),
            list: one && one.id === "system" && d.system.state !== "stopped" && d.system.state !== "left" ? groupsOf(result("system").rows || []).map(function(g) { return ui.partLine(g) }) : lines, figures: [], page: page, leave: go,
            values: ["selector", "shake"].filter(function(k) { return !(one && k === "selector") && d[k] && ["passed", "check"].indexOf(d[k].state) >= 0 && ui.ownValue(k) !== null }) }
    }
    function line(i, r, cal) { return { name: (of(i) || { name: i }).name, state: r.state === "passed" ? "done" : "", side: { passed: cal === false ? "Passed" : "", check: "Look", failed: "Failed", stopped: "Stopped", left: "Not done" }[r.state] || "", tint: r.state === "failed" ? T.bad : r.state === "check" ? T.hot : "" } }
    Timer { interval: 1000; repeat: true; running: jobs.plan !== null; onTriggered: jobs.tick() }
    // As soon as the page is there, so that no empty page shows between Start and the first page
    function begins() {
        if (launched || !plan || plan.stage !== "sovol" && plan.stage !== "runs" || plan.stop || hold || !ui.calibration) return
        launched = true; ticks = 0
        var go = function() { runner.launch(sovols.map(function(i) { return kept(i).sovol }), total(plan.ids.map(kept))) }
        if (!plan.many) { go(); return }
        // The nozzles are clean for all that follows
        runner.clean(total(plan.ids.map(kept)), function() { if (jobs.plan && jobs.plan.stage === "sovol") go(); else jobs.sendRuns() })
    }
    function sendRuns() { if (!plan || plan.stop || sent) return; sent = true; seen = false; down = false; ticks = 0; put({ sent: Date.now() / 1000, was: lastRuns() }); qmlWebSocketClient.sendGcode("TOOLHEAD_OFFSETS") }
    // The runs are over. The printer keeps the last result over its restart. After a stop in the middle that is still the older one
    function lastRuns() { return JSON.stringify((ui.offsetRuns || {}).last || {}) }
    function runsDone() {
        var ok = ((ui.offsetRuns || {}).last || {}).runs > 1 && lastRuns() !== plan.was, d = Object.assign({}, plan.done)
        d.tips = { state: ok ? "passed" : oldStay ? "left" : "failed", text: "" }
        if (ok) ui.noteCalibrated([5])
        put({ done: d })
        if (others.length && !plan.stop && (ok || oldStay)) stageTo("tests")
        else end(ok ? "" : oldStay ? "The offsets from before stay in use" : "The measurement did not finish. The offsets from before stay in use")
    }
    Timer { interval: 150; repeat: true; running: !!jobs.plan && (jobs.plan.stage === "sovol" || jobs.plan.stage === "runs") && !jobs.launched && !jobs.hold; onTriggered: { var h = (ui.s.webhooks || {}).state; if (h !== "shutdown" && h !== "error" && !ui.printing && !jobs.plan.stop) jobs.begins() } }
    readonly property bool quiet: ui.ready && ui.free && !ui.busy && !ui.printing && !ui.calibrating && !ui.homingNow && (ui.s.idle_timeout || {}).state !== "Printing"
    function tick() {
        var p = plan, hook = (ui.s.webhooks || {}).state
        if (!p) return
        ticks++
        // The page of the error tells what happened. A print that somebody started is more important
        if (hook === "shutdown" || hook === "error" || ui.printing) { broke = { plan: whatIsDone(), why: ui.printing ? "A print started, so the rest was not done" : "The printer had an error, so the rest was not done" }; put(null); return }
        if (hold) {
            if (p.stop) { end(); return }
            if (quiet && !ask.visible) {
                var toDo = plan.ids.filter(function(i) { return !plan.done[i] })
                ask.show("Is the bed empty?", "The screen restarted. " + toDo.map(function(i) { return kept(i).name }).join(", ").replace(/, ([^,]*)$/, " and $1") + (toDo.length > 1 ? " are" : " is") + " not done yet. The printer can move.", "Continue", "Cancel", function() { jobs.ticks = 0; jobs.hold = false })
                ask.other = function() { jobs.hold = false; jobs.put({ stop: true }) }
            }
            return
        }
        if (p.stage === "sovol") {
            var on1 = ((ui.calNow || {}).list || []).filter(function(x) { return x.state === "now" })[0]
            if (on1) step1 = (sovols.filter(function(i) { return kept(i).name === on1.name })[0]) || step1
            if (!launched) { if (p.stop) drop(); else if (ui.calibration) begins(); else if (ticks > 20) end("The calibration did not start", true) }
            else if (!began) { if (ui.calibrating) began = true; else if (nozzles.visible || ask.visible) ticks = 0; else if (ticks > 4) drop() }
            else if (ui.calibrating) ticks = 0
            else if (ticks > 5) end("The calibration stopped before its end", step1 || true)
        } else if (p.stage === "runs") {
            var r = (ui.offsetRuns || {}).state
            if (!launched) { if (p.stop) drop(); else if (ui.calibration) begins(); else if (ticks > 20) end("The calibration did not start", true) }
            else if (!sent) { if (p.stop) end(); else if (nozzles.visible || ask.visible) ticks = 0; else if (ticks > 4) drop() }
            else if (!ui.ready) { down = true; ticks = 0 }
            else if (r === "measuring" || r === "choose") { seen = true; ticks = 0 }
            else if (seen || down) { if (!quiet) ticks = Math.min(ticks, 4); else if (ticks > 4) runsDone() }
            else if (ticks > 20) end("The calibration did not start", true)
        } else if (p.stage === "restart") {
            if (p.stop) { end(); return }
            if (!ui.ready) { down = true; ticks = 0 } else if (!quiet) ticks = Math.min(ticks, down ? 0 : ticks)
            if (ui.ready && quiet && ticks >= (down ? 6 : 45)) { if (runsLeft) { stageTo("runs"); launched = true; sendRuns() } else stageTo("tests") }
        } else {
            if (seen) {
                if (suite.running) { ticks = 0; return }
                if (ticks < 2 || !ui.ready) return
                var d = Object.assign({}, p.done), l = {}
                // After a restart of the screen program the results can be from an earlier run
                if (!back || suite.finished > p.sent) (suite.run || []).forEach(function(r) { l[r.id] = r })
                others.forEach(function(i) { d[i] = l[i] ? { state: l[i].state, text: l[i].text } : { state: "left", text: "" } })
                put({ done: d }); end(); return
            }
            if (suite.running) { seen = true; return }
            if (p.stop) { end(); return }
            // The fan test needs cold heads
            if (!sent && others.indexOf("fans") >= 0 && ui.heads.some(function(h) { return h.temperature > 55 })) { if (!cooling) { cooling = true; qmlWebSocketClient.sendGcode("TURN_OFF_HEATERS") } ticks = 0; return }
            cooling = false
            if (!sent) { if (ui.ready) { sent = true; ticks = 0; put({ sent: Date.now() / 1000 }); qmlWebSocketClient.sendGcode("TEST_RUN TESTS=" + others.join(",")) } }
            else if (ticks > 20) end("The printer did not start the tests", true)
        }
    }
    function askStop() {
        var sovol = plan.stage === "sovol" || plan.stage === "runs"
        ask.sure("Cancel?", sovol ? "A step cannot be stopped half way, because a toolhead may be in the gripper. This one finishes, the rest is left out, and what is done is saved."
                                  : "The present job ends as soon as it can. The rest is left out.", sovol ? "Cancel the rest" : "Cancel it", "Continue", function() {
            jobs.halt()
        }, function() { return !!jobs.plan && !jobs.plan.stop })
    }
    function halt() {
        if (!jobs.plan) return
        if (jobs.plan.stage === "sovol") runner.skip()
        if (jobs.plan.stage === "tests" && jobs.sent) { ui.post("/printer/test_run/stop", {}); if ((ui.job || {}).stop) ui.post("/printer/" + String(ui.job.stop).replace(/^\/?(printer\/)?/, ""), {}) }
        jobs.put({ stop: true })
    }
    readonly property var arts: ({ fans: "fan", noise: "x1", shake: "shake", camera: "camera", selector: "selector", heads: "heads", object: "camera", system: "system", spin: "fan", travel: "home", height: "sensor", heaters: "warm", limits: "warm", home: "home", each: "heads" })
    // For the full screen page
    readonly property var full: {
        var p = plan, c = ui.calNow, t = ui.trialOne, j = ui.job
        if (!p) return null
        if (p.stage === "runs" && ((ui.offsetRuns || {}).state === "choose" || !sent)) return null
        if (p.stage === "runs" && !c) c = { line: down ? "Restarting the printer software" : "Getting ready", list: [], percent: 0, left: 0, art: "home", nth: -1 }
        if (p.stage === "sovol" && !c) {
            // The page about the nozzles comes first, or Sovol's page still opens
            if (p.stop || began || p.ids.indexOf("tips") >= 0 || ask.visible) return null
            c = { line: "Getting ready", list: [], percent: 0, left: 0, art: "home", nth: -1 }
        }
        var hook = (ui.s.webhooks || {}).state
        if (hook === "shutdown" || hook === "error") return null
        var steps = p.stage === "sovol" || p.stage === "runs"          // the page of the calibrations says how far it is
        var r = {}, at = "", all = 0, past = 0, share = 0, left = 0
        if (steps) (c.list || []).forEach(function(x) { r[x.name] = x })
        ;(p.stage === "tests" && seen ? suite.run || [] : []).forEach(function(x) { r[x.id] = x })
        var list = p.ids.map(function(i) {
            var o = kept(i) || { name: i, seconds: 60 }, d = p.done[i], x = steps ? r[o.name] : r[i], now = false
            all += o.seconds
            if (steps && x && o.sovol !== undefined) { if (x.state === "done") d = { state: "passed" }; else if (x.side === "Left out") d = { state: "left" }; else now = x.state === "now" }
            else if (p.stage === "tests" && x) { now = x.state === "running"; if (!now && x.state !== "waiting") d = x }
            if (now) { at = o.name; share = steps ? 0 : ui.selfTest.active ? ui.selfTest.part || 0 : t && t.percent > 0 ? t.percent / 100 : j && j.share > 0 ? j.share : 0; past += o.seconds * share }
            else if (d) past += o.seconds
            else if (!p.stop) left += o.seconds
            return d ? line(i, d, p.cal) : { name: o.name, state: now ? "now" : "", side: now ? "Now" : p.stop ? "Not done" : lasts(o.seconds) }
        })
        // The next job to come, or the last one if all are done
        var next = p.ids.filter(function(i) { return !p.done[i] && !(p.stage === "tests" && r[i] && r[i].state !== "waiting" && r[i].state !== "running") })[0]
        var over = p.stage === "tests" && seen && next === undefined
        var said = hold ? "The screen restarted" : steps ? String(c.line).replace(at + ": ", "") : p.stage === "restart" ? "Restarting the printer software" : cooling ? "The toolheads cool down" : ui.selfTest.active && ui.selfTest.line ? ui.selfTest.line : t ? t.line : j ? j.part || j.line : over ? "Finishing" : "Getting ready"
        var n = 0
        list.forEach(function(x, i) { if (x.state === "now") n = i + 1 })
        var inner = 0       // the part of the System Test, if it runs alone
        if (p.ids.length === 1) ui.testParts.forEach(function(x, i) { if (x.state === "now") inner = i + 1 })
        // Sovol's page counts the time of its own steps
        if (p.stage === "sovol") { var own = 0; sovols.forEach(function(i) { own += kept(i).seconds }); past = own * c.percent / 100; left = (c.left || own) + (p.stop || !others.length ? 0 : sum(others.map(kept)) + restartTime + cools(p.ids)) + (p.many && !p.stop ? kept("tips").seconds + restartTime : 0) }
        else if (p.stage === "runs") { past = Math.max(0, past) + kept("tips").seconds * c.percent / 100; left += c.left || kept("tips").seconds }
        else if (p.stage === "tests" && seen) {
            // The printer's part has its own times for the tests: with ours the number does not jump when the tests begin
            var more = 0
            ;(suite.run || []).forEach(function(x) { var w = suited(x.id), k = kept(x.id); if (w && k && (x.state === "running" || x.state === "waiting")) more += w.seconds - k.seconds })
            left = Math.max((suite.seconds_left || 0) - more, left)       // never less than the jobs that still wait in the list
        }
        else if (!p.stop) {
            if (!p.done.fans && !p.many) left += cools(others)
            if (p.stage === "restart") left += Math.max(5, restartTime - Math.max(0, ui.clockNow - p.time))
        }
        return { id: "plan", first: p.first === true, again: steps && c.again === true, title: p.first ? "M1D Unleashed Initial Test" : p.ids.length === 1 ? list[0].name : p.cal ? "Calibrate" : "Self-Test", line: at !== "" && p.ids.length > 1 && said !== at ? at + ": " + said.replace(/^[A-Z](?=[a-z])/, function(x) { return x.toLowerCase() }) : said, step: steps && c.runs > 1 && p.ids.length === 1 ? "Run " + c.run + " of " + c.runs : inner ? "Step " + inner + " of " + ui.testParts.length : n ? (p.cal ? "Step " : "Test ") + n + " of " + p.ids.length : "",
            percent: all ? Math.min(99, 100 * past / all) : 0, left: left, art: ui.homingOn ? "home" : steps ? c.art : p.stage === "restart" ? "home" : cooling ? "cool" : j && !t ? j.picture || "x1" : ui.trialArt || arts[next || p.ids[p.ids.length - 1]] || "any", nth: steps ? c.nth : -1, still: p.stage === "restart",
            list: p.ids.length > 1 ? list : ui.testParts.length ? ui.testParts : steps ? c.parts || [] : t && t.id === "selector" ? t.list : t && t.id === "shake" ? ui.shakeSteps : j && !t ? ui.jobList(j) : [], figures: t && p.ids.length === 1 ? t.figures : [],
            risky: p.stage === "tests" && ui.suiteMoves, stopping: p.stop, after: steps ? "Stops after this step" : "Stopping", cancel: p.stop || (steps && runner.at < 0) ? null : steps && p.ids.length === 1 ? ui.askHalt : askStop }
    }
}
