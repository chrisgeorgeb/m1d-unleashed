import QtQuick 2.12

// Changes one number in small steps, over the page
Rectangle {
    id: nudge
    property string title: ""
    property real now: 0
    property real was: 0
    property real least: -1000
    property real most: 1000
    property real step: 0.1
    property int places: 2
    property var action: null
    function show(t, value, p, lo, hi, f) { title = t; now = was = value; places = p; least = lo; most = hi; step = 0.1; action = f; visible = true }
    function add(by) { now = Math.max(least, Math.min(most, Number((now + by).toFixed(4)))) }
    visible: false
    color: T.shade
    MouseArea { anchors.fill: parent }
    Rectangle {
        anchors.centerIn: parent; width: 620; height: 396; radius: 18; color: T.panel
        Txt { x: 20; y: 16; width: 580; size: 26; bold: 600; text: nudge.title }
        Btn { x: 20; y: 70; width: 120; height: 90; icon: "minus"; enabled: nudge.now > nudge.least; onTapped: nudge.add(-nudge.step) }
        Txt { x: 150; y: 70; width: 320; height: 60; horizontalAlignment: Text.AlignHCenter; size: 40; bold: 600; text: nudge.now.toFixed(nudge.places) + " mm" }
        Txt { x: 150; y: 128; width: 320; horizontalAlignment: Text.AlignHCenter; size: 19; color: T.muted; text: Math.abs(nudge.now - nudge.was) < 0.00005 ? "Not changed" : "Was " + nudge.was.toFixed(nudge.places) + " mm" }
        Btn { x: 480; y: 70; width: 120; height: 90; icon: "plus"; enabled: nudge.now < nudge.most; onTapped: nudge.add(nudge.step) }
        Txt { x: 20; y: 186; height: 70; color: T.muted; text: "Step" }
        Row {
            x: 100; y: 186; spacing: 10
            Repeater { model: nudge.places > 2 ? [0.001, 0.01, 0.1, 1] : [0.01, 0.1, 1, 10]
                Btn { width: 117; label: String(modelData); on: nudge.step === modelData; onTapped: nudge.step = modelData } }
        }
        Row {
            x: 20; y: 296; spacing: 10
            Btn { width: 285; height: 80; kind: "cancel"; label: "Cancel"; onTapped: nudge.visible = false }
            Btn { width: 285; height: 80; kind: "main"; label: "Use this"; onTapped: { nudge.visible = false; if (nudge.action && nudge.now !== nudge.was) nudge.action(nudge.now) } }
        }
    }
}
