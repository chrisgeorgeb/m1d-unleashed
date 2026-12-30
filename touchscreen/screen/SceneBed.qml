import QtQuick 2.12

// The bed comes up until the nozzle touches it, and goes down again
Item {
    id: s
    readonly property real c: art.t % 5
    readonly property real up: art.step(c, 0.4, 2.2) - art.step(c, 3.4, 4.8)
    readonly property real touch: art.pulse(c, 2.1, 3.5, 0.2)
    Pic { pic: "beam"; x: 6; y: 14; width: 488; height: 27 }
    Pic { pic: "glow-g"; x: 170; y: 62; width: 160; height: 160; opacity: s.touch }
    Pic { pic: "bedside"; x: 60; y: 200 - 60 * s.up; width: 380; height: 30 }
    Head2 { x: 207; y: 4; k: 1.13 }
    Rectangle { x: 200; y: 139; width: 100; height: 3; radius: 1.5; color: T.ok; opacity: s.touch }
    Rectangle { x: 464; y: 60; width: 4; height: 150; radius: 2; color: T.button }
    Rectangle { x: 456; y: 200 - 60 * s.up - 3; width: 20; height: 6; radius: 3; color: s.touch > 0.5 ? T.ok : T.hot }
}
