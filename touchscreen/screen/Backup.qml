import QtQuick 2.12

// The backup of the settings: when the last one was made, where it is, and what it keeps
Item {
    id: page
    readonly property var kept: ui.s.upgrade_backup || ({})
    readonly property bool keeping: kept.state === "working"
    readonly property bool failed: kept.state === "failed"
    readonly property bool some: kept.time > 0
    readonly property bool canCopy: some && kept.stick !== undefined
    readonly property var holds: [["Settings of M1D Unleashed", "Speeds, fans, purge and all other upgrades"], ["Calibration values", "The results of your calibrations"], ["Printer settings files", "The files of the original software"], ["Choices on these pages", "Colours, light and other screen settings"]]
    Head { title: "Settings Backup"; back: ui.back; noteColor: ui.whyNot !== "" ? T.hot : T.muted; note: ui.whyNot || "An update from Firmware Updates makes a new one first" }
    Rectangle {
        y: 80; width: 738; height: 92; radius: 14; color: T.panel
        Txt { x: 18; y: 14; width: page.canCopy ? 340 : 530; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; height: 34; size: 24; bold: 600; color: page.failed ? T.bad : T.text; text: page.failed ? "The backup failed" : page.some ? "Last backup: " + T.when(page.kept.time) : "No backup yet" }
        Txt { x: 18; y: 50; width: page.canCopy ? 340 : 530; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; height: 26; size: 19; color: T.muted; text: page.failed ? String(page.kept.text || "").replace(/^Backup failed:\s*/i, "") || "Try again" : !page.some ? "Takes a few seconds" : page.kept.usb === "copied" ? "On the printer and on the USB stick" : page.kept.usb === "failed" ? (page.canCopy ? "The copy to the USB stick failed" : "On the printer. The copy to the USB stick failed") : (page.canCopy ? "On the printer" : "On the printer. Insert a USB stick for a second copy") }
        // The last backup goes to a USB stick. The printer copies it, and says if a stick is there (upgrade_backup: stick)
        Btn {
            id: copy
            readonly property bool done: page.kept.usb === "copied"
            visible: page.canCopy; anchors.right: parent.right; anchors.rightMargin: 184; y: 11; width: 176; height: 70
            icon: done ? "check" : ""; label: done ? "On USB" : "Copy to USB"
            enabled: !done && ui.whyNot === "" && !page.keeping && page.kept.stick === true; why: done || page.keeping ? "" : page.kept.stick !== true ? "Put a USB stick into the printer first" : ui.whyNot
            onTapped: qmlWebSocketClient.sendGcode("UPGRADE_BACKUP COPY=1")
        }
        MouseArea { visible: copy.visible && !copy.enabled && copy.why !== ""; anchors.fill: copy; onClicked: ui.tell(copy.why) }
        Btn { anchors.right: parent.right; anchors.rightMargin: 14; y: 11; width: 160; height: 70; kind: "main"; label: page.keeping ? "Working" : "Back Up"; enabled: ui.whyNot === "" && !page.keeping; onTapped: qmlWebSocketClient.sendGcode("UPGRADE_BACKUP") }
    }
    Rectangle {
        y: 182; width: 738; height: 274; radius: 14; color: T.panel
        Txt { x: 18; y: 8; width: 700; height: 40; size: 24; bold: 600; text: "What it keeps" }
        Repeater {
            model: page.holds
            Item {
                x: 18; y: 50 + index * 54; width: 702; height: 54
                Rectangle { width: 702; height: 1; color: T.line }
                Txt { y: 0; width: 300; height: 54; bold: 500; text: modelData[0] }
                Txt { x: 300; width: 402; height: 54; size: 19; color: T.muted; text: modelData[1] }
            }
        }
    }
}
