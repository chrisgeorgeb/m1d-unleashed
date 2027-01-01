import QtQuick 2.12
import "Fault.js" as F

// Klipper stopped with a fault: the cause, what to do, its own words, and the ways to start it again
Fault {
    id: page
    property bool own: false        // showing the printer's own words
    onVisibleChanged: own = false
    readonly property string said: String((qmlWebSocketParseProfiles.parseDeviceStatesProfile() || {}).webhooks_state_message || (ui.s.webhooks || {}).state_message || "").trim()
    // Klipper adds the same advice on how to restart to every fault
    readonly property string what: said.replace(/\s*(Once the underlying issue is corrected|Please correct the config)[\s\S]*$/, "").replace(/\s*Printer is (shutdown|halted)\s*$/, "").trim()
    // While the printer starts again its message is gone. The cause stays until it is ready
    property string kept: ""
    readonly property string mixed: what
    onMixedChanged: if (what !== "" && !/not ready|is ready|is starting|startup/i.test(what)) { kept = what; ui.stopCause = what }
    Connections { target: ui; onReadyChanged: if (ui.ready) page.kept = "" }
    readonly property string cause: what === "" || /not ready|is starting|startup/i.test(what) ? kept || what : what
    readonly property var was: ui.reached || ui.ended
    // After the emergency stop of a test. What it says stays true if Klipper gives another reason.
    readonly property var cut: ui.halted
    title: cut ? "Emergency stop" : "Printer stopped"
    sub: cut ? cut.name : was ? was.name + (was.layer ? "    " + was.layer.toLowerCase() : "") : o.known && !cut ? "" : "The heaters and motors are off"
    o: {
        if (cut) {
            var n = ui.haltedHeads.map(function(h) { return "T" + h })
            return { title: "You stopped the printer", what: "The heaters and motors are off. The printer has lost its position.", steps: [
                n.length ? "Look at " + T.names(n) + ". A toolhead can be out of its dock." : "Look at the toolheads. One can be out of its dock.",
                "If it is, move the carriage by hand. Put the toolhead fully into its dock.",
                "Make sure that nothing touches the toolheads or the bed.",
                "Touch Restart. Then open Control and touch Home axes." ] }
        }
        var e = F.explain(cause || "The printer gave no reason", F.stops)
        if (e.known && !e.hot) e.what = "The heaters and motors are off." + (page.was ? " This print cannot continue." : "")
        return e
    }
    full: own ? cause || "No message" : ""
    // A usual start takes about 20 seconds: no error, and nothing to touch
    readonly property bool coming: !cut && kept === "" && (what === "" || /not ready|is starting|startup|not connected/i.test(what))
    property bool late: false
    onComingChanged: late = false
    Timer { interval: 60000; running: page.visible && page.coming && !page.late; onTriggered: page.late = true }
    readonly property bool starts: coming && !late
    Row {
        y: 384; spacing: 10
        Btn { width: page.own ? 239 : 364; height: 72; icon: page.own ? "list-checks" : "info"; label: page.own ? "What to do" : "Full message"; onTapped: page.own = !page.own }
        // For the few faults that Restart doesn't clear
        Btn { visible: page.own; width: 239; height: 72; icon: "rotate-ccw"; label: "Restart the software"; onTapped: { qmlWebSocketClient.systemServiceRestart("klipper"); wait.show("Restarting the printer software") } }
        Btn { width: page.own ? 240 : 364; height: 72; kind: page.o.hot === true ? "plain" : "main"; icon: "refresh-cw"; label: "Restart"; onTapped: { qmlWebSocketClient.sendGcode("FIRMWARE_RESTART"); wait.show("Starting again") } }
    }
    Rectangle {
        visible: page.starts; width: 738; height: 460; color: T.bg
        MouseArea { anchors.fill: parent }
        Title { text: "Starting" }
        Turn { x: 341; y: 150; visible: page.starts }
        Txt { y: 230; width: 738; horizontalAlignment: Text.AlignHCenter; size: 28; bold: 600; text: "The printer software starts" }
        Txt { y: 274; width: 738; horizontalAlignment: Text.AlignHCenter; color: T.muted; text: "This takes about 20 seconds" }
    }
}
