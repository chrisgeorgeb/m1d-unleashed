import QtQuick 2.12

// A question or a message over the page. No covers the page without freezing it.
Rectangle {
    id: ask
    property string title: ""
    property string body: ""
    property string yes: ""
    property string no: ""
    property var action: null
    property bool danger: false     // red, for what interrupts work or can't be taken back
    property string half: ""        // a button between the two, for a second way to do it
    property var middle: null
    property var other: null        // what the left button does, if it does something
    property var still: null        // says if the question still makes sense; it closes when it doesn't
    // Start on this question is also the answer for the camera check, so that the printer does not ask the same again
    readonly property bool empties: title === "Is the bed empty?"
    property bool prints: false     // a test print starts: then it counts for the start of that print too
    function accept(go) { var said = empties; visible = false; if (said) ui.bedSaid(prints); if (go) go() }
    readonly property bool holds: still === null || still() === true
    onHoldsChanged: Qt.callLater(look)      // later, because pausing a print looks like neither for a moment
    function look() { if (still !== null && !still()) visible = false }

    function show(t, b, y, n, f) { title = t; body = b; yes = y; no = n || ""; action = f || null; other = null; danger = false; still = null; half = ""; middle = null; prints = false; visible = true }
    function choose(t, b, y, f, m, g, n) { show(t, b, y, n, f); half = m; middle = g }
    // Asks before stopping something. It carries on meanwhile, and the question goes if it ends first.
    function sure(t, b, y, n, f, whileTrue) { show(t, b, y, n, f); danger = true; still = whileTrue || null }
    visible: false
    color: T.shade
    MouseArea { anchors.fill: parent }
    Rectangle {
        anchors.centerIn: parent
        width: 620; height: column.height + 40; radius: 18; color: T.panel
        Column {
            id: column
            readonly property real each: ask.half !== "" ? 186 : 285       // the same size and place in all questions
            x: 20; y: 20; width: parent.width - 40; spacing: 14
            Txt { width: parent.width; size: 28; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 20; text: T.wide(ask.title) }
            Txt { width: parent.width; color: T.muted; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.15; text: T.wide(ask.body) }
            Row {
                anchors.right: parent.right; spacing: 10
                Btn { kind: "cancel"; visible: ask.no !== ""; width: column.each; height: 80; label: ask.no; onTapped: { var go = ask.other; ask.visible = false; if (go) go() } }
                Btn { width: column.each; height: 80; visible: ask.half !== ""; label: ask.half; onTapped: ask.accept(ask.middle) }
                Btn {
                    kind: ask.danger ? "stop" : "main"; width: column.each; height: 80; label: ask.yes
                    onTapped: ask.accept(ask.action)
                }
            }
        }
    }
}
