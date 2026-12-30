import QtQuick 2.12

// One number of the stats pages: its name, the number and what it means. With a share, a bar shows how full it is
Rectangle {
    id: tile
    property string name: ""
    property string value: "-"
    property string note: ""
    property color noteColor: T.muted
    property real share: -1
    property bool warns: false
    height: 104; radius: 14; color: T.panel; border.width: warns ? 2 : 0; border.color: T.hot
    Txt { x: 14; y: 8; width: parent.width - 24; size: 19; color: T.muted; text: tile.name }
    Txt { x: 14; y: 33; width: parent.width - 24; height: 38; size: 28; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 20; text: tile.value }
    Txt { x: 14; y: 71; width: parent.width - 24; height: 26; size: 18; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; visible: tile.share < 0; color: tile.warns ? T.hot : tile.noteColor; text: tile.note }
    Txt { anchors.right: parent.right; anchors.rightMargin: 14; y: 37; width: parent.width - 100; height: 32; horizontalAlignment: Text.AlignRight; size: 18; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 14; visible: tile.share >= 0; color: tile.warns ? T.hot : T.ok; text: tile.note }
    Rectangle {
        visible: tile.share >= 0; x: 14; y: 82; width: parent.width - 28; height: 8; radius: 4; color: T.line
        Rectangle { width: Math.max(8, parent.width * Math.min(1, tile.share)); height: 8; radius: 4; color: tile.warns ? T.hot : T.ok }
    }
}
