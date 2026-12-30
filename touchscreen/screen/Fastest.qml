import QtQuick 2.12

// What this printer can do: raises the toolhead change speeds one step at a time until something fails. The result, or values set by hand, are the speed "Custom"
Item {
    id: page
    property bool explain: false
    readonly property var t: ui.fastest
    readonly property bool on: ui.fastestOn
    readonly property var r: on ? t : t.last || ({})
    readonly property bool any: on || r.state != null
    readonly property bool failed: !on && r.state === "failed"
    readonly property var steps: r.steps || []
    readonly property var kinds: ["swap_accel", "travel_speed", "dock_speed"]
    function send(more) {
        ask.show("Is the bed empty?", "The test is loud. Stay beside the printer, because a failed step can leave a toolhead out of its dock.", "Start", "Cancel",
                 function() { qmlWebSocketClient.sendGcode("HEAD_LIMIT_TEST BED=EMPTY" + more) })
    }
    // The values that the test advises, once all of it passed
    readonly property var result: t.last && t.last.state === "passed" ? t.last.result || null : null
    readonly property bool byHand: ui.swap.limits != null
    readonly property bool used: result !== null && String(ui.swap.level).toLowerCase() === "tuned" && !!ui.swap.tuned && kinds.every(function(k) { return Number(page.result[k]) === Number(ui.swap.tuned[k]) })
    readonly property var fast: ui.swap.fast || ({ travel_speed: 30000, swap_accel: 10000, dock_speed: 2400 })
    // The best value that passed, and the one that failed
    function best(kind) { var v = null; steps.forEach(function(x) { if (x.setting === kind && x.passed) v = x.value }); return v }
    function worst(kind) { var v = null; steps.forEach(function(x) { if (x.setting === kind && !x.passed) v = x.value }); return v }
    Head { title: "Machine Capability Test"; back: ui.back; noteColor: ui.noStart !== "" ? T.hot : T.muted; note: page.on ? "" : ui.noStart || "Tests this printer and sets the fastest safe speed" }
    EStop { visible: page.on; anchors.right: parent.right; height: 70 }
    Row {
        anchors.right: parent.right; anchors.rightMargin: page.on ? 224 : 0; spacing: 10
        Btn { visible: !page.on && page.any; width: 70; icon: "info"; on: page.explain; onTapped: page.explain = !page.explain }
        Btn { visible: !page.on && page.t.can_continue === true; label: "Continue"; enabled: start.enabled; onTapped: page.send(" CONTINUE=1") }
        Btn {
            id: start; width: page.on || page.t.can_continue === true ? 120 : 190; kind: page.on ? "stop" : page.result && !page.explain ? "plain" : "main"; icon: page.on ? "" : page.result ? "refresh-cw" : "play"; label: page.on ? (page.t.stopping ? "Stopping" : "Stop") : page.result ? "Test again" : page.t.can_continue === true ? "Start" : "Start"
            enabled: page.on ? !page.t.stopping : ui.ready && !ui.printing && !ui.busy && ui.free
            onTapped: if (page.on) ui.askStopTrial(); else page.send("")
        }
    }
    Rectangle {
        y: 80; width: 738; height: 132; radius: 14; color: T.panel
        Column {
            visible: page.any; x: 18; y: 12; width: 702; spacing: 4
            Txt { visible: !page.on; size: 19; color: T.muted; text: page.r.finished > 0 ? "Last test: " + T.when(page.r.finished) : "Last test" }
            Txt { width: 702; size: 26; bold: 600; color: page.on ? T.text : page.failed ? T.bad : page.r.state === "passed" ? T.ok : T.hot
                  text: page.on ? (ui.trial ? ui.trial.line : "") : page.r.state === "passed" ? ({ slower: "Your printer needs a slower speed than Fast", same: "Your printer can use Fast, but not more", faster: "Your printer can go faster than Fast" }[page.r.verdict] || "Finished") : page.failed ? "It stopped at a problem" : "Stopped" }
            Txt { width: 702; visible: text !== ""; wrapMode: Text.WordWrap; maximumLineCount: 2; size: 19; color: T.muted
                  text: page.on ? (ui.trial ? ui.trial.count + (page.t.seconds_left > 0 ? ". About " + T.time(page.t.seconds_left) + " left" : "") : "") : page.r.problem ? page.r.problem : page.r.average ? page.r.average.toFixed(1) + " s for each toolhead change" : "" }
        }
    }
    // After a problem: what to do by hand, in the words of the test
    Rectangle {
        visible: page.failed && (page.r.advice || []).length > 0; y: 222; width: 738; height: page.byHand ? 160 : 234; radius: 14; color: T.panel
        Txt { x: 18; y: 8; bold: 600; text: "What to do" }
        Scroll {
            x: 18; y: 44; width: 710; height: parent.height - 52; length: advice.height
            Column { id: advice; width: 694; spacing: 8; Repeater { model: page.r.advice || []; Txt { width: 694; size: 20; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: modelData } } }
        }
    }
    Column {
        visible: page.any && !(page.failed && (page.r.advice || []).length > 0); y: 222; spacing: 8
        Repeater {
            model: page.kinds
            Rectangle {
                readonly property var good: { page.steps; return page.result ? page.result[modelData] : page.best(modelData) }
                readonly property var bad: { page.steps; return page.worst(modelData) }
                width: 738; height: 48; radius: 12; color: T.panel; border.width: page.on && page.t.setting === modelData ? 2 : 0; border.color: T.text
                Txt { x: 18; height: 48; bold: 500; text: ui.settingName(modelData) }
                Txt { x: 260; height: 48; color: parent.good != null ? T.ok : T.muted; text: parent.good != null ? "Passed " + ui.settingValue(modelData, parent.good) : "Not tested" }
                Txt { anchors.right: parent.right; anchors.rightMargin: 18; height: 48; color: T.bad; visible: parent.bad != null; text: "Failed " + ui.settingValue(modelData, parent.bad) }
                Txt { anchors.right: parent.right; anchors.rightMargin: 18; height: 48; size: 19; color: T.muted; visible: parent.bad == null; text: "Fast uses " + ui.settingValue(modelData, page.fast[modelData]) }
            }
        }
    }
    Row {
        visible: !page.on; y: 392; spacing: 10
        Btn { visible: page.byHand; width: 364; height: 64; icon: "sliders-horizontal"; label: "Set manually"; onTapped: ui.open("swaplimits") }
        Btn { visible: page.t.can_save === true && !page.explain; width: 364; height: 64; kind: "main"; label: page.used ? "This result is in use" : "Use this result"; enabled: !page.used && !ui.pending("swap") && ui.ready && !ui.printing && ui.free
              onTapped: ask.show("Use this speed?", "The speed \u201cCustom\u201d then uses the test result. You can choose a different speed at any time.", "Use it", "Cancel", function() { ui.want("swap", "the toolhead change speed", "tuned", "HEAD_LIMIT_SAVE") }) }
    }
    // What it does, in a picture, and what the person must know before it starts
    Rectangle {
        visible: !page.on && (page.explain || !page.any); y: 80; width: 738; height: page.byHand ? 302 : 376; radius: 14; color: T.panel; clip: true
        MouseArea { anchors.fill: parent }      // nothing behind it can be pressed
        Scene { visible: parent.visible; anchors.verticalCenter: parent.verticalCenter; width: 500; kind: "heads" }
        Rectangle { x: 500; width: 2; height: parent.height; color: T.bg }
        Column {
            x: 520; anchors.verticalCenter: parent.verticalCenter; spacing: 26
            Repeater {
                model: [["clock", "About 25 min"], ["heater", "Empty the bed"], ["user", "Stay beside the printer"]]
                Item {
                    width: 206; height: Math.max(30, words.height)
                    Image { y: 0; width: 28; height: 28; source: T.icon(modelData[0]); smooth: true; mipmap: true }
                    Txt { id: words; x: 42; width: 164; size: 22; bold: 500; wrapMode: Text.WordWrap; elide: Text.ElideNone; color: index ? T.text : T.timeTint; text: modelData[1] }
                }
            }
        }
    }
}
