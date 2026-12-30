import QtQuick 2.12

// The head becomes hot
Item {
    id: s
    readonly property real warm: 0.55 + 0.45 * Math.sin(art.t * 1.6)
    Pic { pic: "glow-o"; x: 110; y: 60; width: 280; height: 250; opacity: 0.45 + 0.5 * s.warm }
    Head2 { x: 187; y: 6; k: 1.66; heats: true; lit: 0.5 + 0.5 * s.warm }
}
