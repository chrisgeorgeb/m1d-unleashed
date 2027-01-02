import QtQuick 2.12

// Each heater stays below its limit: the seven toolheads and the bed
Item {
    id: pic
    property bool going: false
    property real t: 0
    width: 168; height: 80
    Clock { on: pic.visible && pic.going; onMoved: pic.t += seconds }
    Repeater {
        model: 8
        Rectangle {
            x: 4 + index * 20; y: 18; width: 14; height: 60; radius: 4; color: "transparent"; border.width: 1; border.color: T.muted
            Rectangle {
                readonly property real part: 0.52 + 0.3 * Math.sin(index * 1.3 + pic.t * 1.6)
                x: 3; width: 8; radius: 2; height: 54 * part; y: 57 - height; color: T.hot
            }
        }
    }
    Repeater { model: 14; Rectangle { x: index * 12; y: 12; width: 8; height: 2; radius: 1; color: T.bad } }
}
