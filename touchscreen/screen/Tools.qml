import QtQuick 2.12

Item {
    id: page
    property string mesh: ""
    onVisibleChanged: if (visible) look()
    function look() {
        ui.get("/printer/objects/query?bed_mesh=probed_matrix", function(r) {
            var m = (((r || {}).status || {}).bed_mesh || {}).probed_matrix || [], low = 1e9, high = -1e9
            m.forEach(function(l) { l.forEach(function(v) { low = Math.min(low, v); high = Math.max(high, v) }) })
            page.mesh = high >= low ? (high - low).toFixed(2) + " mm from low to high" : ""
        })
    }
    readonly property var pick: jobs.calibrations.filter(function(x) { return !!x.busy })[0] || null
    readonly property var worst: jobs.checks.filter(function(x) { return x.bad !== "" })
    readonly property var done: jobs.checks.filter(function(x) { return x.good })
    readonly property bool two: jobs.checks.length > 0
    Title { text: "Tools" }
    Row {
        anchors.right: parent.right; spacing: 10
        Btn { kind: "tile"; opens: true; radius: 12; width: 172; icon: "terminal"; label: "Console"; onTapped: ui.open("messages") }
        Btn { kind: "tile"; opens: true; radius: 12; width: 210; icon: "gauge"; label: "Printer Stats"; onTapped: ui.open("stats") }
    }
    Column {
        y: 80; spacing: 10
        Door { height: page.two ? 122 : 254; icon: "ruler"; title: "Calibrate"; why: "The printer measures a value and uses it"; nowColor: page.pick || jobs.dues.length ? T.hot : T.ok
            now: page.pick ? page.pick.last : !jobs.dues.length ? "Nothing is due" : "Due: " + (jobs.dues.length > 3 ? jobs.dues.length + " calibrations" : jobs.dues.map(function(x) { return x.name }).join(", ")); onTapped: ui.open("calibrate") }
        Door { visible: page.two; icon: "list-checks"; title: "Self-Test"; why: "Tests that the moving parts work. Do this after a repair or a fault."; nowColor: page.worst.length ? T.bad : page.done.length ? T.ok : T.muted
            now: page.worst.length ? "Failed: " + page.worst.map(function(x) { return x.name }).join(", ") : !page.done.length ? "" : page.done.length === jobs.checks.length ? "Last tests passed " + jobs.low(T.day(Math.min.apply(null, page.done.map(function(x) { return x.r.time })))) : page.done[0].name + ": " + page.done[0].last.charAt(0).toLowerCase() + page.done[0].last.slice(1); onTapped: ui.open("check") }
        Row {
            spacing: 10
            Btn { kind: "tile"; opens: true; width: ui.hasCare ? 364 : 738; height: 112; icon: "layers"; label: "Bed Mesh"; sub: page.mesh || "High and low spots of the bed"; enabled: ui.ready; onTapped: ui.open("shape") }
            Btn { visible: ui.hasCare; kind: "tile"; opens: true; width: 364; height: 112; icon: "wrench"; label: "Maintenance"; sub: ui.careDue ? ui.careDue + (ui.careDue === 1 ? " job due" : " jobs due") : "No job is due"; subColor: ui.careDue ? T.hot : T.muted; onTapped: ui.open("care") }
        }
    }
}
