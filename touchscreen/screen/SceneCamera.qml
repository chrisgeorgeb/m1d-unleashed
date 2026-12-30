import QtQuick 2.12

// Bed camera: the light goes on and off, and the camera looks over the bed from the back to the front
Item {
    id: s
    readonly property real c: art.t % 7
    readonly property real look: art.step(c, 0.9, 4.4)
    readonly property real light: 0.55 + 0.45 * art.pulse(c, 0.1, 0.7, 0.12) - 0.2 * art.step(c, 4.6, 5)
    readonly property real good: art.pulse(c, 4.6, 6.9, 0.35)
    readonly property bool looks: c > 0.9 && c < 4.4
    Pic { pic: "frame"; width: 500; height: 236 }
    Pic { pic: "bed"; width: 500; height: 236 }
    Pic { pic: "cone"; x: 64; y: 44; width: 372; height: 160; opacity: s.light }
    Repeater {
        model: 35
        Rectangle {
            readonly property real u: (Math.floor(index / 7) + 0.5) / 5
            readonly property real a: (index % 7 + 0.5) / 7
            readonly property real seen: art.clamp((s.look - u) * 9) * (1 - art.step(s.c, 6.4, 6.9))
            readonly property real w: 9 * art.wide(u) / 330
            x: art.across(a, u) - w; y: art.deep(u) - w * 0.5; width: 2 * w; height: w; radius: w / 2; color: T.ok; opacity: 0.85 * seen
        }
    }
    Item {
        visible: s.looks
        Pic { pic: "glow-b"; width: art.wide(s.look) * 1.2; height: 46; x: 250 - width / 2; y: art.deep(s.look) - 23 }
        Rectangle { width: art.wide(s.look); height: 3; radius: 1.5; x: 250 - width / 2; y: art.deep(s.look) - 1.5; color: T.text; opacity: 0.9 }
    }
    Pic { pic: "glow-g"; x: 40; y: 44; width: 420; height: 210; opacity: 0.6 * s.good }
    Pic { pic: "glow-b"; x: 205; y: -12; width: 90; height: 90; opacity: s.light }
    Pic { pic: "camera"; x: 206; y: 4; width: 88; height: 57 }
}
