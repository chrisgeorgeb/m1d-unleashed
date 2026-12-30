import QtQuick 2.12

// Vibration: the head shakes quicker and quicker, and the curve shows where it shakes most
Item {
    id: s
    readonly property real c: art.t % 8
    readonly property real quick: art.clamp((c - 0.3) / 5.4)
    readonly property bool runs: c > 0.3 && c < 5.7
    readonly property real size: strong(quick)
    readonly property real move: runs ? (2 + 25 * size) * Math.sin(art.t * (12 + 30 * quick)) : 0
    readonly property real keep: 1 - art.step(c, 7.4, 8)
    function strong(x) { return Math.exp(-Math.pow((x - 0.5) / 0.085, 2)) + 0.27 * Math.exp(-Math.pow((x - 0.78) / 0.06, 2)) + 0.1 * Math.exp(-Math.pow((x - 0.24) / 0.07, 2)) }
    Pic { pic: "beam"; x: -140; y: 26; width: 366; height: 25 }
    Pic { pic: "glow-o"; x: 18; y: 60; width: 180; height: 160; opacity: s.runs ? 0.2 + 0.7 * s.size : 0 }
    Head2 { x: 68 - s.move; y: 16; lit: 1; opacity: 0.12 + 0.2 * s.size; visible: s.runs }
    Head2 { x: 68 + 0.4 * s.move; y: 16; lit: 1; opacity: 0.35; visible: s.runs }
    Head2 { x: 68 + s.move; y: 16; lit: 1 }
    Repeater { model: 6; Rectangle { readonly property int far: index % 3; readonly property bool onOne: index < 3; width: 3; height: 46 - far * 10; radius: 1.5; color: T.hot; y: 60 + far * 5; x: onOne ? 54 - far * 11 - 14 * s.size : 156 + far * 11 + 14 * s.size; opacity: s.runs ? art.clamp(s.size * 2.4 - far * 0.5) : 0 } }
    Item {
        x: 236; y: 44; width: 244; height: 148
        Pic { pic: "grid"; width: 244; height: 146 }
        Item { width: 244 * s.quick; height: 146; clip: true; opacity: s.keep; Pic { pic: "curve"; width: 244; height: 146 } }
        Rectangle { visible: s.runs; x: 244 * s.quick - 1; width: 2; height: 146; color: T.text; opacity: 0.6 }
        Pic { pic: "glow-g"; readonly property real f: art.step(s.c, 5.8, 6.3) * s.keep; x: 122 - width / 2; y: 16 - height / 2; width: 40 + 70 * f; height: width; opacity: f }
        Rectangle { readonly property real f: art.step(s.c, 5.8, 6.2) * s.keep; x: 113; y: 7; width: 18; height: 18; radius: 9; color: T.ok; border.width: 3; border.color: T.text; opacity: f }
        Rectangle { x: 121; y: 26; width: 2; height: 118 * art.step(s.c, 5.9, 6.5); color: T.ok; opacity: s.keep }
    }
}
