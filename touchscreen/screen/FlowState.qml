import QtQuick 2.12

// Does filament really move now, which way, and in which head? Only from what the printer reports,
// never from the button that was pressed. Main.qml calls note() with each answer from the printer.
Item {
    id: flow
    property int way: 0             // 1 to the nozzle, -1 back to the spool, 0 it stands still or that isn't known
    property int head: -1
    property string lastStage: ""
    property var lastPlace: null
    Timer { id: hold; interval: 1300; onTriggered: flow.way = 0 }   // no new sign of movement: stop
    function sees(n, w) { head = n; way = w; hold.restart() }
    // speed: of the filament at the nozzle, only its sign counts for T1 to T6 (Main.qml pushes). asked: 1 while an Extrude command of ours runs, -1 for Retract, 0 for none. n: the head in use
    // job: Sovol's own load or unload is at the step where filament moves, for a printer without filament_steps
    function note(s, speed, asked, n, job, jobHead) {
        var f = s.filament_steps || {}, stage = f.active ? String(f.stage || "") : ""
        var turns = Math.abs(speed) < 0.05 ? 0 : speed > 0 ? 1 : -1
        // The feeder is not an extruder motor, so only its distance tells that it turns
        var place = typeof f.distance === "number" ? f.distance : null
        var further = stage !== "" && stage === lastStage && place !== null && lastPlace !== null && place > lastPlace
        lastStage = stage
        lastPlace = place
        if (stage !== "") {
            // Not in home, change and return: there the extruder motor turns the head's lock
            if (further && (stage === "pull" || stage === "rewind")) sees(f.head, -1)
            else if (further && stage === "feed") sees(f.head, 1)
            // The add-on can feed along the tube while the head still heats
            else if (f.feeding === true && turns >= 0 && (further || f.kind === "load")) sees(f.head, 1)
            else if (turns && ["shape", "cool", "pull", "feed", "purge"].indexOf(stage) >= 0) sees(f.head, turns)
        } else if (f.active) return
        // New filament that the feeder takes far into the tube by itself
        else if (f.new_filament) sees(f.new_filament.head, 1)
        else if (job) { if (turns) sees(jobHead, turns) }
        else if (asked && turns === asked) sees(n, asked)
    }
}
