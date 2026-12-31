import QtQuick 2.12

// The small moving pictures of Clean the nozzles, 262 x 82. kind: 0 T0, 1 a toolhead comes out, 2 it goes back, 3 the camera.
// c: seconds in its round of 6. At 2 the picture says the most, so there it waits while another one moves
Item {
    id: s
    property int kind: 0
    property real c: 2
    property int nth: 0             // the toolhead that comes out, 0 to 5
    width: 262; height: 82; clip: true
    function step(a, b) { var x = Math.max(0, Math.min(1, (c - a) / (b - a))); return x * x * (3 - 2 * x) }
    function pulse(a, b, soft) { return step(a, a + soft) * (1 - step(b - soft, b)) }
    Rectangle { anchors.fill: parent; radius: 10; color: T.bg }

    // Pliers pull the soft filament off the nozzle of T0
    Loader { anchors.fill: parent; active: s.kind === 0; source: "CleanT0.qml" }

    // The box with the docks. The toolheads stand in it. One comes out at the top, or a clean one goes back
    Loader { anchors.fill: parent; active: s.kind === 1 || s.kind === 2; source: "CleanDock.qml" }

    // The camera that looks up at the nozzles. A cloth takes the dirt off its glass
    Loader { anchors.fill: parent; active: s.kind === 3; source: "CleanEye.qml" }
}
