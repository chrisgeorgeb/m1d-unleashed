import QtQuick 2.12

// Homing: the beam goes to the back, each head goes to its end, and the bed comes up. A green light at each end
Item {
    id: s
    readonly property real c: art.t % 9.6
    readonly property real back: art.step(c, 0.3, 1.9) - art.step(c, 8.6, 9.6)
    readonly property real toLeft: art.step(c, 2.2, 3.7) - art.step(c, 8.6, 9.6)
    readonly property real toRight: art.step(c, 4, 5.5) - art.step(c, 8.6, 9.6)
    readonly property real up: art.step(c, 5.8, 7.6) - art.step(c, 8.6, 9.6)
    readonly property int now: c < 2 ? 0 : c < 3.8 ? 1 : c < 5.6 ? 2 : c < 7.7 ? 3 : 4
    readonly property real u: 0.72 * (1 - back) + 0.05
    readonly property real k: art.wide(u) / 330
    readonly property real drop: 22 * (1 - up)
    readonly property real rail: art.deep(u) - 92 * k - 6
    Pic { pic: "frame"; width: 500; height: 236 }
    Pic { pic: "bed"; y: s.drop; width: 500; height: 236 }
    Pic { pic: "glow-g"; x: 40; y: 60; width: 420; height: 190; opacity: 0.7 * art.pulse(s.c, 7.4, 8.8, 0.35) }
    readonly property real span: 470 * k
    readonly property real a: 250 - span / 2 + 14 * k + (1 - toLeft) * 120 * k
    readonly property real b: 250 + span / 2 - 14 * k - 55 * k - (1 - toRight) * 110 * k
    Pic { pic: "beam"; width: s.span; height: 27 * s.k; x: 250 - width / 2; y: s.rail }
    Head2 { k: 0.72 * s.k; lit: s.now === 0 || s.now === 1 ? 1 : 0; x: s.a; y: s.rail - 7 * s.k }
    Head2 { k: 0.72 * s.k; lit: s.now === 0 || s.now === 2 ? 1 : 0; x: s.b; y: s.rail - 7 * s.k }
    Repeater {
        model: 4
        Pic {
            readonly property real f: s.c - [1.75, 3.55, 5.35, 7.45][index]
            pic: "glow-g"; visible: f > 0 && f < 0.9 && index < 3; opacity: 1 - f / 0.9; width: 50 + 90 * art.clamp(f * 2); height: width
            x: (index === 0 ? 105 : index === 1 ? s.a : s.b + 55 * s.k) - width / 2; y: s.rail + 13 * s.k - height / 2
        }
    }
    Pic { pic: "glow-g"; readonly property real f: s.c - 1.75; visible: f > 0 && f < 0.9; opacity: 1 - f / 0.9; width: 50 + 90 * art.clamp(f * 2); height: width; x: 395 - width / 2; y: s.rail + 13 * s.k - height / 2 }
    Column {
        x: 474; y: 118 - height / 2; spacing: 10
        Repeater { model: 4; Rectangle { height: index === s.now ? 26 : 10; width: 10; radius: 5; color: index < s.now ? T.ok : index === s.now ? T.hot : T.line } }
    }
}
