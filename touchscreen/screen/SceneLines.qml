import QtQuick 2.12

// Flow and K factor: the toolhead prints line after line, and one of them is the best
Item {
    id: s
    readonly property int rows: 6
    readonly property real c: art.t % 10
    readonly property real at: Math.min(rows, Math.max(0, c - 0.4) / 1.1)
    readonly property bool full: at >= rows
    readonly property int row: Math.min(rows - 1, Math.floor(at))
    readonly property real part: full ? 1 : art.step(at - row, 0.02, 0.8)
    readonly property real turnTo: full ? 0 : art.step(at - row, 0.8, 1)
    readonly property bool goesLeft: row % 2 === 1
    function place(i) { return 0.16 + i * 0.136 }
    readonly property real u: place(row + turnTo)
    readonly property real k: art.wide(u) / 330
    readonly property real x0: art.across(goesLeft ? 0.85 - 0.7 * part : 0.15 + 0.7 * part, u)
    readonly property real gone: art.step(c, 7.1, 7.7)
    readonly property real keep: 1 - art.step(c, 9.4, 10)
    Pic { pic: "bed"; width: 500; height: 236 }
    Repeater {
        model: s.rows
        Rectangle {
            readonly property real v: s.place(index)
            readonly property bool now: index === s.row && !s.full
            readonly property bool best: index === 3
            readonly property real a: art.across(0.15, v)
            readonly property real b: art.across(0.85, v)
            visible: index < s.row || now || s.full; opacity: s.keep * (best ? 1 : 1 - 0.55 * s.gone)
            x: now && s.goesLeft ? s.x0 : a; width: now ? (s.goesLeft ? b - s.x0 : s.x0 - a) : b - a
            height: 5 * art.wide(v) / 330; radius: height / 2; y: art.deep(v) - height / 2; color: best && s.gone > 0.5 ? T.ok : T.text
        }
    }
    Item {
        opacity: 1 - s.gone; y: -26 * s.gone
        Pic { pic: "glow-o"; width: 80 * s.k; height: 40 * s.k; x: s.x0 - width / 2; y: art.deep(s.u) - height / 2 }
        Pic { pic: "beam"; width: 460 * s.k; height: 26 * s.k; x: 250 - width / 2; y: art.deep(s.u) - 116 * s.k }
        Head2 { k: 0.8 * s.k; lit: 1; x: s.x0 - width / 2; y: art.deep(s.u) - 123 * s.k }
    }
}
