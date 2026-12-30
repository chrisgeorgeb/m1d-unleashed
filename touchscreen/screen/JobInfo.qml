import QtQuick 2.12

// One calibration or check without a page of its own: what it is for, its last result, and Start
Item {
    id: page
    readonly property var o: jobs.of(jobs.open1) || ({ id: "", name: "", last: "", due: "", bad: "", off: "", why: "", again: "", seconds: 0 })
    readonly property bool cal: jobs.calibrations.some(function(x) { return x.id === page.o.id })
    readonly property var found: jobs.result(o.id)
    readonly property bool late: o.due !== ""
    Head { title: page.o.name; back: ui.back; note: ui.whyNot !== "" ? ui.noStart : page.o.off || page.o.bad || (page.late && page.o.due ? "Due: " + page.o.due : page.o.when || ""); noteColor: ui.whyNot !== "" || page.late ? T.hot : page.o.bad ? T.bad : page.o.good ? T.ok : T.muted }
    Row {
        anchors.right: parent.right; spacing: 10
        Txt { height: 70; size: 21; bold: 600; color: T.timeTint; text: T.time(page.o.seconds) }
        Btn { kind: "main"; icon: "play"; label: "Start"; enabled: ui.whyNot === "" && page.o.off === "" && page.o.id !== ""; onTapped: jobs.run([page.o]) }
    }
    Purpose { y: 80; height: 376; rows: [["What for", page.o.why || ""], ["When", page.o.again || ""], ["Time", "About " + T.time(page.o.seconds) + "."], ["Result", page.cal ? "The printer uses the new value." + (page.o.sovol !== undefined ? " Its software restarts at the end to save it." : "") : "Passed or failed. No setting changes."]]
        .concat(page.found.text ? [["Last result", page.found.text + "."]] : []).concat(page.o.note ? [["Good to know", page.o.note]] : []) }
}
