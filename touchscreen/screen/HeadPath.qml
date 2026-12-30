import QtQuick 2.12

// Spool, feeder and nozzle, joined by the filament as far as it has got
Item {
    id: path
    property var head: ({})
    property real share: 1
    property int gap: 0             // room under the spool, for a line of text
    // The filament moves now: 1 to the nozzle, -1 back to the spool, 0 it stands still.
    property int way: 0
    property real tick: 0
    readonly property bool moves: way !== 0 && visible
    Clock { on: path.moves; onMoved: path.tick = (path.tick + 10 * seconds) % 7 }
    readonly property int s: head.state
    readonly property color c: head.color
    readonly property bool atFeeder: s === 1 || s === 2 || head.inside === true
    readonly property string tube: (head.tube || {}).state || ""     // put in by a person: see followFeeder in Main.qml
    // How far it is in the tube, 0 to 1. 1 is the place where it waits, just before the head
    readonly property real along: ui.alongOf(head)
    readonly property bool free: (head.frees === true && head.inTool !== true) || tube === "waiting"         // unloaded: the end lies at the edge of the feeder
    readonly property bool atNozzle: s === 2 || s === 3
    readonly property bool atHead: atNozzle || (head.inside === true && !free)      // in the head, maybe not at the nozzle
    readonly property int edge: T.hides(c) ? 1 : 0
    width: 58; height: 178

    Spool { width: 58; share: path.share; full: path.atFeeder; filament: path.c }
    // With a gap the feeder is lower and the rest is shorter
    readonly property int first: 53 + gap
    readonly property int feeder: gap ? 88 : 76
    Repeater {                      // the empty path
        model: 11
        Rectangle { x: 28; y: path.first + 3 + index * 8; visible: y < 136; width: 3; height: 3; color: T.faded }
    }
    Rectangle { visible: path.atFeeder; x: 27 - path.edge; y: path.first; width: 5 + 2 * path.edge; height: path.feeder - path.first + (path.free ? 0 : 3); color: path.c; border.width: path.edge; border.color: T.frame }
    Rectangle { visible: path.atHead; x: 27 - path.edge; y: path.feeder + 22; width: 5 + 2 * path.edge; height: 138 - y; color: path.c; border.width: path.edge; border.color: T.frame }
    Rectangle { visible: path.along > 0; x: 27 - path.edge; y: path.feeder + 22; width: 5 + 2 * path.edge; height: 2 + (106 - path.feeder) * path.along; color: path.c; border.width: path.edge; border.color: T.frame }
    Rectangle {                     // feeder
        x: 16; y: path.feeder; width: 26; height: 24; radius: 6
        color: T.hollow; border.color: T.frame; border.width: 2
        Rectangle {
            anchors.centerIn: parent; width: 12; height: 12; radius: 6
            color: path.atFeeder && !path.free ? path.c : "transparent"
            border.width: 2; border.color: path.atFeeder && !path.free ? (path.edge ? T.frame : path.c) : T.faded
        }
    }
    Rectangle {                     // nozzle: tip, then body
        x: 24; y: 154; width: 11; height: 16; radius: 2
        color: path.atNozzle ? path.c : T.hollow; border.color: T.frame; border.width: 2
    }
    Rectangle {
        x: 18; y: 136; width: 23; height: 21; radius: 3
        color: path.atHead ? path.c : T.hollow; border.color: T.frame; border.width: 2
    }

    Item {                          // moving: the filament gets thicker, and marks run along it
        visible: path.moves; x: 24; y: path.first; width: 11; height: 137 - y; clip: true
        readonly property real step: path.way > 0 ? path.tick * 2 : 14 - path.tick * 2
        Rectangle { anchors.fill: parent; color: path.c }
        Repeater { model: 7; Rectangle { y: index * 14 - 14 + parent.step; width: 11; height: 6; color: T.marks(path.c) } }
        Rectangle { width: 1; height: parent.height; color: T.frame }
        Rectangle { x: 10; width: 1; height: parent.height; color: T.frame }
    }
}
