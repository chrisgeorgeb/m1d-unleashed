import QtQuick 2.12

// What the screen shows while a firmware update runs, and after it
Rectangle {
    id: page
    property int code: 0             // the status that Sovol's program gives
    property real share: 0          // of the download, in percent
    signal closed()
    readonly property bool comes: ui.modComes && ui.modFits !== ""     // with a version of ours for this firmware
    readonly property bool fine: page.code === 7
    readonly property bool runs: [3, 5, 8].indexOf(page.code) >= 0
    anchors.fill: parent; z: 1000; color: T.bg
    MouseArea { anchors.fill: parent }
    Txt { x: 30; y: 14; height: 54; size: 34; bold: 600; text: "Firmware Update" }
    Rectangle {
        x: 30; y: 82; width: 794; height: 290; radius: 14; color: T.panel
        Image { visible: page.code !== 5; anchors.horizontalCenter: parent.horizontalCenter; y: 30; width: 56; height: 56; smooth: true; mipmap: true; source: page.runs ? T.icon("download") : page.fine ? T.okIcon : T.icon("triangle-alert") }
        Image {
            visible: page.code === 5; anchors.horizontalCenter: parent.horizontalCenter; y: 30; width: 56; height: 56; smooth: true; mipmap: true; source: T.icon("refresh-cw")
            RotationAnimation on rotation { running: page.visible && page.code === 5; from: 0; to: 360; duration: 2000; loops: Animation.Infinite }
        }
        Txt {
            y: 104; width: parent.width; height: 40; horizontalAlignment: Text.AlignHCenter; size: 28; bold: 600; color: page.runs ? T.text : page.fine ? T.ok : T.bad
            text: page.code === 3 ? "Downloading " + Math.round(page.share) + "%" : page.code === 8 ? "Opening the file" : page.code === 5 ? "Installing" : page.fine ? "The update is installed" : "The update failed"
        }
        Rectangle { visible: page.code === 3; x: 97; y: 164; width: 600; height: 14; radius: 7; color: T.button; Rectangle { width: Math.max(14, parent.width * page.share / 100); height: 14; radius: 7; color: T.hot } }
        Txt {
            x: 60; y: 184; width: 674; height: 96; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; maximumLineCount: 3; color: page.runs ? T.hot : T.muted
            text: page.runs ? "Do not switch the printer off" + (page.comes ? ".\nThe original screen shows for some minutes. Then these pages come back" : "") : page.fine ? page.comes ? "M1D Unleashed comes back in some minutes.\nDo not start a print before that." : ui.modComes ? "M1D Unleashed comes back by itself\nafter a version for this firmware is published." : "Now run the upgrade installer on a computer.\nIf the bed or toolhead values are missing, do those calibrations again." : "Make sure that the network or the USB stick works. Then try again.\nError code: " + page.code
        }
    }
    Btn { visible: !page.runs; x: 537; y: 392; width: 287; height: 76; kind: "main"; label: page.fine ? "OK" : "Close"; onTapped: page.closed() }
}
