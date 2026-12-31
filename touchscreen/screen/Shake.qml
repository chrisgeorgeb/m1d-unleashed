import QtQuick 2.12

// Measures vibration over the full range and offers better settings. It takes the place of Sovol's own calibration.
Item {
    id: page
    readonly property var t: ui.shake
    readonly property bool on: ui.shaking
    readonly property var results: t.results || []
    property bool explain: false        // what it is for, although there is a result
    property bool came: false           // from there to the result: Back goes there
    onVisibleChanged: { explain = visible && ui.detail; came = false; ui.detail = false }
    onOnChanged: { explain = false; came = false }
    // The printer takes T0 and one head of the other carriage by itself, in this order
    readonly property var heads: {
        var held = ui.onCarriage
        for (var n = 1; n < 7 && !(held > 0); n++) if (ui.active(n)) held = n
        return held > 0 ? [0, held] : [0]
    }
    readonly property string minutes: T.time(heads.length * 230 + 60)
    readonly property bool failed: t.state === "failed"
    // The second version can also use what it found. Sovol keeps one setting for T0 and one for T1 to T6.
    readonly property bool can: Array.isArray(t.can_use)
    readonly property var open: can ? t.can_use : []
    readonly property var used: t.in_use || []
    readonly property var better: results.filter(function(r) { return page.open.indexOf(r.id) >= 0 && r.verdict === "better" }).map(function(r) { return r.id })
    readonly property bool again: t.needs_again === true
    readonly property string doing: ui.changing("shake", true)
    function poor(r) { return r.now_left === undefined || (r.verdict ? r.verdict !== "keep" && used.indexOf(r.id) < 0 : r.now_left > r.best_left + 5) }
    function rowName(r) { return (r.who || "T" + r.head) + (r.axis === "X" ? " left to right" : " front to back") }
    function verdict(r) {
        if (again) return "Not compared"
        if (used.indexOf(r.id) >= 0) return "New setting"
        if (r.now_left === undefined) return "No setting"
        if (r.verdict === "keep") return r.now_left > r.best_left + 5 ? "Keep yours" : "Good"
        return r.verdict === "trade" ? "Your choice" : poor(r) ? "Can be better" : "Good"
    }
    function use(ids, words) {
        ask.show("Use the new setting?", words + " It works immediately. You can go back to the old setting.", "Use it", "Cancel",
                 function() { if (!ui.printing && !page.on) ui.want("shake", "the vibration setting", true, "VIBRATION_USE ROWS=" + ids.join(",")) })
    }
    function useRow(r) {
        use([r.id], rowName(r) + ": " + Math.round(r.best_left) + "% vibration stays" + (r.now_left === undefined ? "." : ", in place of " + Math.round(r.now_left) + "%.")
            + (r.verdict === "trade" ? " But corners get rounder above an acceleration of " + ui.thousands(r.best_accel) + "." : ""))
    }
    function goBack() {
        ask.show("Go back to the old setting?", (t.old_settings ? "Old setting: " + t.old_settings + ". " : "") + "It works immediately.", "Go back", "Cancel",
                 function() { if (!ui.printing && !page.on) ui.want("shake", "the vibration setting", true, "VIBRATION_BACK") })
    }
    readonly property var bad: results.filter(poor)
    readonly property bool outside: bad.some(function(r) { return r.peak < 35 || r.peak > 45 })
    function dated(x) { var m = /^(\d+)-(\d+)-(\d+) (\d+:\d+)$/.exec(String(x || "")); return m ? Number(m[3]) + " " + ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"][m[2] - 1] + " at " + m[4] : String(x || "") }
    function begin() {
        ask.show("Is the bed empty?", "The toolheads shake for about " + minutes + ". This is loud. Only the emergency stop can end the test. No setting changes.", "Start", "Cancel",
                 function() { ui.shakeHeads = page.heads.slice(); qmlWebSocketClient.sendGcode("VIBRATION_TEST") })
    }

    Head {
        title: "Input Shaping"; back: page.came ? function() { page.came = false; page.explain = true } : ui.back
        noteColor: page.on || ui.whyNot === "" ? T.muted : T.hot
        note: page.on ? "" : ui.whyNot !== "" ? ui.noStart : page.results.length && !page.explain ? "Measured " + page.dated(page.t.when) : ""
    }
    EStop { visible: page.on; anchors.right: parent.right; height: 70 }
    Row {
        visible: !page.on; anchors.right: parent.right; spacing: 10
        Btn { visible: page.results.length > 0 && !page.explain && !page.came; width: 70; icon: "info"; onTapped: page.explain = true }
        Btn { icon: page.results.length && !page.explain ? "refresh-cw" : "play"; kind: page.results.length && !page.explain && (page.better.length || page.again) ? "plain" : "main"; label: page.results.length && !page.explain ? "Test again" : "Start"; enabled: ui.ready && !ui.printing && !ui.busy && ui.free && ui.whyNot === ""; onTapped: page.begin() }
    }
    Rectangle {
        visible: page.on; y: 80; width: 738; height: 376; radius: 14; color: T.panel
        Txt { x: 18; y: 120; width: 702; size: 28; bold: 600; text: ui.homingNow ? "Homing first" : page.t.measuring ? "Shaking " + ui.shakeName(page.t.measuring) : "Getting ready" }
        Txt { x: 18; y: 164; width: 702; color: T.muted; text: ui.trial ? ui.trial.count + (ui.trial.left > 0 ? "    About " + T.time(ui.trial.left) + " left" : "") : "" }
        Rectangle {
            x: 18; y: 212; width: 702; height: 14; radius: 7; color: T.button
            Rectangle { height: 14; radius: 7; color: T.hot; visible: ui.trial !== null && ui.trial.percent > 0; width: ui.trial ? parent.width * Math.max(0, ui.trial.percent) / 100 : 0 }
        }
    }
    TestInfo {
        visible: !page.on && (page.explain || !page.results.length); y: 80; height: page.failed ? 296 : 376; art: "shake"
        what: "Measures how the toolheads shake. Prints then have fewer ripples near the corners."; when: page.failed ? "" : page.can ? "If it finds a better setting, you can choose to use it." : "The test changes no setting."
        facts: [["clock", page.minutes], ["heater", "Empty the bed"], ["activity", "This is loud"], ["info", "Do it after you change a belt, a fan or a toolhead"]].slice(0, page.failed ? 3 : 4)
        last: page.results.length ? page.dated(page.t.when) : ""
        onResults: { page.explain = false; page.came = true }
    }
    Rectangle {
        visible: !page.on && page.results.length > 0 && !page.explain; y: 80; width: 738; height: 296; radius: 14; color: T.panel; clip: true
        Txt { x: 18; y: 8; size: 19; color: T.muted; text: "Vibration that stays with your setting" }
        Txt { anchors.right: parent.right; anchors.rightMargin: 18; y: 8; size: 19; color: T.muted; text: "Shorter is better" }
        ListView {
            x: 18; y: 40; width: 702; height: 252; clip: true; boundsBehavior: Flickable.StopAtBounds
            model: page.results
            delegate: Item {
                readonly property bool weak: !page.again && page.poor(modelData)
                readonly property real stays: page.again ? -1 : page.used.indexOf(modelData.id) >= 0 ? modelData.best_left : modelData.now_left === undefined ? -1 : modelData.now_left
                readonly property bool none: stays < 0
                readonly property bool free: page.open.indexOf(modelData.id) >= 0 && modelData.id !== undefined
                width: 702; height: 63
                Txt { y: 2; width: 220; bold: 600; size: 19; text: page.rowName(modelData) }
                Txt { y: 31; width: 220; size: 18; color: T.muted; text: "Shakes most at " + Math.round(modelData.peak) + " Hz" }
                Rectangle {         // the full width is 15%
                    x: 226; y: 22; width: 250; height: 18; radius: 9; color: T.button
                    Rectangle { visible: !parent.parent.none; width: Math.max(18, Math.min(1, parent.parent.stays / 15) * parent.width); height: 18; radius: 9; color: parent.parent.weak ? T.hot : T.ok }
                    Rectangle { x: Math.min(1, modelData.best_left / 15) * 246; y: -5; width: 4; height: 28; color: T.text }
                }
                Txt { x: 490; height: 60; width: 70; bold: 600; text: parent.none ? "" : Math.round(parent.stays) + "%" }
                Txt { height: 60; width: 150; horizontalAlignment: Text.AlignRight; bold: 600; color: page.again ? T.muted : parent.weak ? T.hot : T.ok; anchors.right: parent.right; anchors.rightMargin: parent.free ? 26 : 0; text: page.verdict(modelData) }
                Image { visible: parent.free; anchors.right: parent.right; y: 20; width: 22; height: 22; source: visible ? T.icon("chevron-right", "") : ""; smooth: true; mipmap: true }
                MouseArea { anchors.fill: parent; enabled: parent.free && ui.whyNot === ""; onClicked: page.useRow(modelData) }
            }
        }
    }
    Rectangle {
        visible: !page.on && (page.failed || page.results.length > 0 && !page.explain); y: 386; width: 738; height: 70; radius: 14; color: T.panel
        Txt {
            x: 18; width: (row.children.length && row.width > 0 ? row.x - 14 : 720) - 18; height: 70; size: 19; wrapMode: Text.WordWrap; maximumLineCount: 2; color: page.failed ? T.bad : T.text
            text: page.failed ? "The last test stopped: " + page.t.problem
                : page.again ? "The shaper values changed after this measurement. Compare calculates the result again. The printer does not move."
                : page.better.length ? "The test found a better setting. The line in each bar shows it."
                : page.used.length ? "You use the setting that the test found."
                : !page.bad.length ? "Your setting is good. The line in each bar is the best setting that the test found."
                : page.can ? "The line in each bar is the best setting that the test found. Touch a row to use it."
                : page.outside ? "The line is the best setting that the test found. The standard test cannot see all of this vibration, because it looks from 35 to 45 Hz only."
                : "The line is the best setting that the test found."
        }
        Row {
            id: row; anchors.right: parent.right; spacing: 8
            Btn { visible: page.can && page.t.can_go_back === true; label: "Go back"; enabled: ui.whyNot === "" && !ui.pending("shake"); onTapped: page.goBack() }
            Btn { visible: page.can && page.again; kind: "main"; label: "Compare"; enabled: ui.whyNot === "" && !ui.pending("shake"); onTapped: { ui.shakeHeads = []; ui.want("shake", "the vibration result", true, "VIBRATION_TEST AGAIN=1") } }
            Btn { visible: page.can && !page.again && page.better.length > 0; kind: "main"; label: page.doing || "Use it"; enabled: ui.whyNot === "" && !ui.pending("shake")
                  onTapped: page.use(page.better, "This changes " + (page.better.length === 1 ? "one row" : page.better.length + " rows") + " to the better setting.") }
        }
    }
}
