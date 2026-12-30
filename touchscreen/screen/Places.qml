import QtQuick 2.12

// Head offsets from T0. Saved in one go, like Sovol's page: {number of the cell: "value"}
Item {
    id: page
    property var edits: ({})
    readonly property bool changed: Object.keys(edits).length > 0
    property bool asked: false
    readonly property var t: qmlWebSocketParseProfiles.parseToolChangerProfile() || {}
    function start() { edits = ({}); asked = false }
    function value(i) {
        if (edits[i] !== undefined) return Number(edits[i])
        var row = t["offset_t" + (i % 6 + 1)]
        return row && typeof row[Math.floor(i / 6)] === "number" ? row[Math.floor(i / 6)] : NaN
    }
    function change(i, v) { var e = {}; for (var k in edits) e[k] = edits[k]; e[i] = v.toFixed(3); edits = e }
    Connections {
        target: qmlWebSocketClient
        ignoreUnknownSignals: true
        onSetXyzOffsetValuesResult: (msg) => {
            if (!page.asked) return
            page.asked = false
            if (msg === "ok") { page.edits = ({}); wait.show("Restarting the printer software"); ui.restartUnless() }
            else ask.show("The positions were not saved", "The printer keeps the old ones. Try again.", "OK")
        }
    }
    function leave() { if (changed) ask.sure("Leave without saving?", "Your changes on this page are not saved.", "Discard", "Stay", ui.back); else ui.back() }
    Head { title: "Toolhead Offsets"; back: page.leave }
    Btn { anchors.right: parent.right; kind: "main"; label: "Save"; width: 160; idle: !page.changed; enabled: !page.asked && ui.ready && !ui.printing && ui.free
        onTapped: ask.show("Save the new positions?", "Prints line up with these from now on. The printer software restarts.", "Save", "Cancel", function() { page.asked = true; qmlWebSocketClient.setXyzOffsetValues(page.edits) }) }
    Txt { y: 76; width: 738; height: 28; size: 19; color: T.muted; text: "Distance from toolhead 0 in mm. Calibration sets these, so change them only by a little." }
    Numbers { y: 110; rows: ["X", "Y", "Z"]; high: 76; edits: page.edits; value: page.value; places: 3
        onPicked: (i) => { nudge.show("T" + (i % 6 + 1) + " " + ["X", "Y", "Z"][Math.floor(i / 6)], page.value(i), 3, page.value(i) - 5, page.value(i) + 5, function(v) { page.change(i, v) }) } }
    Row {
        y: 386; spacing: 8
        Txt { width: 92; height: 70; size: 19; color: T.muted; text: "Camera\npictures" }
        Repeater {
            model: 7
            Btn {
                readonly property string file: "/home/sovol/klipper/imgs/debug_calc/" + (index ? "B" : "A") + "_debug_" + Math.max(1, index) + ".jpg"
                width: 82; label: "T" + index; enabled: page.visible && qmlWebSocketClient.isFile("file://" + file)
                onTapped: { photo.title = "T" + index + " from below"; photo.source = "file://" + file; photo.visible = true }
            }
        }
    }
    Rectangle {
        id: photo
        property string title: ""
        property string source: ""
        visible: false; x: -4; y: -12; width: 754; height: 480; color: T.bg
        MouseArea { anchors.fill: parent; onClicked: photo.visible = false }
        Image { anchors.fill: parent; anchors.topMargin: 90; anchors.bottomMargin: 10; fillMode: Image.PreserveAspectFit; cache: false; asynchronous: true; source: photo.visible ? photo.source : "" }
        Head { x: 8; y: 12; title: photo.title; back: function() { photo.visible = false } }
    }
}
