import QtQuick 2.12

// Flow and K factor: the printer prints the test itself, the user touches the best patch.
// Needs flow_test.py. What the page shows comes from printer.flow_test.
Item {
    id: page
    readonly property var t: ui.s.flow_test || ({})
    readonly property var now: ui.flowNow
    readonly property var usual: t.defaults || ({ temp: 220, bed: 55, flow: 1, k: 0.04 })
    property string kind: "flow"
    property string step: "normal"
    property int head: 0
    property int temp: 220
    property int bed: 55
    property string bedFor: ""      // the filament that the two temperatures were chosen for
    readonly property string loaded: ui.filamentId(head)
    onLoadedChanged: if (visible) choose(head)       // another head, or another filament in this one
    // A usual bed temperature for the filament in the head. The person can change it
    readonly property var beds: ({ PLA: 55, PETG: 80, PCTG: 80, TPU: 45, ABS: 100, ASA: 100, HIPS: 100, PC: 110, PA: 90, PVA: 55 })
    function usualBed(n) { var m = /^(PLA|PETG|PCTG|TPU|ABS|ASA|HIPS|PC|PA|PVA)/i.exec(String(ui.heads[n].kind || "")); return m ? beds[m[1].toUpperCase()] : usual.bed }
    // The toolhead temperature: that of the last test of this filament, or a usual one
    function usualTemp(n) {
        var had = ui.flowOf(n), r = (isFlow ? had.flowResult || had.kResult : had.kResult || had.flowResult) || {}, type = String(ui.heads[n].kind || "")
        return Math.min(ui.topHead(n), Math.max(170, Math.min(300, r.temp || (/^(PLA|PETG|PCTG|TPU|ABS|ASA|HIPS|PC|PA|PVA)/i.test(type) ? T.hotOf(type) : usual.temp))))
    }
    // Each filament has its own values, whatever head it is in: see ui.flowKept
    readonly property string filament: ui.filamentName(loaded)
    readonly property var mine: ui.flowKept.fil[loaded] || ({})
    readonly property real flow: mine.flow != null ? mine.flow : usual.flow
    readonly property real useFlow: mine.use != null ? mine.use : usual.flow       // for the K test
    readonly property real k: mine.k != null ? mine.k : usual.k
    function set(what) { ui.keepFlow(head, what) }
    property real best: -1          // the patch that was touched
    property bool fresh: true       // the settings, although there is a test to read
    readonly property bool isFlow: kind === "flow"
    readonly property bool on: now.state === "making" || now.state === "printing"
    readonly property bool reads: !on && !fresh && now.state === "pick"
    readonly property bool ends: !on && !fresh && now.state === "picked" && now.step === "yolo" && !now.again
    readonly property bool sets: !on && !reads && !ends
    readonly property real start: isFlow ? flow : k
    function say(kind, v) { return Number(v).toFixed(kind === "flow" && Math.round(v * 1000) % 10 === 0 ? 2 : 3) }
    readonly property bool high: k > 0.0699     // that test has two ranges
    readonly property bool straight: usual.start_k !== undefined      // flow_test 9 and later: the K test prints straight lines
    function minutes(kind, step) { return kind === "k" ? (!straight ? 3 : step === "yolo" ? 5 : 2) : step === "yolo" ? 10 : 9 }
    readonly property string span: {
        var by = isFlow ? (step === "yolo" ? 0.002 : 0.01) : step === "yolo" ? 0.002 : 0.01, n = !isFlow ? 4 : step === "yolo" ? 3 : 5
        if (!isFlow && straight) return step === "yolo" ? "Each 0.002" : "Each 0.005"
        if (isFlow && step === "normal") return say(kind, page.start) + " down to " + say(kind, Math.max(0.5, page.start - n * by))
        return say(kind, Math.max(0, page.start - n * by)) + " to " + say(kind, page.start + n * by)
    }
    function choose(n) { head = n; var m = ui.flowOf(n); step = isFlow ? m.step || "normal" : "yolo"; var id = ui.filamentId(n); if (bedFor !== id) { bedFor = id; bed = usualBed(n); temp = usualTemp(n) } }
    function change2(v, d) { return Math.max(0.5, Math.min(1.5, Math.round(v * 100 + d) / 100)) }
    function change(kind) { page.kind = kind; choose(head) }
    onVisibleChanged: { explain = visible && ui.detail && sets; came = explain; results = false; ui.detail = false; if (visible) opened() }
    function opened() { if (bedFor !== loaded) choose(head); if (now.state === "pick") fresh = false; follow() }
    readonly property bool bare: ui.heads[head].state === 0 || ui.heads[head].state === 1      // no filament at its nozzle
    onNowChanged: if (visible) follow()
    property string last: ""
    property bool explain: false        // what it is for, before the settings
    property bool came: false           // from there to the settings: Back goes there
    property bool results: false        // the results of all filaments
    // One row for each filament that has a result, the newest first
    readonly property var tested: {
        var l = []
        for (var i in ui.flowKept.fil) { var f = (ui.flowKept.fil[i] || {}).flowResult, k = (ui.flowKept.fil[i] || {}).kResult; if (f || k) l.push({ at: Math.max(f ? f.time : 0, k ? k.time : 0), name: ui.filamentName(i), sub: T.when(Math.max(f ? f.time : 0, k ? k.time : 0)), cells: [f ? { share: (f.v - 1) / 0.2, wide: true, value: "Flow " + say("flow", f.v) } : { share: 0, wide: true, value: "No flow" }, k ? { share: k.v / 0.1, value: "K " + say("k", k.v) } : { share: 0, value: "No K" }] }) }
        return l.sort(function(a, b) { return b.at - a.at })
    }
    // The next step prints as the last one did, when the same filament is still in the toolhead
    function asTested() { if (judged !== ui.filamentId(head)) { choose(head); return } bedFor = judged; temp = now.temp; if (now.bed != null) bed = now.bed }
    function follow() {             // the printer's news: a print that ended, or a value that was set
        var mark = [now.state, now.kind, now.step, now.pick, now.again, now.head, (now.values || []).join(" ")].join()
        if (mark === last) return
        last = mark; best = -1
        if (now.state === "pick") { fresh = false; kind = now.kind; head = now.head; asTested() }
        if (now.state === "picked") {
            fresh = false; kind = now.kind; head = now.head; asTested()
            if (judged === ui.filamentId(head)) step = now.again ? now.step : "yolo"
        }
    }
    readonly property string lastResult: {
        var r = isFlow ? mine.flowResult : mine.kResult
        if (!sets) return ""
        if (!r) return "No test result yet for " + filament
        return r.guess ? "Last result on T" + r.head + ": " + say(kind, r.v) + ", filament not recorded" : filament + ": last result " + say(kind, r.v) + " (T" + r.head + ", " + T.day(r.time).replace("Today", "today").replace("Yesterday", "yesterday") + ")"
    }
    // The filament of the test that was judged just now
    readonly property string judged: (ui.flowKept.head[now.head] || {})[now.kind + "Id"] || (now.head != null ? ui.filamentId(now.head) : "")
    // Which test the page asks about
    readonly property string testName: { var w = (ui.flowKept.head[now.head] || {})[now.kind + "When"]; return "Toolhead " + now.head + "    " + ui.filamentName(judged) + (w > 0 ? "    " + T.when(w).replace(/^(Today|Yesterday)/, function(x) { return x.toLowerCase() }) : "") }
    function begin() {
        ask.show("Is the bed empty?", "T" + head + " prints the " + (isFlow ? "flow" : "K factor") + " test at " + temp + "\u00b0, with the bed at " + bed + "\u00b0" + (isFlow ? "" : " and flow " + say("flow", useFlow)) + ". It takes about " + minutes(kind, step) + " minutes, plus the usual print start.", "Print", "Cancel",
                 function() { qmlWebSocketClient.sendGcode((isFlow ? "FLOW_TEST" : "K_TEST") + " HEAD=" + head + " TEMP=" + temp + " BED=" + bed + " FLOW=" + (isFlow ? flow : useFlow).toFixed(3) + (isFlow ? "" : " K=" + k.toFixed(3)) + " STEP=" + step.toUpperCase()) })
        ask.prints = true
    }

    Head { title: page.ends ? "Your Result" : page.reads ? (page.now.kind === "flow" ? "Touch the Best Disc" : page.now.shape === "lines" ? "Touch the Most Even Line" : "Touch the Sharpest Corner") : "Flow and K Factor"; works: true; back: page.reads ? function() { page.fresh = true } : page.sets && page.came ? function() { page.explain = true } : ui.back
           note: page.reads ? page.testName : page.on ? "The test prints now" : page.sets && page.bare ? "Load filament in T" + page.head + " first" : page.sets && page.now.state === "picked" && page.judged === page.loaded && !page.fresh && page.head === page.now.head && page.kind === page.now.kind ? (page.now.again ? "The best value was at the end. Print this step again" : "Test result: " + page.say(page.kind, page.now.pick) + ". Remove the print, then do " + (page.isFlow ? "YOLO" : "the fine test")) : page.lastResult; noteColor: page.sets && note === page.lastResult ? T.muted : T.hot }
    Txt { visible: page.sets; anchors.right: start.left; anchors.rightMargin: 12; height: 70; size: 21; bold: 600; color: T.timeTint; text: page.minutes(page.kind, page.step) + " min" }
    Btn { id: start; visible: page.sets; anchors.right: parent.right; kind: "main"; icon: "play"; label: "Print"; enabled: ui.ready && !ui.printing && !ui.busy && ui.free && !page.bare; onTapped: page.begin() }
    Btn { id: taker; visible: page.reads; anchors.right: parent.right; kind: "main"; label: page.best < 0 ? "Touch one" : "Select " + page.say(page.now.kind, page.best); enabled: (page.now.values || []).indexOf(page.best) >= 0; onTapped: qmlWebSocketClient.sendGcode("CALIBRATION_PICK VALUE=" + page.best) }

    Btn { visible: page.reads; anchors.right: parent.right; anchors.rightMargin: taker.width + 8; width: 120; label: "No result"
          onTapped: ask.sure("End this test without a result?", "The test on " + T.wide("T" + page.now.head) + " is then over. The last result does not change.", "End test", "Cancel", function() { ui.endFlowTest(); page.fresh = true }, function() { return page.reads }) }

    // The settings
    Row {
        visible: page.sets; y: 80; spacing: 8
        Btn { width: 365; label: "Flow"; sub: "Flow ratio in the slicer"; on: page.isFlow; onTapped: page.change("flow") }
        Btn { width: 365; label: "K factor"; sub: "Pressure advance in the slicer"; on: !page.isFlow; onTapped: page.change("k") }
    }
    Row {
        visible: page.sets; y: 160; spacing: 8
        Repeater {
            model: 7
            Rectangle {
                width: 98.5; height: 84; radius: 14; color: page.head === index ? T.pressed : T.panel; border.width: page.head === index ? 2 : 0; border.color: T.text
                Spool { opacity: ui.fadeOf(ui.heads[index]); x: 10; y: 24; width: 36; full: ui.heads[index].state === 1 || ui.heads[index].state === 2; share: ui.shareOf(index); filament: ui.heads[index].color }
                Txt { x: 52; y: 12; height: 28; bold: 600; text: "T" + index }
                Txt { x: 52; y: 42; width: 44; height: 24; size: 18; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13; color: T.muted; text: ui.heads[index].kind }
                MouseArea { anchors.fill: parent; onClicked: page.choose(index) }
            }
        }
    }
    Row {
        visible: page.sets; y: 254; spacing: 8
        Repeater {
            model: 3
            Rectangle {
                id: box
                width: 240.6; height: 92; radius: 14; color: T.panel
                Txt { x: 10; y: 10; width: 80; height: 26; size: 19; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; color: T.muted; text: index === 0 ? "Toolhead" : index === 1 ? "Bed" : page.isFlow ? "Start flow" : page.straight ? "K range" : "Start K" }
                Txt { x: 10; y: 38; width: 80; height: 42; size: 32; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16; text: index === 0 ? page.temp + "\u00b0" : index === 1 ? (page.bed > 0 ? page.bed + "\u00b0" : "Off") : !page.isFlow && page.straight ? (page.high ? "0.08\u20130.16" : "0\u20130.08") : page.say(page.kind, page.start) }
                readonly property int which: index
                Row {
                    anchors.right: parent.right; anchors.rightMargin: 4; y: 11; spacing: 4
                    Repeater {
                        model: 2
                        Btn { width: 70; icon: index ? "plus" : "minus"; enabled: page.isFlow || !page.straight || box.which < 2 || page.high !== (index === 1)
                              onTapped: { var d = index ? 1 : -1
                                  if (box.which === 0) page.temp = Math.max(170, Math.min(300, page.temp + 5 * d))
                                  else if (box.which === 1) page.bed = d > 0 ? Math.min(120, page.bed === 0 ? 30 : page.bed + 5) : page.bed <= 30 ? 0 : page.bed - 5
                                  else if (page.isFlow) { var f = page.change2(page.flow, d); page.set({ flow: f, use: f }) }
                                  else if (page.straight) page.set({ k: d > 0 ? 0.08 : 0.04 })
                                  else page.set({ k: Math.max(0, Math.min(0.2, Math.round(page.k * 500 + d) / 500)) }) } }
                    }
                }
            }
        }
    }
    Row {
        visible: page.sets; y: 356; spacing: 8
        Rectangle {         // the K test prints with this flow
            visible: !page.isFlow; width: 240.6; height: 96; radius: 14; color: T.panel
            Txt { x: 10; y: 12; width: 80; height: 26; size: 19; color: T.muted; text: "Flow" }
            Txt { x: 10; y: 40; width: 80; height: 42; size: 32; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 20; text: page.say("flow", page.useFlow) }
            Row { anchors.right: parent.right; anchors.rightMargin: 4; y: 13; spacing: 4
                Repeater { model: 2; Btn { width: 70; icon: index ? "plus" : "minus"; onTapped: page.set({ use: page.change2(page.useFlow, index ? 1 : -1) }) } } }
        }
        Repeater {
            model: page.isFlow ? [["normal", "1  Normal"], ["yolo", "2  YOLO"]] : [["yolo", "Fine"], ["normal", "Coarse"]]
            Btn { kind: "tile"; width: page.isFlow ? 365 : 240.6; height: 96; check: page.step === modelData[0]; on: page.step === modelData[0]; label: modelData[1]
                  sub: modelData[0] === page.step ? page.span : modelData[0] === "normal" ? !page.isFlow && page.straight ? "Quicker" : "Finds the right area" : "Finds the exact value"; onTapped: page.step = modelData[0] }
        }
    }

    // The test prints
    Rectangle {
        visible: page.on; y: 80; width: 738; height: 170; radius: 14; color: T.panel
        Txt { x: 18; y: 14; bold: 600; size: 24; text: "Toolhead " + page.now.head + " at " + page.now.temp + "\u00b0" + (page.now.bed != null ? "    Bed at " + page.now.bed + "\u00b0" : "") }
        Txt { x: 18; y: 52; width: 700; size: 20; color: T.muted; wrapMode: Text.WordWrap; text: "This page asks for the best " + (page.now.kind === "flow" ? "disc" : page.now.shape === "lines" ? "line" : "corner") + " when the print is done. You can stop or pause it on the Home page, as any print." }
    }

    // Which one is the best
    Item {
        visible: page.reads; y: 80; width: 738; height: 376
        readonly property var values: page.now.values || []
        readonly property bool flows: page.now.kind === "flow"
        readonly property bool rows: page.now.shape === "lines"
        readonly property int wide: page.now.columns || 1
        readonly property real cell: wide > 4 ? 56 : wide === 4 ? 106 : 140
        readonly property real tall: wide > 4 ? 366 : wide === 4 ? 122 : 160
        id: plate
        readonly property real broad: flows || rows ? 440 : 512
        Rectangle { width: plate.broad; height: 376; radius: 14; color: T.panel }
        Repeater {
            model: plate.rows ? 0 : plate.values.length
            Item {
                readonly property int line: Math.floor(index / plate.wide)
                readonly property int many: Math.min(plate.wide, plate.values.length - line * plate.wide)
                readonly property int lines: Math.ceil(plate.values.length / plate.wide)
                readonly property real v: plate.values[index]
                readonly property bool mine: page.best === v
                x: plate.broad / 2 - many * plate.cell / 2 + (index - line * plate.wide) * plate.cell; y: 188 + (line - lines / 2) * plate.tall
                width: plate.cell; height: plate.tall
                Rectangle { anchors.fill: parent; anchors.margins: 3; radius: 12; color: parent.mine ? T.button : "transparent"; border.width: parent.mine ? 2 : 0; border.color: T.text }
                Rectangle {
                    visible: plate.flows; anchors.horizontalCenter: parent.horizontalCenter; y: 10; width: plate.tall - 52; height: width; radius: width / 2; color: ui.heads[page.now.head || 0].color; border.width: 2; border.color: T.line
                    Rectangle { anchors.centerIn: parent; width: parent.width * 0.66; height: width; radius: width / 2; color: "transparent"; border.width: 1; border.color: T.line }
                    Rectangle { anchors.centerIn: parent; width: parent.width * 0.33; height: width; radius: width / 2; color: "transparent"; border.width: 1; border.color: T.line }
                }
                Item {
                    visible: !plate.flows; x: 4; y: 60; width: 48; height: 200
                    Rectangle { x: -8; y: 45; width: 66; height: 7; radius: 3; rotation: 55; color: ui.heads[page.now.head || 0].color; border.width: 1; border.color: T.line }
                    Rectangle { x: -8; y: 97; width: 66; height: 7; radius: 3; rotation: -55; color: ui.heads[page.now.head || 0].color; border.width: 1; border.color: T.line }
                }
                Txt { anchors.horizontalCenter: parent.horizontalCenter; y: plate.flows ? parent.height - 40 : 250; height: 30; size: plate.flows ? 22 : 18; bold: 600; text: plate.flows ? (page.now.labels || [])[index] || (page.now.step === "yolo" ? Number(parent.v).toFixed(3) : page.say("flow", parent.v)) : (page.now.labels || [])[index] || page.say("k", parent.v).slice(1) }
                MouseArea { anchors.fill: parent; onClicked: page.best = parent.v }
            }
        }
        // Straight lines, as many as the test has. With the marks, the first value is the line in front and only every
        // second line has a number on the bed. A touch or a slide takes the nearest line, the buttons go one line up or down
        Item {
            id: lines
            visible: plate.rows; width: plate.broad; height: 376
            readonly property int many: plate.rows ? plate.values.length : 0
            readonly property bool upward: page.now.marks !== undefined
            readonly property real each: many ? Math.min(44, 336 / many) : 44
            readonly property real first: 188 - many * each / 2
            readonly property real from: 20
            readonly property real wide: 336
            readonly property int gap: (upward ? 2 : 1) * Math.ceil(22 / (each * (upward ? 2 : 1)))       // from one number to the next
            readonly property var marks: page.now.marks || [0.25, 0.75]      // where the speed changes, as parts of the length
            readonly property int chosen: { for (var i = 0; i < many; i++) if (plate.values[i] === page.best) return i; return -1 }
            function row(i) { return upward ? many - 1 - i : i }            // from the top, for a value and back
            function name(i) { return (page.now.labels || [])[i] || page.say("k", plate.values[i]) }
            function go(d) { var i = chosen; if (i < 0) { for (i = 0; i < many - 1 && plate.values[i] < page.k - 0.0001; i++) { } } else i = Math.max(0, Math.min(many - 1, i + d)); page.best = plate.values[i] }
            Repeater {
                model: 2 * lines.marks.length
                Rectangle { x: lines.from + lines.wide * lines.marks[index % lines.marks.length] - 2; y: index < lines.marks.length ? lines.first - 15 : lines.first + lines.many * lines.each + 3; width: 4; height: 12; radius: 2; color: T.muted }
            }
            Repeater {
                model: lines.many
                Item {
                    readonly property bool mine: lines.chosen === index
                    x: lines.from; y: lines.first + lines.row(index) * lines.each; width: lines.wide; height: lines.each; z: mine ? 1 : 0
                    Rectangle { visible: parent.mine; x: -10; anchors.verticalCenter: parent.verticalCenter; width: lines.width - 20; height: Math.max(26, parent.height); radius: 8; color: T.button; border.width: 2; border.color: T.text }
                    Rectangle { anchors.verticalCenter: parent.verticalCenter; width: lines.wide; height: Math.min(5, lines.each / 2); radius: 1; color: ui.heads[page.now.head || 0].color; border.width: lines.each > 20 ? 1 : 0; border.color: T.line }
                    Txt { visible: parent.mine || (index % lines.gap === 0 && (lines.chosen < 0 || Math.abs(index - lines.chosen) * lines.each >= 23)); x: lines.wide + 12; anchors.verticalCenter: parent.verticalCenter; size: 18; bold: parent.mine ? 600 : 400; color: parent.mine ? T.text : T.muted; text: lines.name(index) }
                }
            }
            MouseArea {
                anchors.fill: parent; preventStealing: true
                function take(y) { page.best = plate.values[lines.row(Math.max(0, Math.min(lines.many - 1, Math.floor((y - lines.first) / lines.each))))] }
                onPressed: take(mouse.y); onPositionChanged: take(mouse.y)
            }
        }
        Rectangle {                 // the chosen line, one line up or down, and how to judge
            visible: plate.rows; x: 450; width: 288; height: 376; radius: 14; color: T.panel
            Txt { x: 16; y: 10; size: 19; color: T.muted; text: "Your line" }
            Txt { x: 16; y: 34; width: 256; height: 56; size: 48; bold: 600; color: lines.chosen < 0 ? T.muted : T.text; text: lines.chosen < 0 ? "-" : page.say("k", page.best) }
            Txt { x: 16; y: 90; width: 256; height: 26; size: 18; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; color: T.muted
                  text: lines.chosen < 0 ? "Touch a line" : lines.upward && lines.chosen % 2 && lines.chosen < lines.many - 1 ? "Between " + lines.name(lines.chosen - 1) + " and " + lines.name(lines.chosen + 1) : "This number is on the bed" }
            Btn { x: 14; y: 126; width: 126; height: 72; icon: "minus"; enabled: lines.chosen !== 0; onTapped: lines.go(-1) }
            Btn { x: 148; y: 126; width: 126; height: 72; icon: "plus"; enabled: lines.chosen < 0 || lines.chosen < lines.many - 1; onTapped: lines.go(1) }
            Column {
                x: 16; y: 212; spacing: 10
                Repeater {
                    model: [["The same width everywhere", "This is the best line."], ["Thin or broken where the speed changes", "This K is not right."]]
                    Column { width: 258
                        Txt { width: parent.width; size: 20; bold: 600; color: index ? T.text : T.ok; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: modelData[0] }
                        Txt { width: parent.width; size: 18; color: T.muted; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: modelData[1] } }
                }
            }
        }
        Rectangle {
            id: help; visible: !plate.rows; x: plate.broad + 10; width: 728 - plate.broad; height: 376; radius: 14; color: T.panel
            Column {
                x: 14; y: 14; spacing: plate.flows ? 10 : 14
                Repeater {
                    model: plate.flows ? [["How to judge", "Start at the lowest number. Move a fingernail from the centre to the edge."], ["It catches on the round lines", "Too little plastic. Go to the next higher number."], ["It does not catch", "The first disc like this is the best one."], ["Rough, plastic pushed up", "Too much plastic. Go lower."]]
                                       : [["A blob on the corner", "K is too low. The best one has a higher number."], ["A gap or a thin corner", "K is too high. The best one has a lower number."], ["Sharp, even lines", "This is the right one."]]
                    Column { width: help.width - 26
                        Txt { width: parent.width; size: 20; bold: 600; color: index === 2 ? T.ok : T.text; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: modelData[0] }
                        Txt { width: parent.width; size: 18; color: T.muted; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: modelData[1] } }
                }
            }
        }
    }

    // The number for the slicer
    Rectangle {
        visible: page.ends; y: 80; width: 738; height: 284; radius: 14; color: T.panel
        Txt { x: 24; y: 20; height: 30; size: 22; color: T.muted; text: (page.now.kind === "flow" ? "Flow ratio" : "Pressure advance") + " for " + ui.filamentName(page.judged) }
        Rectangle { x: 24; y: 176; width: 26; height: 26; radius: 13; color: "#" + (page.judged.split("|")[2] || "ffffff"); border.width: 2; border.color: T.line }
        Txt { x: 60; y: 174; height: 30; size: 20; color: T.muted; text: "Tested on toolhead " + page.now.head + " at " + page.now.temp + "\u00b0" }
        Txt { x: 24; y: 56; height: 104; size: 88; bold: 600; text: Number(page.now.pick || 0).toFixed(3) }
        Txt { x: 24; y: 214; width: 690; size: 21; wrapMode: Text.WordWrap; elide: Text.ElideNone; maximumLineCount: 3
              text: page.now.kind === "flow" ? "Type this value in your slicer, in the settings of " + ui.filamentName(page.judged) + ": Flow ratio " + page.say("flow", page.now.pick || 0) + ". It does not change your prints by itself."
                                             : "Type this value in your slicer, in the settings of " + ui.filamentName(page.judged) + ": Enable pressure advance, then " + page.say("k", page.now.pick || 0) + ". It does not change your prints by itself." }
    }
    Row {
        visible: page.ends; y: 374; spacing: 8
        Btn { visible: page.now.kind === "flow"; kind: "main"; width: 365; height: 82; label: "Now the K factor"; onTapped: { page.fresh = true; page.change("k") } }
        Btn { width: 365; height: 82; label: "Another test"; onTapped: { page.fresh = true; page.change(page.now.kind) } }
    }
    // What it is for, and the results of all filaments
    Rectangle {
        visible: page.sets && (page.explain || page.results); width: 738; height: 456; color: T.bg
        MouseArea { anchors.fill: parent }
        Head { title: "Flow and K Factor"; works: true; back: page.results ? function() { page.results = false } : ui.back; note: page.results ? "The last result of each filament" : "" }
        Btn { visible: !page.results; anchors.right: parent.right; width: 150; kind: "main"; label: "Set Up"; onTapped: page.explain = false }
        TestInfo {
            visible: page.explain && !page.results; y: 80; art: "lines"
            what: "Prints a pattern to find the best flow and K factor of a filament. You select the best part."; when: "Do it for each new filament."
            facts: [["clock", "5 to 10 min"], ["heater", "Empty the bed"], ["user", "You look at the print"], ["info", "Enter the values in the slicer"]]
            last: page.tested.length ? page.tested[0].sub : ""
            onResults: page.results = true
        }
        Results { visible: page.results; y: 80; head: "Filament"; side: "Middle line: flow 1.00"; rows: page.tested; foot: "Enter these values in the filament settings of the slicer." }
    }
}
