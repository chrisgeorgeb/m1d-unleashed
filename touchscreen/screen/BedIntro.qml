import QtQuick 2.12

// Before the bed check is switched on for the first time: what it does, and the training that can be skipped
Rectangle {
    id: page
    readonly property var cards: [["Looks at the bed\nbefore each print", "look"], ["Asks you if it\nis clear at first", "ask"], ["Asks only when it\nis not sure later", "sure"]]
    anchors.fill: parent; color: T.bg
    MouseArea { anchors.fill: parent }
    Txt { x: 14; y: 12; width: 740; height: 42; size: 34; bold: 600; text: "Foreign Object Detection" }
    Txt { x: 14; y: 52; width: 740; height: 26; size: 19; color: T.muted; text: "Train the printer to see objects on the bed" }
    Btn { x: 770; y: 8; width: 70; height: 66; icon: "x"; onTapped: ui.bedIntro = false }
    Repeater {
        model: 3
        Rectangle {
            readonly property string is: page.cards[index][1]
            x: 14 + index * 279; y: 84; width: 268; height: 289; radius: 14; color: T.panel
            BedPic { x: 14; y: 14; width: 240; height: 191; cone: parent.is === "look"; things: parent.is === "ask" ? [["part", 0.33, 0.62]] : []; rings: parent.is === "ask" ? [[0.33, 0.62, 82]] : [] }
            Rectangle {
                visible: parent.is === "sure"; x: 102; y: 80; width: 64; height: 64; radius: 32; color: T.okBack
                Image { anchors.centerIn: parent; width: 42; height: 42; smooth: true; mipmap: true; source: "icons/check-ok.png" }
            }
            Txt { y: 212; width: 268; height: 68; horizontalAlignment: Text.AlignHCenter; bold: 600; lineHeight: 1.1; text: page.cards[index][0] }
        }
    }
    Btn { x: 14; y: 383; width: 408; height: 83; kind: "cancel"; label: "Skip Training"; enabled: ui.ready && !ui.printing; onTapped: { ui.setBedCheck(true); ui.bedIntro = false } }
    Btn { x: 432; y: 383; width: 408; height: 83; kind: "main"; label: "Start Training"; enabled: ui.ready && !ui.printing && ui.free; onTapped: { ui.setBedCheck(true); ui.trainBed(); ui.bedIntro = false } }
}
