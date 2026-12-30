import QtQuick 2.12

// Where each head parks, and how far X moves per turn. As on Sovol's page a change works
// at once, so it can be tried, and is only kept once it is saved.
Item {
    id: page
    property var edits: ({})
    property var before: null       // what to go back to: { docks: "...", x: [a, b] }
    property var xNow: null
    property bool asked: false
    readonly property bool changed: before !== null
    readonly property var t: qmlWebSocketParseProfiles.parseToolChangerProfile() || {}
    readonly property var c: qmlWebSocketParseProfiles.parsePrinterConfigProfile() || {}
    readonly property var x0: [Number(c.primary_x_rotation_distance), Number(c.dual_x_rotation_distance)]
    function start() { edits = ({}); before = null; xNow = null; asked = false }
    function value(i) {
        if (edits[i] !== undefined) return Number(edits[i])
        var row = t["change_pos_t" + (i % 6 + 1)]
        return row && typeof row[Math.floor(i / 6)] === "number" ? row[Math.floor(i / 6)] : NaN
    }
    function text() {
        var zero = t.change_pos_t0 || [], out = ['0: ' + JSON.stringify({ x: zero[0], y: zero[1] })]
        for (var n = 1; n < 7; n++) out.push(n + ": " + JSON.stringify({ x: Number(value(n - 1).toFixed(2)), y: Number(value(n + 5).toFixed(2)) }))
        return "{" + out.join(", ") + "}"
    }
    readonly property bool whole: { var a = t.change_pos_t0; for (var i = 0; i < 12; i++) if (isNaN(value(i))) return false; return !!a && typeof a[0] === "number" && typeof a[1] === "number" }
    function remember() { if (before === null) before = { docks: text(), x: x0.slice() } }
    function change(i, v) { remember(); var e = {}; for (var k in edits) e[k] = edits[k]; e[i] = v.toFixed(2); edits = e; qmlWebSocketClient.setChangeNozzlePosValues(text()) }
    function setX(v) { qmlWebSocketClient.sendGcode("SET_X_ROTATION_DISTANCE_RUNTIME PRIMARY=" + Number(v[0].toFixed(3)) + " DUAL=" + Number(v[1].toFixed(3))) }
    function changeX(i, v) { remember(); var n = (xNow || x0).slice(); n[i] = v; xNow = n; setX(n) }
    function undo() {
        if (before === null) return
        if (Object.keys(edits).length) qmlWebSocketClient.setChangeNozzlePosValues(before.docks)
        if (xNow) setX(before.x)
        edits = ({}); xNow = null; before = null
    }
    function keep() { qmlWebSocketClient.sendGcode("SAVE_CONFIG"); edits = ({}); xNow = null; before = null; wait.show("Restarting the printer software") }
    function save() { if (Object.keys(edits).length) { asked = true; qmlWebSocketClient.saveChangeNozzlePosValues(text()) } else keep() }
    Connections {
        target: qmlWebSocketClient
        ignoreUnknownSignals: true
        onSetChangeNozzlePosError: if (page.visible) { page.undo(); ask.show("The printer did not take that position", "It keeps the old one.", "OK") }
        onSaveChangeNozzlePosResult: (msg) => {
            if (!page.asked) return
            page.asked = false
            if (msg === "ok") page.keep(); else ask.show("The positions were not saved", "Try again, or undo the change.", "OK")
        }
    }
    function leave() { if (changed) ask.sure("Leave without saving?", "The old positions come back.", "Undo and leave", "Stay", function() { page.undo(); ui.back() }); else ui.back() }
    Head { title: "Dock Positions"; back: page.leave }
    Row {
        anchors.right: parent.right; spacing: 10
        Btn { label: "Undo"; enabled: page.changed && !page.asked; onTapped: page.undo() }
        Btn { kind: "main"; label: "Save"; width: 130; idle: !page.changed; enabled: !page.asked && ui.ready && !ui.printing && ui.free
            onTapped: ask.show("Save the new positions?", "Every toolhead change uses them from now on. The printer software restarts.", "Save", "Cancel", page.save) }
    }
    Txt { y: 78; width: 738; height: 28; size: 19; color: T.hot; text: "A wrong value can cause a crash. It works immediately, before you save it." }
    Numbers { y: 112; rows: ["X", "Y"]; high: 84; edits: page.edits; value: page.value; places: 2
        onPicked: (i) => { if (page.whole && ui.free && !ui.busy) nudge.show("T" + (i % 6 + 1) + " dock " + ["X", "Y"][Math.floor(i / 6)], page.value(i), 2, page.value(i) - 5, page.value(i) + 5, function(v) { page.change(i, v) }) } }
    Row {
        y: 346; spacing: 10
        Repeater {
            model: ["X step of toolhead 0", "X step of toolheads 1 to 6"]
            Btn {
                readonly property real v: (page.xNow || page.x0)[index]
                kind: "tile"; width: 364; height: 100; label: modelData; sub: isNaN(v) ? "Not known" : v.toFixed(3) + " mm a turn"; enabled: !isNaN(v) && ui.free && !ui.busy; on: page.xNow !== null && page.xNow[index] !== page.x0[index]
                onTapped: nudge.show(modelData, v, 3, v - 1, v + 1, function(n) { page.changeX(index, n) })
            }
        }
    }
}
