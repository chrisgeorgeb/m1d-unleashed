import QtQuick 2.12

// The Object Detection Test asks a person to put an object on the bed, and later to take it off.
// self_test: { question: { title, text } }. bed_check keeps the question: { question: its number, photo, spots, guess }
Rectangle {
    id: page
    readonly property var ask1: ui.selfTest.question || ({})
    readonly property var q: ui.bedCheck
    readonly property bool asks: q.state === "asking"
    readonly property bool takes: String(ask1.title || "").indexOf("Take") === 0
    property string sent: ""        // the answer that goes out now
    property int about: -1          // the question it belongs to
    property int missed: -1         // the question whose answer did not arrive
    readonly property int number: asks ? Number(q.question) || 0 : -1
    readonly property bool waits: !asks || sent !== "" && about === number
    readonly property bool lost: asks && missed === number
    function answer(a) {
        if (waits) return
        var n = number
        sent = a; about = n; missed = -1; limit.restart()
        ui.post("/printer/bed_check/answer", { answer: a, question: n }, function(r) { ui.poll(); if (r === null) page.failed(n) })
    }
    function failed(n) { if (about === n && sent !== "") { sent = ""; missed = n } }
    // The buttons are ready again if the printer took the answer, but still asks the same
    Timer { id: limit; interval: 12000; onTriggered: page.failed(page.about) }
    onNumberChanged: if (number >= 0) ui.wake()
    anchors.fill: parent; color: T.bg
    MouseArea { anchors.fill: parent }
    Component.onCompleted: ui.wake()

    Txt { x: 14; y: 12; width: 826; height: 42; size: 34; bold: 600; text: page.ask1.title || "" }
    Txt { x: 14; y: 52; width: 826; height: 26; size: 19; color: page.lost ? T.bad : T.muted; text: page.lost ? "The printer did not take the answer. Try again" : "Object Detection Test" }
    BedPic {
        x: 14; y: 84; spots: page.takes ? page.q.spots || [] : []
        things: page.takes ? [] : [["cube", 0.5, 0.5]]
        photo: page.takes ? ui.bedPhoto(page.q.photo) : ""
    }
    Rectangle {
        x: 508; y: 84; width: 332; height: 196; radius: 14; color: T.panel
        Column {
            x: 20; width: 292; anchors.verticalCenter: parent.verticalCenter; spacing: 8
            Txt { visible: page.takes; width: parent.width; size: 24; bold: 600; color: page.q.guess === "object" ? T.ok : T.hot; text: page.q.guess === "object" ? "It sees the object" : page.q.guess === "clear" ? "It does not see it" : "It is not sure" }
            Txt { width: parent.width; size: 21; color: page.takes ? T.muted : T.text; wrapMode: Text.WordWrap; maximumLineCount: 5; text: page.ask1.text || "" }
        }
    }
    Btn { x: 508; y: 290; width: 332; height: 83; kind: "main"; enabled: !page.waits; label: page.waits && page.sent !== "stop" ? "Looking" : "Done"; onTapped: page.answer("done") }
    Btn { x: 508; y: 383; width: 332; height: 83; kind: "stop"; enabled: !page.waits; label: page.waits && page.sent === "stop" ? "Stopping" : "Cancel"; onTapped: page.answer("stop") }
}
