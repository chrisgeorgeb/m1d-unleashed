import QtQuick 2.12

// Head changes: the carriage gets a head from its dock, prints with it, and brings it back
Item {
    id: s
    readonly property int turn: Math.floor(art.t / 5)
    readonly property int now: turn * 5 % 6
    readonly property int was: turn === 0 ? 3 : (turn - 1) * 5 % 6
    readonly property real c: art.t - turn * 5
    function dock(n) { return 54 + n * 78.4 }                    // the middle of each dock
    readonly property real up: art.step(c, 0.7, 1.2) - art.step(c, 1.5, 2.1) + art.step(c, 3.7, 4.2) - art.step(c, 4.5, 4.95)
    readonly property bool holds: c > 1.4 && c < 4.35
    readonly property real lit: art.step(c, 1.2, 1.5) - art.step(c, 4.2, 4.45)
    readonly property real away: (art.step(c, 1.9, 2.3) - art.step(c, 3.3, 3.75)) * (now < 3 ? 1 : -1)
    readonly property real x0: art.mix(dock(was), dock(now), art.step(c, 0, 0.7)) + away * (62 + 34 * Math.sin((c - 1.9) * 5.2))
    readonly property real y0: 88 * (1 - up)
    Pic { pic: "bedside"; x: 60; y: 204; width: 380; height: 26 }
    Pic { pic: "glow-o"; x: s.x0 - 50; y: 156; width: 100; height: 92; opacity: Math.abs(s.away) }
    Rectangle { readonly property real f: art.step(s.c, 2.2, 3.3); x: s.dock(s.now) + (s.now < 3 ? 28 : -96); y: 199; width: 68; height: 5 * f; radius: 2; color: T.hot; opacity: art.pulse(s.c, 2.2, 4.9, 0.3) }
    Repeater { model: 6; Pic { pic: "dock"; x: s.dock(index) - 31; y: 4; width: 62; height: 43 } }
    Repeater { model: 6; Head2 { visible: !(s.holds && s.now === index); docked: true; k: 0.68; x: s.dock(index) - 26; y: 14; lit: s.now === index ? s.lit : 0 } }
    Pic { pic: "beam"; x: 0; y: 18 + s.y0; width: 500; height: 25 }
    Pic { pic: "sled"; x: s.x0 - 40; y: 13 + s.y0; width: 80; height: 35 }
    Head2 { empty: true; opacity: s.holds ? 0 : 1; k: 0.68; x: s.x0 - 26; y: 14 + s.y0 }
    Head2 { visible: s.holds; k: 0.68; x: s.x0 - 26; y: 14 + s.y0; lit: s.lit }
}
