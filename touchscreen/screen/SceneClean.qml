import QtQuick 2.12

// The printer cleans a nozzle by itself: the head moves over the brush, which is fixed on the printer
Item {
    id: s
    readonly property real c: art.t % 6.4
    readonly property real rub: art.pulse(c, 0.3, 4.6, 0.4)
    readonly property real clean: art.step(c, 0.8, 4.4)
    readonly property real side: rub * 52 * Math.sin(c * 5.4)
    readonly property real up: 14 * (art.step(c, 4.6, 5.1) - art.step(c, 6, 6.4))
    Pic { pic: "glow-o"; x: 175 + s.side; y: 78; width: 150; height: 150; opacity: 0.5 * s.rub }
    Head2 { x: 206 + s.side; y: 40 - s.up; k: 1.16; heats: true; lit: 1 }
    Row {                           // the bristles bend away from the nozzle
        x: 174; y: 176; spacing: 6
        Repeater { model: 14; Rectangle { readonly property real d: x + 176 - 250 - s.side; width: 5; height: 26; radius: 1; color: T.muted; transformOrigin: Item.Bottom; rotation: s.up < 4 && Math.abs(d) < 26 ? (d < 0 ? -1 : 1) * (26 - Math.abs(d)) * 0.8 : 0 } }
    }
    Rectangle { x: 160; y: 200; width: 180; height: 18; radius: 4; color: T.hollow; border.width: 2; border.color: T.frame }
    Rectangle { x: 120; y: 218; width: 260; height: 2; color: T.frame }
    Repeater {
        model: 7
        Rectangle { readonly property real f: (s.c * 1.1 + index / 7) % 1; width: 5 - index % 3; height: width; radius: width / 2; color: index % 3 ? T.muted : T.hot
            x: 250 + s.side + (index % 2 ? 1 : -1) * (14 + index * 8) * f; y: 176 + 60 * f * f - 34 * f; opacity: s.rub * (1 - f) * (1 - 0.5 * s.clean) }
    }
    Pic { pic: "glow-g"; x: 187; y: 100 - s.up; width: 126; height: 126; opacity: 0.7 * art.pulse(s.c, 4.8, 6.3, 0.35) }
}
