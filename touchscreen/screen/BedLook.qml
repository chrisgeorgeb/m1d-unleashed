import QtQuick 2.12

// Foreign Object Detection: the switch, how far the training is, and what can be done with it
Item {
    id: page
    readonly property var l: ui.bedCheck.learning || ({})
    readonly property bool on: ui.bedOn
    readonly property bool trained: l.mode === "ready"
    readonly property int answers: Number(l.answers) || 0
    readonly property int needed: Number(l.needed) || 30
    readonly property bool can: ui.ready && !ui.printing
    readonly property string always: ui.shown("bedalways", l.always_ask ? "On" : "Off")
    Head { title: "Foreign Object Detection"; note: page.can ? "Check the bed before each print" : ui.whyNot; noteColor: page.can ? T.muted : T.hot; back: ui.back }
    Rectangle {
        y: 80; width: 738; height: 84; radius: 14; color: area.pressed ? T.pressed : T.panel; opacity: page.can ? 1 : 0.6
        Txt { x: 18; y: 12; height: 32; size: 22; bold: 500; text: "Foreign Object Detection" }
        Txt { x: 18; y: 46; height: 26; size: 19; color: page.on ? T.ok : T.muted; text: page.on ? "On" : "Off" }
        Toggle { anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter; on: page.on; waits: ui.changing("bedlook") !== "" }
        MouseArea { id: area; anchors.fill: parent; enabled: page.can; onClicked: if (page.on) ui.setBedCheck(false); else if (page.answers === 0) ui.bedIntro = true; else ui.setBedCheck(true) }
    }
    Rectangle {
        visible: page.on; y: 174; width: 738; height: 118; radius: 14; color: T.panel
        Txt { x: 18; y: 14; height: 34; size: 24; bold: 600; color: page.trained ? T.ok : T.text; text: page.trained ? "Trained" : "Training" }
        Txt { anchors.right: parent.right; anchors.rightMargin: 18; y: 14; height: 34; size: 20; bold: 600; color: T.timeTint; text: page.trained ? page.answers + (page.answers === 1 ? " answer" : " answers") : page.answers + " of " + page.needed + " answers" }
        BedBar { x: 18; y: 54; width: 702; share: page.trained ? 1 : page.answers / page.needed }
        Txt { x: 18; y: 78; width: 702; height: 28; size: 19; color: T.muted; text: page.trained && page.always !== "On" ? "Asks only when it is not sure" : "Asks before each print" }
    }
    Rectangle {
        visible: page.on; y: 302; width: 738; height: 76; radius: 14; color: every.pressed ? T.pressed : T.panel; opacity: page.can ? 1 : 0.6
        Txt { x: 18; height: 76; size: 22; bold: 500; text: "Always ask" }
        Toggle { anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter; on: page.always === "On"; waits: ui.changing("bedalways") !== "" }
        MouseArea { id: every; anchors.fill: parent; enabled: page.can; onClicked: { var v = page.always === "On"; ui.want("bedalways", "Always ask", v ? "Off" : "On", "FOREIGN_OBJECT_DETECTION ALWAYS_ASK=" + (v ? 0 : 1)) } }
    }
    Btn { visible: page.on; y: 388; width: 364; height: 76; label: "Train Again"; enabled: page.can && ui.free; onTapped: ui.trainBed() }
    Btn {
        visible: page.on; x: 374; y: 388; width: 364; height: 76; kind: "cancel"; label: "Forget Answers"; enabled: page.can && page.answers > 0
        onTapped: ask.sure("Forget your answers?", "The printer goes back to its first model and trains again. You cannot undo this.", "Forget", "Cancel", function() {
            ui.command("FOREIGN_OBJECT_DETECTION FORGET=1", function(ok, why) { ui.poll(); if (!ok) ask.show("That did not work", why || "The answers are still there.", "OK") }) }, function() { return page.can })
    }
}
