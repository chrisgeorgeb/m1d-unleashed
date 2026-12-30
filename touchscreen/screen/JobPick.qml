import QtQuick 2.12

// The page behind "Calibrate" and behind "Self-Test": tick some, and they run one after another
Item {
    id: page
    property bool cal: true
    readonly property var all: cal ? jobs.calibrations : jobs.checks
    readonly property var main: all.filter(function(x) { return x.join || x.off !== "" })
    readonly property var late: main.filter(function(x) { return x.due !== "" && x.join })
    readonly property var fine: main.filter(function(x) { return !(x.due !== "" && x.join) })
    readonly property var alone: all.filter(function(x) { return !x.join && x.off === "" && !x.slicer })
    readonly property var slicer: all.filter(function(x) { return !!x.slicer })
    property var touched: null              // the person's own ticks. At first: the calibrations that are due, and no test
    readonly property var first: main.filter(function(x) { return page.cal && x.due !== "" }).map(function(x) { return x.id })
    readonly property var ids: touched || first
    readonly property var picks: main.filter(function(x) { return x.join && page.ids.indexOf(x.id) >= 0 })
    readonly property bool every: picks.length === main.filter(function(x) { return x.join }).length
    onVisibleChanged: if (!visible && ui.sub === "tools") { touched = null; list.to(0) }
    function flip(id) { var l = ids.slice(), i = l.indexOf(id); if (i >= 0) l.splice(i, 1); else l.push(id); touched = l }
    Head { title: page.cal ? "Calibrate" : "Self-Test"; note: ui.whyNot !== "" ? ui.noStart : page.picks.length ? "About " + T.time(jobs.total(page.picks)) : ""; noteColor: ui.whyNot !== "" ? T.hot : T.timeTint; beside: tops; back: ui.back }
    Row {
        id: tops; anchors.right: parent.right; spacing: 10
        Btn { visible: page.main.length > 1; label: page.every ? "Select none" : "Select all"; onTapped: page.touched = page.every ? [] : page.main.map(function(x) { return x.id }) }
        Btn { visible: page.main.length > 0; kind: "main"; icon: "play"; label: page.picks.length ? "Start " + page.picks.length + (ui.whyNot !== "" ? "" : page.cal ? " calibration" : " test") + (ui.whyNot === "" && page.picks.length > 1 ? "s" : "") : "Start"; enabled: page.picks.length > 0 && ui.whyNot === ""; onTapped: jobs.run(page.picks) }
    }
    Scroll {
        id: list
        y: 80; width: 738; height: 376; length: col.height
        Column {
            id: col; spacing: 8
            Group { text: page.cal ? "The printer measures a value and uses it" : "Tests that the moving parts work. Do this after a repair or a fault." }
            Group { visible: page.late.length > 0; text: "Due" }
            Repeater { model: page.late.length; JobRow { o: page.late[index]; on: page.ids.indexOf(j.id) >= 0; onFlipped: page.flip(j.id) } }
            Group { visible: page.late.length > 0 && page.fine.length > 0; text: "Not due" }
            Repeater { model: page.fine.length; JobRow { o: page.fine[index]; on: j.off === "" && page.ids.indexOf(j.id) >= 0; onFlipped: page.flip(j.id) } }
            Group { visible: page.alone.length > 0; text: "These run alone" }
            Repeater { model: page.alone.length; JobRow { o: page.alone[index]; ticks: false } }
            Group { visible: page.slicer.length > 0; text: "Prints a pattern. You type the number in your slicer" }
            Repeater { model: page.slicer.length; JobRow { o: page.slicer[index]; ticks: false } }
        }
    }
}
