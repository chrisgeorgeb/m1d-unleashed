import QtQuick 2.12

// The setting Anonymous Error Reporting in Settings, System. As the other settings with choices: a touch opens it, and what a report holds stands above On and Off
Rectangle {
    id: line
    readonly property var o: ui.reports || ({})
    property var want: null         // the touched one shows at once, the printer answers later
    readonly property bool on: want !== null ? want : o.on === true
    readonly property string about: /^https:\/\//.test(String(o.about || "")) ? String(o.about) : ""
    property bool open: false
    property bool example: false
    readonly property real peek: example ? 282 : 0      // the example opens below the choices: the page goes down to it
    signal opened()
    onOpenChanged: if (!open) example = false
    onVisibleChanged: if (!visible) open = false
    visible: ui.reports !== null && o.sending === true
    width: 726; height: 76 + (open ? inside.height + 14 : 0); radius: 14; color: T.panel
    function put(v) {
        if (v === on && o.asked === true) return
        want = v
        ui.post("/server/m1d_report/choose", { on: v }, function(r) { late.restart(); ui.lookReports(); if (r !== null) ui.reportDone = true; else ui.tell("The printer did not take the change. Try again") })
    }
    Timer { id: late; interval: 1200; onTriggered: line.want = null }
    Item {
        width: parent.width; height: 76
        Column {
            x: 18; anchors.verticalCenter: parent.verticalCenter; width: 570
            Txt { width: parent.width; bold: 500; text: "Anonymous Error Reporting" }
            Txt { width: parent.width; size: 19; color: T.muted; text: "Short reports about errors and updates help to correct faults" }
        }
        Txt { anchors.right: parent.right; anchors.rightMargin: 50; height: parent.height; bold: 500; text: line.on ? "On" : "Off" }
        Image { x: 686; anchors.verticalCenter: parent.verticalCenter; width: 26; height: 26; rotation: line.open ? 180 : 0; source: T.icon("chevron-down-m"); smooth: true; mipmap: true }
        MouseArea { anchors.fill: parent; onClicked: { line.open = !line.open; if (line.open) line.opened() } }
    }
    Column {
        id: inside
        visible: line.open; x: 18; y: 76; width: 690; spacing: 8
        Item {
            width: 690; height: 206
            ReportFacts { width: 510; count: 4; tall: 46 }
            Rectangle {
                opacity: code.status === Image.Ready ? 1 : 0; x: 560; y: 2; width: 130; height: 130; radius: 10; color: "white"
                Image { id: code; anchors.fill: parent; anchors.margins: 8; source: line.open && line.about !== "" ? "image://qr/" + encodeURIComponent(line.about) : ""; fillMode: Image.PreserveAspectFit; smooth: false }
            }
            Txt { visible: code.status === Image.Ready; x: 545; y: 136; width: 160; height: 66; size: 17; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 3; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignTop; text: "Scan to read the full list and the source code" }
        }
        // The example at the left, the choice at the right
        Row {
            spacing: 6
            Btn { width: 226; height: 66; size: 20; icon: "eye"; label: line.example ? "Hide Example" : "See an Example"; onTapped: { rows.kind = 0; line.example = !line.example; line.opened() } }
            Repeater {
                model: 2
                Rectangle {
                    id: item
                    readonly property bool yes: index === 1
                    readonly property bool now: line.on === yes
                    width: 226; height: 66; radius: 12; color: now || touch.pressed ? T.pressed : T.button
                    Rectangle {
                        x: 14; anchors.verticalCenter: parent.verticalCenter; width: 26; height: 26; radius: 6; color: item.now ? T.ok : "transparent"; border.width: item.now ? 0 : 2; border.color: T.muted
                        Image { visible: item.now; anchors.centerIn: parent; width: 20; height: 20; source: T.lit ? "icons/check.png" : "icons/check-d.png"; smooth: true; mipmap: true }
                    }
                    Txt { x: 52; width: 160; height: parent.height; bold: 600; size: 20; text: item.yes ? "On" : "Off" }
                    MouseArea { id: touch; anchors.fill: parent; onClicked: line.put(item.yes) }
                }
            }
        }
        Row {
            visible: line.example; spacing: 6
            Repeater { model: rows.kinds; Btn { width: 226; height: 60; size: 20; label: modelData[1]; on: rows.kind === index; onTapped: rows.kind = index } }
        }
        Txt { visible: line.example; width: 690; height: 26; size: 19; color: T.muted; text: rows.shown.note }
        ReportRows { id: rows; visible: line.example; width: 690 }
    }
}
