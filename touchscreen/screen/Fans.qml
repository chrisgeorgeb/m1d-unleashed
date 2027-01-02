import QtQuick 2.12

// The two part fans at the left, with a slider. The seven nozzle fans at the right: the printer controls them, each at its percentage,
// and each one measures if it turns
Item {
    id: page
    // MAP=0: exactly this fan. Without it, the printer sends the command to the other fan while a print uses T0 for another toolhead
    function speed(fan) { return function(v) { return "SET_FAN_SPEED FAN=" + fan + " SPEED=" + v.toFixed(2) + " MAP=0" } }
    // A fan that is on and does not turn. It needs some seconds to start, so a zero counts only after 5 s
    property var still: ({})
    // The part fan of the toolhead that prints. In a change no toolhead is on the carriage: the last one counts
    property int inUse: -1
    readonly property int headNow: ui.activeHead
    function seeHead() { if (headNow >= 0) inUse = headNow ? 1 : 0 }
    onHeadNowChanged: seeHead()
    Component.onCompleted: seeHead()
    function fanOf(n) { return ui.s[n ? "heater_fan Nozzle_fan_" + n : "heater_fan extruder_fan"] || ({}) }
    readonly property int heard: ui.answers
    onHeardChanged: {
        if (!visible) return
        var c = {}, now = Date.now()
        for (var n = 0; n < 7; n++) { var f = fanOf(n); if (f.speed > 0 && f.rpm === 0) c[n] = still[n] || now }
        still = c
    }
    onVisibleChanged: still = ({})
    readonly property bool exhaust: (ui.s["fan_generic fan3"] || {}).speed !== undefined
    Head { works: true; title: "Fans"; back: ui.leaveControl; note: ui.printing ? "The print file changes the speed again at its next fan command" : "" }
    Repeater {
        model: ui.hasChamber ? 0 : 2
        Rectangle {
            id: panel
            readonly property string fan: "fan" + index
            // Each fan command of a print file sets the fan of the toolhead that prints, and switches the other one off
            readonly property bool rests: ui.printing && !ui.paused && !ui.copies && inUse >= 0 && index !== inUse
            y: 80 + index * 193; width: 484; height: 183; radius: 14; color: T.panel; enabled: ui.ready && !rests
            Txt { x: 20; y: 22; height: 44; bold: 500; color: panel.rests ? T.muted : T.text; text: index ? "T1 to T6 part fan" : "T0 part fan" }
            Txt { visible: panel.rests; anchors.right: parent.right; anchors.rightMargin: 20; y: 22; height: 44; size: 21; color: T.muted; text: "Not used now" }
            Txt { x: 186; y: 22; width: 180; height: 44; horizontalAlignment: Text.AlignRight; size: 18; color: T.hot; visible: !panel.rests; text: blow.drags ? "" : ui.blower(index).note; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 14 }
            Count { fan: index; x: 370; y: 22; width: 94; height: 44; horizontalAlignment: Text.AlignRight; size: 34; opacity: blow.drags || panel.rests ? 0 : 1 }
            Slider { id: blow; x: 0; y: 66; width: 484; signs: false; key: "speed" + panel.fan; label: "the part fan"; value: ui.blower(index).given; live: ui.blower(index).live; marks: [0, 0.25, 0.5, 0.75, 1]; script: page.speed(panel.fan) }
        }
    }
    // An M1D with a chamber heater has two fans more: four lines. The chamber fan runs by itself while the heater is on
    Repeater {
        model: !ui.hasChamber ? 0 : page.exhaust ? 4 : 3        // the exhaust fan only if the printer has one
        Rectangle {
            id: row4
            readonly property bool part: index < 2
            readonly property string fan: "fan" + index
            readonly property var told: ui.s["fan_generic " + fan] || ({})
            readonly property bool rests: part && ui.printing && !ui.paused && !ui.copies && inUse >= 0 && index !== inUse
            readonly property bool holds: index === 2 && ui.chamber.target_temp > 0
            readonly property real set: part ? ui.blower(index).given : told.speed || 0
            y: 80 + index * 96; width: 484; height: 88; radius: 14; color: T.panel; enabled: ui.ready && !rests
            Txt { x: 16; y: row4.holds || row4.rests ? 12 : 22; width: 136; height: 44; size: 20; bold: 500; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16; color: row4.rests ? T.muted : T.text
                  text: ["T0 part fan", "T1 to T6 part fan", "Chamber fan", "Exhaust fan"][index] }
            Txt { visible: row4.holds || row4.rests; x: 16; y: 46; width: 132; height: 26; size: 17; color: row4.holds ? T.hot : T.muted; text: row4.holds ? "Heater is on" : "Not used now" }
            Slider { id: pull; x: 154; y: 4; width: 250; signs: false; key: "speed" + row4.fan; label: row4.part ? "the part fan" : index === 2 ? "the chamber fan" : "the exhaust fan"; least: 0
                     value: row4.set; live: row4.part ? ui.blower(index).live : -1; script: page.speed(row4.fan)
                     taker: row4.holds ? function(v) { ui.want("speed" + row4.fan, "the chamber fan", Math.max(ui.chamberHeat.fan_speed || 0.8, v), page.speed(row4.fan), 0) } : null }
            Count { visible: row4.part; fan: row4.part ? index : 0; x: 396; y: 22; width: 74; height: 44; horizontalAlignment: Text.AlignRight; size: 24; opacity: pull.drags || row4.rests ? 0 : 1 }
            Txt { visible: !row4.part && !pull.drags; x: 396; y: 22; width: 74; height: 44; horizontalAlignment: Text.AlignRight; size: 24; bold: 600; text: row4.told.speed === undefined && !pull.drags ? "-" : pull.shown < 0.005 ? "Off" : Math.round(pull.shown * 100) + "%" }
        }
    }
    Rectangle {
        x: 494; y: 80; width: 244; height: 376; radius: 14; color: T.panel
        Txt { x: 18; y: 8; height: 30; bold: 500; text: "Nozzle fans" }
        Txt { x: 18; y: 35; width: 210; height: 22; size: 17; color: T.muted; text: "Automatic above 45°" }
        // T0 is fixed on its carriage: a line stands between it and the others
        Rectangle { x: 18; y: 107; width: 208; height: 1; color: T.line }
        Repeater {
            model: 7
            Item {
                id: row
                readonly property var it: page.fanOf(index)
                readonly property bool stopped: page.still[index] !== undefined && page.heard >= 0 && Date.now() - page.still[index] > 5000
                y: index ? 111 + (index - 1) * 43 : 62; width: 244; height: 43
                Txt { x: 18; width: 40; height: parent.height; size: 20; bold: 600; text: "T" + index }
                Fan { x: 58; y: 7; width: 29; height: 29; speed: row.stopped ? 0 : row.it.speed || 0 }
                Txt {
                    x: 92; width: 134; height: parent.height; horizontalAlignment: Text.AlignRight; size: 20; bold: row.it.speed > 0 ? 600 : 400
                    color: row.stopped ? T.hot : row.it.speed > 0 ? T.text : T.muted
                    text: row.it.speed === undefined ? "" : !(row.it.speed > 0) ? "Off" : row.stopped ? "Does not turn" : row.it.rpm === 0 ? "Starting" : Math.round(row.it.speed * 100) + "%"
                }
            }
        }
    }
}
