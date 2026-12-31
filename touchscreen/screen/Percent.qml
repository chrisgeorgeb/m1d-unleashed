import QtQuick 2.12

// Change one value of the print, in percent: the speed or the part fan. The value goes to the printer when the finger lifts
Rectangle {
    id: box
    property string what: "speed"
    property int fan: 0
    readonly property bool speeds: what === "speed"
    readonly property var line: speeds ? pace : blow
    function show(kind, n) { what = kind; fan = n || 0; visible = true }
    visible: false; color: T.shade
    // The print ended while it was open
    readonly property bool lives: ui.ready && ui.printing && !ui.finishing
    onLivesChanged: if (!lives) visible = false
    MouseArea { anchors.fill: parent }
    Rectangle {
        anchors.centerIn: parent; width: 700; height: 360; radius: 18; color: T.panel; border.width: 2; border.color: T.line
        Txt { x: 24; y: 18; size: 26; bold: 600; text: box.speeds ? "Print speed" : box.fan ? "Part fan of T1 to T6" : "Part fan of T0" }
        Txt { id: big; visible: box.speeds; x: 24; y: 58; height: 72; size: 60; bold: 600; opacity: box.line.drags ? 0.6 : 1; color: box.line.shown > 1.001 ? T.hot : T.text; text: Math.round(box.line.shown * 100) + "%" }
        Count { id: gust; fan: box.fan; visible: !box.speeds; x: 24; y: 58; height: 72; size: 60; opacity: blow.drags ? 0.6 : 1 }
        Txt { x: 44 + (box.speeds ? big.width : gust.width); y: 86; width: 660 - x; height: 30; size: 19; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; color: note !== "" ? T.hot : T.muted
              readonly property string note: box.speeds ? ui.changing(box.line.key) : ui.blower(box.fan).note
              text: box.line.drags ? "Lift your finger to set it" : note || (!box.speeds ? "The print file can change it again" : ui.paused ? "You can change it when the print continues" : box.line.shown > 1.001 ? "Fast parts can print too thin" : Math.abs(box.line.shown - 1) < 0.001 ? "The speed in the file" : "Normal is 100%") }
        Slider { id: pace; visible: box.speeds; x: 12; y: 150; width: 676; key: "speed"; label: "the speed"; least: 0.5; most: 1.5; by: 0.05; normal: 1; marks: [0.5, 0.75, 1, 1.25, 1.5]; enabled: ui.ready && ui.printing && !ui.paused; value: ui.speedNow
                 script: function(v) { return "M220 S" + Math.round(v * 100) } }
        Slider { id: blow; visible: !box.speeds; x: 12; y: 150; width: 676; key: "speedfan" + box.fan; label: "the part fan"; marks: [0, 0.25, 0.5, 0.75, 1]; value: ui.blower(box.fan).given; live: ui.blower(box.fan).live
                 script: function(v) { return "SET_FAN_SPEED FAN=fan" + box.fan + " SPEED=" + v.toFixed(2) + " MAP=0" } }
        Btn { visible: box.speeds; x: 24; y: 264; width: 320; height: 76; icon: "rotate-ccw"; label: "Back to 100%"; enabled: pace.enabled && Math.abs(pace.shown - 1) > 0.001; onTapped: pace.put(1, 0) }
        Btn { x: 356; y: 264; width: 320; height: 76; kind: "main"; label: "Close"; onTapped: box.visible = false }
    }
}
