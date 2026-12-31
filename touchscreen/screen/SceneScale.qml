import QtQuick 2.12

// Toolhead alignment: two rows of lines meet. One row stands a little to the side, and one pair of lines meets exactly
Item {
    id: s
    readonly property int turn: Math.floor(art.t / 6)
    readonly property real c: art.t - turn * 6
    readonly property int pair: [2, -3, 0, 1][turn % 4]
    readonly property real first: art.step(c, 0.2, 1.3)
    readonly property real second: art.step(c, 1.5, 2.6)
    readonly property real good: art.step(c, 3.2, 3.6)
    readonly property real keep: 1 - art.step(c, 5.5, 6)
    readonly property real pitch: 30
    readonly property real slip: 3.4
    Repeater {
        model: 11
        Item {
            id: one
            readonly property int i: index - 5
            readonly property bool meets: i === s.pair
            readonly property real a: art.clamp(s.first * 11 - index)
            readonly property real b: art.clamp(s.second * 11 - index)
            opacity: s.keep * (meets ? 1 : 1 - 0.55 * s.good)
            Rectangle { x: 250 + one.i * (s.pitch + s.slip) - 6; y: 121; width: 12; height: 78 * one.a; radius: 2; color: art.blend(T.text, T.ok, one.meets ? s.good : 0) }
            Rectangle { x: 250 + one.i * s.pitch + s.pair * s.slip - 6; y: 117 - 78 * one.b; width: 12; height: 78 * one.b; radius: 2; color: art.blend(T.muted, T.ok, one.meets ? s.good : 0) }
        }
    }
    Rectangle { x: 250 - 5.5 * (s.pitch + s.slip); y: 197; width: 11 * (s.pitch + s.slip) * s.first; height: 6; radius: 3; color: T.text; opacity: s.keep * (1 - 0.55 * s.good) }
    Rectangle { x: 250 - 5.5 * s.pitch + s.pair * s.slip; y: 35; width: 11 * s.pitch * s.second; height: 6; radius: 3; color: T.muted; opacity: s.keep * (1 - 0.55 * s.good) }
    Pic { pic: "glow-g"; x: 250 + s.pair * (s.pitch + s.slip) - 55; y: 63; width: 110; height: 110; opacity: 0.8 * s.good * s.keep }
}
