import QtQuick 2.12
import "Fault.js" as F

// The left half of Home: the print that runs or has just ended, a load or unload, or the last print
Rectangle {
    id: card
    readonly property string mode: ui.restarting ? "start" : ui.busy ? "job" : ui.trial ? "test" : ui.printing ? "print" : ui.work ? "work" : ui.trialOver !== null ? "tested" : ui.result !== null ? "ended" : "last"
    readonly property bool live: mode === "print" || mode === "ended"
    readonly property var over: ui.result || ({})
    // A test shows like a print: t is the one that runs, or its result
    readonly property bool testing: mode === "test" || mode === "tested"
    readonly property var t: mode === "test" ? ui.trial : ui.trialOver || ({ percent: -1, figures: [], line: "", count: "", page: "", left: 0 })
    readonly property color testTint: mode === "test" ? (t.stopping || /^(Homing|Checking|Getting|Fetching)/.test(t.line) ? T.hot : T.ok) : t.how === "good" ? T.ok : t.how === "bad" ? T.bad : t.how === "hot" ? T.hot : T.muted
    readonly property bool failed: mode === "ended" && over.how === "error" && !over.old
    readonly property bool knows: mode === "print" || over.percent >= 0       // an old print without what we kept: no number and no bar
    readonly property color tint: hurt ? T.bad : mode === "print" ? (ui.starting || ui.firstHeat !== "" || ui.paused || ui.waiting !== "" ? T.hot : T.ok) : over.how === "error" ? T.bad : over.how === "complete" ? T.ok : T.muted
    readonly property int share: mode === "print" ? ui.percent : Math.max(0, over.percent || 0)
    // The job's step that runs now, and the one after it
    readonly property var steps: ui.jobSteps
    readonly property int stepNow: { for (var i = 0; i < steps.length; i++) if (steps[i].state === "now") return i; return -1 }
    readonly property real jobShare: ui.countShare >= 0 ? ui.countShare : ui.filamentSteps.active && ui.filamentSteps.percent != null ? ui.filamentSteps.percent / 100 : steps.length ? Math.max(0, stepNow) / steps.length : 0
    readonly property var file: mode === "ended" ? ui.fileOf(over.file) : null
    readonly property bool hurt: mode === "print" && ui.trouble !== ""      // an error paused it
    readonly property string second: mode === "print" && !ui.finishing && (ui.paused || !ui.starting) ? "pause" : ""
    function again() { ui.openFile(file) }
    readonly property real inner: width - 28
    width: 362; height: 276; radius: 14
    color: touch.pressed ? T.pressed : T.panel
    MouseArea { id: touch; anchors.fill: parent; enabled: (card.testing && card.t.page !== "") || card.mode === "print" || card.mode === "job" || card.mode === "work" || (card.mode === "ended" && !card.over.old); onClicked: if (card.testing) ui.open(card.t.page); else if (card.mode === "job" || card.mode === "work") ui.open("working"); else if (card.failed || card.hurt) card.more(); else ui.open("detail") }
    function more() { ui.open("trouble") }

    Item {
        visible: card.mode !== "job" && card.mode !== "work" && card.mode !== "start" && !card.testing
        x: 14; y: 14; width: card.inner; height: 112
        Rectangle {
            width: 116; height: 112; radius: 12; color: T.bg
            Image { id: thumb; onStatusChanged: if (status === Image.Error) ui.forgetPicture(source); anchors.fill: parent; anchors.margins: 6; fillMode: Image.PreserveAspectFit; asynchronous: true; smooth: true; sourceSize.width: 208; sourceSize.height: 200
                source: card.mode === "print" ? ui.picture : card.mode === "ended" ? card.over.picture || "" : "" }
            Image { visible: thumb.status === Image.Null || thumb.status === Image.Error; anchors.centerIn: parent; width: 52; height: 52; source: ui.fileIcon(card.mode === "print" ? ui.file : card.mode === "ended" ? card.over.file : ""); smooth: true; mipmap: true }
        }
        Column {
            visible: card.live; x: 130; y: card.knows ? 10 : 42; width: card.inner - 130
            Txt { width: card.inner - 130; height: 58; size: 54; visible: card.knows; bold: 600; text: card.share + "%" }
            Txt { width: card.inner - 130; height: 28; bold: 500; text: card.mode === "print" ? (ui.starting && !ui.leftWithStart && ui.info.estimated_time > 0 ? T.time(ui.info.estimated_time) : ui.timeLeft) : (card.over.how === "complete" ? "Took " : "Ran for ") + ((card.over.time || 0) < 60 ? "under 1 min" : T.time(card.over.time)) }
        }
        Column {
            visible: card.mode === "last"; x: 130; y: 6; width: card.inner - 130; spacing: 2
            Txt { width: card.inner - 130; size: 24; bold: 600; text: ui.listRead ? "No prints yet" : "" }
        }
    }
    Rectangle {
        visible: card.live && card.knows; x: 14; y: 140; width: card.inner; height: 8; radius: 4; color: T.line
        Rectangle { visible: card.share > 0; width: Math.max(8, card.inner * card.share / 100); height: 8; radius: 4; color: card.tint }
    }
    Txt {
        visible: card.live; x: 14; y: 154; width: card.inner - (ends.text !== "" ? ends.width + 10 : 0); height: 30; bold: 600; color: card.tint; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17
        text: card.mode === "print" ? ui.printStatus : card.over.how === "complete" ? "Complete" : card.over.how === "error" ? "Error" + (card.over.cause ? ": " + F.explain(card.over.cause, F.stops).title : "") : "Cancelled"
    }
    Item {
        visible: card.testing; x: 14; y: 14; width: card.inner; height: 170
        Txt { visible: card.t.percent >= 0; width: 150; height: 52; size: 54; bold: 600; text: Math.floor(card.t.percent) + "%" }
        Column {
            x: card.t.percent >= 99.5 ? 160 : card.t.percent >= 0 ? 130 : 0; y: 2; width: card.inner - x
            Txt { width: parent.width; height: 26; horizontalAlignment: card.t.percent >= 0 ? Text.AlignRight : Text.AlignLeft; size: card.t.percent >= 0 ? 19 : 26; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; text: card.t.count }
            Txt { width: parent.width; height: 26; horizontalAlignment: card.t.percent >= 0 ? Text.AlignRight : Text.AlignLeft; size: 19; color: T.muted; text: card.mode === "test" && card.t.left > 0 ? T.time(card.t.left) + " left" : "" }
        }
        Rectangle {
            visible: card.t.percent >= 0; y: 62; width: card.inner; height: 8; radius: 4; color: T.line
            Rectangle { visible: card.t.percent > 0; width: Math.max(8, card.inner * Math.min(100, card.t.percent) / 100); height: 8; radius: 4; color: card.testTint }
        }
        Txt { y: card.t.percent < 0 && card.t.count === "" ? 4 : 74; width: card.inner; height: card.mode === "test" && card.t.stop === "" ? 62 : 32; wrapMode: Text.WordWrap; maximumLineCount: height > 40 ? 2 : 1; verticalAlignment: height > 40 ? Text.AlignTop : Text.AlignVCenter; size: 22; bold: 600; color: card.testTint; text: card.t.stopping ? card.t.after : card.t.line }
        Txt { visible: card.mode === "tested" && !!card.t.why && card.t.how !== "good"; readonly property bool high: card.t.percent < 0 && card.t.count === ""; y: high ? 42 : 108; width: card.inner; height: high ? 122 : 56; verticalAlignment: Text.AlignTop; size: 18; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: high ? 5 : 2; text: card.t.why || "" }
        Art { x: (card.inner - 304) / 2; visible: card.mode === "test" && card.t.figures.length === 0; scale: 0.49; transformOrigin: Item.Top; y: 104; kind: ui.trialArt; going: !/^Homing/.test(card.t.line) }
        Row {
            visible: !(card.mode === "tested" && !!card.t.why && card.t.how !== "good"); y: 108
            Repeater {
                model: card.t.figures.length
                Column {
                    readonly property var pair: card.t.figures[index] || ["", ""]
                    width: card.inner / Math.max(1, card.t.figures.length)
                    Txt { width: parent.width; height: 30; size: 24; bold: 600; text: parent.pair[0] }
                    Txt { width: parent.width; height: 24; size: 18; color: T.muted; text: parent.pair[1] }
                }
            }
        }
    }
    // The printer starts again. That is the only news
    Item {
        visible: card.mode === "start"; x: 14; y: 14; width: card.inner; height: 248
        readonly property int gone: Math.max(0, Math.round(ui.clockNow - ui.downAt))
        Txt { width: card.inner - 42; height: 32; size: 23; bold: 600; color: T.timeTint; text: !ui.wasUp ? "" : parent.gone > 17 ? "Almost ready" : "About " + Math.max(5, Math.ceil((20 - parent.gone) / 5) * 5) + " s left" }
        Turn { visible: card.mode === "start"; x: (card.inner - 64) / 2; y: 122; width: 64; height: 64 }
    }
    // Homing, a head change, a calibration, or anything else that the printer does
    Txt { id: ends; visible: text !== ""; anchors.right: parent.right; anchors.rightMargin: 14; y: 154; height: 30; size: 19; color: T.timeTint; text: card.mode === "print" ? ui.finishText : "" }
    Item {
        id: job
        readonly property var w: ui.work || ({ title: "", line: "", share: -1, list: [], homing: false })
        readonly property var list: w.list
        visible: card.mode === "work"; x: 14; y: 14; width: card.inner; height: 248
        readonly property bool bare: !!w.art || !(w.list || []).length        // with a moving picture in place of the list
        readonly property real share: ui.countShare >= 0 ? ui.countShare : w.share
        readonly property bool hot: (w.heats || []).length > 0 && (w.art === "heat" || w.art === "cool")      // the picture says it all
        readonly property bool far: bare && share >= 0 && !ui.quick        // a short job shows its step, not a number
        // How far it is, as for a test
        Txt { visible: job.far; width: 130; height: 52; size: 54; bold: 600; text: Math.floor(100 * job.share) + "%" }
        Column {
            visible: job.far; x: card.inner - 180; y: 2; width: 180
            Txt { visible: text !== ""; width: 180; height: 26; horizontalAlignment: Text.AlignRight; size: 19; bold: 600; text: job.w.step || "" }
            Txt { width: 180; height: 26; horizontalAlignment: Text.AlignRight; size: 19; color: T.timeTint; text: ui.countText }
            Txt { visible: !job.w.step; width: 180; height: 26; horizontalAlignment: Text.AlignRight; size: 19; color: T.timeTint; text: ui.readyText }
        }
        Txt { visible: job.far && text !== T.wide(ui.homeTitle); y: 72; width: card.inner; height: 30; size: 22; bold: 600; color: T.hot; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; text: T.wide(job.w.line || job.w.title) }
        Txt { visible: !job.far && !job.hot && text !== T.wide(ui.homeTitle); width: card.inner - (job.bare ? 0 : 42); height: 32; size: 23; bold: 600; color: T.hot; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; text: T.wide(job.w.line || job.w.title) }
        Turn { x: card.inner - 32; y: 0; visible: card.mode === "work" && !job.bare }
        Txt { visible: !job.far; y: job.hot ? 0 : 36; width: card.inner; height: 26; horizontalAlignment: words.text !== "" ? Text.AlignRight : Text.AlignLeft; size: job.hot ? 23 : 19; bold: job.hot ? 600 : 400; color: T.timeTint; text: ui.countText }
        Txt { id: words; visible: !job.far; y: 36; width: 150; height: 26; size: 19; bold: 600; text: job.w.step || "" }
        Bar { visible: job.share >= 0; y: job.far ? 62 : job.hot ? 38 : 70; width: card.inner; height: 8; color: T.line; tint: job.w.art === "cool" ? T.timeTint : T.hot; share: job.share }
        Art { x: (card.inner - 304) / 2; visible: card.mode === "work" && job.bare; readonly property bool warms: kind === "heat" || kind === "cool"; y: job.far ? 110 : warms ? 78 : 96; scale: warms && !job.far ? 1.12 : 1; kind: job.w.art || "any"; look: job.w.homing || job.w.art === "home" ? 1 : ui.artLook; going: !job.w.still }
        Steps { visible: !job.bare; y: 90; width: card.inner; list: job.list; tall: Math.min(38, 158 / Math.max(1, job.list.length)) }
    }
    Column {
        visible: card.mode === "job"; x: 14; y: 14; width: card.inner; spacing: 10
        Txt { width: card.inner; height: 58; size: 24; bold: 600; color: T.hot; wrapMode: Text.WordWrap; maximumLineCount: 2; text: T.noHeat(T.wide(ui.jobText.replace(/,? \d+%$/, ""))) }
        Rectangle { width: card.inner; height: 8; radius: 4; color: T.line
            Rectangle { visible: card.jobShare > 0; width: Math.max(8, card.inner * Math.min(1, card.jobShare)); height: 8; radius: 4; color: T.hot } }
        Txt { width: 160; visible: text !== ""; bold: 600; text: card.stepNow >= 0 ? "Step " + (card.stepNow + 1) + " of " + card.steps.length : "" }
        Txt { width: 160; visible: text !== ""; color: T.timeTint; text: ui.countText.replace("About ", "") }
    }
    readonly property bool warms: mode === "job" && (ui.jobArt === "heat" || ui.jobArt === "cool")
    Art { visible: card.mode === "job" && !card.warms; x: 120; y: 66; scale: 0.5; kind: ui.jobArt }
    HeatHead {
        readonly property var o: head >= 0 ? ui.heads[head] || ({}) : ({})
        visible: card.warms; small: true; x: 178; y: 98; head: ui.jobHead; now: o.temperature || 0; target: o.target || 0; cools: ui.jobArt === "cool"
    }
    Row {
        x: 14; y: 190; spacing: 10
        Btn { visible: card.mode === "test" && !!card.t.stop; width: card.inner; height: 72; kind: "stop"; icon: "square"; label: card.t.stopping ? "Stopping" : "Stop"; enabled: !card.t.stopping; onTapped: ui.askStopTrial() }
        Btn { visible: card.mode === "tested"; width: (card.inner - 10) / 2; height: 72; icon: "info"; label: "Details"; enabled: card.t.page !== ""; onTapped: ui.open(card.t.page) }
        Btn { visible: card.mode === "tested"; width: (card.inner - 10) / 2; height: 72; kind: "main"; label: "OK"; onTapped: ui.trialOver = null }
        // With an error, Stop is on the error page
        Btn { visible: card.hurt; width: (card.inner - 10) / 2; height: 72; icon: "info"; label: "Details"; onTapped: card.more() }
        Btn { visible: card.second === "pause"; width: (card.inner - 10) / 2; height: 72; kind: ui.solving !== "" ? "plain" : "main"; icon: ui.paused ? "play" : "pause"; label: ui.paused ? "Resume" : "Pause"; enabled: ui.waiting === ""; onTapped: ui.pauseOrResume() }
        Btn { visible: card.mode === "print" && !card.hurt; width: card.second === "" ? card.inner : (card.inner - 10) / 2; height: 72; kind: "stop"; icon: "square"; label: "Stop"; enabled: ui.waiting === ""; onTapped: ui.askStop() }
        Btn { visible: card.mode === "job"; width: card.inner; height: 72; kind: "stop"; icon: "x"; label: ui.stopping ? "Stopping" : "Cancel"; enabled: !ui.stopping; onTapped: ui.askStopJob() }
        // After it, and when nothing runs
        Btn { visible: card.failed; width: card.inner; height: 72; kind: "main"; label: "Resolve"; onTapped: card.more() }
        Btn { visible: card.mode === "last" || (card.mode === "ended" && !card.failed); width: (card.inner - 10) / 2; height: 72; size: 20; icon: "play"; label: "Print again"; enabled: !!card.file && ui.ready; onTapped: card.again() }
        Btn { visible: card.mode === "last" || (card.mode === "ended" && !card.failed); width: (card.inner - 10) / 2; height: 72; kind: "main"; icon: "hard-drive"; label: "Files"; enabled: ui.ready; onTapped: ui.sovol(1, 17) }
    }
}
