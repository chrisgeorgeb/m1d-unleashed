import QtQuick 2.12

// The first training of the bed check: the person changes the bed in five steps, and the camera looks at it after each one.
// bed_check.calibration: { step: 1 to steps, steps, text, waits: true while the person does something }
Rectangle {
    id: page
    readonly property var q: ui.bedCheck
    readonly property var c: q.calibration || ({})
    readonly property int step: Math.max(1, Number(c.step) || 1)
    readonly property int count: Number(c.steps) || 5
    readonly property var names: ["Clear the bed", "Put 3 small items on it", "Move the items", "Room light on or off", "Take the items off"]
    readonly property var notes: ["Empty the bed", "Use a light, a dark and a coloured item", "Put each item in a new place", "Change the light in the room", "Empty the bed again"]
    readonly property var beds: [[], [["key", 0.7, 0.25], ["clip", 0.3, 0.35], ["cube", 0.55, 0.7]], [["cube", 0.25, 0.3], ["clip", 0.75, 0.6], ["key", 0.35, 0.75]], [["cube", 0.25, 0.3], ["clip", 0.75, 0.6], ["key", 0.35, 0.75]], []]
    readonly property bool known: count === names.length        // else only the text of the printer
    property string sent: ""
    property string about: ""       // the question and the step that it belongs to
    readonly property string here: q.question + "/" + c.step
    property string missed: ""
    readonly property bool sends: sent !== "" && about === here
    readonly property bool looks: c.waits === false || sends && sent === "done"
    readonly property bool lost: missed === here
    function answer(a) {
        if (sends) return
        var h = here
        sent = a; about = h; missed = ""; limit.restart()
        ui.post("/printer/bed_check/answer", { answer: a, question: q.question }, function(r) { ui.poll(); if (r === null) page.failed(h) })
    }
    function failed(h) { if (about === h && sent !== "") { sent = ""; missed = h } }
    Timer { id: limit; interval: 12000; onTriggered: page.failed(page.about) }
    anchors.fill: parent; color: T.bg
    MouseArea { anchors.fill: parent }
    onHereChanged: ui.wake()
    Component.onCompleted: ui.wake()

    Txt { x: 14; y: 12; width: 826; height: 42; size: 34; bold: 600; text: "First Training" }
    Txt { x: 14; y: 52; width: 826; height: 26; size: 19; color: page.lost ? T.bad : T.muted; text: page.lost ? "The printer did not take the answer. Try again" : page.known ? page.notes[page.step - 1] || "" : T.sentence(String(page.c.text || "")) }
    BedPic { x: 14; y: 84; things: page.known ? page.beds[page.step - 1] || [] : []; dim: page.known && page.step === 4 }
    Rectangle {
        x: 508; y: 84; width: 332; height: 289; radius: 14; color: T.panel
        Steps {
            visible: page.known; x: 20; y: 14; width: 296; tall: 52; size: 20
            list: page.names.map(function(n, i) { return { name: n, state: i + 1 < page.step ? "done" : i + 1 > page.step ? "" : page.looks ? "now" : "you", side: "" } })
        }
        Txt { visible: !page.known; anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 24; bold: 600; text: "Step " + page.step + " of " + page.count }
    }
    Btn { x: 508; y: 383; width: 161; height: 83; kind: "cancel"; label: page.sends && page.sent === "stop" ? "Stopping" : "Cancel"; enabled: !page.sends; onTapped: page.answer("stop") }
    Btn { x: 679; y: 383; width: 161; height: 83; kind: "main"; label: page.looks ? "Looking" : "Done"; enabled: !page.looks && !page.sends; onTapped: page.answer("done") }
}
