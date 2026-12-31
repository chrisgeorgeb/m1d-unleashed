import QtQuick 2.12

// Reports about faults, installations and use: what they hold, an example, and yes or no. Nothing is sent without a yes.
// It opens by itself one time on an idle printer, and from Settings, System
Rectangle {
    id: page
    readonly property var r: ui.reports || ({})
    readonly property bool asks: ui.reportPage === "ask"
    property bool example: false
    property bool sent: false           // the answer is on its way
    property bool lost: false
    property bool failed: false         // the printer did not take an answer: then there is a way out, because this page covers all others
    onLostChanged: if (lost) failed = true
    readonly property bool leaves: example || failed
    readonly property bool yes: r.on === true
    readonly property string about: /^https:\/\//.test(String(r.about || "")) ? String(r.about) : ""
    readonly property bool answered: r.asked === true
    readonly property var facts: [["activity", "What", "Errors with the last log messages as numbers, installs, and once a week that it is in use"], ["clock", "When", "At most once a day, never in a print"], ["shield", "Never Included", "File names, pictures, names or log text"],
        ["wifi", "Network Address", "The receiver sees it. Reports are stored without it"], ["check", "Optional", "You can change it in Settings, System"]]
    function answer(on) {
        if (sent) return
        sent = true; lost = false; limit.restart()
        ui.post("/server/m1d_report/choose", { on: on }, function(o) {
            if (o === null) { page.sent = false; page.lost = true; return }
            ui.seeReports(); ui.lookReports(); ui.reportPage = ""
            ui.tell(on ? "Reports are on. Thank you" : "Reports are off")
        })
    }
    Timer { id: limit; interval: 12000; onTriggered: if (page.sent) { page.sent = false; page.lost = true } }
    anchors.fill: parent; color: T.bg
    MouseArea { anchors.fill: parent }
    Btn { visible: page.leaves; x: 14; y: 8; width: 70; icon: "chevron-left"; onTapped: if (page.example) page.example = false; else ui.reportPage = "" }
    Txt { x: page.leaves ? 98 : 18; y: 8; width: 840 - x; height: 42; size: 32; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 24; text: page.example ? "What a Report Contains" : page.asks ? "Help Improve by Allowing Anonymous Error Reporting" : "Anonymous Error Reporting" }
    Txt { x: page.leaves ? 98 : 18; y: 48; width: 840 - x; height: 26; size: 19; color: page.lost ? T.bad : T.muted; text: page.lost ? "The printer did not take the answer. Try again" : page.example ? shown.note : "Reports help to find and correct faults in M1D Unleashed" }
    // The question
    Item {
        visible: !page.example; anchors.fill: parent
        Rectangle {
            x: 14; y: 88; width: 540; height: 285; radius: 14; color: T.panel
            Column {
                x: 18; y: 8
                Repeater {
                    model: page.facts
                    Item {
                        width: 504; height: index === 0 ? 72 : 51
                        Image { y: index === 0 ? 20 : 9; width: 32; height: 32; source: T.icon(modelData[0]); smooth: true; mipmap: true }
                        Txt { x: 52; y: 0; width: 452; height: 26; bold: 600; text: modelData[1] }
                        Txt { x: 52; y: 24; width: 452; height: index === 0 ? 46 : 24; size: 18; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: index === 0 ? 2 : 1; verticalAlignment: Text.AlignTop; text: modelData[2] }
                    }
                }
            }
        }
        Rectangle {
            x: 564; y: 88; width: 276; height: 203; radius: 14; color: T.panel
            readonly property bool has: code.status === Image.Ready
            Rectangle { opacity: parent.has ? 1 : 0; x: 73; y: 12; width: 130; height: 130; radius: 10; color: "white"
                Image { id: code; anchors.fill: parent; anchors.margins: 8; source: page.about !== "" ? "image://qr/" + encodeURIComponent(page.about) : ""; fillMode: Image.PreserveAspectFit; smooth: false } }
            Txt { visible: parent.has; x: 12; y: 148; width: 252; height: 48; size: 18; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 2; horizontalAlignment: Text.AlignHCenter; text: "Scan to read the full list and the source code" }
            Txt { visible: !parent.has; x: 18; width: 240; height: 203; size: 19; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 5; horizontalAlignment: Text.AlignHCenter; text: "The full list and the source code are on the project page of M1D Unleashed" }
        }
        Btn { x: 564; y: 301; width: 276; height: 72; icon: "eye"; label: "See an Example"; onTapped: { page.kind = 0; page.example = true } }
        // The two answers look the same. A tick shows the answer from before
        Btn { x: 14; y: 383; width: 408; height: 83; enabled: !page.sent; icon: page.answered && !page.yes ? "check" : ""; label: "No Thanks"; onTapped: page.answer(false) }
        Btn { x: 432; y: 383; width: 408; height: 83; enabled: !page.sent; icon: page.answered && page.yes ? "check" : ""; label: "Allow"; onTapped: page.answer(true) }
    }
    // The example: each field, also one that this page does not know
    property int kind: 0
    readonly property var kinds: [["error", "Error"], ["install", "Installation"], ["active", "In Use"]]
    readonly property var samples: ({
        error: { type: "error", day: day, version: installed, firmware: "186", count: 1, cause: "pick_up", step: null, error: null, where: [], log: ["Heater Nozzle_3 set to 220, measured 219.6", "T3 couldn't be picked up"] },
        install: { type: "install", day: day, version: installed, firmware: "186", what: "update" },
        active: { type: "active", day: day, version: installed, firmware: "186" } })
    readonly property string day: new Date().toISOString().slice(0, 10)
    readonly property string installed: String((ui.mod || {}).installed || "0.1.0")
    readonly property var shown: {
        var k = kinds[kind][0], of = function(l) { return (l || []).filter(function(x) { return x && x.type === k }).slice(-1)[0] }
        var w = of(r.waiting), l = of(r.last), e = of(r.example)
        return w ? { o: w, note: "This report waits on the printer" } : l ? { o: l, note: "The printer sent this report" } : { o: e || samples[k], note: "An example. The printer did not send it" }
    }
    readonly property var names: ({ day: "Date", version: "M1D Unleashed", firmware: "Printer Firmware", count: "Times on That Day", cause: "Cause", log: "Log Messages, Sent as Numbers", step: "Step of the Update", error: "Type of Fault", where: "Place in the Program",
        what: "Installation" })
    readonly property var order: ["day", "version", "firmware", "what", "cause", "count", "log"]
    function told(v) { return v === null || v === undefined ? "None" : v === true ? "Yes" : v === false ? "No" : Array.isArray(v) ? (v.length ? v.map(plain).join(", ") : "None") : plain(v) }
    function plain(v) { var t = String(v); return /^[a-z][a-z0-9_]*$/.test(t) ? t.replace(/_/g, " ").replace(/^./, function(c) { return c.toUpperCase() }) : t }
    readonly property var rows: {
        var o = shown.o, k = Object.keys(o).filter(function(x) { return x !== "type" }), at = function(x) { var i = order.indexOf(x); return i < 0 ? 99 : i }
        return k.sort(function(a, b) { return at(a) - at(b) || (a < b ? -1 : 1) }).map(function(x) { return [names[x] || x, x === "log" && Array.isArray(o[x]) && o[x].length ? o[x].join("\n") : told(o[x]), x === "log"] })
    }
    Item {
        visible: page.example; anchors.fill: parent
        Row {
            x: 14; y: 88; spacing: 10
            Repeater { model: page.kinds; Btn { width: 268.6; label: modelData[1]; on: page.kind === index; onTapped: { page.kind = index; list.to(0) } } }
        }
        Rectangle {
            x: 14; y: 168; width: 826; height: 298; radius: 14; color: T.panel; clip: true
            Scroll {
                id: list
                x: 18; y: 6; width: 800; height: 286; length: lines.height
                Column {
                    id: lines
                    Repeater {
                        model: page.rows
                        Item {
                            readonly property bool under: modelData[2] === true         // the lines of the log stand below their name
                            width: 784; height: Math.max(44, value.y + value.implicitHeight + (under ? 10 : 16))
                            Txt { width: parent.under ? 784 : 290; height: 44; color: T.muted; text: modelData[0] }
                            Txt { id: value; x: parent.under ? 0 : 300; y: parent.under ? 40 : 0; width: 784 - x; height: parent.height - (parent.under ? 50 : 0); size: parent.under ? 19 : 21; bold: 600; horizontalAlignment: parent.under ? Text.AlignLeft : Text.AlignRight; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: modelData[1] }
                            Rectangle { visible: index < page.rows.length - 1; y: parent.height - 1; width: 784; height: 1; color: T.line; opacity: 0.5 }
                        }
                    }
                }
            }
        }
    }
}
