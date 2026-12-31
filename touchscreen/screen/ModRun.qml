import QtQuick 2.12

// The update of M1D Unleashed. It asks the printer how far it is, and covers all pages while it runs and until its result was read.
// The screen program itself restarts during the update: the new one finds the work in progress here, and says that it is on the screen.
Item {
    id: work
    readonly property var o: ui.mod || ({})
    readonly property var r: o.run || null
    // The result of an update waits while the printer works. It comes back when the work is done and its own result page is closed
    readonly property bool worksNow: ui.full !== null || ui.fullEnd !== null || ui.work !== null || ui.busy || ui.calibrating
    property bool aside: false
    onWorksNowChanged: turnAside.restart()
    Timer { id: turnAside; interval: 3000; onTriggered: work.aside = work.worksNow }       // the light alone looks like work for a second
    property string closed: ""         // the result that was closed here. It goes away without an answer from the printer too
    // Around a firmware update by Sovol: first this one makes ready, then Sovol's update runs, then the upgrades come back
    readonly property bool readies: !!r && r.kind === "ready"
    readonly property bool returned: !!r && r.kind === "return"
    readonly property bool ours: !readies || !!((o.firmware || {}).fits || {})[r.firmware]
    property string mine: ""           // the one that this screen saw at work. Only that one may start Sovol's update
    function launch() {
        mine = ""; finish()
        if (ui.ready && !ui.printing && ui.modFirm === r.firmware) ui.installUpdate()
        else ask.show("The update did not start", "The backup is ready, but the printer cannot start the firmware update now. Try again.", "OK")
    }
    // The calibrations that Sovol's update dropped, by the names on our pages
    function lost(l) {
        var out = []
        for (var i = 0; i < l.length; i++) {
            var n = /^(tool |extruder|gcode_macro)/.test(l[i]) ? "Toolhead Offsets" : /shaper/.test(l[i]) ? "Input Shaping" : /eddy/.test(l[i]) ? "Bed Sensor" : /bed_mesh/.test(l[i]) ? "Bed Mesh" : /stepper|dual_carriage/.test(l[i]) ? "Axis Homing" : l[i]
            if (out.indexOf(n) < 0) out.push(n)
        }
        return out.join(", ")
    }
    readonly property string doAgain: !returned ? "" : ((r.measure || []).length > 0 ? "Do again on Calibrate: " + lost(r.measure) + ". " : "Your settings and calibrations are back. ") + ((r.sections || []).some(function(x) { return /simplyprint/.test(x) }) ? "Link SimplyPrint again." : "")
    readonly property string at: r && !(readies && r.state === "done") && !(String(r.id) === closed && r.state !== "working") && !(r.state !== "working" && (ui.printing || aside && !readies)) ? String(r.state) : ""        // a print that started since then is more important than the result
    readonly property bool runs: at === "working"
    readonly property bool fine: at === "done"
    readonly property bool returns: runs && r.back === true
    readonly property var steps: (o.steps || []).filter(function(x) { return ours || ["save", "firmware"].indexOf(x[0]) >= 0 })
    readonly property int step: { for (var i = 0; i < steps.length; i++) if (r && steps[i][0] === r.step) return i; return 0 }
    // How far it is. The seconds of each step, as updates on a printer took them. The printer tells when the step began, so a screen
    // that starts in the middle goes on from there. A step that takes longer waits near its end, and the time never says more than is known
    readonly property var usual: ({ download: 3, check: 2, save: 5, install: 9, klipper: 46, screen: 18 })
    readonly property bool timed: runs && !readies && !returned && steps.length > 0 && steps.every(function(x) { return usual[x[0]] > 0 })
    property real now: 0
    property real began: 0
    readonly property string place: runs ? r.id + " " + r.step : ""
    onPlaceChanged: { now = Date.now() / 1000; began = r && r.time > 0 && r.time <= now && now - r.time < 600 ? r.time : now }
    Timer { interval: 500; repeat: true; running: work.runs && !ui.dark; triggeredOnStart: true; onTriggered: work.now = Date.now() / 1000 }
    readonly property real inside: !timed ? 0 : Math.max(steps[step][0] === "download" ? r.share || 0 : 0, Math.min(0.95, Math.max(0, now - began) / usual[steps[step][0]]))
    function sum(from, to) { var n = 0; for (var i = from; i < to; i++) n += usual[steps[i][0]]; return n }
    readonly property real toGo: timed ? sum(step + 1, steps.length) + (1 - inside) * usual[steps[step][0]] : 0
    readonly property real part: fine ? 1 : timed ? 1 - toGo / sum(0, steps.length) : steps.length ? step / steps.length : 0
    // The lines of what is new belong to the newest version: only shown for that one
    readonly property string words: fine && !readies && !returned && r.to === o.newest ? (o.changes || []).map(function(x) { return String(x).replace(/\s+/g, " ").trim() }).filter(function(x) { return x !== "" }).join("\n") : ""
    readonly property var news: words === "" ? [] : words.split("\n")
    // An automatic update says so for a minute before it starts
    readonly property int soon: runs ? 0 : o.soon || 0
    property bool notNow: false
    onSoonChanged: if (soon === 0) notNow = false
    function later() { notNow = true; ui.post("/server/m1d_update/later", {}, function() { work.look() }) }
    function atOnce() { ui.post("/server/m1d_update/install", { version: o.newest }, function(r) { work.look(); if (r === null) ask.show("The update did not start", "Nothing changed. The printer started to operate.", "OK") }) }
    property bool asking: false
    property int misses: 0          // a printer without that part is not asked four times a minute for ever
    property bool heard: false         // this screen may have started in the middle of an update: the pages wait for the first answer
    Timer { interval: 4000; running: !work.heard; onTriggered: work.heard = true }
    Rectangle { visible: !work.heard; anchors.fill: parent; color: T.bg; MouseArea { anchors.fill: parent } }
    function look() {
        if (asking) return
        asking = true
        ui.get("/server/m1d_update/status", function(s) {
            asking = false; heard = true
            if (!s || !s.steps) { if (ui.online && ui.mod === null) misses++; return }      // it restarts, or this printer does not have it
            ui.mod = s
            if (s.run && s.run.kind === "ready") {
                if (s.run.state === "working") mine = String(s.run.id)
                else if (s.run.state === "done" && String(s.run.id) !== closed) { if (String(s.run.id) === mine) launch(); else finish() }
            }
            if (s.run && s.run.state === "working" && s.run.step === "screen" && !s.run.back) ui.post("/server/m1d_update/shown", {})
        })
    }
    function finish() { closed = r ? String(r.id) : ""; ui.post("/server/m1d_update/clear", {}, function() { work.look() }) }
    readonly property bool shown: ui.sub === "updates"       // a page that shows the answer
    Timer { interval: work.runs || work.soon > 0 ? 1000 : work.o.auto === true && work.o.fresh === true && !work.shown ? 15000 : work.shown ? 2000 : ui.mod === null && misses < 8 ? 15000 : 600000; repeat: true; running: true; triggeredOnStart: true; onTriggered: work.look() }
    Rectangle {
        visible: work.at !== ""; anchors.fill: parent; color: T.bg
        MouseArea { anchors.fill: parent }
        Txt { x: 30; y: 14; height: 54; size: 34; bold: 600; text: work.readies ? "Firmware Update" : "M1D Unleashed Update" }
        // At work: what it installs and how far it is at the left, the steps at the right
        Item {
            visible: work.runs && !work.returns; anchors.fill: parent
            Rectangle {
                x: 30; y: 82; width: 430; height: 222; radius: 14; color: T.panel
                Seven { x: 27; y: 22; share: work.part }
                Txt { y: 130; width: 430; height: 38; horizontalAlignment: Text.AlignHCenter; size: 28; bold: 600; text: work.readies ? "Sovol Firmware" : "M1D Unleashed" }
                Txt { y: 168; width: 430; height: 32; horizontalAlignment: Text.AlignHCenter; size: 21; color: T.muted; text: !work.r ? "" : !work.readies && !work.returned && work.r.from && work.r.from !== work.r.to ? "Version " + work.r.from + " to " + work.r.to : work.r.to ? "Version " + work.r.to : "" }
            }
            Times { x: 30; y: 312; width: 430; bigSize: work.timed ? 42 : 26; size: 21; big: work.timed ? Math.floor(100 * work.part) + "%" : work.steps.length ? "Step " + (work.step + 1) + " of " + work.steps.length : ""; rest: work.timed ? ui.about(work.toGo) : "" }
            Bar { x: 30; y: 366; width: 430; share: work.part }
            Txt { x: 30; y: 388; width: 430; height: 30; bold: 600; color: T.hot; text: "Do not switch the printer off" }
            Txt { x: 30; y: 416; width: 430; height: 48; verticalAlignment: Text.AlignTop; wrapMode: Text.WordWrap; maximumLineCount: 2; size: 18; color: T.muted; text: work.readies ? work.ours ? "The original screen shows for some minutes. Then these pages come back" : "Then the original screen shows" : "This screen goes dark for a short time near the end" }
            Rectangle {
                x: 470; y: 82; width: 354; height: 366; radius: 14; color: T.panel
                Steps {
                    x: 20; y: 15; width: 314
                    list: work.steps.map(function(s, i) { return { name: s[1], state: i < work.step ? "done" : i === work.step ? "now" : "", side: "" } })
                }
            }
        }
        // Installed: the version at the left, what is new in it at the right
        Item {
            visible: work.fine; anchors.fill: parent
            Rectangle {
                x: 30; y: 82; width: work.news.length ? 330 : 794; height: 296; radius: 14; color: T.panel
                Image { x: (parent.width - 84) / 2; y: 34; width: 84; height: 84; source: T.okIcon; smooth: true; mipmap: true }
                Txt { x: 16; y: 126; width: parent.width - 32; height: 40; horizontalAlignment: Text.AlignHCenter; size: 26; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 18; bold: 600; color: T.ok; text: !work.r ? "" : work.returned ? "M1D Unleashed " + work.r.to + " is back" : "Version " + work.r.to + " is installed" }
                Txt {
                    x: 20; y: 174; width: parent.width - 40; height: 108; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignTop; wrapMode: Text.WordWrap; maximumLineCount: 4; size: 19; color: T.muted
                    text: !work.r ? "" : work.returned ? "Sovol Firmware " + work.r.firmware + " is installed.\n" + work.doAgain : (work.r.auto === true ? "The printer installed it automatically. " : "") + "Your settings and calibrations are the same as before"
                }
            }
            Rectangle {
                visible: work.news.length > 0; x: 370; y: 82; width: 454; height: 296; radius: 14; color: T.panel
                Txt { x: 20; y: 12; width: 400; height: 36; size: 23; bold: 600; text: "What Is New" }
                // Each line in full. A long list scrolls, and its lower edge fades while more is below
                Scroll {
                    id: told
                    x: 20; y: 54; width: 422; height: 232; length: lines.height + 6
                    Column {
                        id: lines
                        width: 408; spacing: 6
                        Repeater {
                            model: work.news.length
                            Item {
                                width: 408; height: line.implicitHeight
                                Rectangle { x: 2; y: 9; width: 7; height: 7; radius: 4; color: T.updateTintText }
                                Txt { id: line; x: 22; width: 384; height: implicitHeight; size: 19; verticalAlignment: Text.AlignTop; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: work.news[index] || "" }
                            }
                        }
                    }
                }
                Rectangle {
                    visible: told.length - told.at > told.height + 2; x: 20; y: 238; width: 416; height: 48
                    gradient: Gradient { GradientStop { position: 0; color: Qt.rgba(T.panel.r, T.panel.g, T.panel.b, 0) } GradientStop { position: 1; color: T.panel } }
                }
            }
        }
        // It failed, or the old version comes back
        Rectangle {
            visible: !work.fine && (!work.runs || work.returns); x: 30; y: 82; width: 794; height: 290; radius: 14; color: T.panel
            Image {
                id: sign
                x: 369; y: 34; width: 56; height: 56; smooth: true; mipmap: true; source: work.returns ? T.icon("refresh-cw") : T.icon("triangle-alert")
                RotationAnimation on rotation { running: !ui.dark && work.returns; from: 0; to: 360; duration: 2000; loops: Animation.Infinite; onRunningChanged: if (!running) sign.rotation = 0 }
            }
            Txt { y: 106; width: 794; height: 40; horizontalAlignment: Text.AlignHCenter; size: 28; bold: 600; color: work.returns ? T.text : T.bad; text: work.returns ? "Putting the old version back" : "The update failed" }
            Txt {
                x: 60; y: 154; width: 674; height: 110; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignTop; wrapMode: Text.WordWrap; maximumLineCount: 4; lineHeight: 1.15; color: work.returns ? T.hot : T.muted
                text: work.returns ? "Do not switch the printer off" : work.r ? work.r.text || "" : ""
            }
        }
        Btn { visible: !work.runs; x: 537; y: 392; width: 287; height: 76; kind: "main"; label: work.fine ? "OK" : "Close"; onTapped: { var good = work.fine; work.finish(); if (good) ui.askReports() } }
    }
    Rectangle {
        visible: work.soon > 0 && !work.notNow && work.at === ""; anchors.fill: parent; color: T.bg
        MouseArea { anchors.fill: parent }
        Txt { x: 30; y: 14; height: 54; size: 34; bold: 600; text: "M1D Unleashed Update" }
        Rectangle {
            x: 30; y: 82; width: 794; height: 290; radius: 14; color: T.panel
            Txt { y: 34; width: 794; height: 80; horizontalAlignment: Text.AlignHCenter; size: 64; bold: 600; color: T.timeTint; text: work.soon + " s" }
            Txt { y: 122; width: 794; height: 40; horizontalAlignment: Text.AlignHCenter; size: 28; bold: 600; text: "Version " + (work.o.newest || "") + " installs automatically" }
            Txt { x: 60; y: 172; width: 674; height: 90; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignTop; wrapMode: Text.WordWrap; maximumLineCount: 3; lineHeight: 1.15; color: T.muted; text: "The printer software and this screen restart. Your settings stay" }
        }
        Btn { x: 30; y: 392; width: 390; height: 76; kind: "cancel"; label: "Not Now"; onTapped: work.later() }
        Btn { x: 434; y: 392; width: 390; height: 76; kind: "main"; label: "Update Now"; onTapped: work.atOnce() }
    }
}
