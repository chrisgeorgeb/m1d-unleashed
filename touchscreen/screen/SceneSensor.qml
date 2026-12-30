import QtQuick 2.12

// Bed sensor: the bed comes near, and the sensor learns which signal belongs to which distance
Item {
    id: s
    readonly property real c: art.t % 7
    readonly property real near: art.step(c, 0.4, 4) * (1 - art.step(c, 5.9, 7))
    readonly property real bed: 206 - 52 * near
    readonly property real keep: 1 - art.step(c, 6.2, 6.9)
    function curve(f) { return 112 - 100 * Math.exp(-3.1 * (1 - f)) }
    Pic { pic: "beam"; x: -120; y: 8; width: 400; height: 24 }
    Head2 { x: 82; y: 0; k: 0.92 }
    Pic { pic: "glow-o"; x: 122; y: 34; width: 110; height: 110; opacity: 0.35 + 0.45 * s.near }
    Pic { pic: "coil"; x: 153; y: 44; width: 48; height: 50 }
    Repeater {
        model: 5
        Pic { readonly property real f: (art.t * 0.55 + index / 5) % 1; pic: "ring"; width: 34 + 92 * f; height: width * 0.3; x: 177 - width / 2; y: 94 + (s.bed - 100) * f - height / 2; opacity: Math.min(1, f * 6) * (1 - f) * (0.5 + 0.5 * s.near) }
    }
    Pic { pic: "bedside"; x: 22; y: s.bed; width: 262; height: 21 }
    Rectangle { x: 226; y: 97; width: 2; height: s.bed - 99; color: T.ok }
    Rectangle { x: 218; y: 96; width: 18; height: 3; radius: 1.5; color: T.ok }
    Rectangle { x: 218; y: s.bed - 4; width: 18; height: 3; radius: 1.5; color: T.ok }
    Item {
        x: 312; y: 46; width: 166; height: 130
        Pic { pic: "grid"; width: 166; height: 130 }
        Repeater {
            model: 23
            Rectangle { readonly property real f: index / 22; readonly property bool seen: f <= s.near || s.c > 4; width: 7; height: 7; radius: 3.5; x: f * 160 - 1; y: s.curve(f) - 3; color: s.c > 4 ? T.ok : T.hot; opacity: seen ? s.keep : 0 }
        }
        Pic { pic: "glow-o"; visible: s.c < 5.9; width: 54; height: 54; x: s.near * 160 + 2.5 - 27; y: s.curve(s.near) - 27 }
        Rectangle { visible: s.c < 5.9; width: 11; height: 11; radius: 5.5; color: T.text; x: s.near * 160 - 3; y: s.curve(s.near) - 5 }
    }
}
