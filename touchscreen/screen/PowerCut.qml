import QtQuick 2.12

// After a power cut in a print. It takes the place of Sovol's question and answers it
// in the same way. It covers the menu, because the question has to be answered.
Rectangle {
    id: cut
    property bool going: false      // said yes, and the printer is getting back to it
    property bool late: false
    property var job: null
    visible: false
    color: T.bg
    function open() {
        going = false; late = false; job = null; visible = true
        ui.get("/server/history/list?limit=1&order=desc", function(r) { cut.job = r && r.jobs && r.jobs.length ? r.jobs[0] : null })
    }
    function answer(yes) {
        if (yes) ui.onceHold()
        qmlWebSocketClient.plrResumePrint(yes)
        if (yes) { going = true; wait.restart() } else visible = false
    }
    Timer { id: wait; interval: 600000; onTriggered: cut.late = true }
    Connections {
        target: qmlWebSocketClient
        ignoreUnknownSignals: true
        // Sovol's own message says what went wrong
        onPlrResumePrintResult: (msg) => { if (msg === "no" || msg === "clear_no") cut.visible = false }
    }
    Connections { target: ui; onPhaseChanged: if (ui.phase === "printing" && cut.visible) { cut.visible = false; ask.visible = false } }
    MouseArea { anchors.fill: parent }
    Txt { x: 58; y: 28; height: 50; size: 34; bold: 600; text: cut.going ? "The print continues" : "The power went off during a print" }
    Rectangle {
        x: 58; y: 96; width: 738; height: 118; radius: 14; color: T.panel
        Txt { x: 20; y: 14; size: 19; color: T.muted; text: "The last print" }
        Txt { x: 20; y: 40; width: 698; size: 26; bold: 600; text: cut.job ? ui.shortName(cut.job.filename) : "Name not known" }
        Txt { x: 20; y: 76; size: 19; color: T.muted; text: cut.job && cut.job.print_duration > 0 ? "Had been printing for " + T.time(cut.job.print_duration) : "" }
    }
    Txt {
        x: 58; y: 228; width: 738; height: 130; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.2; size: 22; color: T.muted
        text: cut.going ? "The printer heats up and finds its place again. This takes a few minutes." + (ui.message !== "" ? "\n\nNow: " + ui.message : "")
            : "Before you resume, look at the print. It must still be stuck to the bed, with nothing in the way of the toolheads. The printer starts to heat and move immediately."
    }
    Row {
        visible: !cut.going; x: 58; y: 376; spacing: 10
        Btn { width: 364; height: 80; kind: "main"; label: "Resume"; onTapped: cut.answer(true) }
        Btn { width: 364; height: 80; kind: "stop"; icon: "square"; label: "Stop print"; onTapped: ask.sure("Stop this print?", "It cannot continue later. You can start it again from Files.", "Stop print", "Back", function() { cut.answer(false) }) }
    }
    Btn { visible: cut.going && cut.late; x: 58; y: 376; width: 364; height: 80; label: "Close this page"; onTapped: cut.visible = false }
}
