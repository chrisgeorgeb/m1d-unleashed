import QtQuick 2.12

// Bed shape: the head goes over the bed line by line, and the colour map comes up behind it
Item {
    id: s
    readonly property int rows: 8
    readonly property real c: art.t % 11
    readonly property real at: Math.min(rows, Math.max(0, c - 0.4) / 0.95)
    readonly property bool full: at >= rows
    readonly property int row: Math.min(rows - 1, Math.floor(at))
    readonly property real part: full ? 1 : art.step(at - row, 0.02, 0.86)
    readonly property bool goesLeft: row % 2 === 1
    readonly property real turnTo: full ? 0 : art.step(at - row, 0.86, 1)         // to the next line
    readonly property real u: (row + 0.5 + turnTo) / rows
    readonly property real k: art.wide(u) / 330
    readonly property real x0: art.across(goesLeft ? 1 - part : part, u)
    readonly property real gone: art.step(c, 8.2, 8.9)
    readonly property real keep: 1 - art.step(c, 10.4, 11)
    readonly property real lineTop: art.deep(row / rows)
    readonly property real low: art.deep((row + 1) / rows)
    Pic { pic: "bed"; width: 500; height: 236 }
    Pic { pic: "glow-b"; x: 20; y: 50; width: 460; height: 200; opacity: 0.55 * s.gone * s.keep }
    Item { width: 500; height: s.full ? 236 : s.lineTop; clip: true; opacity: s.keep; Pic { pic: "heatmap"; width: 500; height: 236 } }
    Item {
        visible: !s.full; clip: true; opacity: s.keep; y: s.lineTop; height: s.low - s.lineTop; x: s.goesLeft ? s.x0 : 0; width: s.goesLeft ? 500 - s.x0 : s.x0
        Pic { pic: "heatmap"; x: -parent.x; y: -parent.y; width: 500; height: 236 }
    }
    Rectangle { visible: !s.full; x: s.goesLeft ? s.x0 : art.across(0, s.u); width: s.goesLeft ? art.across(1, s.u) - s.x0 : s.x0 - x; y: art.deep(s.u) - 1; height: 2; color: T.text; opacity: 0.55 }
    Item {
        opacity: 1 - s.gone; y: -26 * s.gone
        Pic { pic: "glow-o"; width: 90 * s.k; height: 46 * s.k; x: s.x0 - width / 2; y: art.deep(s.u) - height / 2 }
        Pic { pic: "beamlight"; width: 30 * s.k; height: 40 * s.k; x: s.x0 - width / 2; y: art.deep(s.u) - height }
        Pic { pic: "beam"; width: 460 * s.k; height: 26 * s.k; x: 250 - width / 2; y: art.deep(s.u) - 124 * s.k }
        Head2 { k: 0.8 * s.k; lit: 1; x: s.x0 - width / 2; y: art.deep(s.u) - 131 * s.k }
    }
}
