import QtQuick 2.12

// One calibration or check without a page of its own: what it is for and what happens, its last result, and Start
Item {
    id: page
    property bool results: false            // the last result shows
    readonly property var o: jobs.of(jobs.open1) || ({ id: "", name: "", last: "", due: "", bad: "", off: "", why: "", again: "", seconds: 0 })
    readonly property bool cal: jobs.calibrations.some(function(x) { return x.id === page.o.id })
    readonly property var got: jobs.shown(o.id)
    readonly property bool late: o.due !== ""
    readonly property string date: { var r = jobs.result(o.id); return cal ? o.last : r.time > 0 ? T.when(r.time) : "" }
    onVisibleChanged: { results = false; ui.detail = false; if (visible) jobs.readValues() }
    Head { title: page.o.name; beside: page.results ? null : tops; back: page.results ? function() { page.results = false } : ui.back
           note: page.results ? page.date !== "" ? "Last result: " + jobs.low(page.date) : "From before this screen kept the date" : ui.whyNot !== "" ? ui.noStart : page.o.off || page.o.bad || (page.late ? "Due: " + page.o.due : ""); noteColor: page.results ? T.muted : ui.whyNot !== "" || page.late ? T.hot : page.o.bad ? T.bad : T.muted }
    Row {
        id: tops; anchors.right: parent.right
        Btn { width: 150; kind: "main"; icon: page.results ? "refresh-cw" : "play"; label: page.results ? "Do again" : "Start"; enabled: ui.whyNot === "" && page.o.off === "" && page.o.id !== ""; onTapped: jobs.run([page.o]) }
    }
    TestInfo {
        visible: !page.results; y: 80; art: page.visible ? jobs.pictures[page.o.id] || "any" : "any"
        what: page.o.why || ""; when: page.o.again ? "Do it a" + page.o.again.slice(1) : ""
        facts: [["clock", T.time(page.o.seconds)], ["heater", "Empty the bed"]].concat(page.o.id === "noise" || page.o.id === "shake" ? [["activity", "This is loud"]] : [])
            .concat(page.o.sovol !== undefined ? [["refresh-cw", "Printer software restarts"]] : []).concat(page.cal ? [] : [["info", "Changes no setting"]]).concat(page.o.note ? [["info", page.o.note]] : [])
        offers: page.got !== null; last: page.date !== "" ? page.date : "Date not known"; lastColor: page.o.bad ? T.bad : T.muted
        onResults: page.results = true
    }
    Results { visible: page.results; y: 80; head: (page.got || {}).head || ""; side: (page.got || {}).side || ""; curve: (page.got || {}).curve || []; ends: (page.got || {}).ends || []; rows: (page.got || {}).rows || []; foot: (page.got || {}).foot || ""; footColor: (page.got || {}).bad ? T.bad : T.text }
}
