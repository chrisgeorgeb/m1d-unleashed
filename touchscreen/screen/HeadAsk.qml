import QtQuick 2.12

// A toolhead that the print needs is not in its dock. The printer waits for the answer.
// head_dock_check: { state, question, title, text, answers: [[id, label]], asked_for, heads: seven words, at_start, goes_on_in, heads_cooled }
Rectangle {
    id: page
    readonly property var q: ui.dockCheck
    readonly property bool back: q.goes_on_in !== undefined && q.goes_on_in >= 0        // it is there again
    readonly property var answers: (q.answers || []).filter(function(a) { return a[0] !== "cancel" })
    property string sent: ""        // the answer that goes out now
    property int about: -1          // the question it belongs to
    readonly property bool waits: sent !== "" && about === q.question
    property bool lost: false
    function answer(a) {
        sent = a; about = q.question; lost = false; limit.restart()
        ui.post("/printer/head_dock_check/answer", { answer: a, question: q.question }, function(r) { ui.poll(); if (!r || (r.result || {}).accepted === false || r.accepted === false) page.failed() })
    }
    function failed() { sent = ""; lost = true }
    Timer { id: limit; interval: 12000; onTriggered: page.failed() }
    anchors.fill: parent; color: T.bg
    MouseArea { anchors.fill: parent }
    Component.onCompleted: ui.wake()

    Txt { x: 30; y: 18; width: 794; height: 44; size: 34; bold: 600; elide: Text.ElideRight; text: T.wide(page.q.title) }
    Txt { x: 30; y: 62; width: 794; height: 32; size: 22; bold: 600; color: page.back ? T.ok : T.hot; text: page.back ? "The print continues in " + page.q.goes_on_in + " s" : page.q.at_start ? "The print start waits for you" : "The print waits for you" }
    // The docks, from the front. The head that is not there has an orange frame
    Rectangle {
        x: 30; y: 108; width: 794; height: 150; radius: 14; color: T.panel
        Repeater {
            model: 7
            Item {
                readonly property string is: (page.q.heads || [])[index] || "unknown"
                readonly property bool gone: is === "missing"
                x: 20 + index * 109; y: 12; width: 100; height: 126
                Rectangle { anchors.fill: parent; radius: 10; color: "transparent"; border.width: parent.gone ? 3 : 0; border.color: T.hot }
                Hotend { visible: !parent.gone; anchors.horizontalCenter: parent.horizontalCenter; y: -7 }
                Txt { y: 74; width: 100; horizontalAlignment: Text.AlignHCenter; size: 22; bold: 600; color: parent.gone ? T.hot : T.text; text: "T" + index }
                Txt { y: 98; width: 100; horizontalAlignment: Text.AlignHCenter; size: 18; color: parent.gone ? T.hot : T.muted; text: ({ fixed: "Fixed", docked: index === 0 ? "Fixed" : "Docked", carriage: "On carriage", missing: "Missing", off: "Off" })[parent.is] || "" }
            }
        }
    }
    Txt { x: 30; y: 268; width: 794; height: 56; size: 21; wrapMode: Text.WordWrap; maximumLineCount: 2; color: page.lost ? T.bad : T.text
          text: page.lost ? "The printer did not take the answer. Try again." : page.back ? "You do not have to do anything." : T.wide(page.q.text) }
    Txt { visible: page.q.heads_cooled === true; x: 30; y: 326; width: 794; height: 26; size: 19; color: T.hot; text: "The toolheads are cooler while the printer waits. They heat again after your answer." }

    Btn { x: 30; y: 360; width: 220; height: 96; size: 24; kind: "stop"; icon: "x"; label: page.waits && page.sent === "cancel" ? "Stopping" : "Stop print"; enabled: !page.waits
          onTapped: ask.sure("Stop this print?", "It cannot continue later. You can start it again from Files.", "Stop print", "Keep printing", function() { page.answer("cancel") }, function() { return !page.waits }) }
    Row {
        x: 262; y: 360; spacing: 12; layoutDirection: Qt.RightToLeft; width: 562
        Repeater {
            model: page.answers.length
            Btn {
                readonly property var a: page.answers[index] || ["", ""]
                width: page.answers.length === 1 ? 282 : (562 - (page.answers.length - 1) * 12) / page.answers.length; height: 96; size: page.answers.length > 2 ? 18 : 23
                kind: a[0] === "continue" ? "main" : "plain"; label: page.waits && page.sent === a[0] ? "Continuing" : T.wideIf(a[1], page.answers.length > 1 ? 20 : 30); enabled: !page.waits; onTapped: page.answer(a[0])
            }
        }
    }
}
