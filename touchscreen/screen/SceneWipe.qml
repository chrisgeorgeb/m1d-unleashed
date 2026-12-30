import QtQuick 2.12

// A dry cloth cleans the bed below the head
Item {
    id: s
    readonly property real c: art.t % 6
    readonly property real go: art.step(c, 0.3, 4.4)
    readonly property real x0: 60 + 250 * (0.5 - 0.5 * Math.cos(go * 9.42))
    readonly property real good: art.pulse(c, 4.4, 5.9, 0.4)
    Head2 { x: 212; y: 0 - 6; k: 0.96; opacity: 0.85 }
    Pic { pic: "bedside"; x: 20; y: 186; width: 460; height: 36 }
    Repeater { model: 12; Rectangle { readonly property real at: 60 + index * 34; readonly property real gone: art.clamp(s.go * 3.2 - 0.25 - index / 12 * 0.9); x: at; y: 181 - index % 3; width: 6 + index % 4 * 2; height: 5; radius: 2.5; color: T.hot; opacity: 1 - gone } }
    Pic { pic: "cloth"; x: s.x0 - 30; y: 128 + 3 * Math.sin(s.c * 9) * (1 - s.good); width: 190; height: 60; opacity: 1 - art.step(s.c, 4.3, 4.8) + art.step(s.c, 5.6, 6) }
    Pic { pic: "glow-g"; x: 30; y: 136; width: 440; height: 90; opacity: 0.6 * s.good }
}
