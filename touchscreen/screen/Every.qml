import QtQuick 2.12

// An interval with - and + buttons. The new value shows at once, and the printer's
// own value takes over again a few seconds later.
Rectangle {
    id: every
    property string label: ""
    property string unit: ""
    property int value: 0           // 0 is off
    property int by: 10
    property int wanted: -1
    readonly property int shown: wanted >= 0 ? wanted : value
    signal chosen(int value)
    width: 364; height: 104; radius: 14; color: T.panel
    function change(up) {
        wanted = up ? Math.min(2000, (Math.floor(shown / by) + 1) * by) : Math.max(0, (Math.ceil(shown / by) - 1) * by)
        settle.restart(); send.restart()
    }
    function flush() { if (send.running) { send.stop(); chosen(wanted) } wanted = -1 }
    Timer { id: send; interval: 700; onTriggered: every.chosen(every.wanted) }
    Timer { id: settle; interval: 4000; onTriggered: every.wanted = -1 }
    Btn { x: 6; y: 17; icon: "minus"; enabled: every.shown > 0; onTapped: every.change(false) }
    Column {
        anchors.centerIn: parent; width: 200
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; size: 19; color: T.muted; text: every.label }
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; bold: 600; size: 24; text: every.shown > 0 ? every.shown + " " + every.unit : "Off" }
    }
    Btn { anchors.right: parent.right; anchors.rightMargin: 6; y: 17; icon: "plus"; enabled: every.shown < 2000; onTapped: every.change(true) }
}
