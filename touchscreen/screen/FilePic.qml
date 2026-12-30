import QtQuick 2.12

// The picture of a file, 100 x 84. The slicer's own picture if there is one. A calibration without one shows what it prints:
// "layer" squares, "flow" patches, "k" lines. Another file without one shows a cube
Item {
    id: pic
    property string path: ""
    property string kind: ""
    readonly property bool found: path !== "" && qmlWebSocketClient.isFile(path)
    width: 100; height: 84
    Image {
        visible: pic.found; anchors.fill: parent; fillMode: Image.PreserveAspectFit; cache: false; asynchronous: true
        sourceSize.width: 220; sourceSize.height: 200
        source: pic.found ? (pic.path.charAt(0) === "/" ? "file://" + pic.path : pic.path) : ""
    }
    Image { visible: !pic.found && ["layer", "flow", "k"].indexOf(pic.kind) < 0; anchors.centerIn: parent; width: 56; height: 56; source: visible ? T.icon("box-m") : ""; smooth: true; mipmap: true }
    Rectangle {                     // the plate
        id: plate
        visible: !pic.found && ["layer", "flow", "k"].indexOf(pic.kind) >= 0
        x: 8; y: 0; width: 84; height: 84; radius: 8; color: T.hollow; border.width: 2; border.color: T.frame
        Repeater {
            model: plate.visible && pic.kind === "layer" ? 9 : 0
            Rectangle { x: 11 + index % 3 * 22; y: 11 + Math.floor(index / 3) * 22; width: 18; height: 18; radius: 2; color: T.hot }
        }
        Repeater {
            model: plate.visible && pic.kind === "flow" ? 6 : 0
            Rectangle { x: 12 + index % 2 * 32; y: 10 + Math.floor(index / 2) * 23; width: 28; height: 18; radius: 2; color: T.hot; opacity: 0.4 + 0.12 * index }
        }
        Repeater {
            model: plate.visible && pic.kind === "k" ? 7 : 0
            Rectangle { x: 12; y: 12 + index * 9; width: 60; height: 3; radius: 1; color: T.hot
                Rectangle { visible: index !== 3; x: 20; y: -1; width: 20; height: 5; radius: 2; color: T.hot } }
        }
    }
}
