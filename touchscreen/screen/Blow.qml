import QtQuick 2.12

// One part fan, for all pages that show it: they all read "run", so they always agree, also when the page changes.
// A fan needs some seconds to reach a new speed, so the number runs to it in the same way
Item {
    id: blow
    property int fan: 0
    readonly property var told: ui.s["fan_generic fan" + fan] || ({})
    readonly property real actual: told.speed || 0                                  // what the printer has
    readonly property real cap: told.use_speed_factor && told.speed_factor > 0 ? told.speed_factor : 1     // the limit for the print: the printer tells the speed after it
    readonly property real given: Math.min(1, actual / cap)                         // the speed before the limit, for the slider
    readonly property real wanted: ui.shown("speedfan" + fan, given) * cap          // what the fan will get
    readonly property var rpm: told.rpm === undefined ? null : told.rpm             // the tachometer, if there is one
    property real run: 0
    property real from: 0
    property real since: 0
    property bool mine: false       // set on the screen, not by a print file
    readonly property bool taken: Math.abs(actual - wanted) < 0.006
    // The printer takes it only when the homing ends: the fan does not turn yet, so nothing counts
    readonly property bool later: ui.homesNow && !taken
    readonly property string note: !later ? "" : wanted < 0.005 ? "Stops after homing" : actual < 0.005 ? "Starts after homing" : "Changes after homing"
    readonly property bool moves: Math.abs(run - wanted) > 0.004 && !later
    readonly property bool hot: moves && mine
    readonly property real live: hot ? Math.min(1, run / cap) : -1       // for the slider, until the fan has the speed
    readonly property string words: run < 0.005 ? "Off" : Math.max(1, Math.round(run * 100)) + "%"
    property bool knows: false
    // The number runs to its value where the fan turns beside it, and after a touch. A print changes the speed all the
    // time: on the other pages that cost 20 pictures in each second, so there it shows the printer's value at once
    readonly property bool runs: mine || (!ui.dark && ui.sub === "" && (ui.page === 2 || ui.page === 23))
    function begin() { if (ui.pending("speedfan" + fan)) mine = true; if (!runs && !later) run = wanted; from = run; since = Date.now() }
    onWantedChanged: { if (!knows) { knows = ui.s["fan_generic fan" + fan] !== undefined; if (!ui.pending("speedfan" + fan)) run = wanted } begin() }
    onLaterChanged: if (!later) begin()
    onMovesChanged: if (!moves && !later) mine = false
    Timer {
        interval: 50; repeat: true; running: ui.visible && blow.moves
        onTriggered: {
            // Not at the end before the printer took the value and the fan turns. Very slow fans give no signal, so that does not last
            var turns = blow.rpm === null || blow.wanted < 0.005 || blow.rpm > 0 || Date.now() - blow.since > 6000
            var goal = blow.taken && turns ? blow.wanted : blow.from + 0.9 * (blow.wanted - blow.from)
            blow.run += (goal - blow.run) * 0.06
            if (blow.taken && turns && Math.abs(blow.run - blow.wanted) < 0.012) blow.run = blow.wanted
        }
    }
}
