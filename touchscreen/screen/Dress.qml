import QtQuick 2.12

// Our look over one of Sovol's own message boxes. The box stays and keeps doing its work: this
// covers it, shows its words, and presses its own buttons. Without us Sovol's box is as it was.
Rectangle {
    id: dress
    property var box: null
    property string kind: ""        // Sovol's name for the box
    property var under: []          // Sovol's items below, hidden while ours shows
    property var pressable: []      // Sovol's buttons, in order
    readonly property bool on: ui.visible
    readonly property bool brief: kind === "DialogTopTip"      // a note that a tap closes
    readonly property bool looks: kind === "DialogPrintingTip" || kind === "DialogPrintingWarning"      // the camera saw something
    readonly property bool usb: kind === "DialogOTAUpgrade"
    readonly property bool held: usb && ui.sovolOff      // the owner switched the updates of Sovol's firmware off: no button here installs one
    readonly property int buttons: held ? 1 : looks || usb ? 2 : logs ? 1 : kind === "DialogBox" ? (box.btnModel === 0 ? 2 : box.btnModel === 1 ? 1 : 0) : 0
    readonly property bool logs: kind === "DialogBox" && box.jobModel === 7
    readonly property bool waits: !brief && buttons === 0
    readonly property string words: held ? "Sovol firmware updates are off\n\nThis USB stick has Sovol firmware. The printer does not install it.\n\nTo install it, open Settings, System, Advanced and switch Sovol Firmware Updates on. Then put the stick in again."
        : usb ? ui.modComes ? "Install the update?\n\nIt removes M1D Unleashed and these pages. They come back by themselves when a version for this firmware is available. Do not switch the printer off while it runs."
        : "Install the update?\n\nIt puts the original files back, so these pages and the added upgrades stop until they are installed again. Do not switch the printer off while it runs."
        : T.plain(box ? box.tipText : "").replace(/[^.\n]*FOREIGN_OBJECT_DETECTION[^.\n]*\.?\s*/g, "").trim()
    readonly property string first: looks ? "Stop print" : usb ? "Cancel" : buttons === 2 ? T.word(box.btnLText) : ""
    readonly property string second: looks ? "Continue" : held ? "OK" : usb ? "Install it" : buttons === 2 ? T.word(box.btnRText) : kind === "DialogBox" && box.jobModel === 2 ? T.word(box.btnLText) : "OK"
    function press(one) {
        if (looks) { box.close(); if (one) ui.askStop() }
        else if (held) pressable[1].clicked()       // Cancel. 0 is the button that installs
        else if (usb) { if (one || ui.spoolsRead) pressable[one ? 1 : 0].clicked() }
        else if (logs) box.close()      // the logs can go to Sovol from Settings
        else pressable[buttons === 1 ? 2 : one ? 0 : 1].clicked()
    }
    function hide() { for (var i = 0; i < under.length; i++) under[i].opacity = on ? 0 : 1 }
    // The answer "Stop" to the bed check comes back as an error. It is what was asked for.
    // After a calibration our own page tells the result
    readonly property bool needless: shows && (!usb && ui.modNoise(box.tipText) || /^\W*Bed check: stopped/.test(box.tipText || "")
        || Date.now() - ui.told < 60000 && /^\W*(Performing SAVE_CONFIG|Calibration has been completed)/.test(box.tipText || ""))
    readonly property bool shows: box !== null && box.visible
    function drop() { if (needless && shows && on) Qt.callLater(function() { dress.box.close() }) }
    onNeedlessChanged: drop()
    onShowsChanged: { drop(); since = shows ? Date.now() / 1000 : 0; aged = false; turned = 0 }
    // A window can wait for hours for a person. Then it says from when it is
    property real since: 0
    property bool aged: false
    Timer { interval: 120000; running: dress.shows; onTriggered: dress.aged = true }
    // "Fan ... isn't turning": when that fan turns for 20 s, the window closes. The message stays in the messages of the printer.
    // A fan that is off, or that nobody can see, proves nothing: then the window stays
    readonly property string fan: { var m = shows ? /^\W*(?:Error: )?Fan (\w+) (?:isn't turning|RPM ?= ?0)/i.exec(box.tipText || "") : null; return !m ? "" : (/^fan\d$/i.test(m[1]) ? "fan_generic " : "heater_fan ") + m[1] }
    onFanChanged: if (fan !== "" || ui.stuckFan !== "") ui.stuckFan = fan
    readonly property bool turns: { var f = fan !== "" ? ui.s[fan] || {} : {}; return f.speed > 0 && f.rpm > 200 }
    property int turned: 0
    Timer { interval: 1000; repeat: true; running: dress.fan !== ""; onTriggered: { dress.turned = dress.turns ? dress.turned + 1 : 0; if (dress.turned >= 20) dress.box.close() } }
    anchors.fill: parent; z: 1000; visible: on; opacity: needless ? 0 : 1; color: T.shade
    onOnChanged: hide()
    Component.onCompleted: hide()
    MouseArea { anchors.fill: parent; onClicked: if (dress.brief) dress.box.close() }
    Rectangle {
        width: 620; height: column.height + 40; radius: 18; color: T.panel
        anchors.horizontalCenter: parent.horizontalCenter; y: dress.brief ? 20 : (parent.height - height) / 2
        Column {
            id: column
            x: 20; y: 20; width: 580; spacing: 18
            Image {
                visible: dress.waits; anchors.horizontalCenter: parent.horizontalCenter; width: 48; height: 48; source: T.icon("refresh-cw"); smooth: true; mipmap: true
                RotationAnimation on rotation { running: !ui.dark && dress.waits && dress.visible && dress.box !== null && dress.box.visible; from: 0; to: 360; duration: 2000; loops: Animation.Infinite }
            }
            Txt {
                width: 580; size: dress.words.length > 260 ? 19 : 22; wrapMode: Text.Wrap; maximumLineCount: 11; lineHeight: 1.15
                horizontalAlignment: dress.buttons === 0 ? Text.AlignHCenter : Text.AlignLeft; text: dress.words
            }
            Txt { visible: dress.aged && dress.since > 0; width: 580; size: 19; color: T.muted; text: "Since " + T.clock(new Date(dress.since * 1000)) }
            Row {
                visible: dress.buttons > 0; anchors.right: parent.right; spacing: 10
                Btn { visible: dress.buttons === 2; width: 285; height: 80; kind: dress.looks ? "stop" : "plain"; label: dress.first; onTapped: dress.press(true) }
                Btn { width: dress.buttons === 2 ? 285 : 200; height: 80; kind: dress.usb && !dress.held || (dress.kind === "DialogBox" && dress.buttons === 2 && dress.box.jobModel === 1) ? "stop" : "main"; enabled: !dress.usb || ui.spoolsRead; label: dress.second; onTapped: dress.press(false) }
            }
        }
    }
}
