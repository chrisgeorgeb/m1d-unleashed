import QtQuick 2.12

// Runs Sovol's calibrations, in Sovol's own page behind this one, and says how far they are. Jobs.qml starts it
Item {
    id: page
    readonly property var sovol: ui.calibration
    readonly property bool on: !!sovol && sovol.start_calibration || jobs.runsOn          // jobs.runsOn: Toolhead Offsets in several runs
    readonly property bool known: !!(qmlWebSocketParseProfiles.parseDeviceStatesProfile() || {}).probe_is_calibrated
    // Sovol's number, name, minutes, what it does, and its step in Sovol's list
    readonly property var all: [
        [0, "Bed Sensor", 2, "How far away the bed is", 0], [1, "Axis Homing", 1, "Checks X, Y and Z", 2],
        [2, "Input Shaping", 3, "Reduces ripples in prints", 3], [3, "X Carriage Alignment", 9, "Matches both carriages", 4],
        [4, "Toolhead Offsets", 14, "Where each nozzle sits", 5], [5, "Bed Mesh", 4, "High and low spots", 6]]
    property var chosen: []
    readonly property var picks: known || chosen.indexOf(0) >= 0 ? chosen : [0].concat(chosen)      // the bed sensor comes first if it was never done
    // How long a step takes: the same number as on the page that starts it
    function secs(a) { var c = jobs.calibrations.filter(function(x) { return x.sovol === a[0] })[0]; return (c ? c.seconds : a[2] * 60) - (a[0] === 4 && tipSoon ? ui.tipHomes : 0) }
    property int step: -1
    property real began: 0          // when this step started, and how long each one before it took
    property var took: ({})
    property real tick: Date.now() / 1000
    property var skipped: []
    readonly property var list: all.filter(function(a) { return picks.indexOf(a[0]) >= 0 || skipped.indexOf(a[0]) >= 0 })
    readonly property int at: { for (var i = 0; i < list.length; i++) if (list[i][4] === step) return i; return -1 }
    readonly property var cur: at >= 0 ? list[at] : null
    readonly property real gone: began > 0 ? Math.max(0, tick - began) : 0
    // Seconds that are left of this step, and of all
    readonly property real stepLeft: !cur ? 0 : step === 5 ? tipLeft : Math.max(gone < secs(cur) ? 10 : 3, secs(cur) - gone)
    readonly property real remaining: { var m = 0; for (var i = Math.max(0, at); i < list.length; i++) if (skipped.indexOf(list[i][0]) < 0) m += i === at ? stepLeft : secs(list[i]); return m }
    property real most: 0           // the percentage never goes back
    readonly property bool canSkip: { if (!on || skipped.length || at < 0) return false; return at < list.length - 1 }
    Timer { interval: 1000; repeat: true; running: page.on; onTriggered: { page.tick = Date.now() / 1000; page.follow(); page.most = Math.max(page.most, page.far()) } }
    onOnChanged: {
        if (on) { took = ({}); skipped = []; began = 0; most = 0; if (jobs.runsOn) { chosen = [4]; next(5) } return }
        // Sovol ends its work first and tells it then: finished() still needs the list
        Qt.callLater(clear)
    }
    function clear() { if (on) return; chosen = []; ui.scanSeen = false; step = -1 }
    function next(n) {
        var t = Date.now() / 1000
        if (began > 0) { var k = {}; for (var x in took) k[x] = took[x]; k[step] = t - began; took = k }
        began = t; tick = t; step = n; said = ""; share = -1; tip = 0; tipFrom = t; again = -1; seen = t - 1; ui.scanSeen = false
        follow()
    }
    // Toolhead Offsets, from the lines of the printer and never from the selected toolhead: before the measurements it looks at T6 and T0
    // for a moment. 0: it prepares, 1: first look at T6, 2: first look at T0, 3 to 9: it measures T0 to T6, 10: it checks the results
    property int tip: 0
    property real tipFrom: 0
    property int again: -1          // this toolhead is measured a second time, because its height did not agree with the others
    property real againFrom: 0
    property int first: 6           // the toolhead of T1 to T6 that it looks at first: T6, or a different one if T6 is disabled
    property real seen: 0           // the time of the last line that was read
    readonly property var heads: [0, 1, 2, 3, 4, 5, 6].filter(function(n) { return n === 0 || ui.active(n) || !ui.knows })
    readonly property int head: step !== 5 ? -1 : byPart ? runHead : again >= 0 ? again : tip === 1 ? first : tip === 2 ? 0 : tip >= 3 && tip < 10 ? tip - 3 : -1
    // After Axis Homing or X Carriage Alignment in the same run the preparation is short
    readonly property bool tipSoon: picks.indexOf(1) >= 0 || picks.indexOf(3) >= 0
    readonly property var tipTimes: ui.tipTimes.map(function(n, i) { return n - (i === 0 && page.tipSoon ? ui.tipHomes : 0) })
    // Several runs: the part of the printer says which run and which toolhead it is. In the first one its lines say it, as before
    readonly property var many: ui.offsetRuns || ({})
    readonly property int runsAll: step !== 5 ? 1 : many.state === "measuring" ? many.runs : jobs.runsOn ? ui.runsWanted : 1
    readonly property int runNow: runsAll > 1 && many.state === "measuring" ? many.run : 1
    // After "Measure again" only the marked toolheads get new runs, and toolhead 0 before them
    readonly property bool redo: runsAll > 1 && jobs.redo.length > 0
    readonly property bool byPart: runNow > 1 || redo          // the part names the toolhead. In the first run its lines do
    readonly property int runHead: byPart ? many.toolhead : -1
    readonly property var runHeads: redo ? [0].concat(jobs.redo.filter(function(n) { return n > 0 })) : heads
    readonly property real tipLeft: {
        if (step !== 5) return 0
        if (byPart) return Math.max(5, ((runsAll - runNow + 1) * runHeads.length - Math.max(0, runHeads.indexOf(runHead))) * ui.runHeadTime)
        var m = again >= 0 ? Math.max(3, 95 + ui.tipMore - Math.max(0, tick - againFrom)) + tipTimes[10] : Math.max(3, tipTimes[tip] - Math.max(0, tick - tipFrom))
        for (var i = tip + 1; i < 11; i++) if (i < 3 || i === 10 || heads.indexOf(i - 3) >= 0) m += tipTimes[i]
        return m + (runsAll - 1) * heads.length * ui.runHeadTime
    }
    function tipTo(n, time) { if (n > tip) { tip = n; tipFrom = time } }
    function readTip(l) {
        var m = String(l.message), x
        if (/VISION:? t0_x:/.test(m)) tipTo(3, l.time)
        else if (x = /X_Y_MOVE_CAPT\w+:index:([0-6]),/.exec(m)) {
            var n = Number(x[1])
            if (again >= 0 || tip > 9) return
            // After the first look at T0, a line of T1 to T6 is always a measurement, also if a line before it was missed
            if (tip < 2 && n > 0 && (tip === 0 || n === first)) { first = n; tipTo(1, l.time) }
            else tipTo(tip < 3 && n === 0 ? 2 : 3 + n, l.time)
        }
        else if (x = /regrabbing T(\d) and retrying/.exec(m)) { tipTo(10, l.time); again = Number(x[1]); againFrom = l.time; most = 0 }        // more time than before: the percentage goes back one time
        else if (/no retry required|comparison skipped|calibration retry completed/.test(m)) { again = -1; tipTo(10, l.time) }
    }
    // Axis Homing alone: its list stays for the whole step
    readonly property var homeParts: {
        if (!ui.knowsHoming) return []
        if (ui.homingOn) return ui.homeList
        if (ui.homeBegan < began) return ui.planHome("").map(function(id) { return { name: ui.homeNames[id], state: "", side: "" } })
        return ui.homeList.map(function(x, i, l) { return i === l.length - 1 ? { name: x.name, state: "now", side: "Now" } : x })
    }
    readonly property var tipParts: byPart ? runHeads.map(function(n) { return { name: "Toolhead " + n, state: runHead === n ? "now" : n < runHead ? "done" : "", side: "" } }) : [{ name: "Prepare", state: tip < 3 ? "now" : "done", side: "" }].concat(heads.map(function(n) {
        return { name: "Toolhead " + n, state: again === n || (again < 0 && tip === n + 3) ? "now" : tip > n + 3 ? "done" : "", side: again === n ? "Again" : "" } }))
    // The parts of the step that runs. They always say the same as the line above the picture
    readonly property var parts: step === 5 ? tipParts : step === 4 ? ui.outerParts.map(function(n, i) { return { name: n, state: i < motorPart ? "done" : i === motorPart ? "now" : "", side: "" } }) : step === 2 ? homeParts : []
    readonly property int motorPart: share < 0 ? 0 : [1, 2, 2, 2, 3, 4, 4, 4][Math.min(7, Math.round(share * 8))]
    // What the step reports in the printer's lines, and how far that is, from 0 to 1
    property string said: ""
    property real share: -1
    property bool reading: false
    function follow() {
        if (!on) return
        if (reading || step < 3) return
        reading = true
        var asked = step
        ui.get("/server/gcode_store?count=" + (step === 5 ? 100 : 60), function(r) {
            page.reading = false
            if (!r || !r.gcode_store || page.step !== asked) return
            if (asked === 5) { r.gcode_store.forEach(function(l) { if (l.time > page.seen) { page.seen = l.time; page.readTip(l) } }); return }
            var now = "", part = -1
            r.gcode_store.forEach(function(l) {
                if (l.time < page.began - 1) return
                var m = String(l.message), x
                if (asked === 3 && (x = /Testing frequency (\d+)/.exec(m))) now = "Shaking " + x[1] + " times a second"
                else if (asked === 4 && (x = /T([01]) measure unit/.exec(m))) { now = (x[1] === "0" ? "T0" : "The other carriage") + ": first photos"; part = (x[1] === "0" ? 0 : 4) / 8 }
                else if (asked === 4 && (x = /T([01]) forward AC (\d)/.exec(m))) { now = (x[1] === "0" ? "T0" : "The other carriage") + ": drive " + (Number(x[2]) + 1) + " of 3"; part = ((x[1] === "0" ? 1 : 5) + Number(x[2])) / 8 }
                else if (asked === 6 && /Beginning rapid surface scan/.test(m)) ui.scanSeen = true
            })
            page.said = now; page.share = part
        })
    }
    readonly property string words: ui.homingOn ? ui.homingSays : step === 5 ? (byPart ? runHead < 0 ? "Getting ready" : "Measuring T" + runHead : again >= 0 ? "Measuring T" + again + " again" : tip === 10 ? "Checking the results" : tip >= 3 ? "Measuring T" + head : tip > 0 ? "First look at T" + head : ui.levelling ? "Levelling the bed" : "Getting ready")
        : step === 2 ? (ui.homeBegan < began ? "Getting ready" : "Finishing") : said !== "" ? said : ui.message !== "" && ui.message !== "Measuring vibration" && !ui.homingNow ? ui.message : step < 0 ? "Getting ready" : cur ? cur[3] : ""
    // Sovol's flow looks at its list of choices before every step, so taking out what is left
    // makes it finish after this one, and save
    function skip() {
        var c = sovol.opt_calibration, l = []
        for (var i = at + 1; i < list.length; i++) { c["delete"](list[i][0]); l.push(list[i][0]) }
        skipped = l
    }
    function askSkip() {
        ask.sure("Cancel after " + cur[1].charAt(0).toLowerCase() + cur[1].slice(1) + "?", "A step cannot be stopped half way, because a toolhead may be in the gripper. This one finishes, the rest is left out, and what is done is saved.",
                 "Cancel the rest", "Continue", skip, function() { return page.canSkip })
    }
    property var hooked: null
    onSovolChanged: hook()
    Component.onCompleted: hook()
    function part(name) {
        var d = sovol ? sovol.data : []
        for (var i = 0; i < d.length; i++) if (d[i] && d[i][name] !== undefined) return d[i]
        return null
    }
    function hook() {
        var flow = part("runNodePro")
        if (flow && flow !== hooked) { hooked = flow; flow.runNodePro.connect(function(n) { page.next(n) }); if (flow.nodeProComplete) flow.nodeProComplete.connect(page.finished) }
    }
    // Sovol says when all steps are done. It saves then, so the date belongs to this moment.
    function finished() {
        if (step < 0) return
        ui.told = Date.now()
        var out = list.filter(function(a) { return page.skipped.indexOf(a[0]) >= 0 }).map(function(a) { return a[1] })
        if (!jobs.plan) ui.fullEnd = { title: "Calibration", line: "Finished", how: "good", why: "The printer software restarts now to save the result", list: steps().map(function(x) { return { name: x.name, state: x.side === "Left out" ? "" : "done", side: x.side === "Left out" ? x.side : "" } }), figures: [], page: "" }
        ui.noteCalibrated(list.filter(function(a) { return page.skipped.indexOf(a[0]) < 0 }).map(function(a) { return a[4] }))
        if (jobs.plan && jobs.plan.stage === "sovol") jobs.sovolDone(out)
    }
    // For the full screen page
    readonly property var now: !on ? null : { id: "calibration", title: "Calibration", line: cur ? cur[1] + (words !== "" && words !== cur[3] ? ": " + words.charAt(0).toLowerCase() + words.slice(1).replace(/^t(\d)/, "T$1") : "") : "Getting ready", step: at < 0 ? "" : "Step " + (at + 1) + " of " + list.length,
        percent: Math.min(99, most), parts: parts, again: again >= 0,
        left: at < 0 ? 0 : remaining, art: ui.homingOn ? "home" : step === 5 && head < 0 ? (tip === 0 && ui.levelling ? "bed" : "any") : { 0: "sensor", 2: "home", 3: "shake", 4: "ruler", 5: "tips", 6: "scan" }[step] || "home", nth: head, still: false, run: page.runNow, runs: page.runsAll, list: steps(), figures: [], risky: false, stopping: skipped.length > 0, after: "Stops after this step",
        cancel: canSkip ? askSkip : skipped.length ? null : ui.askHalt }
    onNowChanged: ui.calNow = now
    function far() {
        var past = gone
        for (var i = 0; i < at; i++) past += took[list[i][4]] || secs(list[i])
        return at < 0 ? 0 : 100 * past / Math.max(1, past + remaining)
    }
    function steps() {
        return list.map(function(a, i) {
            var out = skipped.indexOf(a[0]) >= 0, past = !out && i < at
            return { name: a[1], state: past ? "done" : i === at ? "now" : "", side: out ? "Left out" : past ? T.shortTime(took[a[4]] || 0) : i === at ? "Now" : T.time(secs(a)) }
        })
    }
    // Starts these numbers of Sovol's list. all: the minutes of the whole run
    // Only the page about the nozzles, and then what comes next
    function clean(all, then) { var c = part("doneEddyCalibration"); if (c) nozzles.open(c, all, then); else then() }
    function launch(list, all) {
        var s = sovol, clean = part("doneEddyCalibration")
        chosen = list
        s.opt_calibration.clear()
        for (var i = 0; i < 6; i++) if (picks.indexOf(i) >= 0) s.opt_calibration.add(i)
        s.needHomeAxis = false
        step = -1
        if (picks.indexOf(4) >= 0 && clean) nozzles.open(clean, all)
        else s.startCalibrationOperate()
    }

    // Our own full screen pages cover this one while it works
    Head { title: "Calibrate"; note: "Getting ready"; back: function() { ui.toTools("calibrate") } }
}
