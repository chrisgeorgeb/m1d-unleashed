import QtQuick 2.12

// A test found a limit, and a person must look at the printer before it goes on. Nothing moves until Continue.
// c: { title, line: what happened, picture: dock, carriage, out, pull, free or gantry (SceneCheck.qml), head, look: what to do,
//      next: what Continue does, go(done), leave() }. go calls done(reason) if the printer does not take it
Rectangle {
    id: page
    readonly property var c: ui.checkNow || ({})
    readonly property var look: c.look || []
    property bool sent: false
    property string why: ""
    readonly property int looks: c.looks || 0       // the printer looked again, and it is still not right
    onLooksChanged: sent = false
    color: T.bg
    MouseArea { anchors.fill: parent }
    Timer { id: limit; interval: 15000; onTriggered: page.sent = false }
    Txt { x: 30; y: 18; width: 794; height: 44; size: 34; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 24; text: page.c.title || "" }
    Txt { x: 30; y: 62; width: 794; height: 32; size: 23; bold: 600; color: T.hot; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 19; text: page.why !== "" ? page.why : page.c.line || "" }
    Rectangle {
        x: 30; y: 108; width: 420; height: 236; radius: 14; color: T.panel; clip: true
        Scene { x: -40; kind: "check-" + (page.c.picture || "dock"); nth: page.c.head === undefined || page.c.head === null ? -1 : page.c.head }
    }
    Rectangle {
        readonly property bool full: page.look.length > 3
        id: todo
        x: 462; y: 108; width: 362; height: 236; radius: 14; color: T.panel
        Txt { x: 20; y: 12; height: 30; size: 22; bold: 600; text: "Do this first" }
        Column {
            id: steps; objectName: "checkSteps"; x: 20; y: todo.full ? 46 : 52; spacing: todo.full ? 4 : 10
            Repeater {
                model: page.look.length
                Row {
                    spacing: 12
                    Rectangle { width: 30; height: 30; radius: 15; color: T.button; y: 2
                        Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 18; bold: 600; text: index + 1 } }
                    Txt { width: 290; size: todo.full ? 18 : 20; wrapMode: Text.WordWrap; maximumLineCount: 2; lineHeight: 0.95; text: T.wide(page.look[index] || "") }
                }
            }
        }
    }
    Rectangle {
        x: 30; y: 360; width: 328; height: 96; radius: 14; color: T.panel
        Txt { x: 18; y: 10; width: 292; height: 76; size: 19; wrapMode: Text.WordWrap; maximumLineCount: 3; text: page.c.next || "" }
    }
    Btn { x: 370; y: 360; width: 170; height: 96; size: 24; kind: "cancel"; label: "Cancel"; enabled: !page.sent; onTapped: page.c.leave() }
    Btn {
        x: 552; y: 360; width: 272; height: 96; size: 28; kind: "main"; icon: "play"; label: page.sent ? "Starting" : "Continue"; enabled: !page.sent
        onTapped: { page.why = ""; page.sent = true; limit.restart(); page.c.go(function(why) { page.sent = false; page.why = why.charAt(0).toUpperCase() + why.slice(1) }) }
    }
}
