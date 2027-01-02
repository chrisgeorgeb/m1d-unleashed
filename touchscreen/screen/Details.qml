import QtQuick 2.12

Item {
    id: page
    readonly property var over: ui.printing ? null : ui.ended       // a print that has just ended
    readonly property string how: over ? over.how : ""
    readonly property bool shows: over !== null && picture.source != ""      // after it: the picture takes the place of the steps
    // While it prints: how far, what comes next and the filament. The steps are there at the start, at the end, and after a touch
    readonly property bool ahead: over === null && ui.printing && !ui.starting && !ui.finishing && !ui.pausedInStart && ui.firstHeat === "" && !looks
    property bool looks: false
    readonly property int share: over ? over.percent : ui.percent
    // A touch on a value changes it, except during the start steps, which set their own
    readonly property bool tunes: over === null && ui.ready && ui.printing && !ui.starting && !ui.finishing
    readonly property int fanSide: ui.activeHead === 0 ? 0 : 1       // while it fetches one: the fan of T1 to T6
    readonly property real blows: ui.blower(fanSide).run
    readonly property color tint: how === "complete" ? T.ok : how === "error" || ui.trouble !== "" ? T.bad : how !== "" ? T.muted : ui.paused || ui.waiting !== "" || ui.starting || ui.firstHeat !== "" ? T.hot : T.ok
    readonly property string status: how === "complete" ? "Complete" : how === "error" ? "Error" : how !== "" ? "Cancelled" : ui.trouble !== "" ? "Error" : ui.printStatus
    readonly property var file: ui.info.thumbnails ? ui.jobPicture({ filename: ui.file, exists: true, metadata: ui.info }) : ""
    // What the nozzle does now: its way as the printer calculates it, and the plastic of the last seconds (Main.qml flowRate).
    // The filament is 1.75 mm thick, so 1 mm of it is 2.405 mm\u00b3. A pull back is no flow
    readonly property var motion: ui.s.motion_report || ({})
    readonly property bool moves: over === null && motion.live_velocity !== undefined
    readonly property string pace: moves ? Math.round(motion.live_velocity) + " mm/s" : over ? "Not known" : ""
    readonly property string flows: moves ? Math.max(0, ui.flowRate).toFixed(1) + " mm\u00b3/s" : over ? "Not known" : ""
    // The filament of the whole print, from the end of the file: grams, and how many of them one mm is.
    // The printer counts the mm that it used, with the filament of the print start. So it can be a little more in the end
    property var slice: null        // { path, grams, each }
    readonly property string path: over ? String(over.file || "") : ui.file
    function weigh() {
        if (!visible || path === "" || (slice && slice.path === path)) return
        var p = path; slice = { path: p, grams: 0, each: 0 }
        ui.readNeeds(p, function(n) {
            if (!n || !page.slice || page.slice.path !== p) return
            var g = n.grams.reduce(function(a, b) { return a + b }, 0), l = n.mm.reduce(function(a, b) { return a + b }, 0)
            page.slice = { path: p, grams: g, each: l > 0 ? g / l : 0 }
        })
    }
    onPathChanged: weigh()
    onVisibleChanged: { looks = false; if (visible) weigh(); else if (slice && !slice.grams) slice = null }
    readonly property real used: slice && slice.each > 0 && (over === null || ui.stats.filename === over.file) ? Math.max(0, ui.stats.filament_used || 0) * slice.each : -1
    readonly property string filament: !slice || !slice.grams ? "Not known" : used < 0 ? Math.round(slice.grams) + " g" : over ? Math.round(used) + " g" : Math.round(used) + " of " + Math.round(Math.max(used, slice.grams)) + " g"
    Item {
        width: parent.width; height: 70
        Btn { icon: "chevron-left"; width: 70; onTapped: ui.back() }
        Title { back: true; text: "Print Details" }
        Row {
            anchors.right: parent.right; spacing: 8
            Btn { visible: ui.printing && !ui.finishing && !ui.chamberWaits; icon: "sliders-horizontal"; label: "Adjust"; onTapped: ui.open("adjust") }
            Btn {
                visible: ui.printing && !ui.finishing && (ui.paused || !ui.starting)     // a pause can't act during the start steps
                kind: "main"; icon: ui.paused ? "play" : "pause"
                label: ui.waiting !== "" ? ui.waiting : ui.paused ? "Resume" : "Pause"; size: 20
                enabled: ui.waiting === ""
                onTapped: ui.pauseOrResume()
            }
            Btn { visible: ui.chamberWaits; kind: "main"; icon: "play"; label: ui.skipsHeat ? "Starting" : "Start Now"; size: 20; enabled: ui.waiting === "" && !ui.skipsHeat; onTapped: ui.skipHeat() }
            Btn { readonly property var file: page.over ? ui.fileOf(page.over.file) : null; visible: page.over !== null && !!file && page.how !== "error"; icon: "play"; label: "Print again"; enabled: ui.ready && !ui.printing; onTapped: ui.openFile(file) }
            Btn { visible: page.over !== null && page.how !== "error"; kind: "main"; icon: "hard-drive"; label: "Files"; enabled: ui.ready; onTapped: ui.sovol(1, 17) }
            Btn { visible: ui.printing; kind: "stop"; icon: "square"; label: "Stop"; size: 20; enabled: ui.waiting === ""; onTapped: ui.askStop() }
        }
    }
    Rectangle {                     // after the start: the file
        visible: page.shows; y: 80; width: 300; height: 376; radius: 14; color: T.panel
        Rectangle {
            x: 12; y: 12; width: 276; height: name.lineCount > 1 ? 190 : 214; radius: 10; color: T.bg; clip: true
            Image { id: picture; anchors.centerIn: parent; width: 260; height: parent.height - 12; fillMode: Image.PreserveAspectFit; asynchronous: true; smooth: true; mipmap: true
                source: page.over ? page.over.picture || "" : ""
                onStatusChanged: if (status === Image.Error) ui.forgetPicture(source) }
        }
        Txt { id: name; x: 16; y: lineCount > 1 ? 208 : 236; width: 268; size: 21; bold: 600; wrapMode: Text.Wrap; maximumLineCount: 2; lineHeight: 1; text: page.over ? page.over.name : "" }
        Txt { x: 16; y: 266; width: 150; height: 44; size: 34; bold: 600; text: page.share + "%" }
        Txt { x: 130; y: 270; width: 154; height: 40; size: 20; bold: 600; horizontalAlignment: Text.AlignRight; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; color: page.tint; text: page.status }
        Rectangle { x: 16; y: 316; width: 268; height: 8; radius: 4; color: T.line
            Rectangle { visible: page.share > 0; width: Math.max(8, 268 * page.share / 100); height: 8; radius: 4; color: page.tint } }
    }
    PrintNext { visible: page.ahead; y: 80; width: 300; height: 376; source: page.file; tint: page.tint; status: page.status; onSteps: page.looks = true }
    Rectangle {                     // every step, with how long it took
        visible: !page.shows && !page.ahead; y: 80; width: 300; height: 376; radius: 14; color: T.panel; clip: true
        ListView {
            id: list
            anchors.fill: parent; anchors.margins: 14; anchors.bottomMargin: page.looks && page.over === null && !ui.starting && !ui.finishing ? 82 : 14
            model: page.over && page.over.stages ? page.over.stages : ui.stages
            boundsBehavior: Flickable.StopAtBounds
            readonly property real each: count > 8 ? Math.max(34, Math.floor(height / count)) : 42       // nine steps fit too
            readonly property int at: ui.stageNow
            onAtChanged: positionViewAtIndex(Math.max(0, at), ListView.Contain)
            onCountChanged: positionViewAtIndex(Math.max(0, at), ListView.Contain)
            onVisibleChanged: if (visible) positionViewAtIndex(Math.max(0, ui.stageNow), ListView.Contain)
            delegate: Item {
                width: list.width; height: list.each
                readonly property bool now: modelData.state === "now"
                Image { visible: modelData.state === "done"; anchors.verticalCenter: parent.verticalCenter; width: 24; height: 24; source: T.okIcon; smooth: true; mipmap: true }
                Rectangle {
                    visible: modelData.state !== "done"; x: 3; anchors.verticalCenter: parent.verticalCenter; width: 18; height: 18; radius: 9
                    color: parent.now ? T.hot : "transparent"
                    border.width: 2; border.color: parent.now ? T.hot : modelData.state === "ended" ? (page.how === "error" ? T.bad : T.text) : T.line
                }
                Txt {
                    x: 36; height: list.each; width: side.x - 44
                    text: T.action(modelData.name).replace(/^(Heating the bed) and cleaning .*$/, "$1"); fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16; bold: parent.now || modelData.state === "ended" ? 600 : 400
                    color: parent.now || modelData.state === "ended" ? T.text : T.muted
                }
                Txt { id: side; anchors.right: parent.right; height: list.each; size: 19; color: /^\d/.test(String(modelData.side)) ? T.timeTint : T.muted; text: modelData.side && modelData.side !== "Now" ? modelData.side : "" }
            }
        }
    }
    Btn { visible: page.looks && page.over === null && !ui.starting && !ui.finishing; x: 14; y: 382; width: 272; height: 60; icon: "chevron-left"; label: "Progress"; onTapped: page.looks = false }
    Rectangle {
        x: 310; y: 80; width: page.over ? 428 : 252; height: 100; radius: 14; color: nowArea.pressed ? T.pressed : T.panel
        readonly property int head: ui.activeHead
        Txt { x: 16; y: 10; size: 19; color: T.muted; text: page.over ? "Result" : "Now" }
        Txt {
            x: 16; y: 34; width: parent.width - (parent.heats ? 50 : 32); height: 30; size: 22; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16
            color: ui.trouble !== "" ? T.bad : ui.paused ? T.hot : T.text; text: page.over ? (page.how === "complete" ? "The print is complete" : page.how === "error" ? "The print stopped with an error" : "The print was cancelled") : !ui.starting && !ui.paused && ui.waiting === "" ? T.wide(T.action(ui.now).replace(/^(Printing.*), layer .*$/i, "$1")) : T.wide(ui.printStatus)
        }
        Txt { visible: ui.watchNote !== ""; x: 16; y: 64; width: parent.width - 44; height: 28; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; color: T.hot; text: ui.watchNote }
        Txt { x: 16; y: 64; width: parent.width - 44; height: 28; visible: parent.head >= 0 && ui.watchNote === "" && !ui.chamberWaits; color: visible ? ui.warmth("T" + parent.head, ui.heads[parent.head].target, T.muted) : T.muted; text: visible ? "Toolhead " + parent.head + "    " + ui.heat(ui.heads[parent.head]) : "" }
        Txt { visible: ui.chamberWaits && ui.watchNote === ""; x: 16; y: 64; width: parent.width - 44; height: 28; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; color: T.hot
              text: ui.chamberNow + (ui.chamberHeat.seconds_left > 0 ? "    " + ui.about(ui.chamberHeat.seconds_left) : "") }
        readonly property bool faulty: ui.trouble !== "" || page.how === "error"
        readonly property bool heats: page.tunes && head >= 0 && !faulty
        Image { visible: parent.heats; anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; width: 24; height: 24; source: visible ? T.icon("chevron-right-m") : ""; smooth: true; mipmap: true }
        MouseArea { id: nowArea; anchors.fill: parent; enabled: parent.faulty || parent.heats; onClicked: parent.faulty ? ui.open("trouble") : ui.askHead(parent.head) }
    }
    Btn {                           // the same tile as on Home
        visible: page.over === null; x: 572; y: 80; width: 166; height: 100
        kind: "tile"; icon: "heater"; label: "Bed"; sub: ui.degrees(ui.bedNow, ui.bed.target, "bed"); subColor: ui.warmth("bed", ui.bed.target, T.muted)
        heats: ui.isHeating("bed", ui.bed.target); runs: ui.isWarm("bed", ui.bed.target); cools: ui.isCooling("bed", ui.bed.target); opens: page.tunes
        onTapped: if (page.tunes) ui.askBed()
    }
    MouseArea { x: 310; y: 70; width: 428; height: 24 }     // a finger that lands just below Adjust, Pause or Stop does nothing
    // Two panels with facts, not a box for each: what happens now, and how far it is
    Rectangle {
        visible: page.over === null; x: 310; y: 190; width: 428; height: 88; radius: 14; color: T.panel
        Row {
            x: 12; y: 14
            Repeater {
                model: page.over ? [] : [["Speed", page.pace], ["Flow rate", page.flows], ["Filament used", page.filament]]
                Item {              // in line with the three columns below
                    width: 146; height: 62
                    Txt { width: 112; height: 24; size: 18; color: T.muted; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; text: modelData[0] }
                    Txt { y: 27; width: 112; height: 30; size: 22; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; text: modelData[1] }
                }
            }
        }
    }
    // During a print: three columns, each a card with two values. After it: one card
    Repeater { model: page.over ? 0 : 3; Rectangle { x: 310 + index * 146; y: 288; width: 136; height: 168; radius: 14; color: T.panel } }
    Rectangle {
        x: 310; y: page.over ? 190 : 288; width: 428; height: 168; radius: 14; color: page.over ? T.panel : "transparent"
        Grid {
            x: page.over ? 16 : 12; y: 14; columns: 3; rowSpacing: 14
            Repeater {
                model: page.over ? [
                    ["Layer", page.over.part || "Not known"],
                    [page.how === "complete" ? "Took" : "Ran for", T.time(page.over.time || 0)],
                    ["Filament used", page.filament],
                    ["Bed", ui.degrees(ui.bedNow, ui.bed.target, "bed"), "bed"]
                ] : [
                    [ui.layerWord, ui.starting || (ui.layerShort === "" && ui.aheadReady && ui.ahead.layers > 0) ? "Not started" : ui.layerShort || "Not known"],
                    ["Running for", T.time(ui.elapsed)],
                    [ui.finishDay === "" || ui.paused ? "Finishes at" : "Ends " + ui.finishDay, ui.finish]
                ].concat([ui.hasChamber ? ["Chamber", ui.chamberNow, "box"] : ["Speed setting", Math.round(ui.speed * 100) + "%"]]).concat([["Part fan", page.blows > 0.001 ? Math.round(page.blows * 100) + "%" : "Off"]]).concat([["Time left", ui.timeLeft !== "" ? ui.timeLeft.replace(/ left$/, "") : ui.finishing ? "None" : "Not known"]])
                Item {
                    readonly property int fits: page.over ? width - 6 : 112
                    width: page.over ? [126, 128, 156][index % 3] : 146; height: 62
                    Txt { width: parent.fits; height: 24; size: page.over ? 19 : 18; color: T.muted; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; text: modelData[0] }
                    Txt { y: 27; width: parent.fits; height: 30; size: 22; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; text: modelData[1]
                          color: modelData[2] === "bed" ? ui.warmth("bed", ui.bed.target, T.text) : modelData[2] === "box" ? ui.warmth("box", ui.chamber.target_temp, T.text) : T.text }
                }
            }
        }
    }
}
