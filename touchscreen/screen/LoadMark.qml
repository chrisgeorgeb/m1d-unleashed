import QtQuick 2.12

// Shows without words if a head has filament. It lies over the tile of the head, with the dot beside its name.
// Green dot: loaded. Orange ring: not loaded, or it ran out. Purple ring: a person must push it into the head, or pull out the free end after an unload. No dot, and a faded reel: empty
Rectangle {
    property var head: ({})
    property int nameY: 0           // the middle of the "T3" text
    property int beside: 25         // from the middle of the tile to the dot
    readonly property int s: head.state === undefined ? 4 : head.state
    visible: s > 0 && s < 4
    readonly property int d: s === 2 ? 12 : 14
    x: parent.width / 2 - beside - d / 2; y: nameY - d / 2; width: d; height: d; radius: d / 2
    color: s === 2 ? T.ok : "transparent"; border.width: s === 2 ? 0 : 3; border.color: head.pushes || head.frees ? T.push : T.hot
}
