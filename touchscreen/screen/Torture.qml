import QtQuick 2.12

// The head change test: before, during and after, with the same view of the heads and the times
Item {
    id: page
    property int count: 50
    readonly property int most: t.max_count > 0 ? t.max_count : 1000
    readonly property var usual: [50, 100, 250, 500].filter(function(n) { return n <= page.most })
    property bool came: false           // from what it is for to the result: Back goes there
    onAnyChanged: came = false
    property bool first: false          // it opened with what it is for
    property bool choose: false         // the choices again, although there is a result
    readonly property var t: ui.test
    readonly property bool on: !!t.running
    // What to show: the run in progress, or the last result kept by the printer
    readonly property var r: on ? t : t.last || ({})
    readonly property bool any: on || r.state != null
    readonly property bool before: !on && (choose || !any)
    onOnChanged: choose = false
    onVisibleChanged: fresh()
    function fresh() { first = visible && ui.detail; choose = visible && (ui.testNew || ui.detail); if (choose) count = ui.testCount; ui.testCount = 50; ui.testNew = false; ui.detail = false }
    // A result over this page can ask for a new test while the page is already open
    Connections { target: ui; onTestNewChanged: if (ui.testNew && page.visible) page.fresh() }
    readonly property bool moves: on && t.state === "running" && t.from != null && t.to != null
    readonly property real share: on && t.count ? t.done / t.count : 0
    readonly property var extra: r.retries_by_head || ({})
    readonly property var weak: { var l = []; for (var n = 0; n < 7; n++) if (extra["T" + n] > 0) l.push(n); return l }
    // The head that the test failed at
    readonly property int bad: { if (on || r.state !== "failed") return -1; var m = /T([0-6])\b/.exec(String(r.problem || "")); return m ? Number(m[1]) : r.to != null ? r.to : -1 }
    readonly property color tint: r.state === "passed" ? T.ok : r.state === "failed" ? T.bad : T.hot
    function lasts(n) { return n * (t.seconds_per_change || 17) + 120 }
    function sentence(x) { x = String(x || ""); return x.charAt(0).toUpperCase() + x.slice(1) }
    // What the test found, then what to do. The level is the one that was tested: a person can change it after the test
    readonly property string speed: { var l = ({ fast: "Fast", middle: "Gentle", steady: "Extra Gentle", stock: "Standard", tuned: "Custom" })[String(r.level || "").toLowerCase()]; return l ? "the " + l + " speed" : "the tested speed" }
    readonly property string found: r.state === "passed" ? "The toolheads change correctly at " + speed + "."
        : r.problem ? sentence(T.tools(r.problem)) + (/[.!]$/.test(r.problem) ? "" : ".") : r.state === "stopped" ? "The test did not finish." : weak.length ? "Some changes needed an extra try." : r.late_commands > 0 ? "A board got a command too late." : "The test found a weak point."
    readonly property bool more: r.state === "passed" && r.count >= 50 && r.count < 500 && !(t.max_count < 500)     // the short test passed: now the long one
    readonly property string advice: r.state === "passed" ? ""
        : r.state === "check" ? (weak.length ? "Clean the dock of " + T.names(weak.map(function(n) { return "T" + n })) + " and remove filament from it. Then do the test again. If it needs extra tries again, select Gentle."
            : "Do the test again. If the result is the same, select Gentle.")
        : r.state === "failed" ? "Look at the toolheads before you move anything." + (bad > 0 ? " Then use Toolheads to dock T" + bad + "." : "") + " Then select Gentle and do the test again." : "You can start it again."
    function begin() {
        ask.show("Is the bed empty?", "Everything moves for about " + T.time(lasts(count)) + ". Stay beside the printer, ready to press Emergency stop.", "Start", "Cancel",
                 function() { qmlWebSocketClient.sendGcode("HEAD_TORTURE_TEST COUNT=" + count) })
    }

    Head { title: "Toolhead Change Test"; beside: page.on ? null : tops; back: page.came ? function() { page.came = false; page.choose = true } : page.choose && page.any && !page.first ? function() { page.choose = false } : ui.back; noteColor: T.hot; note: page.on ? "" : ui.noStart }
    EStop { visible: page.on; anchors.right: parent.right; height: 70 }
    Row {
        id: tops
        visible: !page.on; anchors.right: parent.right; spacing: 10
        Btn { visible: !page.before && ui.hasSwap && (page.r.state === "check" || page.r.state === "failed"); kind: "tile"; opens: true; radius: 12; width: 190; label: "Change speed"; onTapped: ui.openSettings("Printing") }
        Btn { visible: !page.before && page.bad > 0; kind: "main"; icon: "wrench"; label: "Go to T" + page.bad; enabled: ui.ready; onTapped: { ui.selected = page.bad; ui.go(2, 21) } }
        Btn { visible: page.before; kind: "main"; icon: "play"; label: "Start"; enabled: ui.ready && !ui.printing && !ui.busy && ui.free && ui.whyNot === ""; onTapped: page.begin() }
        Btn { visible: !page.before && !(page.bad > 0); kind: page.r.state === "passed" ? "plain" : "main"; icon: "refresh-cw"; label: page.more ? "Test 500 changes" : "Test again"; onTapped: { if (page.more) page.count = 500; page.choose = true } }
    }

    // Before
    TestInfo {
        visible: page.before; y: 80; art: "heads"
        what: "Checks many toolhead changes. Do it after you select a faster speed."
        facts: [["clock", T.time(page.lasts(page.count))], ["heater", "Empty the bed"], ["user", "Stay beside the printer"], ["info", "Do 50 first, then 500"]]
        last: page.any && !page.on ? (page.r.finished > 0 ? T.when(page.r.finished) : ({ passed: "Passed", check: "Look at this", failed: "Failed", stopped: "Stopped" })[page.r.state] || "Finished") : ""; lastColor: page.r.state === "failed" ? T.bad : T.muted
        onResults: { page.choose = false; page.came = true }
        Row {
            spacing: 8
            Repeater {
                model: page.usual
                Btn { width: [78, 80, 94, 100][index]; height: 70; label: modelData + ""; sub: T.time(page.lasts(modelData)); subColor: T.timeTint; on: page.count === modelData; onTapped: page.count = modelData }
            }
            Btn {
                readonly property bool own: page.usual.indexOf(page.count) < 0
                width: 84; height: 70; label: own ? page.count + "" : "Custom"; sub: own ? T.time(page.lasts(page.count)) : ""; subColor: T.timeTint; on: own
                onTapped: ui.askChanges(own ? page.count : 0, page.most, page.lasts, function(v) { page.count = v })
            }
        }
    }

    // During
    Rectangle {
        visible: page.on; y: 80; width: 738; height: 92; radius: 14; color: T.panel
        Txt { id: part; x: 14; y: 6; height: 54; size: 44; bold: 600; text: Math.floor(100 * page.share) + "%" }
        Txt { x: 124; y: 12; height: 30; bold: 600; text: page.t.stopping ? "Stops after this change" : ui.homingOn ? ui.homingSays : page.t.state === "homing" ? "Homing" : page.t.state === "checking" ? "Homing again to check" : ui.about(page.t.seconds_left) }
        Txt { x: 124; y: 38; width: 346; height: 26; size: 19; color: T.muted; text: page.on ? "Change " + Math.min(page.t.done + 1, page.t.count) + " of " + page.t.count : "" }
        Rectangle { x: 14; y: 70; width: 456; height: 9; radius: 4; color: T.line; Rectangle { visible: page.share > 0; width: Math.max(9, 456 * page.share); height: 9; radius: 4; color: T.ok } }
        Btn { x: 484; y: 11; width: 242; size: 20; icon: "square"; label: page.t.stopping ? "Stopping" : "Stop after this one"; enabled: !page.t.stopping
              onTapped: ask.sure("Stop the test?", "It finishes the change it is on first.", "Stop test", "Continue", function() { qmlWebSocketClient.sendGcode("HEAD_TORTURE_STOP") }, function() { return page.on && !page.t.stopping }) }
    }
    Item {          // the arrow from one head to the other
        visible: page.moves
        readonly property real one: 49 + 106.6 * (page.t.from || 0)
        readonly property real two: 49 + 106.6 * (page.t.to || 0)
        id: way; y: 172; width: 738; height: 50
        Rectangle { x: Math.min(way.one, way.two); y: 21; width: Math.abs(way.one - way.two); height: 3; color: T.text }
        Rectangle { x: way.one - 1; y: 21; width: 3; height: 27; color: T.text }
        Rectangle { x: way.two - 1; y: 21; width: 3; height: 18; color: T.text }
        Canvas { x: way.two - 9; y: 37; width: 19; height: 12; property color ink: T.text; onInkChanged: requestPaint(); onVisibleChanged: if (visible) requestPaint(); onPaint: { var c = getContext("2d"); c.reset(); c.fillStyle = String(ink); c.beginPath(); c.moveTo(0, 0); c.lineTo(19, 0); c.lineTo(9.5, 12); c.fill() } }
        Rectangle { x: Math.max(0, Math.min(594, (way.one + way.two) / 2 - 72)); y: 8; width: 144; height: 29; radius: 14; color: T.main
            Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 20; bold: 600; color: T.mainText; text: T.wideIf("T" + page.t.from + " to T" + page.t.to, 99) } }
    }

    // After
    Rectangle {
        visible: !page.on && !page.before; y: 80; width: 738; height: 134; radius: 14; color: T.panel
        Rectangle { id: badge; x: 14; y: 14; width: word.implicitWidth + 32; height: 40; radius: 8; color: page.tint
            Txt { id: word; anchors.centerIn: parent; size: 22; bold: 600; color: T.lit ? T.white : T.dark; text: ({ passed: "Passed", check: "Check", failed: "Failed", stopped: "Stopped" })[page.r.state] || "Finished" } }
        Txt { x: badge.x + badge.width + 20; y: 14; width: 724 - x; height: 40; size: 20; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16
              text: page.r.done + " of " + page.r.count + " toolhead changes completed" }
        Txt { x: 14; y: 60; width: 710; height: 28; size: 20; bold: 500; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16; text: T.wide(page.found) }
        Txt { visible: page.advice !== ""; x: 14; y: 86; width: 710; height: 46; verticalAlignment: Text.AlignTop; size: 18; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 2; text: T.wide(page.advice) }
        Txt { id: offBy; visible: page.advice === "" && page.r.position_error != null; x: 14; y: 94; height: 28; size: 20; color: T.muted; text: "Position error" }
        Txt { visible: offBy.visible; x: offBy.x + offBy.implicitWidth + 12; y: 94; height: 28; size: 20; bold: 600; text: Math.abs(page.r.position_error || 0).toFixed(2) + " mm" }
    }

    Row {
        visible: !page.before; y: 222; spacing: 8
        Repeater {
            model: 7
            Rectangle {
                readonly property int tries: page.extra["T" + index] || 0
                readonly property int times: (page.r.per_head || {})["T" + index] || 0
                readonly property bool here: page.moves && page.t.to === index
                readonly property bool gone: page.moves && page.t.from === index
                readonly property bool fault: page.bad === index
                width: 98.5; height: 106; radius: 14; color: here ? T.button : T.panel
                border.width: here || gone || fault || tries > 0 ? 2 : 0; border.color: here ? T.text : fault ? T.bad : T.hot
                Spool { x: 30; y: 9; width: 38; full: ui.heads[index].state === 1 || ui.heads[index].state === 2; share: ui.shareOf(index); filament: ui.heads[index].color }
                Txt { y: 47; width: parent.width; height: 28; horizontalAlignment: Text.AlignHCenter; bold: 600; text: "T" + index }
                Txt { x: 3; y: 74; width: parent.width - 6; height: 26; horizontalAlignment: Text.AlignHCenter; size: 18; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 14
                      color: parent.fault ? T.bad : parent.here ? T.text : parent.gone || parent.tries > 0 ? T.hot : T.muted
                      text: parent.here ? (index ? "Fetch" : "Comes back") : parent.gone ? (index ? "Put back" : "Leaves") : parent.fault ? "Look here" : parent.tries > 0 ? parent.tries + " extra" : !page.r.per_head ? "" : parent.times + (parent.times === 1 ? " time" : " times") }
                Image { visible: parent.times > 0 && !parent.tries && !parent.fault; anchors.right: parent.right; anchors.rightMargin: 7; y: 8; width: 20; height: 20; source: visible ? T.okIcon : ""; smooth: true; mipmap: true }
                Image { visible: parent.tries > 0 || parent.fault; anchors.right: parent.right; anchors.rightMargin: 7; y: 8; width: 20; height: 20; source: visible ? T.icon("triangle-alert", "") : ""; smooth: true; mipmap: true }
            }
        }
    }
    Rectangle {
        visible: !page.before; y: 336; width: 404; height: 120; radius: 14; color: T.panel
        readonly property var bars: page.r.recent || []
        readonly property real usual: page.r.average || 0
        readonly property real high: { var m = usual * 1.7; bars.forEach(function(v) { m = Math.max(m, v) }); return m || 1 }
        id: times
        Txt { x: 14; y: 8; height: 26; size: 19; bold: 500; text: times.bars.length ? "Time of each change" : "Time of a change" }
        Txt { anchors.right: parent.right; anchors.rightMargin: 14; y: 8; height: 26; size: 19; color: T.muted; text: times.usual ? "Average " + times.usual.toFixed(1) + " s" : "" }
        Repeater {
            model: times.bars.length
            Rectangle { readonly property real v: times.bars[index] || 0; x: 14 + index * 9.4; width: 7; height: Math.max(3, 46 * v / times.high); y: 84 - height; radius: 2; color: v > 1.7 * times.usual ? T.hot : T.ok }
        }
        Rectangle { visible: times.bars.length > 0 && times.usual > 0; x: 14; width: 376; height: 2; y: 84 - 46 * times.usual / times.high; color: T.text }
        Txt { visible: !times.bars.length; x: 14; y: 40; height: 40; size: 28; bold: 600; text: times.usual ? times.usual.toFixed(1) + " s" : "-" }
        Txt { x: 14; y: 88; height: 26; size: 19; color: T.muted; text: page.r.slowest ? "Slowest " + page.r.slowest.toFixed(1) + " s" + (page.r.slowest_to != null ? "    T" + page.r.slowest_from + " to T" + page.r.slowest_to : "") : "" }
    }
    Repeater {
        model: 2
        Rectangle {
            readonly property int number: (index ? page.r.late_commands : page.r.retries) || 0
            visible: !page.before; x: 414 + index * 167; y: 336; width: 157; height: 120; radius: 14; color: T.panel
            Txt { x: 14; y: 6; height: 38; size: 28; bold: 600; color: parent.number ? T.hot : T.ok; text: parent.number + "" }
            Txt { x: 14; y: 42; width: 140; height: 24; size: 19; bold: 500; text: index ? "Late commands" : "Extra tries" }
            Txt { x: 14; y: 66; width: 138; size: 18; lineHeight: 0.92; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 2; text: index ? (parent.number ? "A board was too late" : "All boards are in time") : parent.number ? "A toolhead tried again" : "All worked first time" }
        }
    }
}
