import QtQuick 2.12

// The saved toolhead offsets are not the ones that the printer remembers, and no calibration changed them.
// A picture shows what it does to a print, Numbers shows the offsets. Nothing changes by itself: a person restores the old ones or uses the new ones
Rectangle {
    id: page
    readonly property var o: ui.offsetGuard || ({})
    // As words first: the list is a new one only if a number changed, not each second
    readonly property string told: o.changed ? JSON.stringify(o.changes || {}) : "{}"
    readonly property var changes: JSON.parse(told)
    readonly property var rows: Object.keys(changes).sort().map(function(k) {
        var c = changes[k], was = c["old"] || [], now = c["new"] || [], d = [0, 1, 2].map(function(i) { return (now[i] || 0) - (was[i] || 0) })
        return { id: k, was: was, now: now, d: d, tall: Math.abs(d[2]) >= .02 || Math.abs(d[2]) >= Math.max(Math.abs(d[0]), Math.abs(d[1])) }      // the height first: it can scratch the print
    })
    property int chosen: 0
    property bool numbers: false
    readonly property var row: rows[Math.min(chosen, rows.length - 1)] || ({ id: "T1", was: [], now: [], d: [0, 0, 0], tall: true })
    readonly property bool many: rows.length > 1
    property string sent: ""
    Timer { interval: 20000; running: page.sent !== ""; onTriggered: page.sent = "" }       // the printer refused it: the choice comes back
    onVisibleChanged: if (!visible) { sent = ""; numbers = false; chosen = 0 }
    visible: o.changed === true && rows.length > 0 && ui.ready && !ui.printing && (ui.offsetRuns || {}).state !== "choose" && !jobs.plan; color: T.bg
    function choose(c) { sent = c; qmlWebSocketClient.sendGcode("OFFSET_GUARD " + c + "=1") }
    function mm(v) { return Math.abs(v) < .01 ? "less than 0.01 mm" : Math.abs(v).toFixed(2) + " mm" }
    // All that changed in words, the height first. A very small change is named only if there is no other
    function way(r) {
        var d = r.d, l = [[d[2], "higher", "lower"], [d[0], "to the right", "to the left"], [d[1], "to the back", "to the front"]], big = l.filter(function(x) { return Math.abs(x[0]) >= .01 })
        if (!big.length) big = [l.slice().sort(function(a, b) { return Math.abs(b[0]) - Math.abs(a[0]) })[0]]
        var t = big.map(function(x) { return mm(x[0]) + " " + (x[0] > 0 ? x[1] : x[2]) })
        return t.length < 2 ? t[0] : t.slice(0, -1).join(", ") + " and " + t[t.length - 1]
    }
    function effect(r) {
        var high = Math.abs(r.d[2]) >= .02 ? (r.d[2] > 0 ? "The first layer may not stick to the bed" : "The nozzle may scratch the print") : "", gaps = Math.max(Math.abs(r.d[0]), Math.abs(r.d[1])) >= .02
        if (high === "" && !gaps) return "This change is too small to see in most prints."
        return high === "" ? "You may see gaps between the colours. The picture shows the change larger than it is."
            : high + (gaps ? ", and you may see gaps. The picture shows only the height." : ". The picture shows the change larger than it is.")
    }
    MouseArea { anchors.fill: parent }
    Txt { x: 30; y: 12; width: 600; height: 42; size: 34; bold: 600; text: "Toolhead Offsets Changed" }
    Txt { x: 30; y: 54; width: 794; height: 28; size: 19; bold: 500; color: T.hot; text: "The saved offsets are different from your last calibration. An update can cause this." }

    // Which toolheads, only if there is a choice
    Row {
        x: 30; y: 90; spacing: 8; visible: page.many && !page.numbers
        Repeater {
            model: page.many ? page.rows : []
            Rectangle {
                readonly property bool on: page.row.id === modelData.id
                width: (794 - 8 * (page.rows.length - 1)) / page.rows.length; height: 56; radius: 12; color: on ? T.main : T.button
                Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 21; bold: 600; color: parent.on ? T.mainText : T.text; text: modelData.id }
                MouseArea { anchors.fill: parent; onClicked: page.chosen = index }
            }
        }
    }
    Item {
        visible: !page.numbers
        x: 30; y: page.many ? 154 : 92; width: 794; height: page.many ? 176 : 238
        Repeater {
            model: 2
            Rectangle {
                x: index * 401; width: 393; height: parent.height; radius: 14; color: T.panel; clip: true
                GuardPic { y: (parent.height - height) / 2 + (page.many ? 0 : 10); now: index === 1; tall: page.row.tall; dx: page.row.d[0]; dy: page.row.d[1]; dz: page.row.d[2] }
                Txt { x: 16; y: 8; height: 30; size: 21; bold: 600; color: index ? T.hot : T.ok; text: index ? "Now" : "Before" }
            }
        }
    }
    Txt { visible: !page.numbers; x: 30; y: 334; width: 794; height: 30; size: 21; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; text: "Toolhead " + page.row.id.replace("T", "") + " now prints " + page.way(page.row) + "." }
    Txt { visible: !page.numbers; x: 30; y: 363; width: 794; height: 28; size: 19; color: T.muted; text: page.effect(page.row) }

    Rectangle {
        visible: page.numbers
        x: 30; y: 92; width: 794; height: 272; radius: 14; color: T.panel; clip: true
        Txt { x: 150; y: 6; height: 30; size: 19; color: T.ok; text: "Before, in mm" }
        Txt { x: 482; y: 6; height: 30; size: 19; color: T.hot; text: "Now, in mm" }
        Column {
            y: 38
            Repeater {
                model: page.rows
                Item {
                    id: line
                    readonly property var was: modelData.was
                    readonly property var now: modelData.now
                    readonly property int fine: [0, 1, 2].some(function(i) { return Math.abs((was[i] || 0) - (now[i] || 0)) > .0006 && (was[i] || 0).toFixed(2) === (now[i] || 0).toFixed(2) }) ? 3 : 2       // where two decimals look the same
                    width: 794; height: 38
                    Txt { x: 18; width: 126; height: 38; size: 20; bold: 600; text: "Toolhead " + modelData.id.replace("T", "") }
                    Repeater {
                        model: 3
                        Txt { x: 150 + index * 106; width: 104; height: 38; size: 20; color: T.muted; text: ["X ", "Y ", "Z "][index] + jobs.sign(line.was[index] || 0, line.fine, "") }
                    }
                    Repeater {
                        model: 3
                        Txt {
                            readonly property bool other: Math.abs((line.was[index] || 0) - (line.now[index] || 0)) > .0006
                            x: 482 + index * 104; width: 102; height: 38; size: 20; bold: other ? 600 : 400; color: other ? T.hot : T.muted
                            text: ["X ", "Y ", "Z "][index] + jobs.sign(line.now[index] || 0, line.fine, "")
                        }
                    }
                }
            }
        }
    }
    Txt { visible: page.numbers; x: 30; y: 366; width: 794; height: 28; size: 19; color: T.muted; text: "X is left and right, Y is front and back, Z is the height." }
    Btn { x: 30; y: 402; width: 190; height: 70; label: page.numbers ? "Picture" : "Numbers"; onTapped: page.numbers = !page.numbers }
    Btn { x: 230; y: 402; width: 270; height: 70; enabled: page.sent === ""; label: page.sent === "KEEP" ? "Working" : "Use New Offsets"; onTapped: page.choose("KEEP") }
    Btn { x: 510; y: 402; width: 314; height: 70; kind: "main"; enabled: page.sent === ""; label: page.sent === "BACK" ? "Restarting" : "Restore Old Offsets"; onTapped: page.choose("BACK") }
}
