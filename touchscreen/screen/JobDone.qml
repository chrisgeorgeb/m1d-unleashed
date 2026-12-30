import QtQuick 2.12

// The result of a load or an unload, with the next thing for the person to do. After an unload: pull the filament out,
// with a tick when the sensor shows that it is out
Item {
    id: page
    property var job: null
    readonly property bool has: job !== null
    readonly property bool load: has && job.load
    readonly property var heads: has ? job.heads : []
    readonly property var good: has ? job.good : []
    readonly property var wrong: has ? job.wrong : []
    readonly property var rest: has ? job.rest : []
    readonly property bool clean: !wrong.length && !rest.length
    readonly property bool several: heads.length > 1
    readonly property int n: heads.length ? heads[0] : 0
    readonly property var head: ui.heads[n]
    readonly property var pulls: has ? job.pulls : []
    readonly property bool waits: pulls.length > 0                  // for a person
    function tag(l) { return l.map(function(x) { return "T" + x }) }
    function list(l) { return T.names(tag(l)) }
    function isOut(x) { return !load && good.indexOf(x) >= 0 && pulls.indexOf(x) < 0 && !ui.heads[x].fed }       // T0 can be out of the toolhead, with its end still in the sensor
    readonly property bool allOut: !load && good.length > 0 && good.every(isOut)
    readonly property string trouble: wrong.slice(0, 2).map(function(x) { return (job.bad[x].indexOf("T" + x) < 0 ? "T" + x + ": " : "") + job.bad[x] }).concat(rest.length ? [list(rest) + (rest.length > 1 ? " are" : " is") + " not " + job.word] : []).join("\n")
    // Where the loose end lies
    readonly property string place: {
        var zero0 = pulls.indexOf(0) >= 0, others = pulls.some(function(x) { return x > 0 })
        return zero0 && others ? "T0 ends in the toolhead. The others end at the edge of the AFS." : zero0 ? "The end is still in the toolhead" : "The end is at the edge of the AFS"
    }

    // A load of toolheads 1 to 6 that failed: the picture shows where the filament stopped, and one button loads again
    readonly property int failed: load && wrong.length && wrong[0] > 0 ? wrong[0] : -1
    readonly property bool retries: load && wrong.length > 0 && ui.phase !== "printing"
    readonly property int split: failed >= 0 ? 482 : 512         // where the left box ends
    // What happened, and what to do: the sentences of the printer
    readonly property var says: failed < 0 ? [] : String(job.bad[failed]).replace(new RegExp("^T" + failed + ": "), "").split(/\.\s+/).map(function(x) { return x.replace(/\.$/, "") }).filter(function(x) { return x !== "" })

    // The title says the result, one time
    Txt { x: 30; y: 18; width: 600; height: 44; size: 34; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 24
        text: !page.has ? "" : !page.clean ? (page.wrong.length ? "Look at " + T.wide(page.list(page.wrong)).replace("Tool", "tool") : "Not complete")
            : (page.several ? page.heads.length + " toolheads" : "Toolhead " + page.n) + " " + page.job.word }
    Txt { x: 640; y: 18; width: 184; height: 44; size: 24; bold: 600; horizontalAlignment: Text.AlignRight; color: T.timeTint
        text: !page.has || page.job.total <= 0 ? "" : page.job.total < 90 ? T.shortTime(page.job.total) : T.time(page.job.total) }
    Txt { x: 30; y: 62; width: 794; height: 32; size: 23; bold: 600; color: page.clean && page.waits ? T.push : !page.clean ? T.muted : T.ok
        text: !page.clean ? (page.good.length ? T.wide(page.list(page.good)) + (page.good.length > 1 ? " are " : " is ") + page.job.word : "") : page.waits ? "One step left" : "Finished" }

    Rectangle {
        id: left0
        x: 30; y: 108; width: page.split - 12; height: 348; radius: 14; color: T.panel; clip: true
        Scene { visible: page.failed >= 0; x: -4; y: 6; scale: 0.94; transformOrigin: Item.TopLeft; kind: "pull"; failed: page.failed; early: page.failed >= 0 && !/toolhead|head/i.test(page.says[0] || "") && /feeder|\bAFS\b|spool|selector/i.test(page.says[0] || ""); going: visible }
        // The spool of one toolhead, with its filament
        Item {
            visible: !page.several && page.failed < 0; y: 0; width: 500; height: 190
            // Loaded: the toolhead, with the filament in it
            Head2 { visible: page.load && page.clean; k: 1.2; x: 51.4; y: 28 }
            HeadWork { visible: page.load && page.clean; x: -153; tone: page.head.color || T.hot; going: false }
            Spool { visible: !(page.load && page.clean); x: 30; y: 28; width: 134; full: true; share: ui.shareOf(page.n); filament: page.head.color }
            Txt { x: 196; y: page.load ? 58 : 30; width: 284; height: 40; size: 30; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 20; text: [page.head.maker || "", page.head.type].join(" ").trim() }
            Txt { visible: text !== ""; x: 196; y: page.load ? 98 : 70; width: 284; height: 30; size: 22; color: T.muted; text: ui.gramsOf(page.n) }
            // The way of the loose end: from the spool to the edge of the AFS, or of the sensor of toolhead 0
            Item {
                visible: page.waits; x: 196; y: 112; width: 284; height: 46
                Rectangle { x: 196; width: 88; height: 46; radius: 8; color: T.hollow; border.width: 2; border.color: T.frame }
                Txt { x: 196; width: 88; height: 46; size: page.n ? 19 : 17; bold: 600; horizontalAlignment: Text.AlignHCenter; color: T.muted; text: page.n === 0 ? "Toolhead" : "AFS" }
                Rectangle {
                    visible: page.waits; y: 17; width: 196; height: 12; color: page.head.color; border.width: 1; border.color: T.frame; clip: true
                    Repeater { model: page.waits ? 10 : 0; Rectangle { x: index * 24 - 24 + 24 - pull.tick; y: 1; width: 10; height: 10; color: T.marks(page.head.color) } }
                }
            }
        }
        // Several: every spool, with a sign for what is left to do
        Row {
            visible: page.several && page.failed < 0; x: (500 - width) / 2; y: 26; spacing: 0
            Repeater {
                model: page.several ? page.heads.length : 0
                Item {
                    readonly property int m: page.heads[index] === undefined ? 0 : page.heads[index]
                    readonly property bool pull0: page.pulls.indexOf(m) >= 0
                    readonly property bool fault: page.wrong.indexOf(m) >= 0
                    readonly property bool gone: page.isOut(m)
                    width: Math.min(110, 476 / page.heads.length); height: 150
                    Spool { width: Math.min(58, parent.width - 12); x: (parent.width - width) / 2; y: 4 + (54 - height) / 2; full: true; share: ui.shareOf(parent.m); filament: ui.heads[parent.m].color }
                    Txt { y: 64; width: parent.width; height: 30; size: 21; bold: 600; horizontalAlignment: Text.AlignHCenter; text: "T" + parent.m }
                    Txt { visible: page.load && page.clean; y: 92; width: parent.width; height: 26; size: 18; horizontalAlignment: Text.AlignHCenter; color: T.muted; text: ui.heads[parent.m].type }
                    Image { visible: parent.fault || parent.pull0 || parent.gone; x: (parent.width - 28) / 2; y: 100; width: 28; height: 28; smooth: true; mipmap: true
                        source: parent.fault ? T.icon("x") : parent.pull0 ? "icons/pull-p" + (T.lit ? "d" : "") + ".png" : T.okIcon }
                }
            }
        }
        Rectangle { visible: page.failed < 0; x: 24; y: 190; width: 452; height: 1; color: T.line }
        Txt { visible: page.failed >= 0; x: 20; y: 236; width: parent.width - 40; height: 34; size: 21; bold: 600; color: T.bad; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16; text: page.failed < 0 ? "" : (page.several ? "T" + page.failed + ": " : "") + (page.says[0] || "") }
        Txt { visible: page.failed >= 0; x: 20; y: 270; width: parent.width - 40; height: 68; size: 20; wrapMode: Text.WordWrap; maximumLineCount: 3; lineHeight: 0.95; verticalAlignment: Text.AlignTop
            text: page.failed < 0 ? "" : page.says.slice(1).join(". ") + (page.wrong.length > 1 ? (page.says.length > 1 ? ". " : "") + page.list(page.wrong.slice(1)) + " also did not load" : "") }
        // The next thing to do, large
        Txt { visible: !page.clean && page.failed < 0; x: 24; y: page.waits ? 194 : 200; width: 452; height: page.waits ? 62 : 136; size: page.waits ? 19 : 22; bold: 600; color: T.bad; wrapMode: Text.WordWrap; maximumLineCount: page.waits ? 2 : 4; text: page.trouble === "" ? "" : T.wide(page.trouble) }
        Item {
            readonly property bool low: !page.clean
            visible: page.waits || page.clean; x: 24; y: low ? 254 : 206; width: 452; height: low ? 90 : 130
            Image { id: sign; y: (parent.height - height) / 2; width: parent.low ? 44 : 64; height: width; visible: page.waits || page.allOut || page.load; source: page.waits ? "icons/pull-p" + (T.lit ? "d" : "") + ".png" : T.okIcon; smooth: true; mipmap: true }
            Txt { id: say; x: sign.visible ? sign.width + 18 : 0; y: page.waits ? (parent.height - 90) / 2 + (parent.low ? 4 : 0) : (parent.height - 44) / 2; width: 452 - x; height: 44; size: 30; bold: 600; color: page.waits ? T.push : page.allOut || page.load ? T.ok : T.muted; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 20
                text: page.waits ? (page.pulls.length > 1 ? "Pull the filaments out" : page.several ? "Pull T" + page.pulls[0] + "'s filament out" : "Pull the filament out") : page.load ? (ui.phase === "paused" ? "Ready to continue" : "Ready to print") : !page.allOut ? (page.n === 0 ? (ui.heads[0].inTool ? "New filament is in the toolhead" : "The end is in the sensor") : "The end is in the AFS") : page.several ? "All filaments are out" : "The filament is out" }
            Txt { visible: page.waits; x: say.x; y: say.y + 42; width: say.width; height: 50; size: 19; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 2; lineHeight: 0.9; verticalAlignment: Text.AlignTop; text: page.place }
        }
    }
    // The marks on the loose end move to the spool, only while it can be seen
    Clock { id: pull; property real tick: 0; on: page.visible && page.waits && !page.several; onMoved: tick = (tick + 20 * seconds) % 24 }

    Rectangle {
        x: page.split + 30; y: 108; width: 824 - x; height: 236; radius: 14; color: T.panel
        Steps { id: past; size: 18; visible: page.has && page.heads.length === 1 && page.job.steps.length > 0; x: 16; y: 8; width: parent.width - 30; tall: Math.min(52, 220 / Math.max(1, list.length))
            list: page.has ? page.job.withHand(page.job.steps.map(function(o) { return { name: o.name, state: page.clean || o.state === "done" ? "done" : "", side: o.side !== "Now" ? o.side : page.clean && o.secs ? T.shortTime(o.secs) : "" } }), !page.clean ? "" : page.waits ? "you" : page.allOut ? "done" : "") : [] }
        JobList { visible: !past.visible; x: 16; y: 8; wide: parent.width - 32; job: page.job }
    }
    // In a paused print a good load has Resume beside OK
    readonly property bool goesOn: load && clean && ui.paused && !ui.busy
    Btn { x: page.split + 30; y: 360; width: page.goesOn ? 92 : page.retries ? 106 : 282; height: 96; size: page.goesOn || page.retries ? 24 : 28; kind: page.goesOn || page.retries ? "plain" : "main"; label: page.clean ? "OK" : "Close"; onTapped: page.job.ok() }
    Btn { visible: page.goesOn; x: 644; y: 360; width: 180; height: 96; size: 26; kind: "main"; icon: "play"; label: "Resume"; enabled: ui.waiting === ""; onTapped: { page.job.ok(); ui.pauseOrResume() } }
    MouseArea { visible: again.visible && !again.enabled && again.why !== ""; anchors.fill: again; onClicked: ui.tell(again.why) }
    Btn {
        id: again
        readonly property var stuck: page.wrong.filter(function(x) { return !ui.canLoad(x) })
        visible: page.retries; x: page.split + 146; y: 360; width: 824 - x; height: 96; size: 22; kind: "main"; icon: "toolhead-load"; iconWidth: 16
        label: page.wrong.length > 1 ? "Load " + page.wrong.length + " again" : "Load T" + (page.wrong.length ? page.wrong[0] : 0) + " again"
        enabled: stuck.length === 0 && !ui.busy; why: stuck.length ? ui.loadWhy(stuck[0]) : ""
        onTapped: { var l = page.wrong.slice(); page.job.ok(); ui.askLoad(l) }
    }
}
