import QtQuick 2.12

// Pause before a layer, to change a colour by hand or put something in the print
Item {
    id: page
    readonly property var a: ui.ahead
    readonly property int first: Math.max(2, (a.layer || 0) + 1)
    readonly property int last: a.layers || 2
    readonly property int fixed: a.pause_at || 0
    property int picked: 0
    readonly property int chosen: Math.max(first, Math.min(last, picked || first + 9))
    readonly property bool usable: ui.aheadReady && ui.printing && first <= last
    onVisibleChanged: picked = 0
    function move(by) { picked = Math.max(first, Math.min(last, chosen + by)) }

    Head { title: "Pause at Layer"; back: ui.back }
    Rectangle {
        y: 80; width: 738; height: 92; radius: 14; color: T.panel
        Column {
            x: 18; anchors.verticalCenter: parent.verticalCenter
            Txt { bold: 600; color: page.fixed ? T.hot : T.text; text: page.fixed ? "Pauses before layer " + page.fixed : "No pause set" }
            Txt { size: 19; color: T.muted; text: page.usable ? (page.a.layer ? "Now on layer " + page.a.layer + " of " + page.a.layers : page.a.layers + " layers in this print") : ui.printing ? "Reading the file, or it has no layers left" : "Nothing is printing" }
        }
        Btn { visible: page.fixed > 0; anchors.right: parent.right; anchors.rightMargin: 11; y: 11; label: "Do not pause"; enabled: ui.ready; onTapped: qmlWebSocketClient.sendGcode("LAYER_PAUSE OFF=1") }
    }
    Rectangle {
        y: 182; width: 738; height: 178; radius: 14; color: T.panel; opacity: page.usable ? 1 : T.faint; enabled: page.usable
        Txt { y: 16; width: parent.width; horizontalAlignment: Text.AlignHCenter; color: T.muted; text: "Pause before layer" }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter; y: 66; spacing: 8
            Repeater {
                model: [-50, -10, -1, 0, 1, 10, 50]
                Item {
                    width: modelData ? 86 : 150; height: 84
                    Btn { visible: modelData !== 0; width: 86; height: 84; label: (modelData > 0 ? "+" : "−") + Math.abs(modelData); onTapped: page.move(modelData) }
                    Txt { visible: modelData === 0; anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 48; bold: 600; text: page.chosen }
                }
            }
        }
    }
    // The next layer can begin while a person touches the button. NEXT takes the first one that has not begun, a number would be refused
    Row {
        y: 376; spacing: 10
        Btn { width: 364; height: 80; label: "At the next layer"; enabled: page.usable && ui.ready; onTapped: qmlWebSocketClient.sendGcode("LAYER_PAUSE NEXT=1") }
        Btn { width: 364; height: 80; kind: "main"; label: "Pause before layer " + page.chosen; enabled: page.usable && ui.ready; onTapped: qmlWebSocketClient.sendGcode(page.chosen <= page.first ? "LAYER_PAUSE NEXT=1" : "LAYER_PAUSE LAYER=" + page.chosen) }
    }
}
