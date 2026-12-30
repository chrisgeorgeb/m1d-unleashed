import QtQuick 2.12

// Two X motors: each head goes along the same ruler. The two green bars must be equally long
Item {
    id: s
    readonly property real c: art.t % 9
    readonly property real one: art.step(c, 0.4, 3.2)
    readonly property real two: art.step(c, 3.9, 6.7)
    readonly property real away: art.step(c, 3.2, 3.9)
    readonly property real home: art.step(c, 8.2, 9)
    readonly property real keep: 1 - art.step(c, 8.1, 8.7)
    readonly property real a: 42 + 326 * one - 334 * away        // the left head: measures, then goes home
    readonly property real b: 426 - 384 * away + 326 * two + 58 * home       // the right head comes to the same start
    readonly property bool second: c > 3.55
    Pic { pic: "beam"; x: 6; y: 14; width: 488; height: 26 }
    Pic { pic: "ruler"; x: 40; y: 141; width: 420; height: 34 }
    Rectangle { x: 72; y: 143; height: 30; radius: 3; color: T.ok; opacity: 0.38 * s.keep; width: 326 * (s.second ? s.two : s.one) }
    Pic { pic: "beamlight"; x: (s.second ? s.b : s.a) + 10; y: 100; width: 40; height: 62; opacity: 0.9 * s.keep }
    Head2 { k: 0.8; x: s.a; y: 6; lit: s.second ? 0 : 1 }
    Head2 { k: 0.8; x: s.b; y: 6; lit: s.second ? 1 : 0 }
    Pic { pic: "glow-g"; x: 20; y: 160; width: 440; height: 96; opacity: 0.75 * art.pulse(s.c, 6.7, 8.5, 0.4) }
    Repeater {
        model: 2
        Item {
            y: 190 + index * 18; x: 72; opacity: s.keep
            Rectangle { width: 326; height: 10; radius: 5; color: T.button }
            Rectangle { width: Math.max(10, 326 * (index ? s.two : s.one)); height: 10; radius: 5; color: s.c > 6.7 ? T.ok : T.hot; visible: index === 0 || s.two > 0 }
        }
    }
}
