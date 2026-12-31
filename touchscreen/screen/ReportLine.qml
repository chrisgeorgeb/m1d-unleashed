import QtQuick 2.12

// The line Anonymous Error Reporting in Settings, System. Off works at once. On opens the page that tells what is sent
Line {
    id: line
    readonly property var o: ui.reports || ({})
    property var want: null
    readonly property bool on: want !== null ? want : o.on === true
    visible: ui.reports !== null && o.sending === true
    title: "Anonymous Error Reporting"; full: true; toggle: true; value: on ? "On" : "Off"
    help: "Short reports about errors and updates help to correct faults"
    function off() { want = false; ui.post("/server/m1d_report/choose", { on: false }, function(r) { late.restart(); ui.lookReports(); if (r === null) ui.tell("The printer did not take the change. Try again") }) }
    onTapped: if (on) off(); else ui.reportPage = "settings"
    Timer { id: late; interval: 1200; onTriggered: line.want = null }
}
