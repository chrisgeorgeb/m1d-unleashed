import QtQuick 2.12

// How a toolhead waits for its turn in a print: when it heats and cools, how far its filament goes back, and at what temperature it waits
Item {
    id: page
    readonly property var o: ui.standby
    readonly property string main: ui.shown("heat:on", o.on ? "On" : "Off")
    readonly property bool on: main === "On"
    // The usual lengths, and the printer's own if it is another one
    readonly property string pull: String(Number(o.pull) || 0)
    readonly property var lengths: { var l = ["0", "2", "4", "6"]; if (l.indexOf(pull) < 0) l = l.concat([pull]).sort(function(a, b) { return a - b }); return l.map(function(v) { return [v, v === "0" ? "As sliced" : v + " mm"] }) }
    Head { title: "Toolhead Standby"; note: "Heat each toolhead at the right time, and prevent drips"; back: ui.back }
    Scroll {
        id: scroll
        y: 80; width: 732; height: 376; length: lines.height + 8
        Column {
            id: lines; spacing: 8
            Line { key: "heat:on"; title: "Just-in-Time Preheat"; full: true; help: "Each toolhead gets hot just before its turn. Off uses the times of the slicer"; toggle: true; value: page.main; other: ui.ready; enabled: ui.ready && !page.o.problem
                onTapped: ui.want("heat:on", "Just-in-Time Preheat", page.on ? "Off" : "On", "HEAT_IN_TIME ON=" + (page.on ? 0 : 1)) }
            Txt { visible: !!page.o.problem; x: 18; width: 690; size: 19; color: T.hot; wrapMode: Text.WordWrap; text: "This does not work now. Restart the printer" }
            Line { key: "heat:cool"; title: "Early Cooling"; full: true; help: "The heater turns down 3 seconds before a toolhead change"; toggle: true; other: ui.ready; enabled: ui.ready && page.on
                value: ui.shown("heat:cool", Number(page.o.cool) > 0 ? "On" : "Off")
                onTapped: ui.want("heat:cool", "Early Cooling", value === "On" ? "Off" : "On", "HEAT_IN_TIME COOL=" + (value === "On" ? 0 : 3)) }
            Line { title: "Standby Temperatures"; full: true; help: "How warm a toolhead stays while it waits, for each material"; other: ui.ready; enabled: ui.ready && page.on; onTapped: ui.open("standbyheat") }
            Choices { id: pulls; key: "heat:pull"; title: "Retract Before Docking"; help: "Pulls the filament back when the nozzle has finished. If the slicer also does this, only the rest is added"
                choices: page.lengths; value: ui.shown("heat:pull", page.pull); other: ui.ready; enabled: ui.ready && page.on
                onOpened: show.restart()
                onChosen: (value) => { ui.want("heat:pull", "Retract Before Docking", value, "HEAT_IN_TIME PULL=" + value) } }
        }
    }
    Timer { id: show; interval: 60; onTriggered: if (pulls.open) scroll.to(Math.max(0, pulls.y + pulls.height - scroll.height + 8)) }
}
