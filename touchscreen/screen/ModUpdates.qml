import QtQuick 2.12

// The line Automatic Updates in Settings, System. The part of Moonraker that installs reads this file: it starts by itself only where the owner has this switch
Line {
    id: line
    readonly property var o: ui.mod || ({})
    property var want: null         // the switch moves at once, the printer answers later
    readonly property bool on: want !== null ? want : o.auto === true
    readonly property string from: !(o.autoFrom > 0) ? "" : T.dayAhead(new Date(o.autoFrom * 1000)) || T.clock(new Date(o.autoFrom * 1000))
    visible: ui.mod !== null && o.byHand !== true && o.auto !== undefined
    title: "Automatic Updates"; full: true; toggle: true; value: on ? "On" : "Off"
    help: on && ui.newMod !== "" && !o.autoNote ? "Installs M1D Unleashed " + ui.newMod + (from !== "" ? " when the printer is idle, from " + from : " when the printer has been idle for 30 minutes") : "Installs new versions of M1D Unleashed when the printer is idle"
    function put(v) { want = v; ui.post("/server/m1d_update/auto", { on: v }, function() { late.restart(); ui.lookMod() }) }
    onTapped: if (on) put(false); else ask.show("Install new versions automatically?", "The printer installs a new version 2 days after its release, when it has been idle for 30 minutes. This screen tells you one minute before. The printer software and this screen restart.", "Switch on", "Cancel", function() { line.put(true) })
    Timer { id: late; interval: 1200; onTriggered: line.want = null }
}
