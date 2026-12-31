import QtQuick 2.12

// One maintenance job: how to do it, when it is due, and how often you want it
Item {
    id: page
    property string key: ""         // stays the same while this page closes
    readonly property var j: (ui.care.jobs || {})[key] || ({})
    readonly property bool known: j.title !== undefined
    readonly property bool due: j.state === "due" && !j.postponed
    onVisibleChanged: if (visible) key = ui.careJob; else { hours.flush(); days.flush() }
    function send(command, more) { qmlWebSocketClient.sendGcode("MAINTENANCE_" + command + " JOB=" + key + (more || "")) }

    Head { title: "Maintenance"; back: ui.back }
    Row {
        anchors.right: parent.right; spacing: 8; enabled: ui.online && page.known
        Btn { visible: page.j.can_undo === true; label: "Undo"; onTapped: page.send("UNDO") }
        Btn { visible: page.due; icon: "alarm-clock"; label: "Snooze"; onTapped: { var k = page.key; ui.askSnooze(T.tools(page.j.title), function(d) { if (page.key === k) page.send("LATER", d > 0 ? " DAYS=" + d : "") }, function() { return page.visible && page.due }) } }
        readonly property bool fresh: page.j.can_undo === true && typeof page.j.last_done === "number" && Date.now() / 1000 - page.j.last_done < 3600      // just now: Undo is beside it
        Btn { kind: "main"; icon: "check"; label: parent.fresh ? "Completed" : "Mark as completed"; enabled: !parent.fresh; onTapped: page.send("DONE") }
    }
    Rectangle {
        y: 80; width: 738; height: 196; radius: 14; color: T.panel
        Txt { x: 18; y: 12; width: 702; size: 26; bold: 600; text: T.tools(page.j.title) }
        Txt { x: 18; y: 48; width: 702; color: page.due ? T.hot : page.j.state === "soon" || page.j.state === "due" ? T.hot : page.j.state === "off" ? T.muted : T.timeTint; text: page.known ? ui.careLeft(page.j) : "" }
        Txt { x: 18; y: 78; width: 702; height: 78; wrapMode: Text.WordWrap; maximumLineCount: 3; verticalAlignment: Text.AlignTop; text: T.tools(page.j.how) }
        Txt {
            x: 18; y: 160; width: 702; size: 19; color: T.muted
            text: !page.known ? "" : page.j.recorded === false ? "Never completed. Counted from the first print."
                : typeof page.j.last_done === "number" ? "Last completed " + Qt.formatDate(new Date(page.j.last_done * 1000), "d MMMM yyyy") : "Completed"
        }
    }
    Row {
        y: 286; spacing: 10; enabled: ui.ready && page.known
        Every { id: hours; label: "Every"; unit: "hours"; value: page.j.every_hours || 0; onChosen: page.send("SET", " HOURS=" + value) }
        Every { id: days; label: "Or every"; unit: "days"; value: page.j.every_days || 0; onChosen: page.send("SET", " DAYS=" + value) }
    }
    Txt {
        y: 398; width: reset.visible ? 560 : 738; height: 58; size: 19; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 2
        text: !page.known ? "" : page.j.changed_by_owner ? "Your own interval" : ""
    }
    Btn { id: reset; visible: page.j.changed_by_owner === true; anchors.right: parent.right; y: 398; height: 58; label: "Put back"; onTapped: ask.sure("Put the times back?", "Your own times for this job are replaced by the standard ones.", "Put back", "Cancel",
                                                 function() { hours.wanted = -1; days.wanted = -1; page.send("SET", " RESET=1") }) }
}
