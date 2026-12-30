import QtQuick 2.12

// Choices for this print, opened from print set-up. used: the heads it prints with, src: the head of
// a one-head file (or -1), strict: T0 can't be swapped because the print reaches the sides
Item {
    id: page
    readonly property var o: ui.printOptions
    readonly property var v: qmlWebSocketParseProfiles.parseSaveVariablesProfile() || {}
    readonly property int backup: v.continue_printing_nozzle_enabled && v.continue_printing_nozzle_src === o.src ? Number(v.continue_printing_nozzle_tgt) : -1
    // The rules of Sovol's page: switched on, not used by this print, loaded with the same filament
    readonly property var choices: {
        var out = [["-1", "None", "An empty toolhead pauses the print"]], main = ui.heads[o.src]
        if (main) for (var n = 0; n < 7; n++) {
            var h = ui.heads[n]
            if (n === o.src || o.used.indexOf(n) >= 0 || !ui.active(n) || h.type !== main.type || !(h.state === 1 || h.state === 2) || (o.strict && (n === 0 || o.src === 0))) continue
            out.push([String(n), "T" + n, "T" + n + " continues when T" + o.src + " runs out"])
        }
        return out
    }
    readonly property bool can: ui.ready && !ui.printing
    Head { title: "Options for This Print"; back: ui.back }
    Btn { anchors.right: parent.right; icon: "settings"; label: "All settings"; onTapped: ui.openSettings("Settings") }
    Scroll {
        y: 80; width: 732; height: 376; length: list.height
        Column {
            id: list; width: 726; spacing: 8
            Txt { x: 4; width: 718; height: 30; size: 20; color: T.muted; text: ui.printing ? "You can change these after the print" : "These choices are for this print only. The next print uses Settings" }
            Choose { visible: page.o.src >= 0 && !ui.spoolSwitch; key: "backup"; title: "Backup spool for T" + page.o.src; choices: page.choices; value: ui.shown("backup", String(page.backup)); enabled: page.can; onChosen: (value) => { ui.oneTime("backup", value) } }
            Txt { visible: page.o.src >= 0 && !ui.spoolSwitch && page.choices.length < 2; x: 18; width: 690; size: 19; color: T.muted; text: "A backup needs another toolhead loaded with the same kind of filament" }
            Choose {
                readonly property var o: ui.startOption("bed_scan")
                visible: o !== null; key: "o:bed_scan"; title: "Bed Mesh"; help: "Measures the shape of the bed before this print"
                choices: o ? o.choices.filter(function(c) { return !!ui.scanNames[c[0]] }).map(function(c) { return [c[0], ui.scanNames[c[0]]] }) : []
                value: o ? String(o.value) : ""; enabled: page.can; onChosen: (value) => { ui.oneTime("o:bed_scan", value) }
            }
            Choose { visible: ui.hasWatch; key: "watch"; title: "Spaghetti Detection"; choices: ui.watchChoices; value: ui.shown("watch", String(ui.watch.mode)); enabled: page.can; onChosen: (value) => { ui.oneTime("watch", value) } }
            Line { visible: !ui.hasWatch; key: "watch"; title: "Spaghetti Detection"; help: "The print pauses if the camera finds loose filament"; toggle: true; value: ui.shown("watch", !!page.v.spaghetti_detection) ? "On" : "Off"
                enabled: page.can; onTapped: ui.oneTime("watch", !page.v.spaghetti_detection) }
            Line { key: "timelapse"; title: "Time-Lapse"; help: "The camera takes a photo at each layer"; toggle: true; value: ui.timelapse ? "On" : "Off"; enabled: page.can; onTapped: ui.oneTime("timelapse", !ui.timelapse) }
        }
    }
}
