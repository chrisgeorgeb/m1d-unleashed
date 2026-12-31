import QtQuick 2.12

// A value on a line. It sends nothing while the finger moves; it sends once when the finger lifts.
// A touch on the line moves the knob there, and exactly to a mark that is near. A drag goes on from that place.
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
    property real live: -1          // the real value while it goes to the set one: the part between them is orange
    property bool signs: true       // a minus and a plus at the ends
    property bool bubble: true      // the value above the finger
    readonly property int edge: signs ? 88 : 22
    readonly property real shown: ui.shown(key, value)
    readonly property bool drags: knob.drags
    property real asked: 0          // where the finger has it
    readonly property real at: drags ? asked : shown
    readonly property real full: live >= 0 ? Math.min(live, at) : Math.min(normal, at)       // the end of the white part
    readonly property real span: width - 2 * edge
    function place(v) { return edge + span * (Math.max(least, Math.min(most, v)) - least) / (most - least) }
    function snap(v) { return Number(Math.max(least, Math.min(most, Math.round(v / by) * by)).toFixed(4)) }
    function touch(px) {
        var close = null, reach = Math.max(18, 0.75 * span * by / (most - least))
        marks.forEach(function(m) { var d = Math.abs(place(m) - px); if (d <= reach && (close === null || d < Math.abs(place(close) - px))) close = m })
        return close !== null ? close : snap(least + (px - edge) / span * (most - least))
    }
    function put(v, wait) { v = snap(v); if (Math.abs(v - shown) <= 0.0001) return; if (taker) taker(v); else ui.want(key, label, v, script, wait) }
    height: 96
    Rectangle { x: line.edge; y: 28; width: line.span; height: 24; radius: 12; color: T.button }
    // From the real value to the set one, up or down
    Rectangle { visible: line.live >= 0 && Math.abs(line.live - line.at) > 0.001; x: line.place(line.full) - (line.full > line.least ? 12 : 0); y: 28; width: line.place(Math.max(line.live, line.at)) - x; height: 24; radius: 12; color: line.enabled ? T.hot : T.line }
    Rectangle { visible: line.live >= 0 ? line.full > line.least + 0.001 : line.at > line.least; x: line.edge; y: 28; width: Math.max(line.live >= 0 ? 12 : 24, line.place(line.full) - line.edge); height: 24; radius: 12; color: line.enabled ? T.text : T.line }
    Rectangle { visible: line.at > line.normal && line.normal > line.least; x: line.place(line.normal) - 12; y: 28; width: 12; height: 24; color: line.enabled ? T.text : T.line }     // no round end where the orange begins
    Rectangle { visible: line.at > line.normal; x: line.place(line.normal) - 1; y: 28; width: line.place(line.at) - x; height: 24; color: line.enabled ? T.hot : T.line }
    Rectangle { visible: line.normal > line.least && line.normal < line.most && line.at < line.normal; x: line.place(line.normal) - 1.5; y: 34; width: 3; height: 12; color: T.muted }
    Repeater {
        model: line.marks
        Item {
            x: line.place(modelData)
            Rectangle { visible: modelData > line.least && modelData < line.most && Math.abs(modelData - line.normal) > 0.0001; x: -1.5; y: 34; width: 3; height: 12; color: modelData < line.at ? T.panel : T.muted }
            Txt { x: -40; y: 62; width: 80; horizontalAlignment: Text.AlignHCenter; size: 18; bold: Math.abs(modelData - line.at) < 0.001 ? 600 : 400; color: Math.abs(modelData - line.at) < 0.001 ? T.text : T.muted; text: line.brief(modelData) }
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
        property bool slid: false       // the finger moved: it is a drag, not a touch
        property real from: 0
        property real fromY: 0
        property real grip: 0
        x: line.signs ? line.edge - 18 : 0; y: -2; width: line.width - 2 * x; height: line.marks.length ? 98 : 84; preventStealing: slid       // up or down moves the page
        onPressed: {
            var p = mapToItem(line, mouse.x, mouse.y), on = p.x - line.place(line.shown)
            from = p.x; fromY = p.y; slid = false
            // On the knob, the finger takes it where it is. Beside it, the knob comes to the finger
            line.asked = Math.abs(on) <= 26 ? line.shown : line.touch(p.x)
            grip = p.x - line.place(line.asked); drags = true
        }
        onPositionChanged: {
            if (!drags) return
            var p = mapToItem(line, mouse.x, mouse.y)
            if (p.y < -90 || p.y > 170) { drags = false; return }       // well off the line: nothing changes
            var side = Math.abs(p.x - from), away = Math.abs(p.y - fromY)
            if (!slid && away > 20 && away > side) { drags = false; return }        // it wants to move the page, not the value
            if (!slid && side < Math.max(8, away + 1)) return       // a finger is never fully still
            slid = true
            line.asked = line.snap(line.least + (p.x - grip - line.edge) / line.span * (line.most - line.least))
        }
        onReleased: { if (drags) line.put(line.asked, 0); drags = false }
        onCanceled: drags = false
    }
}
