import QtQuick 2.12

// Motor noise cancelling. The head goes along the beam: rough vibration before it, calm behind it.
// Front to back: the whole beam comes nearer, and the calm spreads from the middle
Item {
    id: s
    readonly property bool deep: art.kind === "y"
    readonly property bool back: art.kind === "x1"
    readonly property real c: art.t % 6
    readonly property real go: art.step(c, 0.5, 4.6)
    readonly property real show: art.pulse(c, 0, 6, 0.35)
    readonly property real k: deep ? 0.7 + 0.2 * go : 0.86
    readonly property real shiver: (1 - go) * 1.8 * Math.sin(art.t * 47)
    readonly property real one: deep ? 250 - 205 * k : back ? 26 : 26 + 284 * go       // the left head
    readonly property real two: deep ? 250 + 205 * k - 76 * k : back ? 408 - 284 * go : 408
    readonly property real rest: 190 * art.step(c, 4.2, 5)            // at the end all of it is calm
    readonly property real edge: (back ? two : one) + 38 * k
    Repeater {
        model: 52
        Rectangle {
            readonly property real at: 24 + index * 8.86
            readonly property real calm: s.show === 0 ? 0 : s.deep ? art.clamp((s.go * 300 - Math.abs(at - 250)) / 46) : art.clamp(((s.back ? at - s.edge : s.edge - at) + 14 + s.rest) / 46)
            readonly property real loud: 12 + 58 * Math.abs(Math.sin(index * 0.62 + art.t * 6.5)) * (0.55 + 0.45 * Math.sin(index * 1.9 - art.t * 4.1))
            x: at; width: 4.6; radius: 2.3; y: 189 - height / 2
            height: art.mix(loud, 5 + 3 * Math.sin(index * 0.5 + art.t * 2), calm)
            color: art.blend(T.hot, T.ok, calm); opacity: s.show * Math.min(1, 0.15 + Math.min(index, 51 - index) / 7)
        }
    }
    Pic { pic: "glow-o"; visible: !s.deep; x: s.edge - 80; y: 142; width: 160; height: 94; opacity: 0.7 * s.show * (1 - art.step(s.c, 4.4, 5)) }
    Pic { pic: "glow-g"; x: 250 - width / 2; y: 189 - height / 2; width: 420; height: 130; opacity: 0.5 * art.pulse(s.c, 4.4, 6, 0.5) }
    Pic { pic: "beam"; width: 460 * s.k * (s.deep ? 1 : 1.163); height: 26 * s.k; x: 250 - width / 2; y: (s.deep ? 6 + 14 * s.go : 18) + (s.deep ? s.shiver : 0) }
    Head2 { k: s.k; lit: s.back ? 0 : 1; x: s.one + (s.back ? 0 : s.shiver); y: (s.deep ? 2 + 14 * s.go : 10) + (s.deep ? s.shiver : 0) }
    Head2 { k: s.k; lit: !s.deep && !s.back ? 0 : 1; x: s.two + (s.back || s.deep ? s.shiver : 0); y: (s.deep ? 2 + 14 * s.go : 10) + (s.deep ? s.shiver : 0) }
}
