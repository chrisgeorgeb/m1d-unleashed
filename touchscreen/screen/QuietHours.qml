import QtQuick 2.12

// Slower toolhead changes and quieter fans between two times of the day. Main.qml does it (night), this page only sets it
Item {
    id: page
    readonly property var o: ui.night
    readonly property bool on: o.on === true
    function hour(h) { return ("0" + h).slice(-2) + ":00" }
    function turn(key, by) { var v = {}; v[key] = (o[key] + by + 24) % 24; if (v[key] !== o[key === "from" ? "to" : "from"]) ui.setNight(v); else { v[key] = (v[key] + by + 24) % 24; ui.setNight(v) } }
    Head { title: "Quiet Hours"; note: ui.nightNow ? "Quiet now. Your normal settings come back at " + page.hour(page.o.to) : "Make less noise between two times of the day"; back: ui.back }
    Scroll {
        y: 80; width: 732; height: 376; length: lines.height
        Column {
            id: lines; spacing: 8
            Line { title: "Quiet Hours"; help: "Your normal settings come back at the end time"; toggle: true; value: page.on ? "On" : "Off"; onTapped: ui.setNight({ on: !page.on }) }
            Row {
                spacing: 8
                Repeater {
                    model: ["from", "to"]
                    Rectangle {
                        id: box
                        readonly property string what: modelData
                        width: 359; height: 92; radius: 14; color: page.on ? T.panel : "transparent"; border.width: page.on ? 0 : 2; border.color: T.line
                        Btn { x: 12; y: 11; width: 76; icon: "minus"; enabled: page.on; onTapped: page.turn(box.what, -1) }
                        Txt { y: 12; width: parent.width; height: 26; horizontalAlignment: Text.AlignHCenter; size: 19; color: T.muted; text: box.what === "from" ? "Starts at" : "Ends at" }
                        Txt { y: 38; width: parent.width; height: 42; horizontalAlignment: Text.AlignHCenter; size: 32; bold: 600; color: page.on ? T.text : T.muted; text: page.hour(page.o[box.what]) }
                        Btn { x: 271; y: 11; width: 76; icon: "plus"; enabled: page.on; onTapped: page.turn(box.what, 1) }
                    }
                }
            }
            Choices {
                id: speeds; visible: ui.nightSpeeds.length > 1; enabled: page.on; title: "Toolhead Change Speed"; help: "A slower change makes less noise, and the print takes longer"
                choices: ui.nightSpeeds.map(function(l) { var t = ui.swapSeconds(l[0]); return [l[0], l[1], "", t === null ? "" : "About " + t.toFixed(1) + " s"] }); value: String(page.o.swap); onChosen: (value) => { ui.setNight({ swap: value }) }
            }
            Line { visible: ui.showQuiet; enabled: page.on; title: "Quiet Mode"; help: "The fans of docked toolheads turn slower when the toolhead is cool"; toggle: true; value: page.o.fans ? "On" : "Off"; onTapped: ui.setNight({ fans: !page.o.fans }) }
        }
    }
}
