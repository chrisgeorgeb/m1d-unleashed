import QtQuick 2.12

// The temperature of a toolhead that waits, for each material: one for a short wait and one for a long wait
Item {
    id: page
    readonly property var usual: ({ PLA: [140, 90], PETG: [160, 100], TPU: [150, 90], ABS: [165, 110], ASA: [165, 110], PC: [165, 120], PA: [165, 110], PVA: [140, 90] })
    // As text: a list that is made again at each answer of the printer would make all rows again, also under a finger
    readonly property string have: Object.keys(usual).filter(function(n) { return !!(ui.standby.materials || {})[n] }).join(",")
    readonly property var names: have === "" ? [] : have.split(",")
    // place 0: the short wait, 1: the long one
    function value(name, place) { return Number(ui.shown("heat:" + name + place, String(Math.round(((ui.standby.materials || {})[name] || usual[name])[place])))) }
    function ask(name, place) {
        var low = place ? 40 : Math.max(40, value(name, 1)), high = place ? value(name, 0) : 165
        pad.show(name + (place ? ", Long Wait" : ", Short Wait"), "", high, [usual[name][place]], function(v) {
            if (v !== page.value(name, place)) ui.want("heat:" + name + place, name + " Standby Temperature", String(v), "HEAT_IN_TIME MATERIAL=" + name + (place ? " LONG=" : " SHORT=") + v)
        }, { least: low, unit: "\u00b0", clears: false, first: value(name, place), note: low + " to " + high + "\u00b0. The standard is " + usual[name][place] + "\u00b0", only: true })
    }
    Head { title: "Standby Temperatures"; note: "Other materials wait at 80\u00b0 below printing, then at 90\u00b0"; back: ui.back }
    Txt { x: 372; y: 78; width: 170; height: 48; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; size: 19; color: T.muted; text: "Up to 5 min" }
    Txt { x: 550; y: 78; width: 170; height: 48; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; size: 19; color: T.muted; text: "Above 5 min" }
    Scroll {
        y: 128; width: 732; height: 328; length: rows.height + 8
        Column {
            id: rows; spacing: 8
            Repeater {
                model: page.names
                Rectangle {
                    id: row
                    readonly property string name: modelData
                    width: 726; height: 78; radius: 14; color: T.panel
                    Txt { x: 18; width: 340; height: parent.height; size: 24; bold: 600; text: row.name === "PA" ? "PA (Nylon)" : row.name }
                    Repeater {
                        model: 2
                        Btn { x: 372 + index * 178; y: 6; width: 170; height: 66; size: 24; enabled: ui.ready; label: page.value(row.name, index) + "\u00b0"; onTapped: page.ask(row.name, index) }
                    }
                }
            }
        }
    }
}
