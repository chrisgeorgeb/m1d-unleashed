import QtQuick 2.12

// An error: the cause, then what to do
Item {
    id: fault
    property string title: ""
    property string sub: ""
    property var o: ({ title: "", what: "", steps: [] })
    property int head: -1           // the toolhead that needs filament: its spool shows at the right
    property int done: 0            // how many steps are complete
    property string full: ""        // the printer's own words, in place of the steps
    Txt { x: 14; width: 546; height: 42; size: 34; bold: 600; text: fault.title }
    Txt { x: 14; y: 42; width: 546; color: T.muted; text: fault.sub }
    Row {
        anchors.right: parent.right; spacing: 10
        Btn { icon: ui.wifi ? "wifi" : "wifi-m"; width: 70; height: 72; onTapped: ui.openWifi() }
        Btn { icon: "bell"; width: 70; height: 72; onTapped: ui.open("messages") }
    }
    Rectangle {
        y: 82; width: 738; height: 290; radius: 14; color: T.panel
        Image { x: 20; y: 26; width: 40; height: 40; source: T.icon("triangle-alert"); smooth: true; mipmap: true }
        Column {
            x: 76; y: 18; width: fault.head >= 0 ? 510 : 644
            Txt { width: parent.width; size: 26; bold: 600; color: T.bad; text: T.wide(fault.o.title) }
            Txt { width: parent.width; color: T.muted; fontSizeMode: fault.o.steps.length ? Text.HorizontalFit : Text.FixedSize; minimumPixelSize: 16; wrapMode: fault.o.steps.length ? Text.NoWrap : Text.Wrap; maximumLineCount: fault.o.steps.length ? 1 : 7; text: fault.full === "" ? T.wide(fault.o.what) : "" }
        }
        Column {
            visible: fault.head >= 0 && fault.full === ""; anchors.right: parent.right; anchors.rightMargin: 24; y: 20; spacing: 4
            Spool { anchors.horizontalCenter: parent.horizontalCenter; width: 72; full: fault.head >= 0 && (ui.heads[fault.head].state === 1 || ui.heads[fault.head].state === 2 || ui.heads[fault.head].state !== 0 && ui.canLoad(fault.head)); share: ui.shareOf(Math.max(0, fault.head)); filament: ui.heads[Math.max(0, fault.head)].color }
            Txt { width: 110; height: 26; size: 19; bold: 600; horizontalAlignment: Text.AlignHCenter; text: "Toolhead " + fault.head }
        }
        Column {
            visible: fault.full === "" && fault.o.steps.length > 0; x: 20; y: 96; spacing: fault.o.steps.length > 3 ? 3 : 10
            Txt { bold: 600; text: "What to do" }
            Repeater {
                model: fault.o.steps
                Row {
                    spacing: 14
                    Rectangle { width: 32; height: 32; radius: 16; color: T.button
                        Txt { visible: index >= fault.done; anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 18; bold: 600; text: index + 1 }
                        Image { visible: index < fault.done; anchors.centerIn: parent; width: 22; height: 22; source: T.okIcon; smooth: true; mipmap: true } }
                    Txt { width: 650; height: 32; size: 21; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; bold: fault.done > 0 && index === fault.done ? 600 : 400; color: index < fault.done ? T.muted : T.text; text: T.wide(fault.head >= 0 ? String(modelData).replace("Touch Filament and load", "Touch Load") : modelData) }
                }
            }
        }
        Scroll {
            visible: fault.full !== ""; x: 20; y: 70; width: 704; height: 206; length: words.height
            Txt { id: words; width: 690; size: 19; wrapMode: Text.WrapAtWordBoundaryOrAnywhere; elide: Text.ElideNone; text: fault.full }
        }
    }
}
