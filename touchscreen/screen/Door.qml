import QtQuick 2.12

// A large way into a part of Tools: its name, what it does, and what is new there
Rectangle {
    id: door
    property string title: ""
    property string why: ""
    property string now: ""
    property color nowColor: T.muted
    property string icon: ""
    signal tapped()
    width: 738; height: 122; radius: 14; color: area.pressed ? T.pressed : T.panel
    Image { x: 26; anchors.verticalCenter: parent.verticalCenter; width: 44; height: 44; source: T.icon(door.icon); smooth: true; mipmap: true }
    Txt { x: 98; y: 12; height: 36; size: 24; bold: 600; text: door.title }
    Txt { x: 98; y: 48; width: door.width - 146; height: 28; size: 20; color: T.muted; text: door.why }
    Txt { visible: text !== ""; x: 98; y: 80; width: door.width - 146; height: 28; size: 20; bold: 500; color: door.nowColor; text: door.now }
    Image { anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; width: 28; height: 28; source: T.icon("chevron-right-m") }
    MouseArea { id: area; anchors.fill: parent; onClicked: door.tapped() }
}
