import QtQuick 2.12

// Nozzle fan test: the fan turns slower in steps, until the slowest speed that is safe
Item {
    id: s
    readonly property int steps: 8
    readonly property real c: art.t % 10
    readonly property int now: Math.min(steps - 1, Math.floor(c / 1.0))
    readonly property bool done: c > 8
    function speed(n) { return 640 - n * 68 }
    readonly property real angle: { var a = 0, n = 0; for (n = 0; n < now; n++) a += speed(n); return a + speed(now) * (c - now) }
    readonly property real strong: (speed(now) - 164) / 476
    Pic { pic: "glow-g"; x: 6; y: -14; width: 264; height: 264; opacity: art.pulse(s.c, 8, 10, 0.4) }
    Pic { pic: "fan"; x: 38; y: 18; width: 200; height: 200 }
    Pic { pic: "rotor"; x: 54; y: 34; width: 168; height: 168; rotation: s.angle }
    Pic { pic: "blur"; x: 54; y: 34; width: 168; height: 168; opacity: 0.75 * s.strong }
    Row {
        x: 280; y: 40; spacing: 7
        Repeater {
            model: s.steps
            Item {
                width: 17; height: 156
                readonly property real tall: 150 * s.speed(index) / 640
                Rectangle { y: 156 - parent.tall; width: 17; height: parent.tall; radius: 5; color: index < s.now || s.done ? T.ok : index === s.now ? T.hot : T.button; opacity: index < s.now && !(s.done && index === s.steps - 1) ? 0.55 : 1 }
            }
        }
    }
    Rectangle { x: 280; y: 201; width: 185; height: 2; color: T.line }
    Rectangle { visible: s.done; x: 280 + 7 * 24 - 4; y: 196 - 150 * s.speed(7) / 640 - 4; width: 25; height: 150 * s.speed(7) / 640 + 8; radius: 8; color: "transparent"; border.width: 3; border.color: T.white; opacity: art.pulse(s.c, 8, 10, 0.3) }
}
