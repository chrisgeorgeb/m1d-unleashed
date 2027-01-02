import QtQuick 2.12

// The speeds of the step "Custom", set by hand. First what can go wrong, then the values. Nothing goes to the printer before Save.
Item {
    id: page
    property bool known: false          // the person has read the warning
    property var draft: ({})
    // What the printer uses for Fast, and the lowest and highest value that its macros take. In mm per minute, as in the printer's file
    readonly property var fast: ui.swap.fast || ({ travel_speed: 30000, swap_accel: 10000, dock_speed: 2400 })
    readonly property var ends: ui.swap.limits || ({ travel_speed: [18000, 30000], swap_accel: [5000, 11000], dock_speed: [1200, 3000] })
    readonly property var kept: ui.swap.tuned || fast
    readonly property var kinds: [
        { id: "travel_speed", by: 25, per: 60 },
        { id: "swap_accel", by: 500, per: 1 },
        { id: "dock_speed", by: 5, per: 60 }]
    function value(id) { return draft[id] !== undefined ? draft[id] : Number(kept[id]) }
    readonly property bool changed: kinds.some(function(k) { return page.value(k.id) !== Number(page.kept[k.id]) })
    readonly property bool asFast: !kinds.some(function(k) { return page.value(k.id) !== Number(page.fast[k.id]) })
    // What the Toolchange Swap Speed Test found, or null. It is the limit then, in place of the values of Fast
    readonly property var tested: { var l = ui.fastest.last; return l && (l.state === "passed" || l.state === "limit") ? l.result || null : null }
    readonly property var safe: tested || fast
    readonly property bool asTest: tested !== null && !kinds.some(function(k) { return page.value(k.id) !== Number(page.tested[k.id]) })
    readonly property bool inUse: !changed && !!ui.swap.tuned && String(ui.swap.level).toLowerCase() === "tuned"
    readonly property bool saving: ui.pending("swap")
    readonly property bool can: ui.whyNot === ""
    // The time of one change with these values, also while a finger moves a slider
    property var felt: ({})
    function feel(id, v) { if (felt[id] === v) return; var d = {}; for (var k in felt) d[k] = felt[k]; d[id] = v; felt = d }
    readonly property var time: { var v = {}; kinds.forEach(function(k) { v[k.id] = page.felt[k.id] > 0 ? page.felt[k.id] : page.value(k.id) }); return ui.swapTime(v) }
    readonly property bool above: kinds.some(function(k) { return (page.felt[k.id] > 0 ? page.felt[k.id] : page.value(k.id)) > Number(page.safe[k.id]) + 0.001 })
    function toTest() { if (ui.from.swaplimits === "fastest") ui.back(); else { ui.back(); ui.open("fastest") } }
    function put(id, v) { var d = {}; for (var k in draft) d[k] = draft[k]; d[id] = v; draft = d }
    function take(from) { var d = {}; kinds.forEach(function(k) { d[k.id] = Number(from[k.id]) }); draft = d }
    function save(go) {
        ui.want("swap", "the toolhead change speed", "tuned", "HEAD_CHANGE_SPEED LEVEL=TUNED TRAVEL=" + Math.round(value("travel_speed") / 60) + " ACCEL=" + Math.round(value("swap_accel")) + " DOCK=" + Math.round(value("dock_speed") / 60))
        if (go) go()
    }
    // Every way out that the person takes comes here first
    function leaving(go) {
        if (!changed) { go(); return }
        if (can) ask.choose("Save your own values?", "The printer then changes toolheads at the Custom speed.", "Save", function() { page.save(go) }, "Discard", go, "Stay here")
        else ask.show("Leave without saving?", ui.whyNot + ", so you cannot save now.", "Discard", "Stay here", go)
    }
    Head { title: "Custom Change Speed"; back: function() { page.leaving(ui.back) }; noteColor: ui.whyNot !== "" ? T.hot : page.inUse ? T.ok : T.muted; note: !page.known ? "" : ui.whyNot !== "" ? ui.whyNot : page.inUse ? "The printer uses these values" : "Set your own toolhead change speed" }

    // The warning
    Rectangle {
        visible: !page.known; y: 80; width: 738; height: 270; radius: 14; color: T.panel
        Image { x: 20; y: 20; width: 44; height: 44; source: "icons/triangle-alert" + (T.lit ? "-od" : "-o") + ".png"; smooth: true; mipmap: true }
        Txt { x: 80; y: 20; height: 44; size: 26; bold: 600; text: "Wrong values can damage your printer" }
        Column {
            x: 28; y: 88; spacing: 22
            Repeater {
                model: [["list-checks", "Do the Toolhead Change Test with 50 changes, then with 500"], ["user", "Stay beside the printer, ready to press Emergency stop"], ["wrench", "Faster changes can wear the parts faster"]]
                Row {
                    spacing: 24
                    Image { width: 28; height: 28; source: T.icon(modelData[0]); smooth: true; mipmap: true }
                    Txt { width: 640; height: 28; size: 22; text: modelData[1] }
                }
            }
        }
    }
    Row {
        visible: !page.known; anchors.right: parent.right; y: 360; spacing: 10
        Btn { kind: "cancel"; width: 180; label: "Go back"; onTapped: ui.back() }
        Btn { kind: "main"; width: 220; label: "I understand"; onTapped: page.known = true }
    }

    // The values
    Btn { visible: page.known; anchors.right: parent.right; width: 160; kind: "main"; idle: !page.changed; enabled: page.can; label: page.saving ? "Saving" : "Save"; onTapped: if (!page.saving) page.save(null) }
    Rectangle {
        visible: page.known; y: 80; width: 738; height: 300; radius: 14; color: T.panel
        Repeater {
            model: page.kinds
            Item {
                id: row
                readonly property var k: modelData
                readonly property real now: page.value(k.id) / k.per
                readonly property real low: page.ends[k.id][0] / k.per
                readonly property real high: page.ends[k.id][1] / k.per
                readonly property real quick: Number(page.safe[k.id]) / k.per
                y: index * 100; width: 738; height: 100
                Rectangle { visible: index > 0; x: 18; width: 702; height: 1; color: T.line }
                Txt { x: 18; y: 8; height: 24; size: 19; color: T.muted; text: ui.settingName(row.k.id) }
                Txt { x: 18; y: 31; height: 36; size: 28; bold: 600; color: knob.at > row.quick + 0.001 ? T.hot : T.text; text: ui.settingValue(row.k.id, knob.at * row.k.per) }
                Txt { x: 18; y: 68; height: 24; size: 18; color: T.muted; text: (page.tested ? "Test passed at " : "Fast uses ") + ui.thousands(row.quick) }
                Slider {
                    id: knob
                    x: 226; y: 6; width: 504; bubble: false; enabled: page.can; value: row.now; least: row.low; most: row.high; by: row.k.by; normal: row.quick
                    taker: function(v) { page.put(row.k.id, Math.round(v * row.k.per)) }
                    onAtChanged: page.feel(row.k.id, Math.round(at * row.k.per))
                }
                Txt { x: 226 + knob.edge - 40; y: 68; width: 80; height: 24; horizontalAlignment: Text.AlignHCenter; size: 18; color: T.muted; text: ui.thousands(row.low) }
                Txt { x: 226 + knob.width - knob.edge - 40; y: 68; width: 80; height: 24; horizontalAlignment: Text.AlignHCenter; size: 18; color: T.muted; text: ui.thousands(row.high) }
            }
        }
    }
    Row {
        visible: page.known; y: 390; spacing: 10
        Rectangle {
            visible: page.time !== null; width: 286; height: 66; radius: 12; color: T.panel
            Txt { id: figure; x: 18; height: 66; size: 32; bold: 600; color: page.above ? T.hot : T.timeTint; text: page.time !== null ? page.time.toFixed(1) + " s" : "" }
            Txt { x: figure.x + figure.implicitWidth + 14; y: 9; height: 24; size: 18; color: T.muted; text: "Estimated time" }
            Txt { x: figure.x + figure.implicitWidth + 14; y: 32; height: 24; size: 18; color: T.muted; text: "for each change" }
        }
        Btn { width: page.time !== null ? 216 : 364; height: 66; icon: "rotate-ccw"; label: "Fast values"; enabled: page.can && !page.asFast; onTapped: page.take(page.fast) }
        Btn { visible: page.tested !== null; width: page.time !== null ? 216 : 364; height: 66; icon: "gauge"; label: "Test result"; enabled: page.can && !page.asTest; onTapped: page.take(page.tested) }
        Btn { visible: page.tested === null; width: page.time !== null ? 216 : 364; height: 66; icon: "gauge"; label: "Find safe values"; onTapped: page.leaving(page.toTest) }
    }
}
