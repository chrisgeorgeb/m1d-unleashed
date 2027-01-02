import QtQuick 2.12

// What this printer can do: raises the toolhead change speeds one step at a time until something fails. The result, or values set by hand, are the speed "Custom"
Item {
    id: page
    property bool explain: false
    property bool came: false           // from what it is for to the result: Back goes there
    onVisibleChanged: opened()
    Component.onCompleted: opened()
    function opened() { explain = visible && ui.detail; came = false; ui.detail = false }
    onOnChanged: { explain = false; came = false }
    readonly property var t: ui.fastest
    readonly property bool on: ui.fastestOn
    readonly property var r: on ? t : t.last || ({})
    readonly property bool any: on || r.state != null
    readonly property bool failed: !on && r.state === "failed"
    // A higher value failed, and lower ones passed: no fault, but the limit of this printer
    readonly property bool limited: !on && (r.state === "limit" || (r.state === "passed" && Object.keys(r.failed || {}).length > 0))
    readonly property var steps: r.steps || []
    readonly property var kinds: ["swap_accel", "travel_speed", "dock_speed"]
    function sentence(x) { x = String(x || ""); return x.charAt(0).toUpperCase() + x.slice(1) }
    function send(more) {
        ask.show("Is the bed empty?", "The test is loud. Stay beside the printer, because a failed step can leave a toolhead out of its dock.", "Start", "Cancel",
                 function() { qmlWebSocketClient.sendGcode("HEAD_LIMIT_TEST BED=EMPTY" + more) })
    }
    // The values that the test advises, once all of it passed
    readonly property var result: t.last && (t.last.state === "passed" || t.last.state === "limit") ? t.last.result || null : null
    readonly property bool byHand: ui.swap.limits != null
    readonly property bool isFast: result !== null && kinds.every(function(k) { return Number(page.result[k]) === Number(page.fast[k]) })
    readonly property string advised: isFast ? "Fast" : "Custom"        // the name of the speed with these values
    readonly property bool used: result !== null && isFast && String(ui.swap.level).toLowerCase() === "fast" || result !== null && String(ui.swap.level).toLowerCase() === "tuned" && !!ui.swap.tuned && kinds.every(function(k) { return Number(page.result[k]) === Number(ui.swap.tuned[k]) })
    readonly property var fast: ui.swap.fast || ({ travel_speed: 30000, swap_accel: 10000, dock_speed: 2400 })
    // The best value that passed, and the one that failed
    function best(kind) { var v = null; steps.forEach(function(x) { if (x.setting === kind && x.passed) v = x.value }); return v }
    function worst(kind) { var v = null; steps.forEach(function(x) { if (x.setting === kind && !x.passed) v = x.value }); return v }
    Head { title: "Toolchange Swap Speed Test"; beside: page.on ? null : tops; back: page.came ? function() { page.came = false; page.explain = true } : ui.back; noteColor: ui.noStart !== "" ? T.hot : T.muted; note: page.on ? "" : ui.noStart || "Finds the fastest safe speed" }
    EStop { visible: page.on; anchors.right: parent.right; height: 70 }
    Row {
        id: tops
        anchors.right: parent.right; anchors.rightMargin: page.on ? 224 : 0; spacing: 10
        Btn { visible: !page.on && page.any && !page.explain && !page.came; width: 70; icon: "info"; onTapped: page.explain = true }
        Btn { visible: !page.on && page.t.can_continue === true; label: "Continue"; enabled: start.enabled; onTapped: if (page.r.state === "check") ui.checkWant = page.r.finished; else page.send(" CONTINUE=1") }
        Btn {
            id: start; width: page.on || page.t.can_continue === true ? 120 : 190; kind: page.on ? "plain" : page.result && !page.explain ? "plain" : "main"; icon: page.on ? "" : page.result ? "refresh-cw" : "play"; label: page.on ? (page.t.stopping ? "Stopping" : "Stop") : page.result ? "Test again" : page.t.can_continue === true ? "Start" : "Start"
            enabled: page.on ? !page.t.stopping : ui.ready && !ui.printing && !ui.busy && ui.free
            onTapped: if (page.on) ui.askStopTrial(); else page.send("")
        }
    }
    Rectangle {
        y: 80; width: 738; height: 132; radius: 14; color: T.panel
        Column {
            visible: page.any; x: 18; y: 12; width: 702; spacing: 4
            Txt { visible: !page.on; size: 19; color: T.muted; text: page.r.finished > 0 ? "Last test: " + T.when(page.r.finished) : "Last test" }
            Txt { width: 702; size: 26; bold: 600; color: page.on ? T.text : page.failed ? T.bad : page.r.state === "passed" || page.limited ? T.ok : T.hot
                  text: page.on ? (ui.trial ? ui.trial.line : "") : page.result ? (page.used ? "In use: " : "Recommended speed: ") + page.advised : page.r.state === "passed" ? "Finished" : page.failed ? "It stopped at a problem" : page.r.state === "check" ? "It waits for your check" : "Stopped" }
            Txt { width: 702; visible: text !== ""; wrapMode: Text.WordWrap; maximumLineCount: 2; size: 19; color: T.muted
                  text: page.on ? (ui.trial ? ui.trial.count + (page.t.seconds_left > 0 ? "    " + ui.about(page.t.seconds_left) : "") : "") : page.r.state === "limit" ? page.sentence(T.tools(page.r.problem)) + ". " + ((page.r.advice || [])[0] || "") + ". Look at the docks before you home."
                        : page.limited ? "Found the limit. " + page.advised + " uses the last step that passed." + (page.r.count > 0 ? " " + page.r.count + " random toolhead changes passed at these values." : "") : page.r.state === "check" ? page.sentence(T.wide(T.tools(page.r.problem))) + ". Touch Continue to see what to check." : page.r.state === "stopped" ? (/you stopped it/i.test(page.r.problem) ? "" : sentence(page.r.problem) + ". ") + "The toolhead change speed is as before." : page.r.problem ? sentence(page.r.problem) + (page.failed && page.r.setting && page.r.value != null ? ", at " + ui.settingName(page.r.setting).toLowerCase() + " " + ui.settingValue(page.r.setting, page.r.value) : "") : page.result ? (page.r.count > 0 ? page.r.count + " random toolhead changes passed at these values" : "All steps passed") + (page.r.average ? ", " + page.r.average.toFixed(1) + " s each." : ".") : "" }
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
                Txt { x: 260; height: 48; color: parent.good != null ? T.ok : T.muted; text: parent.good != null ? (page.result ? "Result " : "Passed ") + ui.settingValue(modelData, parent.good) : "Not tested" }
                Txt { anchors.right: parent.right; anchors.rightMargin: 18; height: 48; color: T.bad; visible: parent.bad != null; text: "Failed " + ui.settingValue(modelData, parent.bad) }
                Txt { anchors.right: parent.right; anchors.rightMargin: 18; height: 48; size: 19; color: T.muted; visible: parent.bad == null; text: "Fast uses " + ui.settingValue(modelData, page.fast[modelData]) }
            }
        }
    }
    Row {
        visible: !page.on; y: 392; spacing: 10
        Btn { visible: page.byHand; width: 364; height: 64; icon: "sliders-horizontal"; label: "Set manually"; onTapped: ui.open("swaplimits") }
        Btn { visible: page.t.can_save === true && !page.explain && !page.used; width: 364; height: 64; kind: "main"; label: "Use " + page.advised; enabled: !ui.pending("swap") && ui.ready && !ui.printing && ui.free
              onTapped: { var use = function() { ui.want("swap", "the toolhead change speed", page.isFast ? "fast" : "tuned", page.isFast ? "HEAD_CHANGE_SPEED LEVEL=FAST" : "HEAD_LIMIT_SAVE") }
                            if (ui.hasTest) ask.choose("Use " + page.advised + "?", "Then test 50 toolhead changes before you print. That test also checks for lost steps.", "Use and test", function() { use(); ui.testNew = true; ui.open("torture") }, "Use it", use, "Cancel")
                            else ask.show("Use " + page.advised + "?", "You can choose a different speed at any time.", "Use it", "Cancel", use) } }
        // The result is in use: next, many changes at this speed
        Btn { visible: page.used && ui.hasTest && !page.explain; width: 364; height: 64; kind: "main"; icon: "arrow-down-up"; label: "Test 50 changes"; enabled: ui.ready && !ui.printing && ui.free; onTapped: { ui.testNew = true; ui.open("torture") } }
    }
    // What it does, in a picture, and what the person must know before it starts
    TestInfo {
        visible: !page.on && (page.explain || !page.any); y: 80; height: page.byHand ? 302 : 376; art: "heads"
        what: "Tests acceleration, travel speed and docking speed, in steps from Standard up to Fast."; when: page.byHand ? "" : "The speed \u201cCustom\u201d can then use the result."
        facts: [["clock", "About 25 min"], ["heater", "Empty the bed"], ["user", "Stay beside the printer"]]
        last: page.any ? page.r.finished > 0 ? T.when(page.r.finished) : "Stopped" : ""; lastColor: page.failed ? T.bad : T.muted
        onResults: { page.explain = false; page.came = true }
    }
}
