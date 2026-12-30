import QtQuick 2.12

// Why Skip Objects cannot work in this print, and the two ticks in the slicer that make it work in the next one
Rectangle {
    id: guide
    visible: false
    color: T.bg
    property int beat: 0            // two for each step: the hand is there, then the thing changes
    readonly property int step: beat >> 1
    function did(n) { return beat > n * 2 }
    readonly property var steps: ["Switch on \"Advanced\" beside Process", "Open \"Others\"", "Tick \"Label objects\"", "Tick \"Exclude objects\"", "Slice the file again"]
    readonly property var spots: [[318, 22], [336, 66], [328, 137], [328, 175], [286, 262]]        // where the hand is
    readonly property bool runs: ui.printing
    onRunsChanged: if (!runs) visible = false
    function open() { beat = 0; visible = true }
    Timer { interval: 1300; repeat: true; running: guide.visible; onTriggered: guide.beat = (guide.beat + 1) % 10 }
    MouseArea { anchors.fill: parent }
    Txt { x: 30; y: 12; width: 794; height: 44; size: 34; bold: 600; text: "Skip Is Not Available" }
    Txt { x: 30; y: 54; width: 794; height: 28; size: 21; color: T.muted; text: "The slicer did not mark the objects in this file" }
    // The settings of the slicer, as a drawing
    Rectangle {
        x: 30; y: 94; width: 391; height: 290; radius: 14; color: T.panel; clip: true
        Txt { x: 18; y: 8; height: 28; size: 20; bold: 600; text: "Process" }
        Txt { x: 210; y: 8; width: 82; height: 28; horizontalAlignment: Text.AlignRight; size: 18; color: guide.step === 0 ? T.text : T.muted; text: "Advanced" }
        Toggle { x: 300; y: 8; small: true; on: guide.did(0) }
        Row {
            x: 18; y: 46; spacing: 6
            Repeater {
                model: ["Quality", "Strength", "Support", "Others"]
                Rectangle {
                    readonly property bool lit: index === (guide.did(1) ? 3 : 0)
                    width: 84; height: 34; radius: 8; color: lit ? T.main : T.button
                    Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 17; bold: lit ? 600 : 400; color: lit ? T.mainText : T.muted; text: modelData }
                }
            }
        }
        Item {
            visible: !guide.did(1); x: 18; y: 94; width: 354; height: 130
            Repeater { model: 4
                Rectangle { y: 6 + index * 32; width: 130 + 34 * ((index * 2) % 3); height: 10; radius: 5; color: T.button
                    Rectangle { x: 354 - width; y: -7; width: 70; height: 24; radius: 6; color: "transparent"; border.width: 2; border.color: T.button } } }
        }
        Item {
            visible: guide.did(1); x: 18; y: 90; width: 354; height: 130
            Txt { height: 26; size: 18; bold: 600; text: "G-code output" }
            Rectangle { y: guide.step === 2 ? 27 : 65; x: -8; width: 370; height: 40; radius: 8; color: T.button; visible: guide.step === 2 || guide.step === 3 }
            Repeater {
                model: ["Label objects", "Exclude objects"]
                Item {
                    readonly property bool ticked: guide.did(2 + index)
                    y: 28 + index * 38; width: 354; height: 38
                    Txt { height: 38; size: 19; bold: ticked ? 600 : 400; color: T.text; text: modelData }
                    Rectangle {
                        x: 298; y: 7; width: 24; height: 24; radius: 5; color: ticked ? T.ok : "transparent"; border.width: ticked ? 0 : 2; border.color: T.muted
                        Image { visible: ticked; anchors.centerIn: parent; width: 18; height: 18; source: T.lit ? "icons/check.png" : "icons/check-d.png"; smooth: true; mipmap: true }
                    }
                }
            }
        }
        Rectangle {
            x: 190; y: 238; width: 182; height: 40; radius: 10; color: guide.did(4) ? T.ok : T.button
            Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 19; bold: 600; color: guide.did(4) ? (T.lit ? T.white : T.dark) : T.muted; text: "Slice plate" }
        }
        // The hand
        Rectangle {
            x: guide.spots[guide.step][0] - 15; y: guide.spots[guide.step][1] - 15; width: 30; height: 30; radius: 15; color: "transparent"; border.width: 3; border.color: T.hot
            Behavior on x { enabled: guide.visible; NumberAnimation { duration: 450; easing.type: Easing.OutCubic } }
            Behavior on y { enabled: guide.visible; NumberAnimation { duration: 450; easing.type: Easing.OutCubic } }
        }
    }
    Rectangle {
        x: 433; y: 94; width: 391; height: 290; radius: 14; color: T.panel
        Txt { x: 18; y: 12; width: 355; height: 30; size: 23; bold: 600; text: "In OrcaSlicer or SovolSlicer" }
        Column {
            x: 18; y: 52; spacing: 6
            Repeater {
                model: guide.steps
                Item {
                    readonly property bool now: guide.step === index
                    width: 355; height: 40
                    Rectangle { y: 5; width: 30; height: 30; radius: 15; color: parent.now ? T.main : T.button
                        Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 18; bold: 600; color: now ? T.mainText : T.muted; text: index + 1 } }
                    Txt { x: 42; width: 313; height: 40; size: 20; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; bold: parent.now ? 600 : 400; color: parent.now ? T.text : T.muted; text: modelData }
                }
            }
        }
    }
    Txt { x: 30; y: 396; width: 490; height: 70; size: 21; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 2; text: "Then you can skip objects in the next print." }
    Btn { x: 542; y: 396; width: 282; height: 70; size: 26; kind: "main"; label: "OK"; onTapped: guide.visible = false }
}
