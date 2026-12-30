import QtQuick 2.12

// A load or an unload covers the whole screen, for one toolhead or for several, whoever started it. It has the layout of
// Overlay.qml: the large picture of the present step, every toolhead of the job, the time toGo for ALL of them, and Cancel.
// The result stays until OK: JobDone.qml. A job that the person cancelled leaves at once.
Rectangle {
    id: all
    property bool on: false
    property bool done: false
    property bool own: false            // started on this screen: then the question after a load is the result
    property bool stopped: false
    property bool sure: false           // the printer said that the whole job is complete
    property string type: "Load"
    property var heads: []              // the toolheads of this job, in the order of the work
    property var good: []
    property var bad: ({})              // { head: what is wrong }
    property var took: ({})             // { head: seconds without the homing }
    property int now: -1
    property real began: 0
    property real ended: 0
    property real headFrom: 0
    property real homing: 0             // seconds of homing during this toolhead
    property real toGo: -1              // seconds for the whole job
    property real at: 0
    property real share: 0

    // The last step is for the person: the job is complete only after it
    readonly property bool byHand: !load && (ui.endsOut || (heads.length > 0 && heads[0] === 0))
    function withHand(l, state) { return byHand && l.length ? l.concat([{ name: "Pull the filament out", state: state, side: "" }]) : l }
    readonly property bool several: heads.length > 1
    readonly property bool load: type === "Load"
    readonly property string word: load ? "loaded" : "unloaded"
    readonly property var wrong: heads.filter(function(n) { return bad[n] !== undefined })
    readonly property var rest: heads.filter(function(n) { return bad[n] === undefined && good.indexOf(n) < 0 })
    // The loose end stays about 1 mm in the feeder, and toolhead 0 has no feeder: the person takes it out
    readonly property var pulls: load ? [] : good.filter(function(n) { return n ? ui.heads[n].frees === true : ui.heads[0].endIn === true })
    readonly property bool pullOut: pulls.length > 0
    readonly property real total: ended - began
    readonly property string timeText: toGo < 0 ? "" : toGo < 3 ? "Almost ready" : ui.about(toGo)
    readonly property bool ends: on && !ui.busy         // the last moment, before the result: the screen keeps the last step
    property var steps: []
    readonly property var stepsNow: ui.jobSteps
    onStepsNowChanged: if (ui.busy && stepsNow.length) steps = stepsNow
    readonly property string step: {
        var last = ends ? steps.filter(function(o) { return o.state === "now" })[0] : null
        var t = ends ? (last ? last.name : "Finishing") : ui.planStep !== "" ? ui.planStep : ui.jobText.replace(/,? \d+%$/, "").replace(/, [^,]*[\u00b0%]$/, "").replace(/ [\d.]+(?: \/ [\d.]+)?\u00b0$/, "")        // the temperature and the percentage have their own places
        return several && now >= 0 && t.indexOf("T" + now) < 0 ? "T" + now + ": " + t.charAt(0).toLowerCase() + t.slice(1) : t
    }
    function list(l) { return T.names(l.map(function(n) { return "T" + n })) }
    function clock() { return Date.now() / 1000 }
    function begin() {
        settle.stop()
        if (on) return                  // the second part of the same job: T0 has a part of its own
        on = true; done = false; stopped = false; sure = false
        type = ui.jobType; own = ui.queue.length > 0 || ui.mine
        heads = !own ? [] : ui.pushLast || (load && ui.jobLoaded.length > 1 && ui.jobLoaded.indexOf(0) >= 0) ? ui.jobLoaded.filter(function(n) { return n !== 0 }).concat([0]) : ui.jobLoaded
        good = []; bad = ({}); took = ({}); now = -1
        began = at = headFrom = clock(); homing = 0; toGo = -1; share = 0
        if (before) { heads = before.heads.concat(heads); good = before.good.slice(); bad = Object.assign({}, before.bad); took = Object.assign({}, before.took); began = before.began; before = null }
        if (ui.jobHead >= 0 && (!own || heads.indexOf(ui.jobHead) >= 0)) next(ui.jobHead)
        var whole = heads.length ? ui.jobWhole(heads.filter(function(n) { return good.indexOf(n) < 0 && bad[n] === undefined && !(n === 0 && ui.pushLast) })) : -1
        if (whole > 0) toGo = whole         // the time and the percentage are there from the first second
    }
    function next(n) {
        if (n === now) return
        if (now >= 0) {
            if (bad[now] === undefined && !stopped && good.indexOf(now) < 0 && clock() - headFrom > 1.6) {       // at the start the program can still say the last toolhead of the job before
                var t = Object.assign({}, took), s = clock() - headFrom - homing
                t[now] = s; took = t
                good = good.concat([now])
            }
        }
        now = n; headFrom = clock(); homing = 0
        if (n >= 0 && heads.indexOf(n) < 0) heads = heads.concat([n])
    }
    function leave() { settle.stop(); on = false; done = false; before = null; ui.pushLast = false }
    function ok() {
        var home = load && ui.paused && !wrong.length && !rest.length      // Resume is there
        leave()
        if (home) ui.go(1, ui.host.isError ? 18 : ui.printing ? 16 : 1)
    }
    // Filament that was only in the tube is back: Main.qml does that without a job
    property var before: null           // the same, if a normal unload of other toolheads follows
    function show(b, kind) { type = kind || "Unload"; heads = b.heads; good = b.good; bad = b.bad; took = b.took; steps = []; now = -1; began = b.began; ended = clock(); done = true }
    function finish() {
        var last = now
        next(-1)
        if (!sure && last >= 0 && !ui.endedWell(last)) good = good.filter(function(n) { return n !== last })     // it stopped early: a warning, or a stop on a web page
        // The program can be faster than our look: a toolhead of a run that ended well counts too, and no other one
        if (own) good = heads.filter(function(n) { return bad[n] === undefined && (good.indexOf(n) >= 0 || (sure && ui.runsDone.indexOf(n) >= 0)) })
        ended = clock()
        if (load && ui.pushLast && !stopped && ui.ready && !wrong.length && good.length === heads.length - 1) {
            before = { heads: heads.filter(function(n) { return n !== 0 }), good: good, bad: bad, took: took, began: began }
            on = false; ui.pushNow(); return
        }
        // The printer felt that the gear did not hold toolhead 0's filament: a person pushes it in, and then it loads again
        if (load && ui.asksPush && !stopped && ui.ready && ui.loadable && heads.indexOf(0) >= 0) {
            var no0 = function(l) { return l.filter(function(n) { return n !== 0 }) }, b = Object.assign({}, bad); delete b[0]
            before = { heads: no0(heads), good: no0(good), bad: b, took: took, began: began }
            on = false; ui.pushNow(true); return
        }
        ui.pushLast = false
        var none = !heads.length
        on = false
        done = !none && !stopped && ui.ready
    }
    // The last step gets its time too
    function lastStep() {
        var p = ui.plan
        if (on && p && p.head === now && p.job === ui.jobBegan) steps = steps.map(function(o) { return o.state === "now" ? { name: o.name, state: "now", side: "Now", secs: Math.max(1, clock() - p.from) } : o })
    }
    function count() {
        var t = clock(), gone = t - at
        at = t
        if (!on || !ui.busy) return
        if (ui.jobHead >= 0 && ui.jobHead !== now) next(ui.jobHead)         // the change can come in the same moment as the start
        var more = ui.jobWaits.filter(function(n) { return heads.indexOf(n) < 0 })            // a job that began on another screen
        if (more.length) heads = heads.concat(more)
        if (ui.homingOn || ui.homingNow) homing += gone
        var sum = ui.countLeft          // for this toolhead and all that wait: jobLeft() in Main.qml
        // It never goes up, and a better number does not make it jump
        if (sum < 0) { if (toGo > 0) toGo = Math.max(0, toGo - gone) } else if (toGo < 0) { if (sum > 0 && now >= 0) toGo = sum } else if (sum < toGo) toGo = Math.max(0, sum, toGo - Math.max(gone, (toGo - sum) * 0.3))
        if (toGo >= 0) share = Math.max(share, Math.min(0.99, (t - began) / Math.max(1, t - began + toGo)))
    }
    Timer { interval: 1000; repeat: true; running: all.on; onTriggered: all.count() }
    // Between the parts of a job there is a moment without one
    Timer { id: settle; interval: 1500; onTriggered: all.finish() }
    Connections {
        target: ui
        onBusyChanged: if (ui.busy) all.begin(); else all.lastStep()
    }
    Connections {
        target: ui
        onBusyChanged: if (ui.busy) return; else if (all.on) { if (all.stopped || (all.now < 0 && !all.good.length && !all.sure && !all.heads.length)) all.leave(); else settle.restart() }
        onJobHeadChanged: if (all.on && ui.busy && ui.jobHead >= 0) all.next(ui.jobHead)
        onStoppingChanged: if (ui.stopping) all.stopped = true
        onFeedsMoreChanged: if (all.on && ui.feedsMore) all.toGo = ui.leftNow()
        onJobProblemChanged: if (all.on && all.now >= 0 && ui.jobProblem !== "") { var b = Object.assign({}, all.bad); b[all.now] = T.tools(ui.jobProblem) + (/wound back$/.test(ui.jobProblem) ? ". Look at the spool and the AFS" : ""); all.bad = b }
        onReadyChanged: if (!ui.ready) all.leave()
        onPhaseChanged: if (ui.phase === "printing") all.done = false
    }

    visible: on || done
    color: T.bg
    MouseArea { anchors.fill: parent }
    Item {                              // while it works
        visible: all.on; anchors.fill: parent
        Txt { x: 30; y: 18; width: 794; height: 44; size: 34; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 24
            text: (all.load ? "Loading " : "Unloading ") + (all.several ? all.heads.length + " toolheads" : all.heads.length ? "toolhead " + all.heads[0] : "filament") }
        Txt { x: 30; y: 62; width: 794; height: 32; size: 23; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; color: ui.jobProblem !== "" ? T.bad : T.hot; text: T.wide(ui.jobProblem !== "" ? ui.jobProblem : all.step) }
        Rectangle {
            x: 30; y: 108; width: 500; height: 236; radius: 14; color: T.panel; clip: true
            Scene { visible: all.on; kind: "job"; going: ui.jobProblem === "" && !all.ends }
        }
        Rectangle {
            x: 542; y: 108; width: 282; height: 236; radius: 14; color: T.panel
            // One toolhead: its steps. Several: every toolhead with its state and its filament
            Steps { size: 20; visible: !all.several; x: 16; y: 8; width: 252; list: visible ? all.withHand(all.ends ? all.steps : ui.jobSteps, "") : []; tall: Math.min(52, 220 / Math.max(1, list.length)) }
            JobList { visible: all.several; x: 16; y: 8; job: all }
        }
        Txt { x: 30; y: 360; width: 150; height: 60; size: 58; bold: 600; text: Math.floor(100 * all.share) + "%" }
        Column {
            x: 190; y: 362
            Txt { width: 340; height: 28; size: 22; bold: 600; color: T.timeTint; text: all.timeText + (all.several && all.timeText !== "" && all.toGo >= 3 ? " for all" : "") }
            Row {
                spacing: 28
                Txt { visible: all.several; height: 28; size: 20; color: T.muted; text: all.good.length + " of " + all.heads.length + " finished" }
                Txt { visible: all.now >= 0 && ui.heads[all.now].temperature > 0; height: 28; size: 20; color: T.muted; text: all.now < 0 ? "" : "Nozzle " + (["heat", "cool", "home", "change", ""].indexOf(ui.fillStage) >= 0 ? ui.heat(ui.heads[all.now]) : Math.round(ui.heads[all.now].temperature) + "\u00b0") }
            }
        }
        Rectangle {
            x: 30; y: 434; width: 500; height: 14; radius: 7; color: T.button
            Rectangle { width: Math.max(14, 500 * all.share); height: 14; radius: 7; color: T.hot }
        }
        Btn { x: 542; y: 360; width: 282; height: 96; size: 28; kind: "stop"; icon: "x"; label: ui.stopping ? "Stopping" : "Cancel"; enabled: ui.busy && !ui.stopping; onTapped: ui.askStopJob() }
    }
    Loader { anchors.fill: parent; active: all.done; source: active ? "JobDone.qml" : ""; onLoaded: item.job = all }
}
