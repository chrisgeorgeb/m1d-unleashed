import QtQuick 2.12

// Runs Sovol's calibrations, in Sovol's own page behind this one, and says how far they are. Jobs.qml starts it
Item {
    id: page
    readonly property var sovol: ui.calibration
    readonly property bool on: !!sovol && sovol.start_calibration
    readonly property bool known: !!(qmlWebSocketParseProfiles.parseDeviceStatesProfile() || {}).probe_is_calibrated
    // Sovol's number, name, minutes, what it does, and its step in Sovol's list
    readonly property var all: [
        [0, "Bed Sensor", 2, "How far away the bed is", 0], [1, "Axis Homing", 1, "Checks X, Y and Z", 2],
        [2, "Input Shaping", 3, "Reduces ripples in prints", 3], [3, "X Carriage Alignment", 9, "Matches both carriages", 4],
        [4, "Toolhead Offsets", 9, "Where each nozzle sits", 5], [5, "Bed Mesh", 4, "High and low spots", 6]]
    property var chosen: []
    readonly property var picks: known || chosen.indexOf(0) >= 0 ? chosen : [0].concat(chosen)      // the bed sensor comes first if it was never done
    readonly property int minutes: { var m = 0; for (var i = 0; i < 6; i++) if (picks.indexOf(i) >= 0) m += all[i][2]; return m }
    property int step: -1
    property real began: 0          // when this step started, and how long each one before it took
    property var took: ({})
    property real tick: Date.now() / 1000
    property var skipped: []
    readonly property var list: all.filter(function(a) { return picks.indexOf(a[0]) >= 0 || skipped.indexOf(a[0]) >= 0 })
    readonly property int at: { for (var i = 0; i < list.length; i++) if (list[i][4] === step) return i; return -1 }
    readonly property var cur: at >= 0 ? list[at] : null
    readonly property real gone: began > 0 ? Math.max(0, tick - began) : 0
    readonly property int remaining: { var m = 0; for (var i = Math.max(0, at); i < list.length; i++) if (skipped.indexOf(list[i][0]) < 0) m += i === at ? Math.max(1, list[i][2] - Math.floor(gone / 60)) : list[i][2]; return m }
    readonly property bool canSkip: { if (!on || skipped.length || at < 0) return false; return at < list.length - 1 }
    Timer { interval: 1000; repeat: true; running: page.on; onTriggered: { page.tick = Date.now() / 1000; page.follow() } }
    onOnChanged: {
        if (on) { took = ({}); skipped = []; began = 0; return }
        // Sovol ends its work first and tells it then: finished() still needs the list
        Qt.callLater(clear)
    }
    function clear() { if (on) return; chosen = []; ui.scanSeen = false; step = -1 }
    function next(n) {
        var t = Date.now() / 1000
        if (began > 0) { var k = {}; for (var x in took) k[x] = took[x]; k[step] = t - began; took = k }
        began = t; tick = t; step = n; said = ""; share = -1; head = -1; ui.scanSeen = false
        follow()
    }
    // Which head is measured: they go in order from T0, and one is done when a later one is selected
    property int head: -1
    readonly property int selected: ui.activeHead
    onSelectedChanged: follow()
    // What the step reports in the printer's lines, and how far that is, from 0 to 1
    property string said: ""
    property real share: -1
    property bool reading: false
    function follow() {
        if (!on) return
        if (step === 5 && (selected === 0 && head < 0 || head >= 0 && selected > head)) head = selected
        if (reading || step < 3 || step === 5) return
        reading = true
        var asked = step
        ui.get("/server/gcode_store?count=60", function(r) {
            page.reading = false
            if (!r || !r.gcode_store || page.step !== asked) return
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
    readonly property string words: ui.homingNow ? "Homing first" : step === 5 && head >= 0 ? (selected !== head && selected >= 0 ? "Checking the results" : "Measuring T" + head)
        : said !== "" ? said : ui.message !== "" && ui.message !== "Measuring vibration" ? ui.message : step < 0 ? "Getting ready" : cur ? cur[3] : ""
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
        percent: far(),
        left: at < 0 ? 0 : remaining * 60, art: ui.homingNow ? "home" : { 0: "sensor", 2: "home", 3: "shake", 4: "ruler", 5: "tips", 6: "scan" }[step] || "home", nth: head, still: false, list: steps(), figures: [], risky: false, stopping: skipped.length > 0, after: "Stops after this step",
        cancel: canSkip ? askSkip : skipped.length ? null : ui.askHalt }
    onNowChanged: ui.calNow = now
    function far() { var all = 0, past = 0; for (var i = 0; i < list.length; i++) { all += list[i][2] * 60; if (i < at) past += list[i][2] * 60 } return all ? Math.min(99, 100 * (past + (cur ? Math.min(gone, cur[2] * 57) : 0)) / all) : 0 }
    function steps() {
        return list.map(function(a, i) {
            var out = skipped.indexOf(a[0]) >= 0, past = !out && i < at
            return { name: a[1], state: past ? "done" : i === at ? "now" : "", side: out ? "Left out" : past ? T.shortTime(took[a[4]] || 0) : i === at ? "Now" : a[2] + " min" }
        })
    }
    // Starts these numbers of Sovol's list. all: the minutes of the whole run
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
