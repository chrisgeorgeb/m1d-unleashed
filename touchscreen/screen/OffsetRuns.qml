import QtQuick 2.12

// Toolhead Offsets with several runs, and the runs do not agree: nothing is saved, and a person chooses.
// The table has the middle value of each toolhead, and how far its runs are apart. A value over the limit is orange
Rectangle {
    id: page
    readonly property var o: ui.offsetRuns || ({})
    readonly property bool asks: o.state === "choose"
    readonly property var found: o.results || ({})
    readonly property var far: o.differ || []
    readonly property bool zero: far.indexOf("T0") >= 0          // toolhead 0 counts for all offsets: then the printer measures all again
    property bool sent: false
    readonly property var rows: Object.keys(found).sort().map(function(k) { var r = found[k]; return { id: k, value: r.value || [], spread: r.spread || [], differs: r.differs || [], note: r.note || "" } })
    readonly property string names: T.names(far.map(function(k) { return Number(String(k).replace("T", "")) }))
    readonly property string hint: rows.some(function(r) { return r.note === "blur" }) ? "The pictures are not sharp. Clean the calibration camera, then measure again."
        : rows.some(function(r) { return r.note === "dirty" }) ? "Something sticks out of the nozzle of " + rows.filter(function(r) { return r.note === "dirty" }).map(function(r) { return r.id }).join(" and ") + ". Clean it, then measure again."
        : zero ? "Toolhead 0 is the zero point of all toolheads. Clean its nozzle, then measure all again."
        : "One run found a different position. Clean the nozzle, then measure again."
    onAsksChanged: sent = false
    Timer { interval: 5000; running: page.o.state === "idle" && jobs.redo.length > 0 && !jobs.plan; onTriggered: jobs.redo = [] }
    Timer { interval: 8000; running: page.sent && page.asks; onTriggered: page.sent = false }       // the printer refused it: the choice comes back
    visible: asks && ui.ready && !ui.printing; color: T.bg
    function choose(c) { sent = true; if (c === "OFFSET_RUNS_SAVE" && !jobs.plan) ui.noteCalibrated([5]); jobs.oldStay = c === "OFFSET_RUNS_KEEP"; if (c === "OFFSET_RUNS_AGAIN") jobs.redo = zero ? [1, 2, 3, 4, 5, 6].filter(function(n) { return ui.active(n) }) : far.map(function(k) { return Number(String(k).replace("T", "")) }); qmlWebSocketClient.sendGcode(c) }
    MouseArea { anchors.fill: parent }
    Txt { x: 30; y: 14; width: 794; height: 42; size: 34; bold: 600; text: "The Runs Do Not Agree" }
    Txt { x: 30; y: 56; width: 794; height: 28; size: 21; bold: 500; color: T.hot; text: "Nothing is saved yet. " + (page.far.length > 1 ? "Look at toolheads " : "Look at toolhead ") + page.names }
    Rectangle {
        x: 30; y: 94; width: 794; height: 272; radius: 14; color: T.panel; clip: true
        Txt { x: 18; y: 6; height: 30; size: 19; color: T.muted; text: "Middle of " + (page.o.runs || 3) + " runs, in mm" }
        Txt { anchors.right: parent.right; anchors.rightMargin: 18; y: 6; height: 30; size: 19; color: T.muted; text: "Largest difference between runs" }
        Column {
            y: 38
            Repeater {
                model: page.rows
                Rectangle {
                    id: row
                    readonly property bool bad: modelData.differs.length > 0 || page.far.indexOf(modelData.id) >= 0
                    readonly property int tall: page.rows.length > 6 ? 33 : 38
                    width: 794; height: tall; color: bad ? T.button : "transparent"
                    Rectangle { visible: row.bad; width: 5; height: parent.height; color: T.hot }
                    Txt { x: 18; width: 126; height: row.tall; size: 20; bold: 600; text: "Toolhead " + modelData.id.replace("T", "") }
                    Repeater {
                        model: 3
                        Txt { x: 150 + index * 104; width: 100; height: row.tall; size: 20; text: ["X ", "Y ", "Z "][index] + jobs.sign(row.parent ? row.values[index] || 0 : 0, 2, "") }
                    }
                    readonly property var values: modelData.value
                    readonly property var spread: modelData.spread
                    readonly property var over: modelData.differs
                    Repeater {
                        model: 3
                        Txt {
                            readonly property bool much: row.over.indexOf(["X", "Y", "Z"][index]) >= 0
                            x: 500 + index * 94; width: 88; height: row.tall; size: 20; horizontalAlignment: Text.AlignRight; bold: much ? 600 : 400; color: much ? T.hot : T.muted
                            text: ["X ", "Y ", "Z "][index] + Number(row.spread[index] || 0).toFixed(2)
                        }
                    }
                }
            }
        }
    }
    Txt { x: 30; y: 370; width: 794; height: 28; size: 19; color: T.muted; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16; text: page.hint }
    Btn { x: 30; y: 402; width: 250; height: 70; kind: "cancel"; enabled: !page.sent; label: "Keep Old Offsets"; onTapped: page.choose("OFFSET_RUNS_KEEP") }
    Btn { x: 290; y: 402; width: 250; height: 70; enabled: !page.sent; label: "Save These Values"; onTapped: page.choose("OFFSET_RUNS_SAVE") }
    Btn { x: 550; y: 402; width: 274; height: 70; kind: "main"; icon: "refresh-cw"; enabled: !page.sent; label: page.sent ? "Working" : page.zero ? "Measure All Again" : page.far.length > 1 ? "Measure Them Again" : "Measure " + page.far.join("") + " Again"; onTapped: page.choose("OFFSET_RUNS_AGAIN") }
}
