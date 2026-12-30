import QtQuick 2.12

// Bed temperatures as tiles. list: [{ bed, name, state: "done", "now", "bad" or "", side }]
// With picks (a list of temperatures), a tile can be touched, and the selected ones have a green box or an edge
Grid {
    id: grid
    property var list: []
    property var picks: null
    property bool many: false
    property real tallness: 72
    signal picked(int bed)
    spacing: 8
    Repeater {
        model: grid.list.length
        Rectangle {
            readonly property var o: grid.list[index] || ({ bed: 0, name: "", state: "", side: "" })
            readonly property bool on: grid.picks !== null && grid.picks.indexOf(o.bed) >= 0
            width: (grid.width - (grid.columns - 1) * grid.spacing) / grid.columns; height: grid.tallness; radius: 10
            color: area.pressed ? T.pressed : on ? T.pressed : T.button; border.width: on || o.state === "now" ? 2 : 0; border.color: o.state === "now" ? T.hot : T.text
            Txt { y: parent.height / 2 - (parent.o.side === "" ? 17 : 31); width: parent.width; height: 34; horizontalAlignment: Text.AlignHCenter; size: 24; bold: 600; text: parent.o.name }
            Txt { y: parent.height / 2 + 1; width: parent.width; height: 26; horizontalAlignment: Text.AlignHCenter; size: 18; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 14; color: parent.o.state === "done" ? T.ok : parent.o.state === "bad" ? T.bad : parent.o.state === "now" ? T.hot : T.muted; text: parent.o.side }
            Image { visible: grid.many && parent.on; x: parent.width - 28; y: 6; width: 22; height: 22; source: visible ? T.okIcon : ""; smooth: true; mipmap: true }
            MouseArea { id: area; anchors.fill: parent; enabled: grid.picks !== null; onClicked: grid.picked(parent.o.bed) }
        }
    }
}
