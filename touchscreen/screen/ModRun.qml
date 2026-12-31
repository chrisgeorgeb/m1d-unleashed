import QtQuick 2.12

// The update of M1D Unleashed. It asks the printer how far it is, and covers all pages while it runs and until its result was read.
// The screen program itself restarts during the update: the new one finds the work in progress here, and says that it is on the screen.
Item {
    id: work
    readonly property var o: ui.mod || ({})
    readonly property var r: o.run || null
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
    readonly property string at: r && !(readies && r.state === "done") && !(String(r.id) === closed && r.state !== "working") && !(r.state !== "working" && ui.printing) ? String(r.state) : ""        // a print that started since then is more important than the result
    readonly property bool runs: at === "working"
    readonly property bool fine: at === "done"
    readonly property bool returns: runs && r.back === true
    readonly property var steps: (o.steps || []).filter(function(x) { return ours || ["save", "firmware"].indexOf(x[0]) >= 0 })
    readonly property int step: { for (var i = 0; i < steps.length; i++) if (r && steps[i][0] === r.step) return i; return 0 }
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
        Rectangle {
            visible: work.runs && !work.returns; x: 30; y: 82; width: 390; height: 366; radius: 14; color: T.panel
            Steps {
                x: 22; y: 14; width: 346
                list: work.steps.map(function(s, i) { return { name: s[1], state: i < work.step ? "done" : i === work.step ? "now" : "", side: s[0] === "download" && work.step === i ? Math.round(100 * (work.r ? work.r.share || 0 : 0)) + "%" : "" } })
            }
        }
        Rectangle {
            visible: work.runs && !work.returns; x: 430; y: 82; width: 394; height: 366; radius: 14; color: T.panel
            Image {
                x: 169; y: 64; width: 56; height: 56; smooth: true; mipmap: true; source: T.icon("refresh-cw")
                RotationAnimation on rotation { running: !ui.dark && work.runs && !work.returns; from: 0; to: 360; duration: 2000; loops: Animation.Infinite }
            }
            Txt { x: 20; y: 140; width: 354; height: 40; horizontalAlignment: Text.AlignHCenter; size: 28; bold: 600; text: (work.readies ? "Sovol Firmware " : "Version ") + (work.r ? work.r.to : "") }
            Txt { x: 20; y: 184; width: 354; height: 60; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; maximumLineCount: 2; color: T.hot; text: "Do not switch the printer off" }
            Txt { x: 20; y: 250; width: 354; height: 60; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; maximumLineCount: 2; size: 19; color: T.muted; text: work.readies ? work.ours ? "The original screen shows for some minutes. Then these pages come back" : "Then the original screen shows" : "This screen goes dark for a short time near the end" }
        }
        Rectangle {
            visible: !work.runs || work.returns; x: 30; y: 82; width: 794; height: 290; radius: 14; color: T.panel
            Image {
                id: sign
                x: 369; y: 34; width: 56; height: 56; smooth: true; mipmap: true; source: work.fine ? T.okIcon : work.returns ? T.icon("refresh-cw") : T.icon("triangle-alert")
                RotationAnimation on rotation { running: !ui.dark && work.returns; from: 0; to: 360; duration: 2000; loops: Animation.Infinite; onRunningChanged: if (!running) sign.rotation = 0 }
            }
            Txt {
                y: 106; width: 794; height: 40; horizontalAlignment: Text.AlignHCenter; size: 28; bold: 600; color: work.fine ? T.ok : work.returns ? T.text : T.bad
                text: work.fine && work.returned ? "M1D Unleashed " + work.r.to + " is back" : work.fine ? "Version " + work.r.to + " is installed" : work.returns ? "Putting the old version back" : "The update failed"
            }
            Txt {
                x: 60; y: 154; width: 674; height: 110; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignTop; wrapMode: Text.WordWrap; maximumLineCount: 4; lineHeight: 1.15; color: work.returns ? T.hot : T.muted
                text: work.fine && work.returned ? "Sovol Firmware " + work.r.firmware + " is installed.\n" + work.doAgain : work.fine ? (work.r.auto === true ? "The printer installed it automatically. " : "") + "Your settings and calibrations are the same as before" : work.returns ? "Do not switch the printer off" : work.r ? work.r.text || "" : ""
            }
        }
        Btn { visible: !work.runs; x: 537; y: 392; width: 287; height: 76; kind: "main"; label: work.fine ? "OK" : "Close"; onTapped: work.finish() }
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
