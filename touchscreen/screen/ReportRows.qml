import QtQuick 2.12

// What a report contains: each field of a waiting report, of one that was sent, or of an example, also a field that these pages do not know
Column {
    id: page
    readonly property var r: ui.reports || ({})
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
    Repeater {
        model: page.rows
        Item {
            readonly property bool under: modelData[2] === true         // the lines of the log stand below their name
            width: page.width; height: Math.max(44, value.y + value.implicitHeight + (under ? 10 : 16))
            Txt { width: parent.under ? page.width : 290; height: 44; color: T.muted; text: modelData[0] }
            Txt { id: value; x: parent.under ? 0 : 300; y: parent.under ? 40 : 0; width: page.width - x; height: parent.height - (parent.under ? 50 : 0); size: parent.under ? 19 : 21; bold: 600; horizontalAlignment: parent.under ? Text.AlignLeft : Text.AlignRight; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: modelData[1] }
            Rectangle { visible: index < page.rows.length - 1; y: parent.height - 1; width: page.width; height: 1; color: T.line; opacity: 0.5 }
        }
    }
}
