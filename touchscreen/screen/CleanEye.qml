import QtQuick 2.12

// The camera that looks up at the nozzles. A cloth takes the dirt off its glass. For CleanStep.qml
Item {
    id: eye
    width: 262; height: 82; clip: true
    readonly property real way: s.step(1, 3.8)
    Rectangle { x: 71; y: 6; width: 120; height: 90; radius: 9; color: T.hollow; border.width: 1.5; border.color: T.text
        Repeater { model: 2; Rectangle { x: index ? 104 : 8; y: 8; width: 8; height: 8; radius: 4; color: "transparent"; border.width: 1.5; border.color: T.muted } } }
    Pic { pic: "glow-b"; x: 81; y: -4; width: 100; height: 100; opacity: 0.5 + 0.5 * eye.way }
    Pic { pic: "lens"; x: 97; y: 11; width: 68; height: 68 }
    Rectangle { x: 118; y: 32; width: 26; height: 26; radius: 13; color: T.panel; border.width: 1.5; border.color: T.text }
    Repeater { model: [[112, 27, 6], [139, 24, 5], [124, 40, 7], [149, 47, 6], [115, 56, 5], [135, 60, 6]]
        Rectangle { x: modelData[0]; y: modelData[1]; width: modelData[2]; height: width - 1; radius: width / 2; color: T.hot; opacity: s.c > 5.4 ? s.step(5.4, 5.9) : 1 - Math.max(0, Math.min(1, (eye.way * 200 - (modelData[0] - 82)) / 14)) } }
    Pic { pic: "cloth"; x: -50 + 190 * eye.way + 130 * s.step(4, 4.8) - 120 * (1 - s.step(0, 0.9)); y: 27 + 7 * Math.sin(s.c * 7) * s.pulse(0.9, 4, 0.3); width: 122; height: 35 }
    Pic { pic: "glow-g"; x: 81; y: -4; width: 100; height: 100; opacity: s.pulse(4, 5.5, 0.4) }
}
