import QtQuick 2.12

// A line with a value and - and + buttons. The new value shows at once. Quick touches go out as one.
Rectangle {
    id: step
    property string key: ""         // its name among the changes that wait for the printer
    property string label: ""
    property string sub: ""
    property real value: 0
    property real least: 0
    property real most: 1
    property real by: 0.1
    property bool centred: false    // 0 is in the middle, not at the end
    property var words: function(v) { return v > 0.001 ? Math.round(v * 100) + "%" : "Off" }
    property var script: null       // function(value): the command
    readonly property real shown: ui.shown(key, value)
    readonly property string note: ui.changing(key)
    width: 738; height: 72; radius: 14; color: T.panel; border.width: enabled ? 0 : 2; border.color: T.line
    function change(d) {
        var v = Number(Math.max(least, Math.min(most, Math.round((shown + d) / by) * by)).toFixed(4))
        if (Math.abs(v - shown) > 0.0001) ui.want(key, label, v, script, 600)
    }
    Column {
        x: 18; anchors.verticalCenter: parent.verticalCenter
        Txt { bold: 500; text: step.label }
        Txt { visible: text !== ""; size: 19; color: step.note !== "" ? T.hot : T.muted; text: step.note || step.sub }
    }
    Row {
        anchors.right: parent.right; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter
        Btn { icon: "minus"; width: 80; height: 64; enabled: step.shown > step.least + 0.0001; onTapped: step.change(-step.by) }
        Txt { width: 124; height: 64; horizontalAlignment: Text.AlignHCenter; bold: 600; text: step.words(step.shown) }
        Btn { icon: "plus"; width: 80; height: 64; enabled: step.shown < step.most - 0.0001; onTapped: step.change(step.by) }
    }
}
