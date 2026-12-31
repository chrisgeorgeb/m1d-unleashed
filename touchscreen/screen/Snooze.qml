import QtQuick 2.12

// How long a reminder stays away
Rectangle {
    id: page
    property string name: ""
    property var action: null
    property var still: null            // it closes when the job is not due any more
    readonly property bool holds: still === null || still() === true
    onHoldsChanged: if (!holds) visible = false
    function show(what, f, whileTrue) { name = what; action = f; still = whileTrue || null; visible = true }
    visible: false; color: T.shade
    MouseArea { anchors.fill: parent }
    Rectangle {
        anchors.centerIn: parent; width: 620; height: 318; radius: 18; color: T.panel
        Image { x: 24; y: 26; width: 32; height: 32; source: T.icon("alarm-clock"); smooth: true; mipmap: true }
        Txt { x: 68; y: 20; width: 530; height: 44; size: 28; bold: 600; text: "Snooze" }
        Txt { x: 24; y: 68; width: 572; height: 30; color: T.muted; text: page.name }
        Row {
            x: 20; y: 116; spacing: 10
            Repeater {
                model: [["1 Day", 1], ["3 Days", 3], ["1 Week", 7], ["1 Month", 30]]
                Btn { width: 137; height: 80; label: modelData[0]; onTapped: { var f = page.action; page.visible = false; if (f) f(modelData[1]) } }
            }
        }
        Btn { kind: "cancel"; x: 20; y: 214; width: 580; height: 80; label: "Cancel"; onTapped: page.visible = false }
    }
}
