import QtQuick 2.12

// Pliers pull the soft filament off the nozzle of T0. For CleanStep.qml
Item {
    width: 262; height: 82; clip: true
    readonly property real pull: s.step(2.2, 3.6)
    readonly property real gone: s.step(3.6, 4) * (1 - s.step(5.3, 5.8))
    Pic { pic: "glow-o"; x: 71; y: -4; width: 120; height: 120; opacity: 0.8 }
    Head2 { k: 0.92; x: 131 - width / 2; y: 54 - height; heats: true; lit: 1 }
    Rectangle { x: 129; y: 52; width: 4; height: 14 * (1 - parent.pull) + 1; radius: 2; color: T.hot; visible: parent.pull < 1 && parent.gone === 0 || s.c > 5.3; opacity: s.c > 5.3 ? s.step(5.3, 5.8) : 1 }
    Rectangle { x: 128 + 74 * parent.pull; y: 57 + 5 * parent.pull; width: 6; height: 13; radius: 3; color: T.hot; opacity: s.c > 5.3 ? s.step(5.3, 5.8) : 1 - parent.gone }
    Pliers { x: 133 + 74 * parent.pull + 60 * (1 - s.step(0.4, 1.6)) * (1 - s.step(5, 5.01)) + 70 * parent.gone; y: 64 + 5 * parent.pull; open: 1 - s.step(1.6, 2) + s.step(3.6, 3.9) }
    Pic { pic: "glow-g"; x: 91; y: 14; width: 80; height: 80; opacity: s.pulse(3.7, 5.4, 0.4) }
}
