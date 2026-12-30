import QtQuick 2.12

// Head positions: the camera looks up at the tip of each head and finds its middle
Item {
    id: s
    readonly property int turn: Math.floor(art.t / 3.2)
    readonly property int head: art.nth >= 0 ? art.nth : turn % 7
    readonly property real c: art.t - turn * 3.2
    readonly property real come: art.step(c, 0.05, 0.7)
    readonly property real off: 1 - art.step(c, 0.6, 1.9)
    readonly property real good: art.step(c, 1.9, 2.15)
    readonly property real go: art.step(c, 2.8, 3.15)
    readonly property real way: turn * 2.4 + 0.6
    readonly property color green: T.ok
    readonly property color orange: T.hot
    readonly property color mark: art.blend(orange, green, good)
    Pic { pic: "lens"; x: 128; y: 9; width: 218; height: 218 }
    Pic { pic: "glow-g"; x: 137; y: 18; width: 200; height: 200; opacity: 0.6 * s.good * (1 - s.go) }
    Item {
        x: 237 + 46 * s.off * Math.cos(s.way + s.off * 2.2); y: 118 + 46 * s.off * Math.sin(s.way + s.off * 2.2); opacity: s.come * (1 - s.go)
        Pic { pic: "tip"; readonly property real w: 86 * (0.8 + 0.2 * s.come); width: w; height: w; x: -w / 2; y: -w / 2 }
    }
    // The four corners close around the tip
    Repeater {
        model: 4
        Item {
            readonly property int sx: index % 2 ? 1 : -1
            readonly property int sy: index < 2 ? -1 : 1
            readonly property real d: 50 + 26 * (1 - art.step(s.c, 0.9, 1.95))
            x: 237 + sx * d; y: 118 + sy * d; opacity: art.step(s.c, 0.7, 1.1) * (1 - s.go)
            Rectangle { x: parent.sx > 0 ? -16 : 0; y: -1.5; width: 16; height: 3; radius: 1.5; color: s.mark }
            Rectangle { x: -1.5; y: parent.sy > 0 ? -16 : 0; width: 3; height: 16; radius: 1.5; color: s.mark }
        }
    }
    Rectangle { readonly property real f: art.clamp((s.c - 1.9) / 0.7); visible: f > 0 && f < 1; x: 237 - width / 2; y: 118 - height / 2; width: 90 + 90 * f; height: width; radius: width / 2; color: "transparent"; border.width: 3; border.color: s.green; opacity: 1 - f }
    Column {
        x: 394; y: 11; spacing: 5
        Repeater {
            model: 7
            Rectangle {
                readonly property bool past: index < s.head || (index === s.head && s.good > 0.5 && art.nth < 0)
                width: 26; height: 26; radius: 13; color: past ? T.ok : index === s.head ? T.hot : T.button
                Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 16; bold: 600; color: !past && index !== s.head ? T.muted : T.lit ? T.white : T.dark; text: index }
            }
        }
    }
}
