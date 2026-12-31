import QtQuick 2.12

// Choose one of the seven heads
Rectangle {
    id: pick
    property string title: ""
    property var allowed: [1, 1, 1, 1, 1, 1, 1]
    property var action: null
    property int now: -1
    function show(t, list, current, f) { title = t; allowed = list; now = current; action = f; visible = true }
    visible: false; color: T.shade
    MouseArea { anchors.fill: parent }
    Rectangle {
        anchors.centerIn: parent; width: 780; height: 370; radius: 18; color: T.panel
        Txt { x: 20; y: 16; width: 600; height: 60; size: 26; bold: 600; text: pick.title }
        Btn { anchors.right: parent.right; anchors.rightMargin: 16; y: 12; kind: "cancel"; label: "Cancel"; onTapped: pick.visible = false }
        Row {
            x: 18; y: 98; spacing: 8
            Repeater {
                model: 7
                Rectangle {
                    readonly property bool can: !!pick.allowed[index] && ui.active(index)
                    readonly property var head: ui.heads[index]
                    width: 99; height: 250; radius: 14; opacity: can ? 1 : T.faint; color: tap.pressed ? T.pressed : T.button; border.width: pick.now === index ? 2 : 0; border.color: T.text
                    Txt { y: 10; width: parent.width; horizontalAlignment: Text.AlignHCenter; opacity: ui.dimOf(parent.head); size: 22; bold: 600; text: "T" + index }
                    Spool { opacity: ui.fadeOf(parent.head); x: 20; y: 56; width: 60; full: head.state === 1 || head.state === 2; filament: head.color }
                    Txt { x: 4; y: 130; width: parent.width - 8; horizontalAlignment: Text.AlignHCenter; opacity: ui.dimOf(parent.head); size: 19; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13; text: head.type }
                    LoadMark { head: parent.head; nameY: 27 }
                    Pill { x: 4; y: 200; width: parent.width - 8; head: parent.head }
                    MouseArea { id: tap; anchors.fill: parent; enabled: parent.can; onClicked: { pick.visible = false; if (pick.action) pick.action(index) } }
                }
            }
        }
    }
}
