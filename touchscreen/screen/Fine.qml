import QtQuick 2.12

// A small panel with a value and - and +, half as wide as the page
Rectangle {
    id: step
    property string key: ""
    property string label: ""
    property string sub: ""
    property real value: 0
    property real least: 0
    property real most: 1
    property real by: 0.1
    property var words: function(v) { return Math.round(v * 100) + "%" }
    property var script: null
    readonly property real shown: ui.shown(key, value)
    readonly property string note: ui.changing(key, true)
    function change(d) {
        var v = Number(Math.max(least, Math.min(most, Math.round((shown + d) / by) * by)).toFixed(4))
        if (Math.abs(v - shown) > 0.0001) ui.want(key, label, v, script, 600)
    }
    width: 364; height: 74; radius: 14; color: T.panel
    Column {
        x: 16; anchors.verticalCenter: parent.verticalCenter
        Txt { width: 134; size: 20; bold: 500; text: step.label }
        Txt { width: 134; size: 18; color: step.note !== "" ? T.hot : T.muted; text: step.note || step.sub }
    }
    Plain { x: 146; y: 2; icon: "minus"; enabled: step.enabled && step.shown > step.least + 0.0001; onTapped: step.change(-step.by) }
    Txt { x: 212; width: 84; height: 74; horizontalAlignment: Text.AlignHCenter; bold: 600; color: step.enabled ? T.text : T.muted; text: step.words(step.shown) }
    Plain { x: 292; y: 2; icon: "plus"; enabled: step.enabled && step.shown < step.most - 0.0001; onTapped: step.change(step.by) }
}
