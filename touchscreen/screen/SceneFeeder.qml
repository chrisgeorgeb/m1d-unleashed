import QtQuick 2.12

// A person puts filament into the AFS, for toolheads 1 to 6: a finger pushes it into an inlet, then the AFS pulls it in.
// It is the drawing of ScenePull.qml, two times larger: the lower corner with three inlets. A cycle is 6 s
Item {
    id: s
    readonly property color c: "#ffffff"
    readonly property real t: art.t % 6
    readonly property real push: art.step(t, 0.3, 1.9)
    readonly property real pull: Math.max(0, Math.min(1, (t - 2.1) / 2.9))
    readonly property real tip: 402 - 128 * push - 300 * pull       // the end of the filament. The inlet is at 274
    readonly property real keep: 1 - art.step(t, 5.5, 6)
    readonly property int row: 118                                  // the inlet in use
    readonly property bool pulls: t > 2.1 && t < 5
    // The part of the filament that shows between two edges, with marks that run along it
    Component {
        id: strand
        Item {
            id: part
            readonly property int from: parent.from
            readonly property int to: parent.to
            x: from; width: to - from; height: 16; clip: true
            Rectangle {
                x: Math.max(-4, s.tip - part.from); width: Math.max(0, part.width + 4 - x); height: 16; color: s.c; clip: true; border.width: T.lit ? 1 : 0; border.color: T.frame
                Repeater { model: 18; Rectangle { x: index * 28 - parent.x - part.from % 28 + (s.tip % 28 + 28) % 28 - 28; width: 11; height: 16; color: T.marks(s.c) } }
            }
        }
    }
    // The clear tubes to the toolheads
    Repeater { model: 3; Rectangle { x: -6; y: 118 - 52 * index - 14; width: 170; height: 28; color: T.hollow; border.width: 2; border.color: T.frame } }
    Loader { readonly property int from: 0; readonly property int to: 152; y: s.row - 8; opacity: s.keep; sourceComponent: strand }
    // The AFS: the inlets are at the right, with a number beside each
    Rectangle { x: 150; y: -218; width: 160; height: 448; radius: 20; color: T.hollow; border.width: 3; border.color: T.frame }
    Rectangle { x: 174; y: -206; width: 72; height: 424; radius: 16; color: "transparent"; border.width: 2; border.color: T.frame }
    Repeater {
        model: 3
        Item {
            readonly property int n: index + 1
            readonly property bool on: n === 1
            y: 118 - 52 * index
            Rectangle { visible: parent.on; x: 178; y: -23; width: 64; height: 46; radius: 23; color: T.ok; opacity: s.pulls ? 0.3 + 0.2 * Math.sin(art.t * 6) : 0 }
            Rectangle { x: 184; y: -18; width: 52; height: 36; radius: 18; color: parent.on ? T.ok : "transparent" }
            Txt { x: 174; y: -18; width: 72; height: 36; horizontalAlignment: Text.AlignHCenter; size: 28; bold: 600; color: parent.on ? (T.lit ? T.white : T.dark) : T.muted; text: parent.n }
            Rectangle { x: 268; y: -20; width: 28; height: 40; radius: 14; color: T.hollow; border.width: 3; border.color: T.frame }
        }
    }
    Column { x: 174; y: 143; Repeater { model: ["A", "F", "S"]; Txt { width: 72; height: 24; horizontalAlignment: Text.AlignHCenter; size: 24; bold: 600; color: T.text; text: modelData } } }
    // The filament goes into the inlet
    Loader { readonly property int from: 280; readonly property int to: 506; y: s.row - 8; opacity: s.keep; sourceComponent: strand }
    Pic { pic: "finger"; opacity: 1 - art.step(s.t, 2.2, 2.8); x: 446 - 122 * s.push; y: s.row - 26; width: 156; height: 52 }
    // Which way
    Repeater {
        model: 3
        Image { x: 372 - index * 20; y: 58; width: 32; height: 32; rotation: 180; source: T.icon("chevron-right-m"); smooth: true; mipmap: true; opacity: s.t < 2.1 ? 0.25 + 0.75 * Math.max(0, 1 - Math.abs((index - art.t * 4 % 3 + 3) % 3 - 0.5)) : 0 }
    }
    Repeater {
        model: 3
        Image { x: 88 - index * 20; y: 146; width: 32; height: 32; rotation: 180; source: T.icon("chevron-right-m"); smooth: true; mipmap: true; opacity: s.pulls ? 0.25 + 0.75 * Math.max(0, 1 - Math.abs((index - art.t * 4 % 3 + 3) % 3 - 0.5)) : 0 }
    }
}
