import QtQuick 2.12

// A minus or plus beside a value: only the sign, with room for a finger
Item {
    id: sign
    property string icon: ""
    signal tapped()
    width: 70; height: 70
    Rectangle { anchors.fill: parent; radius: 12; color: T.pressed; visible: area.pressed }
    Image { anchors.centerIn: parent; width: 30; height: 30; opacity: sign.enabled ? 1 : 0.35; source: T.icon(sign.icon, ""); smooth: true; mipmap: true }
    MouseArea { id: area; anchors.fill: parent; onClicked: sign.tapped() }
}
