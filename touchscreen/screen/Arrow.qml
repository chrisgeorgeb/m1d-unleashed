import QtQuick 2.12

// A large arrow button for moves by hand, with its name below. One colour for all, in T.arrow.
Rectangle {
    id: arrow
    property string icon: ""
    property string label: ""
    property bool home: false       // the middle one, white when homing is needed
    property bool main: false
    signal tapped()
    radius: 12; color: !enabled ? Qt.rgba(T.button.r, T.button.g, T.button.b, 0.4) : main ? (area.pressed ? T.mainDown : T.main) : area.pressed ? T.pressed : home ? T.button : T.arrow
    // One that is off keeps its place and its box, grey as in Btn.qml
    Image { anchors.horizontalCenter: parent.horizontalCenter; y: arrow.label === "" ? (arrow.height - height) / 2 : arrow.home ? 13 : arrow.height / 2 - 40; opacity: arrow.enabled ? 1 : 0.35; width: arrow.label === "" ? 34 : arrow.home ? 30 : 42; height: width; source: T.icon(arrow.icon, arrow.enabled && arrow.main ? "main" : ""); smooth: true; mipmap: true }
    Txt { y: arrow.home ? 47 : arrow.height / 2 + 5; opacity: arrow.enabled ? 1 : 0.55; width: parent.width; height: 30; horizontalAlignment: Text.AlignHCenter; size: arrow.home ? 20 : 22; bold: 600; color: arrow.main ? T.mainText : T.text; text: arrow.label }
    MouseArea { id: area; anchors.fill: parent; onClicked: arrow.tapped() }
}
