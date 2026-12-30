import QtQuick 2.12

// "Is the bed clear?": the printer looked at the bed with its camera before a print, and waits for the answer.
// bed_check: { state, kind: "clear", "again" or "remove", question, guess: "clear", "object" or "unsure", photo, error, spots, learning }
Rectangle {
    id: page
    readonly property var q: ui.bedCheck
    readonly property bool asks: q.state === "asking"
    readonly property bool again: q.kind === "again"
    readonly property bool takes: q.kind === "remove"
    readonly property var learning: q.learning || ({})
    readonly property bool trains: learning.mode !== "ready"
    readonly property bool seems: q.guess === "clear"           // the printer thinks that it is clear
    readonly property string fault: q.error ? T.sentence(String(q.error).charAt(0).toUpperCase() + String(q.error).slice(1)) : ""
    property string sent: ""        // the answer that goes out now
    property int about: -1          // the question it belongs to
    property int missed: -1         // the question whose answer did not arrive
    readonly property bool waits: !asks || sent !== "" && about === q.question
    readonly property bool lost: asks && missed === q.question
    function answer(a) {
        if (waits) return
        var n = q.question
        sent = a; about = n; missed = -1; limit.restart()
        ui.post("/printer/bed_check/answer", { answer: a, question: n }, function(r) { ui.poll(); if (r === null) page.failed(n) })
    }
    function failed(n) { if (about === n && sent !== "") { sent = ""; missed = n } }
    // The buttons are ready again if the printer took the answer, but still asks the same
    Timer { id: limit; interval: 12000; onTriggered: page.failed(page.about) }
    readonly property int number: asks ? Number(q.question) || 0 : -1
    onNumberChanged: if (number >= 0) ui.wake()
    anchors.fill: parent; color: T.bg
    MouseArea { anchors.fill: parent }
    Component.onCompleted: ui.wake()

    Txt { x: 14; y: words.visible ? 12 : 22; width: 826; height: 42; size: 34; bold: 600; text: page.takes ? "Clear The Bed" : page.again ? "Look Again" : "Is The Bed Clear?" }
    Txt {
        id: words
        visible: text !== ""; x: 14; y: 52; width: 826; height: 26; size: 19; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; color: page.lost ? T.bad : T.muted
        text: page.lost ? "The printer did not take the answer. Try again" : page.takes ? "Take the object off. The print waits."
            : page.again ? (page.trains ? "This is training object detection. " : "") + (place.shows ? "The printer sees something here." : "The printer sees something.")
            : page.trains ? "This is training object detection. Your answer allows the printer to build a model to improve accuracy." : ""
    }
    BedPic {
        id: place
        x: 14; y: 84; spots: page.q.spots || []
        photo: ui.bedPhoto(page.q.photo)
    }
    Rectangle {
        x: 508; y: 84; width: 332; height: page.trains ? 96 : 196; radius: 14; color: T.panel
        Rectangle {
            id: sign
            x: 20; width: 40; height: 40; radius: 20; anchors.verticalCenter: parent.verticalCenter; color: page.seems ? T.okBack : Qt.rgba(T.push.r, T.push.g, T.push.b, 0.25)
            Image { anchors.centerIn: parent; width: 26; height: 26; smooth: true; mipmap: true; source: page.seems ? "icons/check-ok.png" : T.icon("eye") }
        }
        Column {
            x: 76; width: 246; anchors.verticalCenter: parent.verticalCenter
            Txt { width: parent.width; size: 24; bold: 600; text: page.seems ? "It looks clear" : page.q.guess === "object" ? "It sees something" : "It is not sure" }
            Txt { width: parent.width; size: 19; color: page.fault !== "" ? T.hot : T.muted; wrapMode: Text.WordWrap; maximumLineCount: page.trains ? 2 : 4; text: page.fault !== "" ? page.fault : "The printer's guess" }
        }
    }
    Rectangle {
        visible: page.trains; x: 508; y: 190; width: 332; height: 90; radius: 14; color: T.panel
        Txt { x: 18; y: 12; height: 34; bold: 600; text: "Training" }
        Txt { anchors.right: parent.right; anchors.rightMargin: 18; y: 12; height: 34; size: 20; bold: 600; color: T.timeTint; text: (page.learning.answers || 0) + " of " + (page.learning.needed || 30) }
        BedBar { x: 18; y: 56; width: 296; share: (page.learning.answers || 0) / (page.learning.needed || 30) }
    }
    // The two buttons keep their places. The white one follows the guess
    Btn {
        x: 508; y: 290; width: 332; height: 83; enabled: !page.waits
        kind: page.takes || page.seems && !page.again ? "main" : "plain"
        label: !page.asks || page.waits && page.sent === "done" ? "Looking" : page.takes ? "Done" : page.waits && page.sent === "clear" ? "Continuing" : "Bed Is Clear"
        onTapped: page.answer(page.takes ? "done" : "clear")
    }
    Btn {
        x: 508; y: 383; width: 332; height: 83; enabled: !page.waits
        kind: page.takes ? "stop" : page.seems && !page.again ? "plain" : "main"
        label: page.takes ? (page.waits && page.sent === "stop" ? "Stopping" : "Stop Print") : "Something Is There"
        onTapped: if (!page.takes) page.answer("object"); else {
            var n = page.q.question
            ask.sure("Stop this print?", "You can start it again from Files.", "Stop print", "Keep printing", function() { page.answer("stop") }, function() { return page.takes && !page.waits && page.q.question === n })
        }
    }
}
