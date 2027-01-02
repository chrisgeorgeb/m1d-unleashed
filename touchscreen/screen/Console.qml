import QtQuick 2.12

// What the printer said, and commands to it. The newest is at the bottom.
Item {
    id: page
    property var lines: []
    property string seen: ""
    property bool wrong: false          // only errors
    property var sent: []               // our commands that still run
    property var recent: []
    property bool picking: false        // the list of earlier commands shows
    property bool low: true             // the newest line is in view
    function start() {
        read(); ui.readProblems(Date.now() / 1000); ui.noiseSeen = ui.noiseWhy
        ui.get("/server/database/item?namespace=m1d_screen&key=console", function(r) { var v = (r || {}).value; if (Array.isArray(v)) page.recent = v })
        ui.get("/printer/gcode/help", function(r) { if (r && typeof r === "object") board.help = r })
    }
    function read() {
        ui.get("/server/gcode_store?count=500", function(r) {
            if (!r || !r.gcode_store) return
            var out = [], l = r.gcode_store, asked = false
            for (var i = 0; i < l.length; i++) {
                var raw = String(l[i].message), bad = l[i].type !== "command" && T.fault(raw), command = l[i].type === "command"
                var heat = /^(\/\/ ?)?(ok )?(B|T\d*):\s*-?\d/.test(raw)
                // The heaters report their temperatures all the time: only an answer to M105 stays
                if (heat && !asked || /^ok\s*$/.test(raw)) continue
                if (heat) asked = false
                if (command) asked = /^\s*M105\b/i.test(raw)
                var text = T.note(raw) || (command ? raw : T.tools(raw)).replace(/^(\/\/|!!|##|echo:)\s?/gm, "").trim(), end = out[out.length - 1]
                if (bad && /webhooks request/i.test(text)) text = "The emergency stop was used"
                if (text === "" || /^action:/.test(text)) continue
                if (bad) end = same(out, text, l[i].time) || end
                if (end && end.text === text && end.sent === command) { end.times++; end.time = l[i].time }
                else out.push({ time: l[i].time, text: text, bad: bad, sent: command, times: 1 })
            }
            out = restarts(out).slice(-150)
            if (l.length) ui.readProblems(l[l.length - 1].time)
            var mark = JSON.stringify(out)
            if (mark !== page.seen) { page.seen = mark; page.lines = out }
        })
    }
    // The same error some lines before, in the same minute and without a restart between them
    function same(out, text, time) {
        for (var i = out.length - 1; i >= 0 && time - out[i].time < 60; i--) {
            if (/^Klipper state: (Disconnect|Ready)$/i.test(out[i].text)) return null
            if (out[i].bad && out[i].text === text) return out[i]
        }
        return null
    }
    // One line for each restart of the printer. What is older than the last one is over
    property real since: 0
    function restarts(l) {
        var out = []
        l.forEach(function(x) {
            if (!x.sent && /^Klipper state: (Shutdown|Disconnect|Ready)$/i.test(x.text)) { if (/Disconnect|Ready/i.test(x.text)) { var end = out[out.length - 1]; if (end && end.restart && x.time - end.time < 60) end.time = x.time; else out.push({ time: x.time, text: "", restart: true, bad: false, sent: false, times: 1 }) } else out.push(x); return }
            out.push(x)
        })
        // The screen saw a restart that left no line, or that is older than the list
        var known = out.filter(function(x) { return x.restart }).pop(), at = ui.restartedAt
        if (at > 0 && (!known || at > known.time + 90) && out.length && at >= out[0].time) {
            var i = 0
            while (i < out.length && out[i].time < at) i++
            out.splice(i, 0, { time: at, text: "", restart: true, bad: false, sent: false, times: 1 })
        }
        known = out.filter(function(x) { return x.restart }).pop()
        page.since = known ? known.time : 0
        out.forEach(function(x) { if (x.restart) x.text = "Printer restarted " + T.clock(new Date(x.time * 1000)) })
        return out
    }
    Timer { interval: page.sent.length ? 700 : 2000; repeat: true; running: page.visible; onTriggered: page.read() }
    readonly property var shown: (wrong ? errors : lines).concat(wrong ? [] : sent.map(function(x) { return { time: x.time, text: x.text, waits: true, sent: true, bad: false, times: 1 } }))
    // Only errors: the last restart stays between the old errors and the new ones
    readonly property var errors: {
        var bad = lines.filter(function(l) { return l.bad }), back = lines.filter(function(l) { return l.restart }).pop()
        if (!back || !bad.length) return bad
        var newer = bad.filter(function(l) { return l.time > since })
        return bad.filter(function(l) { return l.time <= since }).concat([back], newer.length ? newer : [{ time: back.time, text: "No errors since the restart", good: true, bad: false, sent: false, times: 1 }])
    }
    onShownChanged: if (low) Qt.callLater(list.positionViewAtEnd)

    readonly property bool runs: ui.printing || ui.busy || ui.trial !== null || ui.work !== null
    function calm(t) { return /^(M105|M114|M115|M119|HELP|STATUS|GET_\w+|QUERY_\w+|BED_MESH_OUTPUT)(\s|$)/i.test(t) }
    function ready(t) {
        if (/^M112(\s|$)/i.test(t)) { note(t); ui.post("/printer/emergency_stop", {}); return }
        if (/^(RESTART|FIRMWARE_RESTART|SAVE_CONFIG)(\s|$)/i.test(t)) {
            ask.sure("Send " + t + " now?", "The printer software restarts." + (ui.printing ? " This stops the print, and the print cannot continue." : " The printer must home again after that.") + (ui.unsaved && !/^SAVE_CONFIG/i.test(t) ? " A new calibration value is not saved yet, and the restart deletes it. Send SAVE_CONFIG to keep it." : ""), "Send", "Cancel", function() { page.send(t) })
        } else if (runs && !calm(t)) {
            ask.sure("Send " + (t.length > 24 ? t.split(" ")[0] : t) + " now?", (ui.printing ? "A print is running. This command can spoil the print." : "The printer does a job now. This command can disturb it.") + " It waits until the printer finishes its current step.", "Send", "Cancel", function() { page.send(t) })
        } else send(t)
    }
    function note(t) {
        recent = [t].concat(recent.filter(function(x) { return x !== t })).slice(0, 20)
        ui.post("/server/database/item", { namespace: "m1d_screen", key: "console", value: recent })
    }
    function send(t) {
        var mine = { time: Date.now() / 1000, text: t }
        note(t); low = true
        sent = sent.concat([mine])
        ui.command(t, function(ok, why) {
            page.sent = page.sent.filter(function(x) { return x !== mine })
            page.read(); ui.poll()
        })
        again.restart()
    }
    Timer { id: again; interval: 400; onTriggered: page.read() }

    Head { title: "Console"; back: ui.back }
    Btn { anchors.right: parent.right; width: 262; kind: "tile"; radius: 12; icon: "triangle-alert"; label: "Only errors"; flips: page.wrong; runs: false; onTapped: page.wrong = !page.wrong }
    // Motor Noise Cancellation is off for some motors: what to do. It stays until it is corrected
    readonly property bool tells: ui.noiseWhy !== ""
    onTellsChanged: if (low) Qt.callLater(list.positionViewAtEnd)
    onVisibleChanged: if (visible) ui.noiseSeen = ui.noiseWhy
    Rectangle {
        visible: page.tells; y: 80; width: 738; height: 86; radius: 14; color: T.panel
        Rectangle { x: 0; y: 12; width: 4; height: 62; radius: 2; color: T.hot }
        Txt { x: 18; width: ui.noiseTest ? 540 : 702; height: 86; size: 19; wrapMode: Text.WordWrap; maximumLineCount: 3; fontSizeMode: Text.Fit; minimumPixelSize: 16; text: (/noise/i.test(ui.noiseWhy) ? "" : "Motor Noise Cancellation: ") + ui.noiseWhy }
        Btn { visible: ui.noiseTest; x: 576; y: 8; width: 154; height: 70; label: "Calibrate"; onTapped: ui.open("calibrate") }
    }
    // A new version of the upgrades. The line stays until it is installed
    readonly property bool offers: ui.newMod !== ""
    onOffersChanged: if (low) Qt.callLater(list.positionViewAtEnd)
    Rectangle {
        visible: page.offers; y: page.tells ? 174 : 80; width: 738; height: 70; radius: 14; color: T.panel
        Rectangle { x: 18; y: 27; width: 16; height: 16; radius: 8; color: T.updateTint }
        Txt { x: 46; width: 500; height: 70; bold: 600; text: "M1D Unleashed " + ui.newMod + " is available" }
        Btn { x: 576; y: 8; width: 154; height: 54; label: "View"; onTapped: ui.open("updates") }
    }
    Rectangle {
        id: frame
        y: 80 + (page.tells ? 94 : 0) + (page.offers ? 78 : 0); width: 738; height: 378 - y; radius: 14; color: T.panel; clip: true
        ListView {
            id: list
            x: 12; y: 10; width: 714; height: frame.height - 20; clip: true; boundsBehavior: Flickable.StopAtBounds
            model: page.shown
            onMovementEnded: page.low = contentY + height >= contentHeight - 30
            Component.onCompleted: positionViewAtEnd()
            delegate: Item {
                width: list.width; height: Math.max(35, words.implicitHeight + 10)
                readonly property bool past: modelData.bad && modelData.time <= page.since
                Rectangle { visible: modelData.restart === true; x: 12; y: parent.height / 2 - 1; width: 190; height: 2; color: T.frame }
                Rectangle { visible: modelData.restart === true; x: 512; y: parent.height / 2 - 1; width: 190; height: 2; color: T.frame }
                Txt { visible: modelData.restart === true; width: parent.width; height: parent.height; horizontalAlignment: Text.AlignHCenter; size: 19; bold: 600; text: modelData.restart ? modelData.text : "" }
                Rectangle { visible: modelData.bad; opacity: parent.past ? 0.87 : 1; width: 4; height: parent.height - 8; y: 4; radius: 2; color: T.stop }
                Txt { visible: !modelData.restart; x: 12; y: 5; size: 18; color: T.muted; text: T.clock(new Date(modelData.time * 1000)) }
                Rectangle { visible: modelData.sent; x: 68; y: 2; width: Math.min(words.contentWidth + 20, 560); height: words.implicitHeight + 6; radius: 8; color: T.button }
                Txt { id: words; x: modelData.sent ? 78 : 74; y: 5; width: modelData.times > 1 ? 570 : modelData.sent ? 540 : 632; size: 19; bold: modelData.sent ? 600 : 400; wrapMode: Text.WrapAtWordBoundaryOrAnywhere; elide: Text.ElideNone
                      visible: !modelData.restart; opacity: parent.past ? 0.87 : 1; color: modelData.good ? T.ok : modelData.bad ? T.bad : /\bpassed\b|\bcomplete[d]?\b/i.test(modelData.text) && !modelData.sent ? T.ok : T.text; text: modelData.text }
                Turn { visible: modelData.waits === true; anchors.right: parent.right; anchors.rightMargin: 8; y: 4; width: 26; height: 26 }
                Rectangle { visible: modelData.times > 1; anchors.right: parent.right; anchors.rightMargin: 4; y: 4; width: 48; height: 26; radius: 13; color: T.button
                    Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 18; bold: 600; text: "x" + modelData.times } }
            }
        }
        Txt { visible: page.shown.length === 0; anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; color: T.muted; text: page.wrong ? "No errors in the last messages" : "No messages yet" }
        Btn { visible: !page.low; anchors.right: parent.right; anchors.rightMargin: 10; y: frame.height - 80; width: 70; icon: "arrow-down"; onTapped: { page.low = true; list.positionViewAtEnd() } }
    }
    Rectangle {
        y: 386; width: 620; height: 70; radius: 12; color: T.hollow; border.width: 2; border.color: T.frame
        Txt { x: 18; width: 584; height: 70; color: T.muted; text: ui.ready ? "Type a command" : "The printer is not ready" }
        MouseArea { anchors.fill: parent; enabled: ui.online; onClicked: board.show("") }
    }
    Btn { x: 630; y: 386; width: 108; label: "Recent"; on: page.picking; enabled: page.recent.length > 0; onTapped: page.picking = !page.picking }
    Rectangle {
        visible: page.picking; y: 80; width: 738; height: 298; radius: 14; color: T.panel; border.width: 2; border.color: T.text; clip: true
        MouseArea { anchors.fill: parent }
        ListView {
            id: old
            anchors.fill: parent; anchors.margins: 8; clip: true; boundsBehavior: Flickable.StopAtBounds; model: page.recent
            delegate: Rectangle {
                width: old.width; height: 70; radius: 10; color: pick.pressed ? T.pressed : "transparent"
                Txt { x: 14; width: 690; height: 70; bold: 600; text: modelData }
                Rectangle { x: 14; y: 69; width: old.width - 28; height: 1; color: T.line }
                MouseArea { id: pick; anchors.fill: parent; onClicked: { page.picking = false; board.show(modelData) } }
            }
        }
    }
    // Over the whole screen, the menu too
    Typing { id: board; x: -108; y: -12; width: 854; height: 480; recent: page.recent; onSends: (t) => { page.ready(t) } }
}
