import QtQuick 2.12

// The box with the docks. The toolheads stand in it. One comes out at the top, or a clean one goes back. For CleanStep.qml
Item {
    id: box
    width: 262; height: 82; clip: true
    readonly property bool back: s.kind === 2
    readonly property real up: back ? 1 - s.step(2.3, 4) + s.step(5.2, 6) : s.step(0.3, 1.9) * (1 - s.step(5, 5.9))
    function at(n) { return 66 + n * 35 }
    Pic { visible: box.back; pic: "glow-g"; x: box.at(s.nth) - 45; y: 8 - 22 * box.up; width: 90; height: 90; opacity: s.pulse(0.6, 5.4, 0.6) }
    Repeater { model: 6
        Item {
            readonly property bool on: index === s.nth
            x: box.at(index) - 15; y: 12 - (on ? 20 * box.up : 0); width: 30; height: 49; opacity: on ? 1 : 0.6
            Head2 { docked: true; heats: true; k: 0.395; lit: 1 }
            Rectangle { visible: parent.on && !box.back; x: 13.5; y: 49; width: 3; height: 8; radius: 1.5; color: T.hot; opacity: box.up }
        } }
    Rectangle { x: 44; y: 58; width: 212; height: 40; radius: 7; color: T.hollow; border.width: 1.5; border.color: T.text
        Repeater { model: 6; Item {
            readonly property bool on: index === s.nth && box.up > 0.1
            x: box.at(index) - 44
            Rectangle { visible: !parent.on; x: -4; y: 9; width: 8; height: 8; radius: 4; color: T.ok }
            Image { visible: parent.on; x: -9; y: 3; width: 18; height: 18; source: T.icon(box.back ? "arrow-down" : "arrow-up"); smooth: true; mipmap: true } } } }
}
