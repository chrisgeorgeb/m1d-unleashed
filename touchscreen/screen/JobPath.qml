import QtQuick 2.12

// The drawing of one head during a load or unload: the spool, the feeder and the nozzle of HeadPath.qml, with a small
// moving picture for each step in place of a word. It is as wide as the tile, and nothing moves when a job starts.
Item {
    id: path
    property var head: ({})
    property real share: 1
    property int gap: 26
    // home, change, heat, shape, cool, pull, rewind, feed, heatfeed (both at once), tube (it waits in front of the head),
    // purge, wait, done, problem
    property string step: "wait"
    property real part: 0           // how far this step is, 0 to 1: the heat, or the way of the filament. -1: not known
    property real along: 0          // a head that waits for its turn: how far its filament lies along the tube
    property real warm: 0           // heat and feed at once: how hot the head is, 0 to 1. part is then the way of the filament
    property bool full: false       // the filament is in the head
    property bool atHead: true      // where the problem is: the head, or else the feeder
    property bool still: false      // waits for its turn
    property real t: 0
    width: 98; height: 218
    onStepChanged: t = 0
    Clock { on: path.visible && !path.still && (path.step !== "tube" || path.heats) && !(path.step === "done" && path.t > 1); onMoved: path.t += seconds }

    readonly property color c: head.color || "#ffffff"
    readonly property int edge: T.hides(c) ? 1 : 0
    readonly property int mid: 49
    readonly property int first: 53 + gap
    readonly property int feeder: gap ? 88 : 76
    readonly property bool hot: heats || step === "shape" || step === "purge"
    readonly property color tint: step === "problem" && atHead ? T.bad : step === "cool" ? T.timeTint : hot ? T.hot : T.frame
    readonly property bool heats: step === "heat" || step === "heatfeed" || (step === "tube" && warm > 0.05)      // the filament can wait while the head heats
    function turn(time) { return (t % time) / time }
    function ease(v) { v = Math.max(0, Math.min(1, v)); return v * v * (3 - 2 * v) }

    // Homing: the head goes from end to end. Change: the carriage comes, holds the head and takes it down
    readonly property real sweep: step === "home" ? Math.sin(t * 2.4) : 0
    readonly property real side: sweep * 24
    readonly property real far: turn(3.2)
    readonly property real gone: step === "change" ? (far < 0.5 ? 0 : far < 0.86 ? ease((far - 0.5) / 0.2) : 1 - ease((far - 0.86) / 0.14)) : 0
    readonly property real low: gone * 24

    // Where the filament ends
    readonly property bool runs: step === "pull" || step === "rewind" || step === "feed" || step === "heatfeed" || step === "purge" || step === "shape"
    readonly property int way: step === "pull" || step === "rewind" ? -1 : step === "shape" ? (turn(1.6) < 0.5 ? 1 : -1) : 1
    readonly property real tip: step === "pull" ? 168 - 44 * ease(turn(2.4) / 0.85) : step === "rewind" ? 124 - 11 * Math.max(0, part) : step === "feed" || step === "heatfeed" ? 113 + 18 * Math.max(0, part) : step === "tube" ? 113 + 18 * Math.max(0, part) : full ? 138 : 0
    readonly property bool inHead: full && step !== "pull" && step !== "rewind" && step !== "feed" && step !== "heatfeed" && step !== "tube"
    readonly property int flow: Math.floor(t * 10) % 7 * 2

    Spool { x: 20; width: 58; share: path.share; full: true; filament: path.c }
    Item {                          // the spool turns: a light band goes round the filament
        visible: path.step === "rewind" || path.step === "feed" || path.step === "heatfeed" || path.step === "purge"
        readonly property real thick: (14 + 28 * Math.max(0.12, Math.min(1, path.share))) * 58 / 64
        x: 34; y: 27 - thick / 2; width: 30; height: thick; clip: true
        Repeater { model: 4; Rectangle { y: ((index * 14 + (path.way > 0 ? path.flow : 14 - path.flow)) % 56) - 8; width: 30; height: 4; color: T.marks(path.c); opacity: 0.55 } }
    }
    Repeater {                      // the empty path
        model: 11
        Rectangle { x: 48; y: path.first + 3 + index * 8; visible: y < 136 && path.step !== "home" && path.step !== "change"; width: 3; height: 3; color: T.faded }
    }
    Rectangle { x: 47 - path.edge; y: path.first; width: 5 + 2 * path.edge; height: path.feeder - path.first + 3; color: path.c; border.width: path.edge; border.color: T.frame }
    Rectangle {                     // the filament or its empty tube, from the feeder to the head, also when that moves
        readonly property real down: 26 + path.low
        readonly property real reach: Math.sqrt(down * down + path.side * path.side)
        visible: path.inHead || path.step === "home" || path.step === "change"
        x: path.mid + path.side / 2 - width / 2 + 0.5; y: 125 + path.low / 2 - reach / 2; width: path.inHead ? 5 + 2 * path.edge : 3; height: reach
        rotation: -Math.atan2(path.side, down) * 57.2958
        color: path.inHead ? path.c : T.faded; border.width: path.inHead ? path.edge : 0; border.color: T.frame
    }

    Rectangle { visible: path.step === "wait" && path.still && !path.inHead && path.along > 0; x: 47 - path.edge; y: path.feeder + 22; width: 5 + 2 * path.edge; height: 2 + (106 - path.feeder) * path.along; color: path.c; border.width: path.edge; border.color: T.frame }
    // Without the line of text the feeder is higher: the filament between it and the part above
    Rectangle { visible: path.inHead && !path.runs && height > 0; x: 47 - path.edge; y: path.feeder + 22; width: 5 + 2 * path.edge; height: 114 - y; color: path.c; border.width: path.edge; border.color: T.frame }

    // Under and behind the head
    Item {                          // homing: the rail with its two ends
        visible: path.step === "home"; anchors.fill: parent
        Rectangle { x: 8; y: 145; width: 82; height: 3; color: T.frame }
        Repeater { model: 2; Rectangle { readonly property bool met: (index ? path.sweep : -path.sweep) > 0.93; x: index ? 88 : 4; y: 132; width: 6; height: 29; radius: 2; color: met ? T.ok : T.frame } }
    }
    Item {                          // head change: the dock, and the carriage that comes for the head
        visible: path.step === "change"; anchors.fill: parent
        readonly property real come: path.far < 0.3 ? path.ease(path.far / 0.3) : 1
        Rectangle { x: 24; y: 128; width: 51; height: 3; color: T.frame }
        Rectangle { x: 24; y: 128; width: 3; height: 24; color: T.frame }
        Rectangle { x: 72; y: 128; width: 3; height: 24; color: T.frame }
        Rectangle { x: 2; y: 201 + path.low - 55 * parent.come; width: 94; height: 3; color: T.faded }
        Rectangle {
            id: fork; readonly property bool holds: path.far > 0.36 && path.far < 0.96
            x: 29; y: 187 - 55 * parent.come + path.low; width: 41; height: 30; radius: 4; color: "transparent"; border.width: 3; border.color: holds ? T.ok : T.hot
        }
    }

    // The head: tip, then body
    Item {
        id: nozzle
        x: path.side; y: path.low; width: 98; height: 218
        readonly property real level: path.step === "heatfeed" || path.step === "tube" ? Math.max(0, Math.min(1, path.warm)) : path.step === "heat" || path.step === "cool" ? Math.max(0, Math.min(1, path.part)) : 0
        readonly property bool glass: path.step === "pull" || path.heats || path.step === "cool"
        Rectangle { x: 44; y: 154; width: 11; height: 16; radius: 2; color: path.inHead && !parent.glass ? path.c : T.hollow; border.color: path.tint; border.width: 2 }
        Rectangle { x: 38; y: 136; width: 23; height: 21; radius: 3; color: path.inHead && !parent.glass ? path.c : T.hollow; border.color: path.tint; border.width: 2 }
        Item {                      // the heat in it, from the tip up
            visible: nozzle.level > 0; x: 38; width: 23; height: 30 * nozzle.level; y: 168 - height; clip: true
            Rectangle { x: 8; y: parent.height - 14; width: 7; height: 14; color: path.tint }
            Rectangle { x: 2; y: parent.height - 30; width: 19; height: 17; color: path.tint }
        }
    }

    Item {                          // filament that moves is thicker, with marks that run along it
        visible: path.runs; x: 44; y: path.first; width: 11; height: Math.max(0, (path.step === "purge" || path.step === "shape" ? 137 : path.tip) - y); clip: true
        readonly property int at: path.way > 0 ? path.flow : 12 - path.flow
        Rectangle { anchors.fill: parent; color: path.c }
        Repeater { model: 9; Rectangle { y: index * 14 - 14 + parent.at; width: 11; height: 6; color: T.marks(path.c) } }
        Rectangle { width: 1; height: parent.height; color: T.frame }
        Rectangle { x: 10; width: 1; height: parent.height; color: T.frame }
    }
    Item {                          // the filament waits in the tube, in front of the head
        visible: path.step === "tube"; anchors.fill: parent
        Rectangle { x: 47 - path.edge; y: path.feeder + 22; width: 5 + 2 * path.edge; height: path.tip - y; color: path.c; border.width: path.edge; border.color: T.frame }
        Rectangle { x: 40; y: path.tip; width: 19; height: 3; color: T.hot }
    }
    Rectangle {                     // the feeder, in front of the filament. Its wheel turns
        x: 36; y: path.feeder; width: 26; height: 24; radius: 6; color: T.hollow; border.width: 2; border.color: path.step === "problem" && !path.atHead ? T.bad : T.frame
        Rectangle {
            anchors.centerIn: parent; width: 14; height: 14; radius: 7; color: path.c; border.width: path.edge * 2; border.color: T.frame
            rotation: path.step === "rewind" || path.step === "feed" || path.step === "heatfeed" || path.step === "purge" ? path.way * path.t * 200 % 360 : 0
            Rectangle { anchors.centerIn: parent; width: 14; height: 3; color: T.hollow }
            Rectangle { anchors.centerIn: parent; width: 3; height: 14; color: T.hollow }
        }
    }

    Repeater {                      // heating: warm air under the nozzle
        model: path.heats ? 3 : 0
        Item {
            x: 30 + index * 16; y: 176; width: 8; height: 34
            Repeater {
                model: 4
                Rectangle {
                    readonly property real on: (Math.sin(path.t * 6 + index * 1.3) + 1) / 2
                    x: 2; y: index * 8; width: 3; height: 10; radius: 1; rotation: index % 2 ? 28 : -28; color: T.hot; opacity: 0.25 + 0.75 * on
                }
            }
        }
    }
    Repeater {                      // cooling: air from both sides
        model: path.step === "cool" ? 6 : 0
        Rectangle {
            readonly property int row: index % 3
            readonly property real go: (path.t * 1.1 + row * 0.33) % 1
            x: index < 3 ? 4 + 18 * go : 82 - 18 * go; y: 138 + row * 12; width: 12; height: 3; radius: 1; color: T.timeTint; opacity: go < 0.2 ? go * 5 : go > 0.7 ? (1 - go) * 3.3 : 1
        }
    }
    Image { visible: path.step === "cool"; x: 35; y: 180; width: 28; height: 28; source: T.icon("snowflake", ""); rotation: path.t * 24 % 360; smooth: true; mipmap: true }
    Item {                          // shaping: the tip goes out a little and back in
        visible: path.step === "shape"; readonly property real out: Math.sin(path.turn(1.6) * 3.1416)
        x: 45; y: 170; width: 9; height: 22 * out; clip: true
        Rectangle { y: parent.height - 24; width: 9; height: 18; color: path.c }
        Rectangle { x: 2; y: parent.height - 8; width: 5; height: 8; radius: 2; color: path.c }
    }
    Item {                          // purging: plastic comes out and falls
        visible: path.step === "purge"; anchors.fill: parent
        readonly property real go: path.turn(1.8)
        Rectangle { x: 46; y: 170 + (parent.go > 0.72 ? (parent.go - 0.72) * 110 : 0); width: 7; height: Math.max(0, Math.min(1, parent.go / 0.72) * 32 - (parent.go > 0.72 ? (parent.go - 0.72) * 110 : 0)); radius: 3; color: path.c; border.width: path.edge; border.color: T.frame }
        Repeater { model: 3; Rectangle { x: 32 + index * 4; y: 210 - index * 5; width: 35 - index * 8; height: 6; radius: 3; color: path.c; border.width: 1; border.color: T.frame; opacity: index === 2 ? path.turn(1.8) : 1 } }
    }
    Repeater {                      // the end of a job, or a head that waits for its turn
        model: path.step === "wait" ? 3 : 0
        Rectangle { x: 30 + index * 15; y: 184; width: 9; height: 9; radius: 5; color: path.still ? T.faded : T.text; opacity: path.still ? 1 : Math.floor(path.t * 3) % 3 === index ? 1 : 0.3 }
    }
    Item {                          // done
        visible: path.step === "done"; readonly property real grow: path.ease(path.t / 0.35)
        x: 32; y: 178; width: 34; height: 34
        Rectangle { anchors.centerIn: parent; width: 34 + 26 * path.ease((path.t - 0.2) / 0.7); height: width; radius: width / 2; color: "transparent"; border.width: 2; border.color: T.ok; opacity: Math.max(0, 1 - path.t) }
        Rectangle { anchors.centerIn: parent; width: 34 * parent.grow; height: width; radius: width / 2; color: T.ok }
        Image { anchors.centerIn: parent; width: 24 * parent.grow; height: width; source: T.lit ? "icons/check.png" : "icons/check-d.png"; smooth: true; mipmap: true }
    }
    Item {                          // a problem: beside the part that has it
        visible: path.step === "problem"; anchors.fill: parent
        readonly property real beat: (Math.sin(path.t * 4) + 1) / 2
        Rectangle { x: path.atHead ? 29 : 28; y: path.atHead ? 128 : path.feeder - 8; width: path.atHead ? 41 : 42; height: path.atHead ? 48 : 40; radius: 9; color: "transparent"; border.width: 3; border.color: T.bad; opacity: 0.25 + 0.75 * parent.beat }
        Rectangle { x: 34; y: 182; width: 30; height: 30; radius: 15; color: T.bad; Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 24; bold: 600; color: T.hollow; text: "!" } }
    }
}
