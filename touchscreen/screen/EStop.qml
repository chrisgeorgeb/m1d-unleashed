import QtQuick 2.12

// Stops everything at once. It acts when it is touched, asks nothing, and passes every queue.
// Only for tests that move the heads.
Rectangle {
    id: stop
    width: 214; height: 72; radius: 12
    color: ui.halting ? T.stopDown : T.stop
    border.width: 3; border.color: T.white
    Row {
        anchors.centerIn: parent; spacing: 12
        Image { width: 30; height: 30; anchors.verticalCenter: parent.verticalCenter; source: T.icon("octagon-alert", "stop"); smooth: true; mipmap: true }
        Column {
            anchors.verticalCenter: parent.verticalCenter
            Txt { height: 25; size: 21; bold: 600; color: T.white; text: ui.halting ? "Stopping" : "Emergency" }
            Txt { height: 25; size: 21; bold: 600; color: T.white; text: ui.halting ? "now" : "stop" }
        }
    }
    MouseArea { anchors.fill: parent; onPressed: ui.halt() }
}
