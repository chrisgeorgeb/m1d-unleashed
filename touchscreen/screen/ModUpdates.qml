import QtQuick 2.12

// The versions of M1D Unleashed: the one on the printer, the newest one, and what is new in it. A touch on Update installs it, or the printer does it by itself if the switch is on
Item {
    id: page
    readonly property var o: ui.mod || ({})
    readonly property bool fresh: o.fresh === true
    // The added upgrades were not put on the printer with m1d.py: this page then only says so
    readonly property bool byHand: o.byHand === true
    readonly property bool looking: o.checking === true || asked.running
    readonly property var news: o.changes || []
    readonly property string why: String(o.why || "")
    readonly property string fault: !looking && o.problem ? String(o.problem) : ""
    readonly property bool waits: !fresh && !byHand && !!o.firmware && !!o.newest && o.newest !== o.installed && !o.run     // the newest one is for another firmware by Sovol
    property bool sent: false
    readonly property bool knows: o.auto !== undefined      // an older part of Moonraker has no automatic updates
    property var want: null         // the switch moves at once, the printer answers later
    readonly property bool auto: want !== null ? want : o.auto === true
    function setAuto(v) {
        want = v; ui.post("/server/m1d_update/auto", { on: v }, function() { late.restart(); ui.lookMod() })
    }
    function flip() {
        if (auto) setAuto(false)
        else ask.show("Install new versions automatically?", "The printer installs a new version 2 days after its release, when it has been idle for 30 minutes. This screen tells you one minute before. The printer software and this screen restart.", "Switch on", "Cancel", function() { page.setAuto(true) })
    }
    Timer { id: late; interval: 1200; onTriggered: page.want = null }
    function look() { asked.restart(); ui.post("/server/m1d_update/check", {}) }
    function start() { if (!byHand && !(Date.now() / 1000 - (o.checked || 0) < 600)) look() }
    function install() {
        var v = o.newest
        ask.sure("Install version " + v + "?", "The printer software and this screen restart. Your settings and calibrations stay. If the new version does not start, the old version comes back. Do not switch the printer off.", "Update", "Cancel", function() {
            page.sent = true
            ui.post("/server/m1d_update/install", { version: v }, function(r) {
                page.sent = false; ui.lookMod()
                if (r === null) ask.show("The update did not start", "Nothing changed. Check again, then try again.", "OK")
            })
        }, function() { return page.fresh && page.why === "" })
    }
    Timer { id: asked; interval: 1500 }
    Head { title: "M1D Unleashed Updates"; back: ui.back; noteColor: page.why !== "" ? T.hot : T.muted; note: page.why || "Install new versions of the added upgrades" }
    Btn { visible: !page.byHand; anchors.right: parent.right; icon: "refresh-cw"; label: page.looking ? "Checking" : "Check again"; enabled: !page.looking; onTapped: page.look() }
    Rectangle {
        y: 80; width: 738; height: page.byHand ? 152 : page.knows ? 168 : 92; radius: 14; color: T.panel
        Txt {
            x: 18; y: 14; width: page.byHand ? 700 : 500; height: 34; size: 24; bold: 600
            text: page.byHand ? "Updates are not in use yet" : page.fresh ? "Version " + page.o.newest + " is available" : page.waits ? "Version " + page.o.newest + " needs other firmware" : page.o.newest ? "You have the newest version" : page.looking ? "Looking for a new version" : page.o.none ? "No version is published yet" : "The newest version is not known"
        }
        Txt { visible: !page.byHand; x: 18; y: 50; width: page.fresh ? 530 : 700; height: 26; size: 19; color: page.fault !== "" ? T.hot : T.muted; text: page.fault !== "" ? page.fault : page.waits ? "Look at Firmware Updates. One button there updates both" : "On the printer: " + (page.o.installed || "not known") }
        Txt { visible: page.byHand; x: 18; y: 52; width: 700; height: 90; size: 19; color: T.muted; wrapMode: Text.WordWrap; text: "The added upgrades work. They were not installed with the M1D Unleashed installer, so this page cannot update them. After one installation with it from a computer, you can update them here" }
        Btn { visible: page.fresh; anchors.right: parent.right; anchors.rightMargin: 14; y: 11; width: 160; height: 70; kind: "main"; label: page.sent ? "Starting" : "Update"; enabled: page.why === "" && !page.sent; onTapped: page.install() }
        Item {
            visible: page.knows && !page.byHand; y: 92; width: 738; height: 76
            Rectangle { x: 18; width: 702; height: 1; color: T.line }
            Txt { x: 18; y: 10; width: 600; height: 30; bold: 500; text: "Automatic Updates" }
            Txt {
                x: 18; y: 40; width: 610; height: 26; size: 19; color: page.auto && page.o.autoNote ? T.hot : T.muted
                text: !page.auto ? "Installs new versions when the printer is idle" : page.o.autoNote ? "Not installed: " + page.o.autoNote : page.fresh && page.o.autoFrom > 0 ? "Installs this version when the printer is idle, from " + (T.dayAhead(new Date(page.o.autoFrom * 1000)) || T.clock(new Date(page.o.autoFrom * 1000))) : page.fresh ? "Installs this version when the printer has been idle for 30 minutes" : "Installs new versions when the printer is idle"
            }
            Toggle { anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter; on: page.auto; waits: page.want !== null }
            MouseArea { anchors.fill: parent; onClicked: page.flip() }
        }
    }
    Rectangle {
        visible: page.news.length > 0; y: page.knows ? 258 : 182; width: 738; height: page.knows ? 198 : 226; radius: 14; color: T.panel
        Txt { x: 18; y: 8; width: 700; height: 44; size: 24; bold: 600; text: "New in version " + (page.o.newest || "") }
        Scroll {
            x: 18; y: 54; width: 712; height: page.knows ? 136 : 160; length: lines.height
            Column {
                id: lines
                width: 696; spacing: 8
                Repeater {
                    model: page.news.length
                    Item {
                        width: 696; height: one.height
                        Rectangle { x: 4; y: 10; width: 7; height: 7; radius: 4; color: T.muted }
                        Txt { id: one; x: 26; width: 670; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: page.news[index] || "" }
                    }
                }
            }
        }
    }
}
