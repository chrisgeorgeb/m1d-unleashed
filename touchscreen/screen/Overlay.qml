import QtQuick 2.12

// A calibration or a test covers the whole screen, also if the console started it. It has one button, Cancel.
// The tests that change heads have the emergency stop too. The result stays until OK.
Rectangle {
    id: over
    readonly property var now: ui.full
    readonly property bool on: now !== null
    readonly property var o: now || ui.fullEnd || ({ title: "", line: "", list: [], figures: [], how: "", why: "", percent: -1 })
    readonly property bool prints: ui.printing      // a print that starts is more important than an old result
    onDoneChanged: if (done) hill.restart()
    onPrintsChanged: if (prints) ui.fullEnd = null
    readonly property bool done: !on && ui.fullEnd !== null && !prints
    // One step is no list: then two values show in its place
    readonly property var list: (o.list || []).length > 1 ? o.list : []
    readonly property bool short0: ui.quick && ui.full !== null && ui.countAll > 0      // a short job: no number
    readonly property real percent: !on || o.you || o.waits === true ? -1 : o.percent >= 0 && !(o.left <= 0 && o.percent === 0) ? o.percent : ui.countShare >= 0 ? 100 * ui.countShare : o.percent === undefined ? -1 : o.percent
    readonly property var figures: (o.figures || []).length ? o.figures : on && !guide && (o.list || []).length === 1 ? [[ui.degrees(ui.bedNow, ui.bed.target, "bed"), "Bed"], [ui.heat(ui.heads[0]), "Toolhead 0"]] : []
    // What a job made better, for each part: { name, less: percent, or null if nothing was measured }
    readonly property var parts: done && o.parts ? o.parts : []
    // A scan shows its map, a run of several bed temperatures shows a result for each
    readonly property var map: done && o.map ? o.map : []
    readonly property var temps: done && o.grid ? o.grid : []
    readonly property bool cards4: on && o.first === true && list.length > 0         // the First Test: FirstCards.qml
    readonly property var boxes: on ? o.boxes || [] : []
    readonly property var speeds: done && o.speeds ? o.speeds : null
    readonly property var changes: done && o.changes ? o.changes : null
    readonly property bool own: speeds !== null || changes !== null      // a result with a page of its own
    readonly property bool side: !own && (list.length > 0 || figures.length > 0)
    // A result has no number and no bar below its box: the box goes down to the lower edge of OK.
    // Without anything at the right it is wide, and OK is as wide
    readonly property bool flat: done && !side && parts.length === 0 && (temps.length === 0 || !o.why)
    readonly property int deep: done && side && !logs && !offers ? 348 : 236
    readonly property var values: done && !own ? o.values || [] : []       // what the tests found: ValueRow.qml
    readonly property color tint: o.how === "good" ? T.ok : o.how === "bad" ? T.bad : o.how === "hot" ? T.hot : T.muted
    function up(x) { x = String(x || ""); return x.charAt(0).toUpperCase() + x.slice(1) }
    function ok() { var e = ui.fullEnd; ui.fullEnd = null; if (e && e.leave) e.leave(); if (e && (e.how !== "good" || e.more) && e.page) ui.open(e.page) }
    visible: on || done
    color: T.bg
    MouseArea { anchors.fill: parent }
    Txt { x: 30; y: 18; width: 540; height: 44; size: 34; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 24; text: T.wide(over.o.title) }
    Txt { x: 30; y: 62; width: over.own ? 794 : 540; height: 32; size: 23; bold: 600; color: over.done ? over.tint : over.o.you ? T.push : T.hot; text: over.on && over.o.stopping ? over.o.after : over.up(T.wide(over.o.line)) }
    EStop { visible: over.on && over.o.risky === true; x: 610; y: 18 }
    Rectangle {
        visible: !over.cards4 && over.parts.length === 0 && over.temps.length === 0 && !over.own; x: 30; y: 108; width: over.side ? 500 : 794; height: over.deep; radius: 14; color: T.panel
        Art { visible: over.on && !scene.has; anchors.horizontalCenter: parent.horizontalCenter; y: over.tells ? 16 : 49; scale: over.tells ? 1.05 : 1.55; kind: over.o.art || "wait"; look: over.o.id === "job" && over.o.art !== "home" ? ui.artLook : 1; nth: over.o.nth === undefined ? -1 : over.o.nth; going: !over.o.still }
        Scene {
            id: scene
            visible: over.on && has; x: over.boxes.length ? 156 - width / 2 : (parent.width - width) / 2; y: over.boxes.length ? -28 : over.tells ? -36 : 0; scale: over.boxes.length ? 0.6 : over.tells ? 0.66 : 1
            kind: over.o.id !== "job" && over.o.art === "x0" ? "home" : over.o.art || "any"; nth: over.o.nth === undefined ? -1 : over.o.nth; going: !over.o.still
        }
        Txt { visible: over.tells; x: over.boxes.length ? 14 : 22; y: 160; width: over.boxes.length ? 284 : parent.width - 44; height: over.boxes.length ? 66 : 72; size: over.boxes.length ? 19 : 21; fontSizeMode: Text.Fit; minimumPixelSize: 18; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; maximumLineCount: 3; text: !over.tells ? "" : !over.guide ? T.wide(over.o.about) : T.wide(over.o.text + (over.o.heats ? " Now " + ui.heat(ui.heads[0]) : "")) }
        StepBoxes { visible: over.boxes.length > 0; x: 312; y: 12; width: 176; columns: 1; tall: (212 - 6 * (over.boxes.length - 1)) / Math.max(1, over.boxes.length); values: true; beside: true; list: over.boxes }
        Heights { id: scanned; visible: over.map.length > 1; rows: over.map; anchors.fill: parent
            Mesh3D { id: hill; x: 6; y: 6; width: 488; height: over.o.why ? 270 : 336; largest: 1.05; page: scanned.known ? scanned : null; onLarger: ui.meshFull.show(scanned, hill) }
            Txt { x: 22; y: 280; width: 456; height: 60; size: 20; wrapMode: Text.WordWrap; maximumLineCount: 2; horizontalAlignment: Text.AlignHCenter; color: over.o.how === "bad" ? T.bad : T.text; text: T.wide(over.o.why || "") }
        }
        Column {
            visible: over.done && over.map.length < 2; width: parent.width - 60; x: 30; y: (parent.height - 78 * over.values.length - height) / 2; spacing: over.values.length ? 6 : 14
            readonly property int big: over.values.length === 0 ? 84 : over.logs ? 40 : 64
            Image { visible: !(over.logs && over.values.length > 1); x: (parent.width - width) / 2; width: parent.big; height: width; source: !over.done ? "" : over.o.how === "good" ? T.okIcon : over.o.how === "bad" ? T.icon("x") : over.o.how === "" ? T.icon("minus") : "icons/triangle-alert" + (T.lit ? "-od" : "-o") + ".png"; smooth: true; mipmap: true }
            Txt { width: parent.width; size: 23; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; maximumLineCount: 4; fontSizeMode: Text.Fit; minimumPixelSize: 18; height: Math.min(implicitHeight, over.logs && over.values.length > 1 ? 66 : 112); text: T.wide(over.o.why || "") }
        }
        Column {
            x: 12; anchors.bottom: parent.bottom; anchors.bottomMargin: 12; spacing: 8
            Repeater { model: over.values.length; ValueRow { width: over.side ? 476 : 770; kind: over.values[index] || "" } }
        }
    }
    Rectangle {
        visible: !over.cards4 && over.side && over.parts.length === 0; x: 542; y: 108; width: 282; height: 236; radius: 14; color: T.panel
        Steps { visible: over.list.length > 0; x: 16; y: 8; width: 252; tall: Math.min(52, 220 / Math.max(1, over.list.length)); list: over.list }
        Column {
            visible: over.list.length === 0; x: 22; y: 16; spacing: 8
            Repeater {
                model: over.figures.length
                Column {
                    readonly property var f: over.figures[index] || ["", ""]
                    Txt { height: 38; size: 32; bold: 600; text: parent.f[0] }
                    Txt { height: 24; size: 19; color: T.muted; text: parent.f[1] }
                }
            }
        }
    }
    Loader { x: 30; y: 108; width: 794; height: 230; active: over.cards4; source: active ? "FirstCards.qml" : ""; onLoaded: item.room = 794 }
    TempGrid { visible: over.temps.length > 0; x: 30; y: 108; width: 794; columns: 4; tallness: Math.min(74, (236 - 8 * (Math.ceil(over.temps.length / 4) - 1)) / Math.max(1, Math.ceil(over.temps.length / 4))); list: over.temps }
    Txt { visible: over.temps.length > 0; x: 30; y: 360; width: 490; height: 96; size: 22; wrapMode: Text.WordWrap; maximumLineCount: 3; verticalAlignment: Text.AlignTop; color: over.o.how === "bad" ? T.bad : T.text; text: T.wide(over.o.why || "") }
    // The result of the motors: how much vibration is gone, and a picture of it before and after
    Row {
        id: cards
        property real t: 0
        visible: over.parts.length > 0; x: 30; y: 108; spacing: 10
        Clock { on: cards.visible; onMoved: cards.t += seconds }
        Repeater {
            model: over.parts.length
            Rectangle {
                id: card
                readonly property var p: over.parts[index] || ({ name: "", less: null })
                readonly property bool better: p.less !== null && p.less >= 1
                width: (794 - 10 * (over.parts.length - 1)) / over.parts.length; height: 236; radius: 14; color: T.panel
                Txt { x: 18; y: 10; width: parent.width - 36; height: 30; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; text: T.wide(card.p.name) }
                Txt { x: 18; y: 40; height: 54; size: card.better ? 48 : 28; bold: 600; color: card.better ? T.ok : T.text; text: card.better ? card.p.less + "%" : card.p.less === null ? "Not measured" : "No change" }
                Txt { visible: card.better; x: 128; y: 44; width: parent.width - 140; height: 50; size: 19; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 2; lineHeight: 0.9; text: card.width > 300 ? "less vibration" : "less\nvibration" }
                Repeater {
                    model: 22
                    Rectangle {
                        readonly property bool after: index > 10
                        readonly property real big: 10 + 58 * Math.abs(Math.sin(index * 0.95 + cards.t * 6))
                        x: 18 + index * (card.width - 40) / 22 + (after ? 6 : 0); width: 5; radius: 2; color: after && card.better ? T.ok : T.hot
                        height: after && card.better ? Math.max(4, big * (1 - card.p.less / 100)) : big; y: 152 - height / 2
                    }
                }
                Txt { x: 18; y: 196; width: card.width / 2 - 20; height: 28; size: 19; color: T.muted; text: over.o.check ? "Cancellation off" : "Before" }
                Txt { x: card.width / 2 + 6; y: 196; width: card.width / 2 - 20; height: 28; size: 19; color: T.muted; text: over.o.check ? "Cancellation on" : "Now" }
            }
        }
    }
    Txt { visible: over.parts.length > 0; x: 30; y: 360; width: 490; height: 60; size: 22; wrapMode: Text.WordWrap; maximumLineCount: 2; text: T.wide(over.o.why || "") }
    Txt { visible: over.parts.length > 0 && over.o.took > 0; x: 30; y: 424; width: 490; height: 30; size: 20; bold: 600; color: T.timeTint; text: "Took " + (over.o.took < 90 ? T.shortTime(over.o.took || 0) : T.time(over.o.took || 0)) }
    Times {
        visible: over.on && over.buttons.length === 0; x: 30; y: 360; width: 500; big: over.percent >= 0 && !over.short0 ? Math.floor(over.percent) + "%" : ""
        note: / 1 of 1$/.test(over.o.step) ? "" : over.o.step || ""; rest: over.o.you || over.o.waits === true || over.o.stopping ? "" : ui.countText; ends: over.o.you || over.o.waits === true || over.o.stopping ? "" : ui.readyText
    }
    Bar { visible: over.on && over.percent >= 0; x: 30; y: 434; width: 500; height: 14; share: over.percent / 100 }
    // A guide: what to do now, and the button for the next step
    readonly property bool guide: on && o.guide === true
    readonly property bool tells: guide || (on && !!o.about)      // words under a smaller picture
    readonly property var buttons: guide ? o.buttons : []
    readonly property bool three: buttons.length > 1       // Cancel, a second choice in grey, and the main one at the right
    readonly property int wide: three ? 256 : 282
    Txt { visible: over.guide && over.buttons.length === 1; x: 30; y: 360; width: 210; height: 96; size: 22; color: T.muted; text: over.o.step || "" }
    Btn { visible: over.buttons.length > 0; x: 824 - over.wide; y: 360; width: over.wide; height: 96; size: over.three ? 24 : 28; kind: "main"; label: over.buttons.length ? over.buttons[0][1] : ""; onTapped: over.o.press(over.buttons[0][0]) }
    Btn { visible: over.three; x: 299; y: 360; width: over.wide; height: 96; size: 24; label: over.three ? over.buttons[1][1] : ""; onTapped: over.o.press(over.buttons[1][0]) }
    Btn {
        visible: over.on; x: over.three ? 30 : over.buttons.length ? 248 : 542; y: 360; width: over.wide; height: 96; size: 28; kind: over.guide ? "cancel" : over.o.risky === true ? "plain" : "stop"; icon: "x"       // red is only for the emergency stop, where there is one
        label: ui.halting ? "Stopping" : over.o.stopping ? "Stopping" : "Cancel"; enabled: !over.o.stopping && !ui.halting && !!over.o.cancel; onTapped: over.o.cancel()
    }
    // Something failed: its logs can go to us
    readonly property bool logs: done && ui.hasLogs && o.how === "bad" && parts.length === 0 && temps.length === 0
    Btn { visible: over.logs; x: 30; y: 360; width: over.flat ? 392 : 500; height: 96; size: 24; icon: "arrow-up-from-line"; label: "Send Logs"; sub: "Helps to find the cause"; onTapped: { over.ok(); ui.open("sendlogs") } }
    ChangeResult { visible: over.changes !== null; x: 30; y: 108; r: over.changes || ({}); onClose: ui.fullEnd = null; onNext: { var n = longer ? 500 : r.count || 50; ui.fullEnd = null; ui.testCount = n; ui.testNew = true; ui.open("torture") } }
    SpeedResult { visible: over.speeds !== null; x: 30; y: 108; r: over.speeds || ({}); used: ui.fastestUsed; advised: ui.fastestIsFast ? "Fast" : "Custom"
        onClose: ui.fullEnd = null
        onNext: if (used) { ui.fullEnd = null; ui.testNew = true; ui.open("torture") } else ui.useFastest() }
    // The selector test found a faster speed
    readonly property bool offers: done && o.offer === true && ui.selectorBetter && !logs
    Btn { visible: over.offers; x: 30; y: 360; width: over.flat ? 502 : 500; height: 96; size: 28; kind: "main"; icon: "check"; label: "Use " + Math.round(ui.selectorFound) + " mm/s"; onTapped: { ui.useSelector(); over.ok() } }
    Btn { visible: over.done && !over.own; x: over.offers ? 542 : !over.flat ? 542 : over.logs ? 432 : 30; y: 360; width: over.offers || !over.flat ? 282 : over.logs ? 392 : 794; height: 96; size: 28; kind: over.offers ? "plain" : "main"; label: over.offers ? "Not now" : "OK"; onTapped: over.ok() }
}
