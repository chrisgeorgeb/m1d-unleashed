import QtQuick 2.12

// The bed icon while the bed heats: the heat goes up slowly. Two pictures move, nothing else
Item {
    id: icon
    property real n: 0
    Clock { on: icon.visible; onMoved: icon.n = (icon.n + 4.5 * seconds) % 10 }
    readonly property string ink: (T.lit ? "-od" : "-o") + ".png"
    Image { anchors.fill: parent; source: icon.visible ? "icons/heatbase" + icon.ink : ""; smooth: true; mipmap: true }
    Image {
        width: icon.width; height: icon.height; source: icon.visible ? "icons/heatwave" + icon.ink : ""; smooth: true; mipmap: true
        y: 2 - icon.n * 0.45; opacity: Math.max(0, Math.min(1, icon.n < 3 ? icon.n / 3 : (10 - icon.n) / 5))
    }
}
