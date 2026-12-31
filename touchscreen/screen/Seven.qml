import QtQuick 2.12

// The seven toolheads of the printer, the sign of M1D Unleashed. One after the other appears while a job goes on
Row {
    id: seven
    property real share: 1
    width: 376; height: 96; spacing: 7
    Repeater {
        model: 7
        Item {
            width: 47.7; height: 96
            Hotend { x: 4.8; y: 4; opacity: 0.2 + 0.8 * Math.max(0, Math.min(1, seven.share * 7 - index)) }
        }
    }
}
