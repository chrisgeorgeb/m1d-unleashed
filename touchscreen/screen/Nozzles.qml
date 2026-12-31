import QtQuick 2.12

// Clean the nozzles before the calibration of the head positions. It takes the place of Sovol's guide, which stays
// closed. Sovol's own list of steps does the work: homing, the head to its dock, all heads to 130 degrees.
// It covers the menu, because the heads stay hot until there is an answer.
Rectangle {
    id: cover
    property var guide: null        // Sovol's guide
    property var flow: null         // its list of steps
    property real lasts: 0            // seconds for the whole run
    property int step: -1
    property real since: 0          // when this step began
    property real tick: 0
    property bool broke: false      // the heating stopped by itself
    readonly property bool going: !!guide && guide.startNozzleClear
    readonly property bool hot: !!guide && guide.nozzleClearProcessDone
    // Sovol's step, what we call it, and about how long it takes in seconds
    readonly property var steps: [[0, "Measuring the bed sensor", 120], [1, "Homing", 40], [2, "Docking the toolhead", 12], [4, "Moving toolhead 0 forward", 12],
        [7, "Heating toolheads 0 to 2", 50], [8, "Heating toolheads 3 and 4", 45], [9, "Heating toolheads 5 and 6", 45]]
    readonly property string words: { var w = "Starting"; steps.forEach(function(s) { if (s[0] <= step) w = s[1] }); return w }
    readonly property int remains: { var n = 0; steps.forEach(function(s) { if (s[0] > step && s[0] > 0) n += s[2]; else if (s[0] === step) n += Math.max(3, s[2] - (tick - since)) }); return n }
    visible: false
    color: T.bg
    property var then: null         // what comes after the page. null: Sovol's list of steps
    function open(g, m, next) {
        flow = null; then = next || null
        for (var i = 0; i < g.contentData.length; i++) if (g.contentData[i] && g.contentData[i].runNodePro !== undefined) flow = g.contentData[i]
        if (!flow) { if (then) then(); else g.open(); return }
        guide = g; lasts = m; step = -1; broke = false
        g.nozzleClearProcessDone = false
        visible = true
    }
    function heat() {
        broke = false; step = -1; tick = since = Date.now() / 1000
        flow.startNodeFlow()
        guide.startNozzleClear = true; guide.nozzleClearProcessDone = false
        guide.startClear()          // the calibration homes again: the motors go off here
    }
    function cold() {
        if (going) { flow.stopNodeFlow(); guide.startNozzleClear = false; qmlWebSocketClient.sendGcode("TURN_OFF_HEATERS") }
        else guide.quitNozzleClear()
    }
    // Sovol's guide only stops its steps. The heads that are warm already would stay on
    function fail() {
        broke = true
        guide.startNozzleClear = false; guide.nozzleClearProcessDone = false
        if (ui.ready) qmlWebSocketClient.sendGcode("TURN_OFF_HEATERS")
    }
    // A print started somewhere else. Its own heaters must stay on, so only the heads that are still at our
    // temperature and that the file does not use go off, after the start steps
    property bool owes: false
    property bool asks: false
    function hand() {
        owes = going || hot
        if (going) flow.stopNodeFlow()
        guide.startNozzleClear = false; guide.nozzleClearProcessDone = false
        visible = false
    }
    function off(used) {
        for (var n = 0; n < 7; n++) if (Math.round(ui.heads[n].target) === 130 && used.indexOf(n) < 0 && (!ui.printing || n !== ui.activeHead)) qmlWebSocketClient.sendGcode("M104 T" + n + " S0 MAP=0")
        owes = false
    }
    Timer {
        interval: 3000; repeat: true; running: cover.owes
        onTriggered: {
            if (!ui.ready) { cover.owes = false; return }
            if (!ui.printing) { cover.off([]); return }
            if (ui.starting || ui.paused || cover.asks) return
            cover.asks = true
            ui.readNeeds(ui.stats.filename, function(r) {
                cover.asks = false
                if (!cover.owes || !ui.printing) return
                var named = !!r && r.direct !== false && r.map.length === r.grams.length && r.map.every(function(h) { return h >= 1 && h <= 7 })
                // Without a clear list all stay on: the end of the print switches them off
                if (!r || (!named && r.grams.length !== 7)) { cover.owes = false; return }
                var v = qmlWebSocketParseProfiles.parseSaveVariablesProfile() || {}, hands = v.map_nozzles_enabled && v.map_nozzles ? v.map_nozzles : [0, 1, 2, 3, 4, 5, 6], used = []
                r.grams.forEach(function(g, i) { if (g > 0) { var h = named ? r.map[i] - 1 : i; used.push(h, Number(hands[h])) } })
                cover.off(used)
            })
        }
    }
    function leave() { if (guide && ui.ready) cold(); visible = false; jobs.quits() }
    function next() {
        ask.show("Is the bed empty?", "Everything moves for about " + T.time(lasts) + ". After that the printer software restarts to save the result.", "Start", "Cancel", function() {
            cover.cold(); cover.visible = false
            if (cover.then) cover.then(); else cover.guide.startCalibration()
        })
    }
    Connections {
        target: cover.visible ? cover.flow : null
        ignoreUnknownSignals: true
        onRunNodePro: { cover.step = nodeId; cover.tick = cover.since = Date.now() / 1000 }
        onNodeProError: cover.fail()
        onNodeProTimeout: cover.fail()
    }
    Connections {
        target: ui
        onReadyChanged: if (!ui.ready && cover.visible) { if (cover.going) { cover.flow.stopNodeFlow(); cover.guide.startNozzleClear = false } cover.visible = false }
        onPrintingChanged: if (ui.printing && cover.visible) cover.hand()
    }
    Timer { interval: 1000; repeat: true; running: cover.visible && cover.going; onTriggered: cover.tick = Date.now() / 1000 }
    MouseArea { anchors.fill: parent }
    // The four pictures move one after the other, so that the printer has little to draw
    property real show: 0           // seconds
    readonly property int now: Math.floor(show / 6) % 4
    Clock { on: cover.visible; onMoved: cover.show += seconds }

    Txt { x: 30; y: 14; height: 54; size: 34; bold: 600; text: "Clean the Nozzles" }
    Txt {
        x: 330; y: 14; width: 494; height: 54; horizontalAlignment: Text.AlignRight; size: 21
        color: cover.broke ? T.bad : cover.hot ? T.hot : cover.going ? T.text : T.muted
        text: cover.broke ? "The heating stopped. Try again" : cover.hot ? "The nozzles are hot. Clean them now" : cover.going ? cover.words : "Heat makes old filament soft"
    }
    Grid {
        x: 30; y: 76; columns: 2; spacing: 10
        Repeater {
            model: ["Remove filament from the toolhead 0 nozzle", "Take out toolheads 1 to 6, one at a time", "Put each toolhead back when its nozzle is clean", "Clean the calibration camera if it is dirty"]
            Rectangle {
                width: 278; height: 148; radius: 14; color: T.panel; clip: true
                CleanStep { x: 8; y: 8; kind: index; nth: Math.floor(cover.show / 24) % 6; c: cover.now === index ? (2 + cover.show % 6) % 6 : 2 }
                Rectangle { x: 14; y: 14; width: 30; height: 30; radius: 15; color: T.main; Txt { anchors.centerIn: parent; size: 19; bold: 600; color: T.mainText; text: index + 1 } }
                Txt { x: 14; y: 92; width: 254; height: 54; size: 19; wrapMode: Text.WordWrap; maximumLineCount: 2; text: modelData }
            }
        }
    }
    Rectangle {
        x: 606; y: 76; width: 218; height: 306; radius: 14; color: T.panel
        Column {
            x: 18; y: 12
            Repeater {
                model: 7
                Item {
                    readonly property var head: ui.heads[index]
                    visible: ui.active(index); width: 182; height: 34
                    Txt { height: 34; size: 21; bold: 600; text: "T" + index }
                    Txt { anchors.right: parent.right; height: 34; size: 21; color: ui.warmth("T" + index, parent.head.target, T.muted); text: ui.heat(parent.head) }
                }
            }
        }
        Txt { visible: cover.going; x: 18; y: 258; width: 182; height: 36; bold: 600; color: T.timeTint; text: ui.about(Math.max(1, cover.remains)) }
    }
    Row {
        x: 30; y: 392; spacing: 10
        Btn { width: 200; height: 76; kind: cover.going ? "stop" : "plain"; icon: "x"; label: "Cancel"; onTapped: cover.leave() }
        Btn { width: 287; height: 76; icon: "thermometer"; label: cover.going ? "Heating" : "Heat the nozzles"; enabled: ui.ready && !cover.going && !cover.hot; onTapped: cover.heat() }
        Btn { width: 287; height: 76; kind: "main"; label: "Continue"; enabled: ui.ready && !cover.going; onTapped: cover.next() }
    }
}
