import QtQuick 2.12

// The feeder and the nozzle alone, for a page without the full drawing. It shows only while filament moves
Item {
    property int head: 0
    visible: ui.flow.way !== 0 && ui.flow.head === head
    width: 76; height: 98; clip: true
    HeadPath { y: -88; gap: 26; head: ui.heads[parent.head]; way: parent.visible ? ui.flow.way : 0 }
}
