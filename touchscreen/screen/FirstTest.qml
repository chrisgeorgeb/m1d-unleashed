import QtQuick 2.12

// Offers the short first test one time after an install. It opens by itself, or from Tools, Self-Test
Rectangle {
    id: page
    readonly property bool offer: ui.firstPage === "offer"
    // It can open where another button was: a second tap on that one is no answer
    property bool early: true
    Timer { interval: 1000; running: page.early; onTriggered: page.early = false }
    anchors.fill: parent; color: T.bg
    MouseArea { anchors.fill: parent }
    Txt { x: 18; y: 12; width: 818; height: 42; size: 34; bold: 600; text: "M1D Unleashed Initial Test" }
    Txt { x: 18; y: 52; width: 818; height: 26; size: 20; color: T.muted; text: "Do this once, before your first print. It checks that the upgrades work." }
    FirstCards { x: 14; y: 88; room: 826 }
    Row {
        anchors.horizontalCenter: parent.horizontalCenter; y: 330; spacing: 44
        Repeater {
            model: [["clock", T.time(ui.first.seconds)], ["heater", "Empty the bed"], ["user", "Stay beside the printer"]]
            Row {
                spacing: 10
                Image { y: 4; width: 28; height: 28; source: T.icon(modelData[0]); smooth: true; mipmap: true }
                Txt { height: 36; size: 21; bold: 500; color: index ? T.text : T.timeTint; text: modelData[1] }
            }
        }
    }
    Btn { x: 14; y: 383; width: 408; height: 83; size: 24; label: page.offer ? "Skip" : "Back"; onTapped: if (!page.early) ui.endFirst(false) }
    Btn { x: 432; y: 383; width: 408; height: 83; size: 24; kind: "main"; icon: "play"; label: "Start"; enabled: ui.whyNot === ""; onTapped: if (!page.early) ui.endFirst(true) }
}
