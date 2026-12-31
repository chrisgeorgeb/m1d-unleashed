import QtQuick 2.12

// System Test: the computer asks each part of the printer, and each one answers
Item {
    id: s
    readonly property var parts: ["cpu", "thermometer", "hard-drive", "wifi", "camera", "lightbulb"]
    readonly property real each: 1.1
    // While the test runs, the picture shows its real parts: boards, sensors, storage and network, camera and light
    readonly property var real: ui.testParts
    function told(n) { return real.length === 4 ? real[[0, 1, 2, 2, 3, 3][n]].state : null }
    readonly property real c: art.t % (each * parts.length + 1.6)
    function px(n) { return 90 + (n % 3) * 160 }
    function py(n) { return n < 3 ? 40 : 196 }
    Repeater {
        model: s.parts
        Item {
            readonly property var told: s.told(index)
            readonly property real f: told === null ? (s.c - index * s.each) / s.each : told === "now" ? (art.t + (index === 3 || index === 5 ? 0.55 : 0)) % s.each / s.each * 0.94 : -1
            readonly property bool now: f >= 0 && f < 1
            readonly property bool good: told === null ? f >= 0.95 : told === "done"
            readonly property real dx: s.px(index) - 250
            readonly property real dy: s.py(index) - 118
            readonly property real far: Math.sqrt(dx * dx + dy * dy)
            readonly property real go: 0.5 - 0.5 * Math.cos(Math.PI * 2 * art.clamp(f / 0.95))      // there and back
            Rectangle { x: 250; y: 117; width: parent.far; height: 3; radius: 1.5; transformOrigin: Item.Left; rotation: Math.atan2(parent.dy, parent.dx) * 180 / Math.PI; color: parent.good ? T.ok : T.line }
            Rectangle { visible: parent.now; x: 250 + parent.dx * parent.go - 7; y: 118 + parent.dy * parent.go - 7; width: 14; height: 14; radius: 7; color: T.text }
            Rectangle {
                x: s.px(index) - 32; y: s.py(index) - 32; width: 64; height: 64; radius: 12; color: T.button; border.width: 3; border.color: parent.good ? T.ok : parent.now ? T.text : T.line
                Image { anchors.centerIn: parent; width: 34; height: 34; source: T.icon(modelData); smooth: true; mipmap: true }
            }
        }
    }
    Rectangle {
        x: 210; y: 78; width: 80; height: 80; radius: 14; color: T.panel; border.width: 3; border.color: T.text
        Image { anchors.centerIn: parent; width: 44; height: 44; source: T.icon("monitor"); smooth: true; mipmap: true }
    }
}
