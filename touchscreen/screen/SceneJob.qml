import QtQuick 2.12

// One continuous picture for a load, an unload and a head change. The carriage puts the old head in ITS dock and fetches the
// head that the printer really uses. Then the picture moves in on that same head, and only the filament, the heat and the
// air around it change. Nothing jumps: one timer moves each part to its new place.
// Toolhead 0 never leaves its own carriage, so it shows alone, without the docks and the beam.
Item {
    id: s
    readonly property int target: art.target
    readonly property string step: ui.busy ? ui.jobNow : "change"
    readonly property bool puts: ui.busy && ["dock", "return"].indexOf(String(ui.filamentSteps.active ? ui.filamentSteps.stage : "")) >= 0     // at the end of the job
    readonly property bool work: ["heat", "heatfeed", "tube", "cool", "shape", "pull", "rewind", "feed", "purge"].indexOf(step) >= 0
    readonly property bool unload: ui.busy && ui.jobType !== "Load"
    readonly property bool rest: step === "wait" || step === "problem"        // no picture of its own: what shows stays

    // The way of the carriage. Numbers of heads: 0 is toolhead 0, -1 is none
    property int held: -1           // what the carriage carries before this way
    property int goal: -1
    property real c: 0              // seconds on this way
    property bool runs: false
    property real xs: 250           // where the carriage starts
    readonly property bool same: goal > 0 && goal === held       // it only comes back to the middle
    readonly property bool leaves: held > 0 && !same
    readonly property real part: leaves ? 1.7 : 0
    readonly property real b: c - part
    readonly property real all: same ? 0.7 : goal > 0 ? part + 2.35 : part
    function dock(n) { return 54 + (n - 1) * 78.4 }
    readonly property real x1: leaves ? art.mix(xs, dock(held), art.step(c, 0, 0.6)) : xs
    readonly property real cx: !runs ? xs : same ? art.mix(xs, 250, art.step(c, 0, 0.7)) : c < part ? x1 : goal > 0 ? art.mix(art.mix(x1, dock(goal), art.step(b, 0, 0.6)), 250, art.step(b, 1.8, 2.3)) : x1
    readonly property real up: !runs || same ? 0 : c < part ? art.step(c, 0.6, 1) - art.step(c, 1.25, 1.65) : goal > 0 ? art.step(b, 0.6, 1) - art.step(b, 1.3, 1.75) : 0
    readonly property int on: !runs || same ? held : c < part ? (c < 1.12 ? held : -1) : goal > 0 && b > 1.15 ? goal : -1       // on the carriage now
    readonly property real cy: 14 + 88 * (1 - up)
    property real zero: 0           // 1: only toolhead 0 shows
    readonly property real lone: zero * zero * (3 - 2 * zero)

    // The camera: 0 all docks, 1 the head alone
    property real near: 0
    readonly property real n: near * near * (3 - 2 * near)
    readonly property real hx: cx - 26
    readonly property real k: art.mix(0.68, 1.2, n)
    readonly property real px: art.mix(hx, 204.4, n)
    readonly property real py: art.mix(cy, 28, n)
    property real glow: 0
    property real strand: 0
    property real air: 0
    property real warm: 0
    property real wipe: 0
    property real deep: 0           // the end of the filament: 0 at the top of the head, 1 at the tip
    readonly property real band: glow * (step === "heat" || step === "heatfeed" ? 0.3 + 0.7 * ui.jobWarm : 1)
    property real homes: 0
    property real gone: 0           // an unload: 1 when the end is out of the head, above the picture
    property bool started: false

    function toward(v, to, time) { return v < to ? Math.min(to, v + gap / time) : Math.max(to, v - gap / time) }
    function plan(g) { xs = cx; goal = g; c = 0; runs = true }
    function begin() {
        started = true
        held = ui.onCarriage > 0 ? ui.onCarriage : -1
        if (target === 0) zero = 1
        else if (work && target > 0) { held = target; near = 1 }     // opened in the middle of a job
    }
    function tick() {
        if (!started) begin()
        homes = toward(homes, step === "home" ? 1 : 0, 0.4)
        if (target === 0) { if (runs) { held = goal > 0 ? goal : -1; xs = 250; runs = false } zero = toward(zero, 1, 0.8); if (zero === 1) near = 0 }
        else if (step === "home") near = toward(near, 0, 0.7)
        else {
            if (target > 0 || puts) zero = toward(zero, 0, 0.8)
            var ready = target > 0 && held === target && xs === 250 && zero === 0
            if (runs) {
                if (zero < 0.35) c = Math.min(all, c + gap)
                if (c >= all) { var end = cx; held = goal > 0 ? goal : -1; xs = goal > 0 ? 250 : end; runs = false }
            } else if (puts ? held > 0 : target > 0 && !ready && !rest && !(held === target && xs === 250)) {
                if (near > 0) near = toward(near, 0, 0.7); else plan(puts ? -1 : target)
            } else if (work && ready) near = toward(near, 1, 0.9)
            else if (step === "change") near = toward(near, 0, 0.7)
        }
        var close = step !== "home" && (target === 0 ? zero : near) > 0.6
        glow = toward(glow, close && ["heat", "heatfeed", "shape", "feed", "purge"].indexOf(step) >= 0 || (close && step === "tube" && ui.jobWarm > 0.05) || (step === "wait" && glow > 0.5) ? 1 : 0, 0.5)
        strand = toward(strand, close && (["heatfeed", "tube", "shape", "pull", "rewind", "feed", "purge"].indexOf(step) >= 0 || (step === "wait" && strand > 0) || ((unload || target === 0) && (step === "heat" || step === "cool"))) ? 1 : 0, 0.4)
        var aim = unload ? (step === "pull" || step === "rewind" || (step === "wait" && deep < 0.9) ? 0 : 1) : step === "feed" || step === "purge" || step === "wait" ? 1 : target === 0 ? 0.4 : 0
        deep = strand < 0.1 ? aim : toward(deep, aim, 2.5)
        wipe = toward(wipe, close && wipes ? 1 : 0, 0.4)
        gone = step === "rewind" ? toward(gone, 1, 1.4) : strand > 0 && unload && rest ? gone : 0
        warm = toward(warm, close && (step === "heat" || step === "heatfeed") ? 1 : 0, 0.4)
        air = toward(air, close && step === "cool" ? 1 : 0, 0.4)
    }
    readonly property real beat: art.t
    property real gap: 0            // seconds since the last picture
    property real beaten: 0
    onBeatChanged: { gap = Math.max(0, Math.min(0.1, beat - beaten)); beaten = beat; tick() }

    Item {                          // all docks, the beam and the carriage. It stays whole and fades, while the head comes to the front
        width: 500; height: 236
        opacity: (1 - art.step(s.n, 0, 0.45)) * (1 - s.lone) * (1 - s.homes); visible: opacity > 0
        Pic { pic: "bedside"; x: 60; y: 204; width: 380; height: 26 }
        Repeater { model: 6; Pic { pic: "dock"; x: s.dock(index + 1) - 31; y: 4; width: 62; height: 43 } }
        Repeater { model: 6; Head2 { visible: s.on !== index + 1; docked: true; k: 0.68; x: s.dock(index + 1) - 26; y: 14 } }
        Repeater {
            model: 6
            Txt {
                readonly property bool aim: s.target === index + 1
                x: s.dock(index + 1) - 20; y: 172; width: 40; height: 26; horizontalAlignment: Text.AlignHCenter; size: 18; bold: aim ? 600 : 400; color: aim ? T.hot : T.muted; text: "T" + (index + 1)
            }
        }
        Pic { pic: "beam"; x: 0; y: 4 + s.cy; width: 500; height: 25 }
        Pic { pic: "sled"; x: s.cx - 40; y: s.cy - 1; width: 80; height: 35 }
        Head2 { visible: s.on <= 0; empty: true; k: 0.68; x: s.cx - 26; y: s.cy }
    }

    // What happens at the head. After a load it wipes its tip
    readonly property color tone: s.target >= 0 ? ui.heads[s.target].color || T.hot : T.hot
    readonly property bool wipes: step === "wait" && ui.busy && !unload && strand > 0
    Item {                          // the wiper
        visible: opacity > 0; opacity: s.wipe
        Rectangle { x: 190; y: 212; width: 120; height: 12; radius: 3; color: T.button; border.width: 1; border.color: T.frame }
        Repeater { model: 2; Rectangle { x: 218 + index * 52; y: 178; width: 12; height: 35; radius: 3; color: T.button; border.width: 1; border.color: T.frame } }
    }
    Item {
        id: slide
        width: 500; height: 236
        Pic { pic: "glow-o"; x: 150; y: 65; width: 200; height: 170; opacity: s.glow * (1 - s.warm) * 0.55; visible: opacity > 0 }
        HeatFlow { visible: opacity > 0; opacity: s.air; x: 204.4; y: 28; k: 1.2; cools: true; going: art.going }
        HeatFlow { visible: opacity > 0; opacity: s.warm; x: 204.4; y: 28; k: 1.2; going: art.going; power: ui.jobWarm }
        // The same head, from the carriage to the large picture
        Head2 { visible: s.on > 0 && opacity > 0; opacity: (1 - s.lone) * (1 - s.homes); k: s.k; x: s.px; y: s.py; heats: true; lit: s.band }
        Head2 { visible: s.zero > 0; opacity: s.lone * (1 - s.homes); k: 1.2; x: 204.4; y: 28; heats: true; lit: s.band }
        HeadWork { visible: opacity > 0; opacity: s.strand; step: s.step; tone: s.tone; deep: s.deep; gone: s.gone; going: art.going }
        SequentialAnimation {
            running: !ui.dark && s.wipes && art.visible && art.going; loops: Animation.Infinite
            onRunningChanged: if (!running) slide.x = 0
            XAnimator { target: slide; from: 0; to: 46; duration: 400 }
            XAnimator { target: slide; from: 46; to: -46; duration: 800 }
            XAnimator { target: slide; from: -46; to: 0; duration: 400 }
        }
    }
    Scene { visible: s.homes > 0; opacity: s.homes; kind: "home"; going: art.going }
}
