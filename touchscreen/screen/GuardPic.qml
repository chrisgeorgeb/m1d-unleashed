import QtQuick 2.12

// What changed offsets do to a print, drawn larger than it is. Height: the first layer from the side, under the nozzle.
// Sideways: two colours from above, the toolhead's colour in the hole that toolhead 0 left
Item {
    id: pic
    property bool now: false
    property bool tall: false       // the height changed, not the place
    property real dx: 0             // mm: + is to the right, + is to the back, + is higher
    property real dy: 0
    property real dz: 0
    readonly property color own: "#3fa2f6"
    readonly property color other: "#a3afba"
    function large(mm) { return !now || Math.abs(mm) < .0015 ? 0 : (mm > 0 ? 1 : -1) * Math.max(7, Math.min(18, Math.abs(mm) * 90)) }
    width: 392; height: 176

    Item {
        visible: pic.tall; anchors.fill: parent
        readonly property real up: pic.now ? (pic.dz > 0 ? 1 : pic.dz < 0 ? -1 : 0) : 0
        id: side
        readonly property real bed: height - 30
        Head2 { k: 0.72; x: 196 - width / 2; y: side.bed - height - (side.up > 0 ? 34 : side.up < 0 ? 3 : 14); lit: 0 }
        Rectangle { x: 46; y: side.bed; width: 300; height: 7; radius: 3; color: T.off }
        // Lines of plastic, seen from their ends: good ones are pressed on the bed, too high ones are round and loose, too low ones are thin
        Repeater {
            model: 9
            Rectangle {
                readonly property real lift: side.up > 0 ? [9, 5, 12, 7, 14, 6, 11, 4, 10][index] : 0
                width: side.up > 0 ? 15 : side.up < 0 ? 31 : 27; height: side.up > 0 ? 15 : side.up < 0 ? 4 : 13; radius: side.up < 0 ? 2 : height / 2
                x: 196 + (index - 4) * 28 - width / 2; y: side.bed - height - lift; color: pic.own
            }
        }
    }
    Item {
        visible: !pic.tall; anchors.centerIn: parent; width: 132; height: 132
        Rectangle { anchors.fill: parent; radius: 10; color: pic.other }
        Rectangle { visible: pic.now; x: 34; y: 34; width: 64; height: 64; color: T.hollow }       // the gap shows here
        Rectangle { x: 34 + pic.large(pic.dx); y: 34 - pic.large(pic.dy); width: 64; height: 64; color: pic.own }
    }
}
