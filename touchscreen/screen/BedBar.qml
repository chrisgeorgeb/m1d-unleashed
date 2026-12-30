import QtQuick 2.12

// How far the training of the bed check is
Rectangle {
    property real share: 0
    height: 12; radius: 6; color: T.button
    Rectangle { visible: parent.share > 0; width: Math.max(12, parent.width * Math.min(1, parent.share)); height: 12; radius: 6; color: T.ok }
}
