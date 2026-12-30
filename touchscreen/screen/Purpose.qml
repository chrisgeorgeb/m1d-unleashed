import QtQuick 2.12

// What a test is for, what happens, how long it takes and what the result means
Rectangle {
    id: box
    property var rows: []           // [question, answer]
    width: 738; radius: 14; color: T.panel; clip: true
    MouseArea { anchors.fill: parent }      // nothing behind it can be pressed
    Scroll {
        x: 18; y: 12; width: 712; height: box.height - 24; length: list.height
        Column {
            id: list; spacing: 12
            Repeater {
                model: box.rows
                Item {
                    width: 700; height: answer.height
                    Txt { width: 150; size: 20; bold: 600; text: modelData[0] }
                    Txt { id: answer; x: 158; width: 540; size: 20; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: T.wide(modelData[1]) }
                }
            }
        }
    }
}
