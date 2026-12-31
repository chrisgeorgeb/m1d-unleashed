import QtQuick 2.12

// One scale of the alignment print, as it lies on the bed: at the left (or below) the lines of toolhead 0, at the other side
// the lines of the measured toolhead. The other lines move with the choice, so the picture becomes the same as the print
Item {
    id: s
    property bool upright: false            // the scale for front to back: it stands
    property int lines: 6                   // to each side of the middle
    property var line: null                 // the chosen one, halves lie between two lines. null: none
    property color one: T.white             // toolhead 0
    property color two: T.white
    property string name: ""                // of the measured toolhead, "T3"
    property bool touch: true
    signal chosen(real v)
    readonly property int many: 2 * lines + 1
    readonly property real pitch: (upright ? height - 24 : width - 84) / many - slip
    readonly property real thick: pitch * 0.42
    readonly property real slip: 2          // pixels for each step. The real difference is too small for a screen
    readonly property real middle: upright ? height / 2 : width / 2 + 16
    readonly property real joint: upright ? width / 2 : height / 2
    readonly property real reach: Math.min(112, joint - 46)
    function at(i, first) { return i * (pitch + (first ? slip : 0)) + (first ? 0 : (line === null ? 0 : line) * slip) }
    function place(v) { return upright ? middle - v : middle + v }
    // What was chosen: one pair, or two for a value between them
    Rectangle {
        visible: s.line !== null
        readonly property real wide: s.pitch * (s.line !== null && s.line !== Math.round(s.line) ? 2 : 1)
        readonly property real v: s.line === null ? 0 : s.line * (s.pitch + s.slip)
        x: s.upright ? s.joint - s.reach - 6 : s.place(v) - wide / 2; y: s.upright ? s.place(v) - wide / 2 : s.joint - s.reach - 6
        width: s.upright ? 2 * s.reach + 12 : wide; height: s.upright ? wide : 2 * s.reach + 12
        radius: 8; color: T.button; border.width: 2; border.color: T.ok
    }
    Repeater {
        model: 2
        Item {
            id: comb
            readonly property bool first: index === 0
            readonly property color ink: first ? s.one : s.two
            readonly property bool edge: T.hides(ink)
            readonly property real begin: s.place(s.at(s.upright ? s.lines : -s.lines, first)) - s.pitch * 0.5
            readonly property real all: 2 * s.lines * (s.pitch + (first ? s.slip : 0)) + s.pitch
            // T0 lies below the joint, or at its left
            readonly property bool low: s.upright ? !first : first
            readonly property real back: s.joint + (low ? 1 : -1) * s.reach
            Rectangle { x: s.upright ? comb.back - 3 : comb.begin; y: s.upright ? comb.begin : comb.back - 3; width: s.upright ? 6 : comb.all; height: s.upright ? comb.all : 6; radius: 3; color: comb.ink; border.width: comb.edge ? 1 : 0; border.color: T.line }
            Repeater {
                model: s.many
                Rectangle {
                    readonly property int i: index - s.lines
                    readonly property real more: i === 0 ? 20 : i % 3 === 0 ? 9 : 0
                    readonly property real size: s.reach - 2 + more
                    readonly property real c: s.place(s.at(i, comb.first))
                    readonly property real from: comb.low ? s.joint + 2 : s.joint - 2 - size
                    x: s.upright ? from : c - s.thick / 2; y: s.upright ? c - s.thick / 2 : from
                    width: s.upright ? size : s.thick; height: s.upright ? s.thick : size; radius: 2
                    color: comb.ink; border.width: comb.edge ? 1 : 0; border.color: T.line
                }
            }
        }
    }
    Txt { x: s.upright ? s.joint - s.reach - 58 : 10; y: s.upright ? s.middle - 15 : s.joint + s.reach - 44; width: 34; height: 30; size: 20; bold: 600; text: "T0" }
    Txt { x: s.upright ? s.joint + s.reach + 26 : 10; y: s.upright ? s.middle - 15 : s.joint - s.reach + 14; width: 34; height: 30; size: 20; bold: 600; text: s.name }
    MouseArea {
        anchors.fill: parent; enabled: s.touch; preventStealing: true
        function take(m) { var v = s.upright ? s.middle - m.y : m.x - s.middle; s.chosen(Math.max(-s.lines, Math.min(s.lines, Math.round(v / (s.pitch + s.slip))))) }
        onPressed: take(mouse); onPositionChanged: take(mouse)
    }
}
