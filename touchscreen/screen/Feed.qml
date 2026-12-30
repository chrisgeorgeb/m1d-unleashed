import QtQuick 2.12

// Retract or Extrude. After a touch the button itself shows what happens: first the heating, then the movement
Rectangle {
    id: feed
    property int way: 1             // 1 = extrude, -1 = retract
    property int head: 0
    readonly property bool mine: ui.doing.indexOf(way > 0 ? "Extruding" : "Retracting") === 0
    readonly property bool runs: mine && ui.flow.way !== 0
    readonly property real goal: ui.heads[head].target
    readonly property real now: ui.heads[head].told ? ui.heads[head].temperature : 0
    readonly property bool heats: mine && !runs && / after heating$/.test(ui.doing) && !(goal > 0 && now >= goal - 2)
    property real slide: 0          // the arrow goes the way of the filament
    property string why: ""
    signal tapped()
    width: 130; height: 70; radius: 12
    color: mine || (area.pressed && enabled) ? T.pressed : enabled ? T.button : Qt.rgba(T.button.r, T.button.g, T.button.b, 0.4)
    border.width: mine ? 2 : 0; border.color: heats ? T.hot : T.ok
    Clock { on: feed.visible && feed.runs; onMoved: feed.slide = (feed.slide + 32 * seconds) % 26; onOnChanged: feed.slide = 0 }
    Row {
        anchors.horizontalCenter: parent.horizontalCenter; height: parent.height; spacing: 8; opacity: feed.enabled || feed.mine ? 1 : 0.55
        Item {
            y: 22; width: 22; height: 26; clip: true
            Repeater { model: 2; Image { y: feed.way * feed.slide - feed.way * index * 26; width: 22; height: 26; fillMode: Image.PreserveAspectFit; source: T.icon("arrow-" + (feed.way > 0 ? "down" : "up") + (feed.runs ? "" : feed.way > 0 ? "-to-line" : "-from-line"), ""); smooth: true; mipmap: true } }
        }
        Txt { height: feed.height; size: feed.mine && !feed.heats ? 18 : 20; bold: 600; color: feed.heats ? T.hot : feed.enabled || feed.mine ? T.text : T.muted
              text: feed.heats ? "Heating" : feed.mine ? (feed.way > 0 ? "Extruding" : "Retracting") : feed.way > 0 ? "Extrude" : "Retract" }
    }
    // How far the heating is
    Rectangle { visible: feed.heats; x: 14; y: 56; width: feed.width - 28; height: 4; radius: 2; color: T.line
        Rectangle { width: parent.width * Math.max(0.04, Math.min(1, feed.goal > 0 ? (feed.now - 20) / Math.max(1, feed.goal - 20) : 0)); height: 4; radius: 2; color: T.hot } }
    MouseArea { id: area; anchors.fill: parent; enabled: feed.enabled && !feed.mine; onClicked: feed.tapped() }
}
