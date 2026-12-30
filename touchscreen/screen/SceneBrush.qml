import QtQuick 2.12

// The wire brush cleans the tip of the head
Item {
    id: s
    readonly property real c: art.t % 6.4
    readonly property real rub: art.pulse(c, 0.3, 4.6, 0.4)
    readonly property real clean: art.step(c, 0.8, 4.4)
    readonly property real lift: art.step(c, 4.6, 5.1) - art.step(c, 6, 6.4)
    readonly property real side: rub * 56 * Math.sin(c * 5.4)
    Pic { pic: "glow-o"; x: 126 - s.side * 0.2; y: 70; width: 150; height: 150; opacity: 0.5 * s.rub }
    Head2 { id: head; x: 196 - 48; y: 2 - 10 * s.lift; k: 1.16; heats: true; lit: 1 }
    Pic { pic: "brush"; x: 72 + s.side + 60 * s.lift; y: 132 + 16 * s.lift; width: 300; height: 97 }
    Repeater {
        model: 9
        Rectangle { readonly property real f: (s.c * 1.1 + index / 9) % 1; width: 5 - index % 3; height: width; radius: width / 2; color: index % 3 ? T.muted : T.hot
            x: 194 + (index % 2 ? 1 : -1) * (12 + index * 7) * f; y: 142 + 86 * f * f - 26 * f; opacity: s.rub * (1 - f) * (1 - 0.5 * s.clean) }
    }
    Pic { pic: "glow-g"; x: 130; y: 76; width: 126; height: 126; opacity: 0.7 * art.pulse(s.c, 4.8, 6.3, 0.35) }
}
