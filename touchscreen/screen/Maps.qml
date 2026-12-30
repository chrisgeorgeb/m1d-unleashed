import QtQuick 2.12

// The bed maps that the print start keeps, one for each bed temperature.
// print_start.maps: [{ bed, time, checks, plate }]
Item {
    id: page
    readonly property var list: (ui.s.print_start || {}).maps || []
    readonly property bool can: ui.ready && !ui.printing && ui.free && !ui.busy
    function drop(what, title, text) {
        ask.sure(title, text, "Delete", "Keep", function() { qmlWebSocketClient.sendGcode("PRINT_START_MAPS DELETE=" + what) }, function() { return page.can })
    }
    Head { title: "Stored Bed Maps"; back: ui.back; note: page.list.length ? "" : ui.noStart }
    Btn { visible: page.list.length > 1; anchors.right: parent.right; label: "Delete all"; enabled: page.can; onTapped: page.drop("ALL", "Delete all bed maps?", "The next print scans the full bed again. You cannot undo this.") }
    Scroll {
        y: 80; width: 738; height: 376; length: rows.height
        Column {
            id: rows
            width: 726; spacing: 8
            Txt { width: 726; height: 58; size: 19; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 2; text: "The printer uses a map for prints within 5\u00b0 of its bed temperature. A quick scan always runs first. Only Quick Scan and Adaptive Scan use the maps." }
            Repeater {
                model: page.list.length
                Rectangle {
                    readonly property var m: page.list[index] || ({ bed: 0, time: 0, checks: 0, plate: "" })
                    width: 726; height: 84; radius: 14; color: T.panel
                    Txt { x: 18; width: 100; height: 84; size: 28; bold: 600; color: T.hot; text: Math.round(parent.m.bed) + "\u00b0" }
                    Txt { x: 124; y: 12; width: 440; height: 30; bold: 600; elide: Text.ElideRight; text: "Measured " + T.when(parent.m.time).replace(/^(Today|Yesterday)/, function(x) { return x.toLowerCase() }) + (parent.m.plate ? "    " + parent.m.plate : "") }
                    Txt { x: 124; y: 43; width: 440; height: 28; size: 19; color: T.muted; text: parent.m.checks === 1 ? "1 check since then" : (parent.m.checks || "No") + " checks since then" }
                    Btn { anchors.right: parent.right; anchors.rightMargin: 10; y: 7; height: 70; size: 20; width: 110; label: "Delete"; enabled: page.can
                          onTapped: page.drop(Math.round(page.list[index].bed), "Delete the map for " + Math.round(page.list[index].bed) + "\u00b0?", "The next print at this temperature scans the full bed again. You cannot undo this.") }
                }
            }
            Rectangle {
                visible: page.list.length === 0; width: 726; height: 84; radius: 14; color: T.panel
                Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; color: T.muted; text: "No map is stored. The next print stores one" }
            }
        }
    }
}
