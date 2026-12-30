import QtQuick 2.12

// A table of numbers for T1 to T6. A changed one is orange until it is saved.
Item {
    id: table
    property var rows: []
    property int high: 76
    property int places: 2
    property var edits: ({})
    property var value: null
    signal picked(int cell)
    width: 738; height: 34 + rows.length * (high + 6)
    Repeater { model: 6; Txt { x: 48 + index * 115; width: 109; height: 30; horizontalAlignment: Text.AlignHCenter; bold: 600; color: T.muted; text: "T" + (index + 1) } }
    Repeater { model: table.rows; Txt { y: 34 + index * (table.high + 6); width: 40; height: table.high; horizontalAlignment: Text.AlignHCenter; size: 24; bold: 600; color: T.muted; text: modelData } }
    Repeater {
        model: table.rows.length * 6
        Btn {
            readonly property real v: { var e = table.edits; return table.value ? table.value(index) : NaN }
            x: 48 + index % 6 * 115; y: 34 + Math.floor(index / 6) * (table.high + 6); width: 109; height: table.high
            label: isNaN(v) ? "None" : v.toFixed(table.places); enabled: !isNaN(v); on: table.edits[index] !== undefined
            onTapped: table.picked(index)
        }
    }
}
