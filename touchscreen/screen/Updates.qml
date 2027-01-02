import QtQuick 2.12

// The one page for updates: the firmware by Sovol and M1D Unleashed below each other, in the same form: what is on the printer, and what is available.
// The card at the bottom says what an update does, and has one button for it
Item {
    id: page
    readonly property var o: qmlWebSocketParseProfiles.parseOtaInfoProfile() || {}
    readonly property var m: ui.mod || ({})
    readonly property bool fresh: ui.sovolNew
    readonly property var kept: ui.s.upgrade_backup || ({})
    readonly property bool canKeep: ui.s.upgrade_backup != null
    readonly property bool free: why === "" && !waits && !sent
    property bool looking: false
    property bool sent: false
    // The release notes open below the row of a touched arrow, one row at a time: "sovol", "mod" or "". They are always the notes of the newest known version,
    // so without an update they tell what is on the printer
    property string reading: ""
    // As one text first: the answers of the printer come again and again, and the same text must not make the list new, because that moves the page
    property int goes: 0
    Timer { id: follow; interval: 30; onTriggered: list.to(page.goes) }        // the row has its new height then
    readonly property string modWords: (m.changes || []).map(function(x) { return String(x).replace(/\s+/g, " ").trim() }).filter(function(x) { return x !== "" }).join("\n")
    readonly property var modNotes: modWords === "" ? [] : modWords.split("\n")
    readonly property string sovolWords: String(o.description_1 || o.description_0 || "").replace(/<\s*li[^>]*>/gi, "\n- ").replace(/<\s*(br|\/p|\/li|\/h\d)[^>]*>/gi, "\n").replace(/<[^>]*>/g, "").replace(/&nbsp;/g, " ").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&")
        .split(/\r?\n/).map(function(x) { return x.trim() }).filter(function(x) { return x !== "" }).join("\n")
    readonly property var sovolNotes: sovolWords === "" ? [] : sovolWords.split("\n")
    readonly property bool sovolTells: !ui.sovolOff && !!o.latest_version && (sovolNotes.length > 0 || !ui.printing)
    readonly property bool modTells: !byHand && !!m.newest
    onSovolTellsChanged: if (!sovolTells && reading === "sovol") reading = ""
    onModTellsChanged: if (!modTells && reading === "mod") reading = ""
    // 187 for 187_10_1001. All of it if only the end differs
    readonly property bool brief: !fresh || ui.firmCode(o.latest_version) !== ui.firmCode(o.current_version)
    function number(v) { return page.brief && ui.firmCode(v) !== "" ? ui.firmCode(v) : String(v || "") }
    readonly property string next: number(o.latest_version)
    // A new version that waits because the owner switched these updates off
    readonly property string held: !ui.sovolOff || !o.have_latest ? "" : ui.firmCode(o.latest_version) !== ui.firmCode(o.current_version) && ui.firmCode(o.latest_version) !== "" ? ui.firmCode(o.latest_version) : String(o.latest_version || "")
    readonly property string here: number(o.current_version)
    // With M1D Unleashed from its own installer it comes back by itself after Sovol's update. Put on by hand, it cannot
    readonly property bool ours: ui.modBack && (!fresh || ui.modFirm !== "")
    readonly property bool byHand: ui.mod === null || m.byHand === true
    readonly property bool fits: ui.modFits !== ""
    readonly property bool modFresh: m.fresh === true && !byHand
    // first: both are new, but ours is not for the new firmware by Sovol. Ours can go on now
    readonly property string state: fresh ? ours && fits ? "both" : modFresh ? "first" : ours ? "wait" : "hand" : modFresh ? "mod" : ""
    readonly property bool modNew: state === "mod" || state === "first" || state === "both" && ui.modFits !== m.installed
    // The version on the printer again: an update stopped before it was complete, for example at a power cut
    readonly property bool again: (state === "mod" || state === "first") && String(m.newest) === String(m.installed)
    // Why an update cannot start now. The screen knows most reasons, the part that installs knows the others. An answer from before this page was open does not count,
    // and a light or a fan makes the printer "operate" for a second: that needs two answers. Without an update there is nothing to forbid
    property bool told: false
    property int busyFor: 0
    onMChanged: { told = true; busyFor = String(m.why || "") === ui.operating ? busyFor + 1 : 0 }
    property bool lasts: false          // the screen's own reason: the same rule, it has to stay for more than two seconds
    readonly property string mine: operates && !lasts ? "" : ui.whyNot
    readonly property bool operates: ui.whyNot === ui.operating
    onOperatesChanged: { lasts = false; if (operates) longer.restart(); else longer.stop() }
    Timer { id: longer; interval: 2500; onTriggered: page.lasts = true }
    readonly property string why: count === 0 ? "" : mine !== "" ? mine : state === "hand" || !told || busyFor === 1 ? "" : String(m.why || "")
    // A version below 1.0 is a beta version, and the page says so
    function beta(v) { return String(v || "").indexOf("0.") === 0 }
    function named(v) { return String(v || "") + (beta(v) ? " Beta" : "") }
    // Nobody can say that there is no update when GitHub did not answer, or when nobody asked
    readonly property bool sure: !ui.printing && ui.spoolsRead && (byHand || !m.problem && (!!m.newest || m.none === true))
    readonly property bool asks: looking || m.checking === true
    // A new version of M1D Unleashed that needs other firmware than the printer has or Sovol offers
    readonly property bool other: !modFresh && !byHand && !!m.newest && ui.newer(m.newest, m.installed) && !m.run && state !== "both"
    readonly property var says: again ? ["The last update stopped before it was complete. Your settings and calibrations stay.", "The Sovol firmware does not change.", "Install Again"] : ({
        both: ["Updating installs the new Sovol firmware and then reinstalls M1D Unleashed and your backed up settings.", "The original screen shows for some minutes.", "Backup and Upgrade"],
        wait: ["We recommend that you wait until M1D Unleashed is ready. This page then shows both updates.", "M1D Unleashed goes away if you update now.", "Update Sovol Only"],
        mod: ["Updating installs the new M1D Unleashed. Your settings and calibrations stay.", m.autoNote ? "Not installed automatically: " + m.autoNote : "The Sovol firmware does not change.", "Update"],
        first: ["Updating installs the new M1D Unleashed. Your settings and calibrations stay.", "The Sovol firmware does not change. We recommend that you wait with that update.", "Update"],
        hand: ["Updating installs the new Sovol firmware.", "It removes M1D Unleashed. After the update, install it again from a computer.", canKeep ? "Backup and Upgrade" : "Update"] })[state] || ["", "", ""]
    readonly property bool risky: state === "wait" || state === "hand"       // the upgrades go away: a caution sign on the button, and its reason in the same colour
    readonly property int count: (fresh ? 1 : 0) + (modNew ? 1 : 0)

    function failed() { ask.show("The update did not start", "Nothing changed. Check again, then try again.", "OK") }
    function send(path, body) { sent = true; ui.post(path, body, function(r) { page.sent = false; ui.lookMod(); if (r === null) page.failed() }) }
    function update() {
        var was = state, ours = was === "mod" || was === "first", still = function() { return page.state === was && page.why === "" }
        var go = was === "hand" ? (canKeep ? keep : ui.installUpdate) : ours ? function() { page.send("/server/m1d_update/install", { version: page.m.newest }) } : function() { page.send("/server/m1d_update/firmware", { to: ui.modFirm }) }
        ask.sure(was === "wait" ? "Update without M1D Unleashed?" : ours ? (again ? "Install M1D Unleashed again?" : "Update M1D Unleashed?") : was === "hand" && !canKeep ? "Install the firmware update?" : "Backup and upgrade?",
            (was === "wait" ? "\u2022 The printer first makes a backup of your settings.\n\u2022 The upgrades and pages of M1D Unleashed go away.\n\u2022 You print with the original software and screen.\n\u2022 M1D Unleashed comes back automatically with your settings when it is ready. There is no date yet.\n"
            : was === "hand" ? (canKeep ? "\u2022 The printer first makes a backup of your settings.\n" : "") + "\u2022 The upgrades and pages of M1D Unleashed go away.\n\u2022 They do not come back automatically on this printer. Install them again from a computer.\n" : "") + (ours ? "The printer software and this screen restart. If the new version does not start, the old version comes back.\n" : "") + "Do not switch the printer off, and do not start a print.", ours || was === "hand" && !canKeep ? "Start" : "Back up and start", "Cancel", go, still)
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

    function look(late) {
        if (ui.mod !== null && !byHand && !late) ui.post("/server/m1d_update/check", {}, function() { ui.lookMod() })
        if (ui.printing) return
        looking = true; limit.restart(); qmlWebSocketClient.startOtaNewVersionCheck()
    }
    // GitHub answers only some questions in an hour: not again within a minute, but always after a touch on Check again
    function start() { told = false; busyFor = 0; ui.seeMod(ui.newMod); ui.lookMod(); look(Date.now() / 1000 - (m.checked || 0) < 60) }
    readonly property string offered: ui.newMod         // who reads this page needs no window about the same version
    onOfferedChanged: ui.seeMod(offered)
    Timer { id: limit; interval: 20000; onTriggered: page.looking = false }
    Connections { target: qmlWebSocketClient; ignoreUnknownSignals: true; onOtaNewVersionCheckResult: page.looking = false }
    Head { title: "Firmware Updates"; back: function() { ui.back() }; noteColor: page.why !== "" ? T.hot : T.muted; note: page.why || (page.asks && page.count === 0 ? "Looking for updates" : page.count === 2 ? "2 updates are available" : page.count === 1 && page.again ? "Install this version again" : page.count === 1 ? "1 update is available" : page.sure ? (page.held !== "" || ui.sovolOff && page.other ? "No updates to install" : "No updates are available") : ui.printing ? "The printer looks for updates after the print" : "") }
    Btn { anchors.right: parent.right; icon: "refresh-cw"; label: page.asks ? "Checking" : "Check again"; enabled: !page.asks; onTapped: page.look() }
    // The two rows scroll if the notes are open. The card at the bottom stays where it is
    Scroll {
        id: list
        y: 80; width: 738; height: (card.visible ? card.y - 10 : 456) - y; length: rows.height
        Column {
            id: rows; spacing: 10
            Repeater {
                model: 2
                Rectangle {
                    id: row
                    readonly property bool sovol: index === 0
                    readonly property bool fresh: sovol ? page.fresh : page.modNew
                    readonly property bool bad: !sovol && (page.state === "wait")
                    readonly property string installed: sovol ? page.here : String(page.m.installed || "")
                    readonly property bool known: sovol ? !ui.printing && !ui.sovolOff && ui.spoolsRead : !page.byHand && page.m.none !== true && !page.m.problem && !!page.m.newest && !page.other       // the newest version is known, and it is on the printer
                    readonly property bool good: !fresh && !bad && known
                    readonly property string name: sovol ? "sovol" : "mod"
                    readonly property bool tells: sovol ? page.sovolTells : page.modTells
                    readonly property bool open: tells && page.reading === name
                    readonly property var notes: sovol ? page.sovolNotes : page.modNotes
                    // The version of the notes. It stands above them if it is not the version in the name of the row
                    readonly property string about: sovol ? page.next : page.named(page.m.newest)
                    readonly property string title: sovol ? (fresh ? page.next : installed) : page.named(fresh ? (page.state === "both" ? ui.modFits : page.m.newest) : installed)
                    width: 738; height: 82 + (open ? box.height + 16 : 0); radius: 14; color: T.panel
                    Rectangle {
                        x: 14; y: 14; width: 54; height: 54; radius: 12; color: row.fresh ? T.updateTint : T.hollow
                        Image { anchors.centerIn: parent; width: 30; height: 30; smooth: true; mipmap: true; source: row.fresh ? "icons/download.png" : row.bad ? "icons/triangle-alert" + (T.lit ? "-od" : "-o") + ".png" : row.good ? T.okIcon : T.icon("layers") }
                    }
                    Txt { x: 82; y: 10; width: 590; height: 34; size: 24; bold: 600; text: (row.sovol ? "Sovol Firmware" : "M1D Unleashed") + (row.title !== "" ? " Version " + row.title : "") }
                    Txt {
                        x: 82; y: 44; width: row.tells ? 590 : 636; height: 26; size: 19; color: row.bad ? T.hot : row.good ? T.ok : row.fresh ? T.updateTintText : T.muted
                        text: row.bad ? "Does not support Sovol firmware " + page.next + " yet" : row.fresh && !row.sovol && page.again ? "The last update is not complete" : row.fresh ? "Update available. On the printer: " + (row.installed || "not known") : row.sovol ? (ui.sovolOff ? (page.held !== "" ? "Version " + page.held + " is available. " : "") + "Updates are off in Settings, System, Advanced" : ui.printing ? "Not checked during a print" : ui.spoolsRead ? "Up to date" : "Looking for a new version") : page.byHand ? "Installed by hand. Install it one time from a computer to update it here" : page.state === "both" ? "Up to date. Supports Sovol firmware " + page.next : row.known ? "Up to date" : page.m.checking === true ? "Looking for a new version" : page.m.problem ? String(page.m.problem) : page.m.none === true ? "No new version is published yet" : page.other ? "Version " + page.m.newest + " needs other Sovol firmware" + (ui.sovolOff ? ". Its updates are off" : "") : "Touch Check again to look for a new version"
                    }
                    Image { visible: row.tells; x: 698; y: 28; width: 26; height: 26; rotation: row.open ? 180 : 0; source: T.icon("chevron-down-m"); smooth: true; mipmap: true }
                    MouseArea { width: 738; height: 82; enabled: row.tells; onClicked: { page.reading = row.open ? "" : row.name; if (page.reading !== "") { page.goes = index * 92; follow.restart() } } }
                    Column {
                        id: box
                        visible: row.open; x: 82; y: 82; width: 636; spacing: 8
                        Txt { width: parent.width; size: 20; bold: 600; text: "Release Notes" + (row.about !== row.title ? " for Version " + row.about : "") }
                        Txt { visible: !row.sovol && row.fresh && page.beta(page.m.newest); width: parent.width; size: 19; color: T.muted; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: "Beta: tested on one printer so far, so you may find faults" }
                        Txt { visible: row.notes.length === 0; width: parent.width; size: 19; color: T.muted; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: row.sovol ? "No release notes from Sovol for this version" : "This version has no release notes" }
                        Repeater {
                            model: row.open ? row.notes : []
                            Item {
                                // A point, if the line is one of a list. Sovol writes free text
                                readonly property bool point: !row.sovol || /^[-*\u2022]\s*/.test(modelData)
                                width: box.width; height: line.height
                                Rectangle { visible: parent.point; x: 2; y: 10; width: 6; height: 6; radius: 3; color: T.muted }
                                Txt { id: line; x: parent.point ? 20 : 0; width: parent.width - x; size: 20; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.1; text: row.sovol ? modelData.replace(/^[-*\u2022]\s*/, "") : modelData }
                            }
                        }
                    }
                }
            }
        }
    }
    // The words are one block at the left, the button is at the right. The card is as high as the words. All edges are 14. It stands at the bottom of the page; three lines in every state, so that the button stays in one place
    Rectangle {
        id: card
        visible: page.state !== ""; y: 456 - height; width: 738; height: Math.max(story.height, 70) + 28; radius: 14; color: T.panel
        Column {
            id: story; x: 14; width: 738 - go.width - 14 * 2 - 14; spacing: 6; anchors.verticalCenter: parent.verticalCenter
            Txt { width: parent.width; size: 19; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.1; text: page.says[0] }
            Txt { width: parent.width; size: 19; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.1; color: page.risky || page.state === "mod" && page.m.autoNote && !page.again ? T.hot : T.muted; text: page.says[1] }
        }
        Btn { id: go; anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; width: 256; height: 70; kind: page.risky ? "plain" : "main"; icon: page.risky ? "triangle-alert" : ""; heats: page.risky; label: page.waits ? "Backing up" : page.sent ? "Starting" : page.says[2]; enabled: page.free; onTapped: page.update() }
    }
}
