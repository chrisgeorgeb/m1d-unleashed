import QtQuick 2.12

Item {
    id: page
    property var on: [true, true, true, true, true, true, true]
    readonly property var now: { var out = []; for (var n = 0; n < 7; n++) out.push(ui.active(n)); return out }
    readonly property bool changed: on.some(function(v, n) { return v !== now[n] })
    function start() { on = now.slice() }
    function flip(n) { var l = on.slice(); l[n] = !l[n]; on = l }
    function save() {
        for (var n = 0; n < 7; n++) if (on[n] !== now[n]) qmlWebSocketClient.setNozzleEnable(n, on[n])
        ui.restartSoon()
        wait.show("Restarting the printer software")
        ui.back()
    }
    Head { title: "Disable Toolheads"; back: ui.back }
    Btn { anchors.right: parent.right; kind: "main"; label: "Save"; width: 160; idle: !page.changed; enabled: !ui.printing && ui.free && !ui.busy
        onTapped: ask.show("Save and restart?", "The printer software restarts, and the printer homes again before it next moves.", "Save", "Cancel", page.save) }
    Txt { y: 80; width: 738; height: 30; color: T.muted; text: "The printer does not use a disabled toolhead. Touch a toolhead to change it." }
    Row {
        y: 124; spacing: 8
        Repeater {
            model: 7
            Rectangle {
                width: 98.5; height: 250; radius: 14; color: press.pressed ? T.pressed : T.panel
                Spool { x: 19; y: 22; width: 60; full: page.on[index] && ui.heads[index].state > 0; filament: ui.heads[index].color; opacity: page.on[index] ? 1 : 0.3 }
                Txt { y: 98; width: parent.width; horizontalAlignment: Text.AlignHCenter; size: 24; bold: 600; text: "T" + index }
                Toggle { x: (parent.width - width) / 2; y: 152; on: page.on[index] }
                Txt { y: 200; width: parent.width; height: 28; horizontalAlignment: Text.AlignHCenter; size: 19; color: page.on[index] ? T.text : T.muted; text: page.on[index] ? "Enabled" : "Disabled" }
                MouseArea { id: press; anchors.fill: parent; onClicked: page.flip(index) }
            }
        }
    }
}
