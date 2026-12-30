import QtQuick 2.12

// A value on a line. It sends nothing while the finger moves; it sends once when the finger lifts.
// Only the knob can be dragged: a touch on the line does nothing. With taker, a touch on a step selects it.
Item {
    id: line
    property string key: ""
    property string label: ""
    property real value: 0
    property real least: 0
    property real most: 1
    property real by: 0.05
    property var marks: []          // values with a mark and a number below
    property var words: function(v) { return Math.round(v * 100) + "%" }
    property var brief: function(v) { return String(Math.round(v * 100)) }
    property var script: null
    property var taker: null         // function(value), instead of a command: it can ask first
    property real normal: most      // above this value the line is orange
    property bool signs: true       // a minus and a plus at the ends
    property bool bubble: true      // the value above the finger
    readonly property int edge: signs ? 88 : 22
    readonly property real shown: ui.shown(key, value)
    readonly property bool drags: knob.drags
    property real asked: 0          // where the finger has it
    readonly property real at: drags ? asked : shown
    readonly property real span: width - 2 * edge
    function place(v) { return edge + span * (Math.max(least, Math.min(most, v)) - least) / (most - least) }
    function snap(v) { return Number(Math.max(least, Math.min(most, Math.round(v / by) * by)).toFixed(4)) }
    function put(v, wait) { v = snap(v); if (Math.abs(v - shown) <= 0.0001) return; if (taker) taker(v); else ui.want(key, label, v, script, wait) }
    height: 96
    Rectangle { x: line.edge; y: 28; width: line.span; height: 24; radius: 12; color: T.button }
    Rectangle { visible: line.normal < line.most; x: line.place(line.normal); y: 28; width: line.place(line.most) - x; height: 24; radius: 12; color: T.hot; opacity: 0.28 }
    Rectangle { visible: line.at > line.least; x: line.edge; y: 28; width: Math.max(24, line.place(Math.min(line.normal, line.at)) - line.edge); height: 24; radius: 12; color: line.enabled ? T.text : T.line }
    Rectangle { visible: line.at > line.normal && line.normal > line.least; x: line.place(line.normal) - 12; y: 28; width: 12; height: 24; color: line.enabled ? T.text : T.line }     // no round end where the orange begins
    Rectangle { visible: line.at > line.normal; x: line.place(line.normal) - 1; y: 28; width: line.place(line.at) - x; height: 24; color: line.enabled ? T.hot : T.line }
    Repeater {
        model: line.marks
        Item {
            x: line.place(modelData)
            Rectangle { visible: modelData > line.least && modelData < line.most && Math.abs(modelData - line.normal) > 0.0001; x: -1.5; y: 34; width: 3; height: 12; color: modelData < line.at ? T.panel : T.muted }
            Txt { x: -40; y: 62; width: 80; horizontalAlignment: Text.AlignHCenter; size: 18; bold: Math.abs(modelData - line.at) < 0.001 ? 600 : 400; color: Math.abs(modelData - line.at) < 0.001 ? T.text : T.muted; text: line.brief(modelData) }
            MouseArea { visible: line.taker !== null; x: -width / 2; y: -2; width: Math.min(150, line.span * line.by / (line.most - line.least)); height: 98; onClicked: line.put(modelData, 0) }
        }
    }
    Plain { visible: line.signs; x: 0; y: 5; icon: "minus"; enabled: line.enabled && line.shown > line.least + 0.0001; onTapped: line.put(line.shown - line.by, 600) }
    Plain { visible: line.signs; x: line.width - 70; y: 5; icon: "plus"; enabled: line.enabled && line.shown < line.most - 0.0001; onTapped: line.put(line.shown + line.by, 600) }
    Rectangle {
        readonly property int size: line.drags ? 58 : 44
        x: line.place(line.at) - size / 2; y: 40 - size / 2; width: size; height: size; radius: size / 2; color: line.enabled ? T.text : T.muted; border.width: line.drags ? 5 : 3; border.color: line.drags ? T.frame : T.panel
    }
    Rectangle {
        visible: line.drags && line.bubble; x: line.place(line.at) - 46; y: -38; width: 92; height: 42; radius: 10; color: T.main
        Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; bold: 600; color: T.mainText; text: line.words(line.asked) }
    }
    MouseArea {
        id: knob
        property bool drags: false
        property real grip: 0
        x: drags ? 0 : line.place(line.shown) - 42; y: drags ? 0 : -2; width: drags ? line.width : 84; height: 84; preventStealing: true
        onPressed: { var p = mapToItem(line, mouse.x, mouse.y); grip = p.x - line.place(line.shown); line.asked = line.shown; drags = true }
        onPositionChanged: {
            if (!drags) return
            var p = mapToItem(line, mouse.x, mouse.y)
            if (p.y < -90 || p.y > 170) { drags = false; return }       // well off the line: nothing changes
            line.asked = line.snap(line.least + (p.x - grip - line.edge) / line.span * (line.most - line.least))
        }
        onReleased: { if (drags) line.put(line.asked, 0); drags = false }
        onCanceled: drags = false
    }
}
