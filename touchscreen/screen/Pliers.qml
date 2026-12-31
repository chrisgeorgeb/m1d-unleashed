import QtQuick 2.12

// Small pliers that point to the left. x and y are the tips of the jaws. open: 0 closed, 1 open
Item {
    id: p
    property real open: 0
    readonly property real turn: 5 + 13 * open
    width: 1; height: 1
    Repeater {
        model: 2
        Item {
            readonly property int way: index ? 1 : -1
            x: 27; rotation: way * p.turn; transformOrigin: Item.TopLeft
            Rectangle { x: -27; y: parent.way < 0 ? -1 : -5; width: 30; height: 6; radius: 2; color: T.hollow; border.width: 1.5; border.color: T.text; antialiasing: true }
            Rectangle { x: 2; y: parent.way < 0 ? 0 : -9; width: 58; height: 9; radius: 4.5; color: T.button; border.width: 1.5; border.color: T.text; antialiasing: true; rotation: parent.way * 7; transformOrigin: Item.Left }
        }
    }
    Rectangle { x: 21; y: -6; width: 12; height: 12; radius: 6; color: T.panel; border.width: 1.5; border.color: T.text }
}
