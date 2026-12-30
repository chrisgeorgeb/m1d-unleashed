import QtQuick 2.12

// The filament goes into the head, or back out of it. At "Extrude and retract" it goes both ways
Item {
    id: s
    readonly property string step: ui.busy ? ui.jobNow : ui.pulls ? "feed" : ""
    readonly property bool both: step === "shape"
    readonly property bool down: both ? art.t % 1.6 < 0.8 : art.kind === "in"
    readonly property bool out: down && step !== "feed" && step !== "heatfeed"      // plastic comes out of the nozzle
    readonly property bool hot: step === "" || step === "purge" || step === "shape" || step === "heatfeed"
    readonly property color c: ui.busy && ui.jobHead >= 0 ? ui.heads[ui.jobHead].color || T.hot : ui.pulls && ui.pulls.head >= 0 ? ui.heads[ui.pulls.head].color || T.hot : art.head >= 0 ? ui.heads[art.head].color || T.hot : T.hot
    readonly property int run: Math.floor(art.t * 34) % 24
    Pic { visible: s.hot; pic: "glow-o"; x: 150; y: 96; width: 200; height: 170; opacity: 0.6 }
    Rectangle {                     // the filament, with marks that run along it
        x: 242; y: -4; width: 16; height: 78; color: s.c; border.width: 1; border.color: T.frame; clip: true
        Repeater { model: 6; Rectangle { x: 1; y: index * 24 - 24 + (s.down ? s.run : 24 - s.run); width: 14; height: 10; color: T.marks(s.c) } }
    }
    Repeater {                      // which way
        model: 6
        Image {
            readonly property int at: index % 3
            readonly property real on: ((s.down ? at : 2 - at) - art.t * 3) % 3
            x: index < 3 ? 176 : 292; y: 4 + at * 20; width: 32; height: 32; rotation: s.down ? 90 : -90; source: T.icon("chevron-right-m"); smooth: true; mipmap: true
            opacity: 0.25 + 0.75 * Math.max(0, 1 - Math.abs((on + 3) % 3 - 0.5))
        }
    }
    Rectangle { visible: s.out; x: 246; y: 200; width: 8; height: 40; radius: 3; color: s.c; border.width: T.hides(s.c) ? 1 : 0; border.color: T.frame }
    Head2 { x: 202; y: 58; k: 1.2; heats: true; lit: s.hot ? 1 : 0 }
}
