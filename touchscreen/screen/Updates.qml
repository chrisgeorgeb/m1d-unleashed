import QtQuick 2.12

// The firmware by Sovol and M1D Unleashed below each other, in the same form: what is on the printer, and what is available.
// The card at the bottom says what an update does, and has one button for it
Item {
    id: page
    readonly property var o: qmlWebSocketParseProfiles.parseOtaInfoProfile() || {}
    readonly property var m: ui.mod || ({})
    readonly property bool fresh: !!o.have_latest
    readonly property var kept: ui.s.upgrade_backup || ({})
    readonly property bool canKeep: ui.s.upgrade_backup != null
    readonly property bool free: ui.whyNot === "" && !waits && !sent
    property bool looking: false
    property bool sent: false
    property string reading: ""         // the notes: "sovol" or "mod"
    readonly property string notes: {
        if (reading === "mod") return (m.changes || []).map(function(x) { return "\u2022 " + x }).join("\n")
        var t = String(o.description_1 || o.description_0 || "")
        return t.replace(/<\s*(br|\/p|\/li|\/h\d)[^>]*>/gi, "\n").replace(/<[^>]*>/g, "").replace(/&nbsp;/g, " ").replace(/&amp;/g, "&").trim()
    }
    // 187 for 187_10_1001. All of it if only the end differs
    readonly property bool brief: !fresh || ui.firmCode(o.latest_version) !== ui.firmCode(o.current_version)
    function number(v) { return page.brief && ui.firmCode(v) !== "" ? ui.firmCode(v) : String(v || "") }
    readonly property string next: number(o.latest_version)
    readonly property string here: number(o.current_version)
    // With M1D Unleashed from its own installer it comes back by itself after Sovol's update. Put on by hand, it cannot
    readonly property bool ours: ui.modBack && (!fresh || ui.modFirm !== "")
    readonly property bool byHand: ui.mod === null || m.byHand === true
    readonly property bool fits: ui.modFits !== ""
    readonly property string state: fresh ? !ours ? "hand" : fits ? "both" : "wait" : m.fresh === true && !byHand ? "mod" : ""
    readonly property bool modNew: state === "mod" || state === "both" && ui.modFits !== m.installed
    readonly property var says: ({
        both: ["Updating installs the new Sovol firmware and then reinstalls M1D Unleashed and your backed up settings.", "The original screen shows for some minutes.", "Backup and Upgrade"],
        wait: ["We recommend that you wait until M1D Unleashed is ready. This page then shows both updates.", "M1D Unleashed goes away if you update now.", "Update Sovol Only"],
        mod: ["Updating installs the new M1D Unleashed. Your settings and calibrations stay.", "The Sovol firmware does not change.", "Update"],
        hand: ["Updating installs the new Sovol firmware.", "It removes M1D Unleashed. After the update, install it again from a computer.", canKeep ? "Backup and Upgrade" : "Update"] })[state] || ["", "", ""]
    // An update has this colour: its sign and the line below its name. No other page uses it
    readonly property color news: T.lit ? "#1f62c9" : "#3d86f0"
    readonly property color newsText: T.lit ? "#1f62c9" : "#6fadff"
    readonly property bool risky: state === "wait" || state === "hand"       // the upgrades go away: a caution sign on the button, and its reason in the same colour
    readonly property int count: (fresh ? 1 : 0) + (modNew ? 1 : 0)

    function failed() { ask.show("The update did not start", "Nothing changed. Check again, then try again.", "OK") }
    function send(path, body) { sent = true; ui.post(path, body, function(r) { page.sent = false; ui.lookMod(); if (r === null) page.failed() }) }
    function update() {
        var was = state, still = function() { return page.state === was && ui.whyNot === "" }
        var go = was === "hand" ? (canKeep ? keep : ui.installUpdate) : was === "mod" ? function() { page.send("/server/m1d_update/install", { version: page.m.newest }) } : function() { page.send("/server/m1d_update/firmware", { to: ui.modFirm }) }
        ask.sure(was === "wait" ? "Update without M1D Unleashed?" : was === "mod" ? "Update M1D Unleashed?" : was === "hand" && !canKeep ? "Install the firmware update?" : "Backup and upgrade?",
            (was === "wait" ? "\u2022 The printer first makes a backup of your settings.\n\u2022 The upgrades and pages of M1D Unleashed go away.\n\u2022 You print with the original software and screen.\n\u2022 M1D Unleashed comes back automatically with your settings when it is ready. There is no date yet.\n"
            : was === "hand" ? (canKeep ? "\u2022 The printer first makes a backup of your settings.\n" : "") + "\u2022 The upgrades and pages of M1D Unleashed go away.\n\u2022 They do not come back automatically on this printer. Install them again from a computer.\n" : "") + "Do not switch the printer off, and do not start a print.", was === "mod" || was === "hand" && !canKeep ? "Start" : "Back up and start", "Cancel", go, still)
    }
    // The backup of a printer where only Sovol's part runs: first the backup, then the update
    property bool waits: false
    property real before: 0
    property bool begun: false          // an older failure is not the answer
    function keep() { before = kept.time || 0; begun = false; waits = true; slow.restart(); qmlWebSocketClient.sendGcode("UPGRADE_BACKUP") }
    onKeptChanged: if (waits) {
        if (kept.state === "working") begun = true
        else if (kept.state === "done" && kept.time > before) { waits = false; if (fresh && ui.whyNot === "") ui.installUpdate(); else failed() }
        else if (kept.state === "failed" && begun) noBackup()
    }
    function noBackup() { waits = false; ask.sure("Update without a backup?", "The backup failed. " + String(kept.text || "").replace(/^Backup failed:\s*/i, ""), "Update", "Cancel", function() { ui.installUpdate() }, function() { return page.fresh && ui.whyNot === "" }) }
    Timer { id: slow; interval: 100000; onTriggered: if (page.waits) page.noBackup() }

    function look() { if (ui.modBack) ui.post("/server/m1d_update/check", {}); looking = true; limit.restart(); qmlWebSocketClient.startOtaNewVersionCheck() }
    function start() { look() }
    Timer { id: limit; interval: 20000; onTriggered: page.looking = false }
    Connections { target: qmlWebSocketClient; ignoreUnknownSignals: true; onOtaNewVersionCheckResult: page.looking = false }
    Head { title: page.reading === "mod" ? "New in M1D Unleashed " + (page.m.newest || "") : page.reading !== "" ? "New in Sovol Firmware " + page.next : "Firmware Updates"; back: function() { if (page.reading !== "") page.reading = ""; else ui.back() }; noteColor: ui.whyNot !== "" ? T.hot : T.muted; note: page.reading !== "" ? "" : ui.whyNot || (page.count === 2 ? "2 updates are available" : page.count === 1 ? "1 update is available" : "No updates are available") }
    Btn { visible: page.reading === ""; anchors.right: parent.right; icon: "refresh-cw"; label: page.looking ? "Checking" : "Check again"; enabled: !page.looking; onTapped: page.look() }
    Repeater {
        model: 2
        Rectangle {
            id: row
            readonly property bool sovol: index === 0
            readonly property bool fresh: sovol ? page.fresh : page.modNew
            readonly property bool bad: !sovol && (page.state === "wait")
            readonly property string installed: sovol ? page.here : String(page.m.installed || "")
            readonly property bool good: !fresh && !bad && (sovol || !page.byHand)
            visible: page.reading === ""; y: 80 + index * 92; width: 738; height: 82; radius: 14; color: T.panel
            Rectangle {
                x: 14; y: 14; width: 54; height: 54; radius: 12; color: row.fresh ? page.news : T.hollow
                Image { anchors.centerIn: parent; width: 30; height: 30; smooth: true; mipmap: true; source: row.fresh ? "icons/download.png" : row.bad ? "icons/triangle-alert" + (T.lit ? "-od" : "-o") + ".png" : row.good ? T.okIcon : T.icon("layers") }
            }
            Txt { x: 82; y: 10; width: 470; height: 34; size: 24; bold: 600; text: (row.sovol ? "Sovol Firmware" : "M1D Unleashed") + (row.fresh ? " Version " + (row.sovol ? page.next : page.state === "mod" ? page.m.newest : ui.modFits) : row.installed !== "" ? " Version " + row.installed : "") }
            Txt {
                x: 82; y: 44; width: row.fresh ? 470 : 636; height: 26; size: 19; color: row.bad ? T.hot : row.good ? T.ok : row.fresh ? page.newsText : T.muted
                text: row.bad ? "Does not support Sovol firmware " + page.next + " yet" : row.fresh ? "Update available. On the printer: " + (row.installed || "not known") : row.sovol ? "Up to date" : page.byHand ? "Installed by hand" : page.state === "both" ? "Up to date. Supports Sovol firmware " + page.next : "Up to date"
            }
            Btn { visible: row.fresh && (row.sovol ? String(page.o.description_1 || page.o.description_0 || "") !== "" : (page.m.changes || []).length > 0); anchors.right: parent.right; anchors.rightMargin: 14; y: 14; height: 54; label: "What is new"; onTapped: page.reading = row.sovol ? "sovol" : "mod" }
        }
    }
    // The words are one block at the left, the button is at the right. The card is as high as the words. All edges are 14. It stands at the bottom of the page; three lines in every state, so that the button stays in one place
    Rectangle {
        visible: page.reading === "" && page.state !== ""; y: 456 - height; width: 738; height: Math.max(story.height, 70) + 28; radius: 14; color: T.panel
        Column {
            id: story; x: 14; width: 738 - go.width - 14 * 2 - 14; spacing: 6; anchors.verticalCenter: parent.verticalCenter
            Txt { width: parent.width; size: 19; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.1; text: page.says[0] }
            Txt { width: parent.width; size: 19; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.1; color: page.risky ? T.hot : T.muted; text: page.says[1] }
        }
        Btn { id: go; anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; width: 256; height: 70; kind: page.risky ? "plain" : "main"; icon: page.risky ? "triangle-alert" : ""; heats: page.risky; label: page.waits ? "Backing up" : page.sent ? "Starting" : page.says[2]; enabled: page.free; onTapped: page.update() }
    }
    Rectangle {
        visible: page.reading !== ""; y: 80; width: 738; height: 376; radius: 14; color: T.panel
        Scroll {
            x: 18; y: 14; width: 712; height: 348; length: words.height
            Txt { id: words; width: 696; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.15; text: page.notes }
        }
    }
}
