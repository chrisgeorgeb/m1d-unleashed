import QtQuick 2.12

// Covers the pages while the printer restarts, and goes when it is ready again
Rectangle {
    id: wait
    property string title: ""
    property string note: ""
    property bool went: false           // it has stopped answering, so ready means ready again
    function show(t, n) { title = t; note = n || "This takes about 20 seconds"; went = !ui.ready; visible = true; limit.restart() }
    visible: false
    color: T.bg
    MouseArea { anchors.fill: parent }
    Connections { target: ui; onReadyChanged: { if (!ui.ready) wait.went = true; else if (wait.went) wait.visible = false } }
    Timer { id: limit; interval: 30000; onTriggered: wait.visible = false }
    Column {
        anchors.centerIn: parent; width: 620; spacing: 14
        Image {
            anchors.horizontalCenter: parent.horizontalCenter; width: 56; height: 56; source: T.icon("refresh-cw"); smooth: true; mipmap: true
            RotationAnimation on rotation { running: !ui.dark && wait.visible; from: 0; to: 360; duration: 2000; loops: Animation.Infinite }
        }
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; size: 28; bold: 600; text: wait.title }
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; color: T.muted; text: wait.note }
    }
}
