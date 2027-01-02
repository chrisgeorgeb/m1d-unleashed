import QtQuick 2.12

// At the end of a run of tests: one value that a test found, and the button that uses it. kind: selector or shake
Rectangle {
    id: row
    property string kind: ""
    readonly property var v: ui.ownValue(kind) || ({ name: "", value: "", label: "" })
    property bool sent: false
    onVChanged: if (v.label === "") sent = false
    height: 70; radius: 12; color: T.button
    Timer { interval: 8000; running: row.sent; onTriggered: row.sent = false }
    Txt { x: 16; y: 8; width: parent.width - 236; height: 24; size: 19; color: T.muted; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16; text: row.v.name }
    Txt { x: 16; y: 32; width: parent.width - 236; height: 30; size: 23; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 18; text: row.v.value }
    Btn { visible: row.v.label !== ""; x: parent.width - 212; y: 0; width: 212; height: 70; size: 21; kind: "main"; label: row.sent ? "Saving" : row.v.label; enabled: !row.sent; onTapped: { row.sent = row.v.waits === true; row.v.go() } }
    Row {
        visible: row.v.label === ""; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter; spacing: 8
        Image { width: 24; height: 24; source: T.okIcon; smooth: true; mipmap: true }
        Txt { height: 24; size: 20; bold: 600; color: T.ok; text: "In use" }
    }
}
