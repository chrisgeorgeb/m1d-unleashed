import QtQuick 2.12

// Filament selector: it goes to each feeder, takes its gear, and turns it
Item {
    id: s
    readonly property int turn: Math.floor(art.t / 1.9)
    function place(n) { var x = n % 10; return x > 5 ? 10 - x : x }        // there and back
    readonly property int now: place(turn)
    readonly property real c: art.t - turn * 1.9
    readonly property real at: art.mix(turn === 0 ? 0 : place(turn - 1), now, art.step(c, 0, 0.7))
    readonly property real up: art.step(c, 0.7, 0.95) - art.step(c, 1.65, 1.9)
    readonly property real spin: art.step(c, 0.9, 1.7)
    readonly property var tints: ["#ffffff", "#eeff00", "#d8b2d2", "#0084ff", "#ff3b30", "#bc948a"]
    Repeater {
        model: 6
        Item {
            readonly property bool on: s.now === index && s.up > 0.4
            x: 29 + index * 76.8; y: 4
            Pic { pic: "glow-o"; visible: parent.on; x: -36; y: -28; width: 132; height: 140; opacity: 0.75 * s.up }
            Pic { pic: "feeder"; width: 58; height: 92 }
            Rectangle { x: 26.5; y: 0; width: 5; height: 62; radius: 2; color: s.tints[index]; border.width: T.lit ? 1 : 0; border.color: "#8b97a3" }
            Pic { pic: "gear"; x: 12; y: 21; width: 34; height: 34; rotation: (parent.on ? 200 * s.spin : 0) + index * 17 }
            Rectangle { x: 26.5; y: 90; width: 5; height: 16; radius: 2; color: s.tints[index]; border.width: T.lit ? 1 : 0; border.color: "#8b97a3" }
        }
    }
    Pic { pic: "beam"; x: 6; y: 190; width: 488; height: 27 }
    Rectangle { x: 58 + 76.8 * s.at - 5; y: 176 - 22 * s.up; width: 10; height: 24 + 22 * s.up; radius: 3; color: T.frame }
    Pic { pic: "carrier"; x: 58 + 76.8 * s.at - 36; y: 134 - 24 * s.up; width: 72; height: 57 }
}
