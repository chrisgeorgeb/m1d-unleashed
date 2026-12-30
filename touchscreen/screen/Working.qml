import QtQuick 2.12

// The job that runs now: a bed scan, levelling, homing, a head change, a load or an unload, whoever started it.
// What really happens at the left, its parts at the right, the time that is left, and one Cancel. The result stays until OK.
Item {
    id: page
    readonly property bool load: ui.busy
    readonly property var f: ui.filamentSteps.active ? ui.filamentSteps : ({})
    readonly property bool on: load || ui.work !== null
    // Between two parts of a job there can be a moment without one: the last one stays until the end is sure
    property var was: ({})
    readonly property var w: ui.work || was
    Connections { target: ui; onWorkChanged: if (ui.work) page.was = ui.work }
    property string loadWas: ""
    property bool worked: false
    onOnChanged: if (on) { worked = true; loadWas = load ? ui.jobTitle : "" }
    function start() { worked = on; was = ui.work || ({}); loadWas = load ? ui.jobTitle : "" }
    readonly property bool ending: !on && ui.workWas !== null && ui.fullEnd === null
    readonly property bool over: !on && !ending
    readonly property var end: ui.workOver
    readonly property bool bad: over && loadWas === "" && end !== null && !end.ok
    // The large result (Overlay.qml) shows a scan or a levelling, so this page is no longer necessary
    readonly property bool shown: visible && over && worked && (ui.fullEnd !== null || ui.cancelled)
    onShownChanged: if (shown) Qt.callLater(function() { if (page.shown) ui.back() })

    readonly property string line: load ? T.noHeat(ui.jobText.replace(/,? \d+%$/, "")) : on || ending ? w.line || (w.hot ? "" : w.under || w.title || "") : bad ? "Failed" : worked || end ? "Finished" : "Nothing is running"
    readonly property real percent: ui.countShare >= 0 && on ? 100 * ui.countShare : load ? (f.percent != null ? f.percent : -1) : w.share === undefined || w.share < 0 ? -1 : 100 * w.share
    readonly property var steps: load ? ui.jobSteps : (w.list || []).length > 1 ? (over ? w.list.map(function(x) { return x.state === "now" && !bad ? { name: x.name, state: "done", side: "" } : x.state === "now" ? { name: x.name, state: "now", side: "Failed", tint: T.bad } : x }) : w.list) : []
    readonly property var grid: load ? [] : w.grid || []
    // Unknown commands: what the printer knows about itself, in place of steps
    readonly property var told: {
        if (load || !(on || ending) || !w.facts || (w.heats || []).length) return []
        var p = ui.position || [], h = ui.heads[ui.activeHead] || null, n = function(v) { return isFinite(v) ? Number(v).toFixed(1) + " mm" : "-" }
        return [["X", n(p[0])], ["Y", n(p[1])], ["Z", n(p[2])], ["Toolhead", h ? "T" + ui.activeHead : "None"], ["Nozzle", h ? ui.heat(h) : "-"], ["Bed", ui.degrees(ui.bed.temperature || 0, ui.bed.target, "bed")], ["Time", ui.workBegan > 0 ? T.shortTime(Math.max(1, Math.round(ui.clockNow - ui.workBegan))) : "-"]]
    }
    readonly property bool wide: steps.length === 0 && grid.length === 0 && told.length === 0      // nothing for the right side
    readonly property bool cancels: (on || ending) && (load || w.halts === true) || over
    readonly property string kind: load ? ui.jobArt : w.art || "any"
    readonly property bool warm: on && !load && (w.heats || []).length > 0 && (kind === "heat" || kind === "cool")       // it has its own page
    // One line of facts, only what is known
    readonly property string facts: {
        var out = []
        if (load) {
            if (f.distance != null) out.push(Math.round(f.distance) + (f.total ? " of " + Math.round(f.total) : "") + " mm of filament")
            if (ui.jobHead >= 0 && ui.heads[ui.jobHead].temperature > 0) out.push("Nozzle " + ui.heat(ui.heads[ui.jobHead]))
        } else {
            if (ui.pulls) return ""          // the line below the picture tells it
            if (w.raw) return "The message is: " + w.raw
            if (w.facts || w.outer) return w.under
            if (ui.bedNow !== null && ui.bedNow !== undefined) out.push("Bed " + ui.degrees(ui.bedNow, ui.bed.target, "bed"))
            if (w.homing && ui.positionText !== "") out.push(ui.positionText)
        }
        return out.join("     ")
    }
    Head { title: page.load ? ui.jobTitle + (ui.jobPlace !== "" ? "    " + ui.jobPlace : "") : page.on || page.ending ? page.w.title || "Working" : page.loadWas !== "" ? page.loadWas : page.end ? page.end.title : page.w.title && page.worked ? page.w.title : "Printer"; back: ui.back }
    HeatPage { visible: page.warm; y: 80; heats: page.w.heats || []; cools: page.kind === "cool" }
    Rectangle {
        visible: !page.warm; y: 80; width: page.wide ? 738 : 430; height: 226; radius: 14; color: T.panel; clip: true
        Scan { visible: page.on && !page.load && page.w.dots === true; anchors.centerIn: parent; width: 206; height: 206 }
        Scene {
            id: scene
            visible: (page.on || page.ending) && has && !(page.w.dots === true && !page.load); anchors.centerIn: parent; scale: page.wide ? 0.95 : 0.86
            nth: page.w.nth === undefined ? -1 : page.w.nth; kind: (page.kind === "x0" || page.kind === "y") && (page.load || page.w.homing) ? "home" : page.kind; going: !page.w.still
        }
        Art { visible: (page.on || page.ending) && !scene.has && !(page.w.dots === true && !page.load); anchors.centerIn: parent; scale: 1.3; kind: page.kind; look: 1; going: !page.w.still }
        Column {
            visible: page.over; anchors.centerIn: parent; width: parent.width - 50; spacing: 14
            Image { visible: page.worked || page.end !== null; x: (parent.width - 84) / 2; width: 84; height: 84; source: !page.over ? "" : page.bad ? T.icon("x") : T.okIcon; smooth: true; mipmap: true }
            Txt { width: parent.width; size: 22; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; maximumLineCount: 4; text: T.wide(page.bad ? page.end.why.replace(/\s*\n\s*/g, " ") : page.worked && page.w.pull ? "To use it, touch Filament, then Load" : page.worked || page.end ? "The printer is ready for the next job" : "Nothing is running") }
        }
    }
    Rectangle {
        visible: !page.wide; x: 440; y: 80; width: 298; height: page.cancels ? 280 : 376; radius: 14; color: T.panel
        Column {
            visible: page.told.length > 0; x: 18; y: 12
            Repeater { model: page.told.length
                Item { width: 262; height: 50; readonly property var o: page.told[index] || ["", ""]
                    Txt { height: 50; color: T.muted; text: parent.o[0] }
                    Txt { anchors.right: parent.right; height: 50; bold: 600; text: parent.o[1] } } }
        }
        Steps { visible: page.grid.length === 0 && page.told.length === 0; x: 18; y: 8; width: 262; list: page.steps; tall: Math.min(52, 264 / Math.max(1, page.steps.length)) }
        TempGrid { x: 10; y: 10; width: 278; columns: 3; spacing: 6; tallness: Math.min(66, (260 - 6 * (Math.ceil(page.grid.length / 3) - 1)) / Math.max(1, Math.ceil(page.grid.length / 3))); list: page.grid }
    }
    // The title says it already for a job with one part
    Txt { visible: !page.warm && (!(page.on || page.ending) || T.wide(page.line) !== T.wide(page.load ? ui.jobTitle : page.w.title || "")); y: 314; width: 430; height: 32; size: 23; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; color: page.on || page.ending ? T.hot : page.bad ? T.bad : T.ok; text: T.wide(page.line) }
    readonly property bool number: percent >= 0 && !ui.quick       // a short job shows its step, not a number
    readonly property string step: load ? "" : w.step || ""
    Txt { visible: page.on && !page.warm && page.number; y: 348; width: 110; height: 46; size: 42; bold: 600; text: Math.floor(page.percent) + "%" }
    Txt { visible: page.on && !page.warm && !page.number; y: 348; width: 200; height: 46; size: 26; bold: 600; text: page.step }
    Txt { visible: page.on && !page.warm; x: page.number ? 118 : page.step !== "" ? 200 : 0; y: 348; width: 430 - x; height: ends.text !== "" ? 25 : 46; size: ends.text !== "" ? 20 : 22; bold: 600; horizontalAlignment: !page.number && page.step !== "" ? Text.AlignRight : Text.AlignLeft; color: T.timeTint; text: ui.countText }
    Txt { visible: page.on && !page.warm && page.number; x: 210; y: 414; width: 220; height: 42; horizontalAlignment: Text.AlignRight; size: 19; color: T.muted; text: page.step }
    Txt { id: ends; visible: page.on && !page.warm && text !== ""; x: page.number ? 118 : page.step !== "" ? 200 : 0; y: 372; width: 430 - x; height: 25; size: 20; bold: 600; horizontalAlignment: !page.number && page.step !== "" ? Text.AlignRight : Text.AlignLeft; color: T.timeTint; text: ui.readyText }
    Bar { visible: page.on && !page.warm && page.percent >= 0; y: 398; width: 430; share: page.percent / 100 }
    Txt {
        readonly property bool wrong: page.load && ui.jobProblem !== ""
        visible: page.on && !page.warm; y: 414; width: 430; height: 42; size: wrong || page.w.raw ? 18 : 19; bold: wrong ? 600 : 400; wrapMode: Text.WordWrap; maximumLineCount: 2; lineHeight: 0.9; color: wrong ? T.bad : T.muted; text: wrong ? T.wide(ui.jobProblem) : page.facts
    }
    Btn {
        visible: (page.on || page.ending) && (page.load || page.w.halts === true); x: 440; y: 372; width: 298; height: 84; size: 26; kind: "stop"; icon: "x"
        readonly property bool stops: page.load ? ui.stopping : ui.shaping ? ui.shapeStops || ui.shapeRun.stopping === true : ui.halting
        label: stops ? "Stopping" : "Cancel"; enabled: page.on && !stops
        onTapped: if (page.load) ui.askStopJob(); else if (ui.shaping) ui.stopShape(); else if (ui.bedJob) ui.stopWarm(); else if (ui.full && ui.full.cancel) ui.full.cancel(); else ui.askHalt()
    }
    Btn { visible: page.over; x: 440; y: 372; width: 298; height: 84; size: 26; kind: "main"; label: "OK"; onTapped: { ui.workOver = null; ui.back() } }
}
