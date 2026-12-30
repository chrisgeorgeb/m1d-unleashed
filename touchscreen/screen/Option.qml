import QtQuick 2.12

// An option that the printer describes itself. On and off are a switch, anything else is a list of choices.
Item {
    id: option
    property var o: null
    property bool wait: false       // something runs that must not see this change
    readonly property alias open: list.open
    property string more: ""        // what is true now, in place of the help
    signal opened()
    function shut() { list.open = false }
    // Our words for the options that we know: title, what it does, and for each choice its name and what it means.
    // A third one is the time it takes. "on" and "off" say which values make it a switch.
    readonly property var known: ({
        bed_scan: { title: "Bed Mesh", help: "The printer measures the shape of the bed, so that the first layer follows it",
            full: ["Full Scan", "A full bed mesh is completed before every print", "About 40 s"], quick: ["Quick Scan", "A quick scan is carried out before the print. Any anomalies trigger a full scan", "About 17 s"],
            area: ["Adaptive Scan", "A quick scan of only the area to be printed is carried out. Any anomalies trigger a full scan", "From about 8 s"] },
        settle: { title: "Bed Heat Stabilisation", help: "The bed gets its final shape some time after it is hot. A wait at the start of a print makes the print more accurate. A full scan from Bed Mesh always waits 2 minutes",
            gone: { "10": "5" }, "0": ["No wait"], "1": ["1 minute"], "2": ["2 minutes"], "5": ["5 minutes"] },      // gone: a choice that we no longer show, and what shows in its place
        purge_time: { title: "Purge Sequence", help: "A purge pushes the old filament out of the nozzle",
            first_use: ["When required", "A purge happens as the print needs that nozzle for the first time"], start: ["Before printing", "All nozzles that the print uses purge in sequence before it starts"] },
        purge_routine: { title: "Purge and Wipe", help: "How each toolhead cleans its nozzle before it prints",
            original: ["Standard", "The nozzle pushes the filament out in one go, then wipes", "About 14 s"], optimised: ["Optimised", "Short pushes with the fan on. The filament settles in the box and does not stand up", "About 36 s"] },
        purge_length: { title: "Purge Amount", help: "Fills the nozzle before it prints. A load has its own, larger purge. T0 always uses 30 mm before the print",
            "30": ["30 mm"], "20": ["20 mm"], "15": ["15 mm"] },
        t0_check: { title: "Toolhead 0 Flow Check", help: "The printer checks if filament comes out of toolhead 0 when it purges",
            message: ["Message only", "The print continues and a message shows"], pause: ["Pause the print", "The print pauses until toolhead 0 is loaded"], off: ["Off"] },
        long_wait: { title: "Idle Nozzle Check", help: "Checks again if filament comes out of a toolhead that waited a long time before its first use",
            "60": ["After 1 hour"], "30": ["After 30 minutes"], "0": ["Off"] },
        t0_heat: { title: "Toolhead 0 Preheat", help: "When toolhead 0 heats, if it prints first",
            during: ["During the bed scan", "Toolhead 0 heats in the last part of the scan, so the print starts sooner"], after: ["After the bed scan", "Toolhead 0 heats when the scan is complete"] },
        corners: { title: "Cornering Speed", help: "Faster corners save time, but the corners of the part become less sharp",
            usual: ["Normal"], "6.5": ["Fast"], "8": ["Fastest"] },
        light: { title: "Light Timeout", help: "The printer light goes off after this time without use. It stays on during a print", on: ["Never"], "10": ["10 minutes"], "30": ["30 minutes"], "60": ["1 hour"] },
        nozzle_fans: { title: "Nozzle Fans", help: "The small fan on each toolhead keeps its top part cool",
            need: ["Automatic", "Each fan follows the temperature of its toolhead, which is quieter"], sovol: ["Fixed speed", "Each fan runs at one speed when its toolhead is above 45\u00b0"] },
        stop: { title: "When You Cancel", help: "What happens when you cancel a load or an unload",
            quick: ["Stop immediately", "The heater goes off now. A toolhead change always finishes first"], usual: ["Finish the step", "The current step is completed before the load or unload stops"] },
        rewind: { title: "Rewind Speed", help: "How fast an unload winds the filament back to the spool",
            usual: ["Normal", "The filament winds back after a wait of about 30 seconds"], no_wait: ["No wait", "The filament winds back at the normal speed immediately"], quick: ["Fast", "The filament winds back immediately, as fast as it loads"] },
        put_back: { title: "Toolhead After Loading", help: "Which toolhead is on the carriage after a load or an unload",
            usual: ["Previous toolhead", "The printer changes back to the toolhead that was in use", "About 10 s"], no: ["Loaded toolhead", "The toolhead that was loaded last stays on the carriage"], dock: ["None", "The toolhead goes back to its dock"] },
        heat_feed: { title: "Feed While Heating", help: "The filament moves to the toolhead while the nozzle heats, so a load takes less time",
            usual: ["Off", "The filament moves when the nozzle is hot"], early: ["While heating", "The filament moves while the nozzle heats, which saves about 25 seconds"], always: ["Always", "The filament also moves during homing and toolhead changes"] },
        insert: { title: "Automatic Feed", help: "How far the AFS pulls in new filament when you insert it", far: ["To the toolhead", "The filament stops just before the toolhead, so the next load is quicker"], usual: ["100 mm", "The filament stops just after the AFS"] },
        end: { title: "Eject After Unload", help: "Where the end of the filament stops", usual: ["In the AFS", "You pull the filament out by hand"], out: ["Out of the AFS", "The AFS pushes the filament out", "Up to 10 s"] },
        purge_cool: { title: "Purge Cooling", help: "The fan cools the purged filament, so that it falls off and does not stick to the wiper", "0": ["Off"], "2": ["2 seconds"], "3": ["3 seconds"], "5": ["5 seconds"] },
        batch_heat: { title: "Preheat Waiting Toolheads", help: "Which toolheads heat early when you load or unload more than one",
            usual: ["Off", "Each toolhead heats when it is its turn"], next: ["Next toolhead", "The next toolhead heats while the present one works"], all: ["All toolheads", "All toolheads wait at 160\u00b0. Not more than three heat at the same time"] },
        unload_fan: { title: "Unload Cooling", help: "The part fan cools the nozzle during an unload, so that it takes less time", yes: "on", nope: "off" },
        load_purge: { title: "Fast PLA Purge", help: "PLA purges 1.5 times as fast after a load. Other filament uses the normal speed", yes: "quick", nope: "usual" },
        tidy: { title: "Automatic Clean-Up", help: "Old logs and copies of settings are removed each week when the printer is idle", yes: "weekly", nope: "off" },
        safe_save: { title: "Settings Protection", help: "A power cut during a save cannot delete the saved settings", yes: "on", nope: "off" }
    })
    readonly property var k: o ? known[o.id] || null : null
    readonly property var values: o ? o.choices.map(function(c) { return String(c[0]) }) : []
    readonly property bool usable: values.length > 1
    // [on, off] if it is a switch
    readonly property var pair: {
        if (k && k.yes) return values.length < 2 || (values.indexOf(k.yes) >= 0 && values.indexOf(k.nope) >= 0) ? [k.yes, k.nope] : null
        return !k && values.length === 2 && values.indexOf("on") >= 0 && values.indexOf("off") >= 0 ? ["on", "off"] : null
    }
    readonly property string help: !o ? "" : !usable ? "This printer version does not have it" : more !== "" ? more : k ? k.help : o.help || ""
    visible: o !== null
    width: 726; height: pair ? line.height : list.height
    Line {
        id: line; visible: option.pair !== null; full: true; enabled: option.enabled && option.usable; key: option.o ? option.o.key || "" : ""; title: !option.o ? "" : option.k ? option.k.title : option.o.title; help: option.help; toggle: true
        value: option.pair && option.o && String(option.o.value) === option.pair[0] ? "On" : "Off"
        onTapped: ui.setOption(option.o, value === "On" ? option.pair[1] : option.pair[0], option.wait)
    }
    Choices {
        id: list; visible: option.pair === null; enabled: option.enabled && option.usable; key: option.o ? option.o.key || "" : ""; title: !option.o ? "" : option.k ? option.k.title : option.o.title; help: option.help
        choices: !option.o ? [] : option.o.choices.filter(function(c) { return !(option.k && option.k.gone && option.k.gone[c[0]]) }).map(function(c) { var w = option.k && option.k[c[0]]; return w ? [c[0], w[0], w[1] || "", w[2] || ""] : [c[0], c[1], c[2] || ""] })
        value: !option.o ? "" : option.k && option.k.gone && option.k.gone[option.o.value] || String(option.o.value)
        onOpened: option.opened()
        onChosen: (value) => { ui.onceDrop(option.o.key); ui.setOption(option.o, value, option.wait) }
    }
}
