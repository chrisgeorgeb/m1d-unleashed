import QtQuick 2.12

// Choices in place of a page, as words or as colours
Item {
    id: pick
    property var choices: []
    property string now: ""
    property bool colours: false
    signal chosen(string value)
    GridView {
        id: grid
        anchors.fill: parent; clip: true
        cellWidth: pick.colours ? width / 6 : width / 3; cellHeight: 80
        model: pick.choices
        delegate: Item {
            width: grid.cellWidth; height: 80
            readonly property bool on: String(modelData).toLowerCase() === pick.now.toLowerCase()
            Btn { visible: !pick.colours; width: parent.width - 10; label: pick.colours ? "" : modelData; on: parent.on; check: on; onTapped: pick.chosen(modelData) }
            Rectangle {
                visible: pick.colours
                width: parent.width - 10; height: 70; radius: 12; color: pick.colours ? modelData : "transparent"
                border.width: parent.on ? 4 : 1; border.color: parent.on ? T.text : T.line
                MouseArea { anchors.fill: parent; onClicked: pick.chosen(modelData) }
            }
        }
    }
    Rectangle {
        visible: grid.contentHeight > grid.height
        anchors.right: parent.right; width: 5; radius: 3; color: T.line
        y: grid.visibleArea.yPosition * grid.height; height: grid.visibleArea.heightRatio * grid.height
    }
}
