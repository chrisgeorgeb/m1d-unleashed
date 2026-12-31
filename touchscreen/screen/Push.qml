import QtQuick 2.12

// Toolhead 0 has no feeder: a person puts the filament in. This page shows how, follows the two sensors,
// and unlocks Load when the filament is in the head
Rectangle {
    id: cover
    property var list: [0]          // the heads that load after it
    readonly property var head: ui.heads[0]
    readonly property bool old: head.frees === true && head.inTool === true           // the end of the last filament is still in it
    readonly property int at: old ? 0 : head.state === 0 ? 0 : head.inside || head.state === 2 ? 2 : head.state === 1 ? 1 : 0
    readonly property int shows: at === 2 && !isIn ? 1 : at         // the push is the step to do again
    // The filament is in. After a load that the gear did not hold, only when it came out and went in again
    readonly property bool isIn: at === 2 && (!again || moved)
    property bool moved: false
    onAtChanged: if (at < 2) moved = true
    readonly property bool can: ui.loadable && ui.active(0)
    visible: false
    color: T.bg
    property bool again: false      // the load began, and the gear did not hold the filament
    property bool unsure: false     // the part fan ran, so the printer could not tell if plastic came out
    readonly property bool claims: again && (unsure || ui.pushAsks > 1)       // the person can say that it did. After the second time also when the printer is sure
    function open(l, second) { list = l; again = second === true; moved = false; unsure = again && /^Not sure/.test(String((ui.filamentSteps.last || {}).problem || "")); visible = true }
    function load() {
        visible = false
        if (unsure && !ui.paused) ui.command("SET_FAN_SPEED FAN=fan0 SPEED=0 MAP=0", function() { ui.poll() })      // in a pause the fan belongs to the print
        ui.startJob(list, "Load")
    }
    onCanChanged: if (!can && visible) { visible = false; ui.pushLeft() }         // a print or a job started somewhere else
    MouseArea { anchors.fill: parent }
    Txt { x: 30; y: 18; width: 794; height: 44; size: 34; bold: 600; text: cover.list.length > 1 ? "Load toolhead 0 first" : "Load toolhead 0" }
    Txt { x: 30; y: 62; width: 794; height: 32; size: 23; bold: 600; color: cover.isIn ? T.ok : T.push
        text: cover.old ? "Pull the filament out and cut the end" : cover.isIn ? "Filament is in. Touch Load" : cover.at === 2 ? (cover.unsure ? "The part fan was on. The printer cannot tell if plastic came out" : cover.again ? "The gear does not hold the filament. Pinch the two levers and push" : "Push the filament in until the gear holds it") : cover.at === 1 ? "Pinch the two levers and push the filament in" : "Put the filament into the sensor" }
    Rectangle {
        x: 30; y: 108; width: 500; height: 236; radius: 14; color: T.panel
        Scene { visible: cover.visible; kind: "push"; nth: cover.old ? 3 : cover.isIn ? 2 : Math.min(1, cover.at); going: !cover.isIn }
    }
    Rectangle {
        x: 542; y: 108; width: 282; height: 236; radius: 14; color: T.panel
        Steps { x: 16; y: 8; width: 252; tall: 46; list: [cover.old ? "Pull out and cut" : "Into the sensor", "Into the toolhead", "Load"].map(function(n, i) { return { name: n, state: i < cover.shows ? "done" : i === cover.shows ? "you" : "", side: "" } }) }
        Txt { x: 16; y: 150; width: 252; height: 80; size: 19; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 3; verticalAlignment: Text.AlignVCenter
            text: cover.old ? "Pinch the two levers and pull. The gear cannot hold a used end." : cover.at === 2 && cover.unsure && !cover.isIn ? (ui.paused ? "No plastic? Switch the part fan off and push again." : "No plastic? Push again and touch Load. The fan stops.") : cover.at === 2 ? (cover.isIn ? "Release the levers." : "Then release the levers and touch Load.") + (cover.list.length > 1 ? " The others load after it." : "") : cover.at === 1 ? "The levers are on the left and right of the cable." : "The sensor is on the left side of the printer." }
    }
    // Load is next: a green edge that comes and goes
    Rectangle {
        id: next
        visible: cover.isIn; x: 318; y: 360; width: 512; height: 108; radius: 18; color: "transparent"; border.width: 4; border.color: T.ok
        SequentialAnimation {
            running: !ui.dark && next.visible; loops: Animation.Infinite
            OpacityAnimator { target: next; from: 1; to: 0.25; duration: 800 }
            OpacityAnimator { target: next; from: 0.25; to: 1; duration: 800 }
        }
    }
    Row {
        x: 30; y: 366; spacing: 12
        Btn { width: 282; height: 96; kind: "cancel"; icon: "x"; size: 26; label: "Cancel"; onTapped: { cover.visible = false; ui.pushLeft() } }
        // The printer can be wrong. After the second time the person can say so
        Btn { visible: cover.claims; width: 288; height: 96; size: 22; label: "Plastic came out"
              onTapped: { cover.visible = false; ui.pushAsks = 0; ui.command("FILAMENT_AT_NOZZLE HEAD=0 VALUE=1", function() { ui.poll() }); ui.pushLeft(true) } }
        Btn { width: cover.claims ? 200 : 500; height: 96; kind: "main"; icon: "toolhead-load"; iconWidth: 16; size: 26; label: "Load"; enabled: cover.at === 2; onTapped: cover.load() }
    }
}
