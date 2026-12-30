import QtQuick 2.12

// The last step before a print: the window shows which toolhead prints each colour of the file. Only Print here starts it
Rectangle {
    id: check
    property var setup: null
    readonly property var used: setup && visible ? setup.used : []
    readonly property int wrong: setup && visible ? setup.wrong : 0
    readonly property bool can: setup && visible ? setup.can : false
    readonly property string why: setup && visible && setup.line && setup.line.level > 0 ? setup.line.text : ""
    readonly property real each: Math.min(150, (770 - 6 * Math.max(0, used.length - 1)) / Math.max(1, used.length))
    function show(page) { setup = page; visible = true }
    visible: false; color: T.shade
    MouseArea { anchors.fill: parent }
    Rectangle {
        anchors.centerIn: parent; width: 810; height: 436; radius: 18; color: T.panel
        Txt { x: 20; y: 14; width: 770; height: 36; size: 28; bold: 600; text: "Confirm the Toolheads" }
        Txt { x: 20; y: 50; width: 770; height: 26; size: 19; color: check.why !== "" || check.wrong > 0 ? T.hot : T.muted; text: check.why !== "" ? check.why : check.wrong > 1 ? check.wrong + " toolheads to check" : check.wrong === 1 ? "1 toolhead to check" : check.used.length === 1 ? "The toolhead matches the file" : "All toolheads match the file" }
        Row {
            y: 88; anchors.horizontalCenter: parent.horizontalCenter; spacing: 6
            Repeater {
                model: check.used.length
                Rectangle {
                    id: pair
                    readonly property int i: check.used[index] === undefined ? 0 : check.used[index]
                    readonly property int n: check.setup ? check.setup.map[i] : 0
                    readonly property var head: ui.heads[n]
                    readonly property var match: check.setup && check.visible ? check.setup.matchOf(i, n) : ({ level: 0, word: "" })
                    readonly property color wanted: check.setup && check.visible ? check.setup.colourOf(i) : "#000000"
                    width: check.each; height: 238; radius: 12; color: T.button
                    Rectangle { x: 8; y: 8; width: parent.width - 16; height: 48; radius: 8; color: pair.wanted; border.width: T.hides(color) ? 2 : 0; border.color: T.frame }
                    Txt { x: 3; y: 57; width: parent.width - 6; height: 24; horizontalAlignment: Text.AlignHCenter; size: 18; text: T.colourName(pair.wanted); fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13 }
                    Image { x: (parent.width - 24) / 2; y: 81; width: 24; height: 24; source: T.icon("arrow-down"); smooth: true; mipmap: true }
                    Spool { x: (parent.width - 62) / 2; y: 106; width: 62; opacity: ui.fadeOf(pair.head); full: pair.head.state === 1 || pair.head.state === 2; filament: pair.head.color }
                    Txt { y: 163; width: parent.width; height: 28; horizontalAlignment: Text.AlignHCenter; size: 23; bold: 600; text: "T" + pair.n }
                    LoadMark { head: pair.head; nameY: 177; beside: 27 }
                    Mark { x: (parent.width - 24) / 2; y: pair.match.level === 0 ? 200 : 191; width: 24; height: 24; level: pair.match.level }
                    Txt { visible: pair.match.level > 0; x: 3; y: 214; width: parent.width - 6; height: 22; horizontalAlignment: Text.AlignHCenter; size: 17; color: T.hot; text: pair.match.word; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13 }
                }
            }
        }
        Btn { x: 20; y: 342; width: 380; height: 78; kind: "cancel"; label: "Back"; onTapped: check.visible = false }
        Btn { x: 410; y: 342; width: 380; height: 78; kind: "main"; icon: "play"; label: "Print"; enabled: check.can; onTapped: { check.visible = false; check.setup.begin() } }
    }
}
