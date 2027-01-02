.pragma library
// What went wrong and what to do, for the messages the printer really sends. A message that
// isn't here shows as it is, without steps.
// [message, title, what it means, steps, a button: its words and its command]. $1 is the first thing found in the message.
var pauses = [
    [/Feeder (\d)'s filament is stuck/, "T$1 does not feed", "The filament does not move into the toolhead.",
        ["Make sure that the T$1 spool turns freely.", "Look for a knot or a break in the filament.", "Touch Resume. The print continues from this point."]],
    [/run out or snapped at feeder (\d)/, "T$1 has no more filament", "The filament is at its end, or it is broken.",
        ["Push new filament for T$1 into the AFS.", "Touch Filament and load T$1.", "Touch Resume. The print continues from this point."]],
    [/ran out on T(\d).*T\d can't take over/, "T$1 has no more filament", "The backup toolhead is not ready.",
        ["Push new filament for T$1 into the AFS.", "Touch Filament and load T$1.", "Touch Resume. The print continues from this point."]],
    [/Head changes are locked/, "The toolheads are not in the correct places", "An earlier change failed. The printer cannot change toolheads.",
        ["Put each loose toolhead fully in its dock.", "Touch \"Toolheads are in place\". The printer looks at its sensors.", "Touch Resume."], ["Toolheads are in place", "NOZZLE_CLEAR_FAULT"]],
    [/T(\d) can't be picked up: its dock is empty/, "T$1 is not in its dock", "The printer cannot fetch the toolhead.",
        ["Find T$1 and put it fully in its dock.", "Touch Resume. The printer tries again."]],
    [/T(\d) can't be put back: its dock is already full/, "The T$1 dock is full", "The printer cannot put the toolhead on the carriage into its dock.",
        ["Make sure that each toolhead is in its own dock.", "Touch Resume. The printer tries again."]],
    [/T(\d) can't be put back: no head/, "There is no toolhead on the carriage", "The printer wanted to dock T$1.",
        ["Find T$1 and put it fully in its dock.", "Touch Resume."]],
    [/the head lock didn't open(?: \(T(\d)\))?/, "The toolhead lock did not open", "All toolheads are in their docks.",
        ["Look for filament or dirt in the lock on the carriage.", "Touch Resume. The printer tries again."]],
    [/T(\d) should be on the carriage/, "T$1 is not on the carriage", "The printer looked for it there, but its dock is full.",
        ["Make sure that the carriage is empty.", "Make sure that each toolhead is fully in its dock.", "Touch Resume."]],
    [/can't tell which head is on the carriage/, "Which toolhead is on the carriage?", "The dock sensors do not give a clear answer.",
        ["Make sure that each toolhead is fully in its dock.", "Look for dirt on the dock sensors.", "Touch Resume."]],
    [/bumped into something/, "The toolhead hit something", "The printer then could not home again.",
        ["Remove loose filament and parts from the bed.", "Make sure that the toolheads can move freely.", "Touch Resume. The printer homes again."]],
    [/T(\d) ran out and T\d could not take over|T(\d) has run out and no backup/, "T$1 has no more filament", "The backup toolhead is not ready.",
        ["Push new filament for T$1 into the AFS.", "Touch Filament and load T$1.", "Touch Resume. The print continues from this point."]],
    [/Can't resume: T(\d) (?:isn't ready|has no filament)/, "T$1 is not ready", "The print cannot continue without filament in T$1.",
        ["Push filament for T$1 into the AFS.", "Touch Filament and load T$1.", "Touch Resume."]],
    [/no filament in T(0) \([^)]*\)(?!,)|T(0) is not loaded\. Load T0/, "T$1 is not loaded", "The filament is not at the nozzle.",
        ["Touch Filament and load T$1.", "Touch Resume."]],
    [/no filament in (T\d(?: \([^)]*\))?(?:, T\d(?: \([^)]*\))?)*)/, "There is no filament in $1", "The print needs it.",
        ["Push filament into the AFS for each empty toolhead.", "Touch Filament and load each empty toolhead.", "Touch Resume."]],
    [/T(\d)'s filament did not move during its purge/, "No filament comes from T$1", "The printer pushed filament, but it did not move.",
        ["Make sure that the spool turns freely.", "Look for a blocked nozzle.", "Touch Resume."]],
    [/T(\d) is only at (?:\d+) C/, "T$1 is too cold", "The filament cannot melt.",
        ["Touch Control and set the temperature of T$1.", "Wait until T$1 is hot.", "Touch Resume."]],
    [/T0's height measurement can't be trusted/, "The height of T0 is not known", "The printer measured different heights.",
        ["Clean the tip of T0 and the plate below it.", "Touch Resume. If it occurs again, stop the print."]],
    [/Feeder (\d) couldn't be checked/, "The AFS does not answer for T$1", "Its motion sensor gave no value, so this check is not possible.",
        ["Make sure that the T$1 spool turns freely.", "Look for a loose cable at the AFS.", "Touch Resume."]],
    [/still being loaded/, "Filament still loads", "The print cannot continue at the same time.",
        ["Wait until the load ends, or stop it on Filament.", "Touch Resume."]],
    [/head change failed while loading/, "A toolhead change failed", "The printer cannot continue this print.",
        ["Touch Stop.", "Make sure that each toolhead is fully in its dock.", "Start the print again."]],
    [/[Ss]paghetti/, "The camera sees loose filament", "The print possibly came off the bed.",
        ["Look at the print.", "If it is good, touch Resume.", "If it is not good, touch Stop."]],
    [/FILAMENT RUNOUT on T(\d)/, "T$1 has no more filament", "The print cannot continue without it.",
        ["Push new filament for T$1 into the AFS.", "Touch Filament and load T$1.", "Touch Resume. The print continues from this point."]],
    [/FILAMENT RUNOUT|T0 is empty/, "T0 has no more filament", "The print cannot continue without it.",
        ["Push new filament into the T0 hole at the left.", "Touch Filament and load T0.", "Touch Resume. The print continues from this point."]],
    [/too cold to move filament/, "The nozzle is too cold", "The filament cannot melt.",
        ["Touch Control and set the temperature of the toolhead.", "Wait until it is hot.", "Touch Resume."]],
    [/Loading failed/, "The filament did not load", "It did not get to the nozzle.",
        ["Cut the filament tip flat.", "Push it in again, then load it on Filament.", "Touch Resume."]],
    [/(?:ran out on T(\d)|T(\d) has no filament)/, "T$1 has no more filament", "The print needs filament in T$1 to continue.",
        ["Push new filament for T$1 into the AFS.", "Touch Filament and load T$1.", "Touch Resume. The print continues from this point."]],
    [/before the first layer: no filament moved in T(0)\./, "No filament comes from T$1", "The printer found this before the first layer.",
        ["Touch Filament and load T$1.", "Touch Resume. The printer purges T$1 and does the check again."]],
    [/[Nn]o filament moved in T(0)\./, "No filament comes from T$1", "The print is paused.",
        ["Touch Filament and load T$1.", "Touch Resume. The print continues from this point."]],
    [/before the first layer: no filament moved in T(0(?:, T\d)+)/, "No filament comes from T$1", "The printer found this before the first layer.",
        ["Touch Filament and load T0.", "Look for a blocked nozzle in the other heads.", "Make sure that their spools turn freely.", "Touch Resume. The printer does the check again."]],
    [/before the first layer: no filament moved in T(\d(?:, T\d)*)/, "No filament comes from T$1", "The printer found this before the first layer.",
        ["Make sure that the spool turns freely.", "Look for a blocked nozzle.", "Touch Resume. The printer does the check again."]],
    [/[Nn]o filament moved in T(\d(?:, T\d)*)/, "No filament comes from T$1", "The print is paused.",
        ["Make sure that the spool turns freely.", "Look for a blocked nozzle.", "Touch Resume. The printer does the check again."]],
    [/T(\d) couldn't be picked up/, "The printer cannot fetch T$1", "The toolhead did not lock on the carriage.",
        ["Make sure that T$1 is fully in its dock.", "Touch Resume. The printer tries again."]],
    [/T(\d) couldn't be put back/, "The printer cannot dock T$1", "The toolhead did not go into its dock correctly.",
        ["Look for filament or dirt in the T$1 dock.", "Touch Resume. The printer tries again."]],
    [/More than one (?:head is out of its dock|dock is empty)/, "More than one toolhead is out of its dock", "Only one toolhead can be on the carriage.",
        ["Put the loose toolheads back into their docks.", "Make sure that each toolhead is fully in its dock.", "Touch Resume."]],
    [/T(\d)'s temperature reading is wrong/, "The T$1 temperature is not correct", "The printer does not use a toolhead with an incorrect temperature.",
        ["Take T$1 out of its dock.", "Look for dirt or damage on its contacts.", "Put T$1 back. Then touch Resume."]]
]
// A temperature above its limit: a heater could still be on, or the sensor gives an incorrect value. So no restart at once
var tooHot = ["Switch the printer off. A heater could still be on.", "When it is cool, look for damage on the heater, the sensor and the wires.",
    "If there is no damage, switch the printer on. Watch the temperature.", "If this occurs again, switch the printer off and do not use it."]
var stops = [
    [/Move out of range/, "A move was out of range", "The file moves a toolhead outside the area that the printer can use.", ["Make sure that the slicer uses the M1D printer profile.", "Slice the model again."]],
    [/Extrude below minimum temp/, "The nozzle was too cold", "The printer does not push filament through a cold nozzle.", ["Make sure that the file sets a nozzle temperature.", "Slice the model again."]],
    [/M112|emergency stop|webhooks request/i, "The emergency stop was used", "", ["Make sure that the toolheads can move freely.", "Touch Restart. Then open Control and touch Home axes."]],
    [/Heater \S*chamber\S* not heating at expected rate/i, "The chamber did not heat correctly", "", ["Let the printer become cool.", "Close the door and the lid.", "Look at the heater and sensor wires.", "Touch Restart. Then open Control and touch Home axes."]],
    [/Heater (\S+) not heating at expected rate/, "$1 did not heat correctly", "", ["Let the printer become cool.", "Look at the heater and sensor wires.", "Touch Restart. Then open Control and touch Home axes."]],
    [/ADC out of range/i, "A temperature was out of range", "The printer stopped. The cause could be a heater, a sensor or a wire.", tooHot, null, true],        // without the name of the sensor
    [/(?:MCU|Heater) .*(?:sensor|thermistor)/i, "A temperature sensor does not work correctly", "", ["Look for a loose plug or a broken sensor wire.", "Touch Restart. Then open Control and touch Home axes."]],
    [/(?:Communication timeout during homing|homing stopped, because a control board)/i, "The homing stopped", "A control board answered too late.", ["Start the print again.", "If this occurs again, switch the printer off and on."]],
    [/Lost communication/i, "A control board does not answer", "", ["Switch the printer off. Wait 10 seconds.", "Look for a loose cable.", "Switch the printer on."]],
    [/Timer too close/i, "A control board received a command too late", "", ["Touch Restart. Then open Control and touch Home axes.", "If this occurs again, switch the printer off and on."]],
    [/^The printer restarted$/, "The printer restarted", "This print cannot continue.", ["Remove the print from the bed.", "Start the print again from Files."]],
    [/not connected|startup/i, "The printer software does not run", "", ["Wait one minute.", "If this page stays, touch Restart."]]
]
function heater(name) { return name === "heater_bed" ? "The bed" : name === "extruder" ? "The T0 nozzle" : /Nozzle_(\d)/.test(name) ? "The T" + /Nozzle_(\d)/.exec(name)[1] + " nozzle" : /chamber/i.test(name) ? "The chamber" : name }
// "Sensor 'heater_generic Nozzle_3' temperature 330.2 not in range -273.150:325.000"
function part(name) {
    var n = /Nozzle_(\d)/.exec(name)
    return n ? "toolhead " + n[1] : name === "extruder" ? "toolhead 0" : name === "heater_bed" ? "the bed" : /chamber/i.test(name) ? "the chamber" : /host/i.test(name) ? "the control board" : "a sensor"
}
function outOfRange(text) {
    var m = /Sensor '([^']+)' temperature (-?[\d.]+) not in range (-?[\d.]+):(-?[\d.]+)/i.exec(text)
    if (!m) return null
    var p = part(m[1]), is = Number(m[2]), most = Number(m[4])
    // One decimal when the value and the limit would look equal. It goes away from the limit, so 315.04 is not "315" too
    var least = Number(m[3]), limit = is > most ? most : least, shown = Math.round(is)
    if (shown === Math.round(limit)) shown = is > most ? Math.ceil(is * 10 - 0.001) / 10 : Math.floor(is * 10 + 0.001) / 10
    var measured = "The sensor measured " + shown + "\u00b0. "
    if (is > most) return { title: p === "a sensor" ? "A temperature was too high" : p.charAt(0).toUpperCase() + p.slice(1) + " was too hot", what: measured + "The limit is " + Math.round(most) + "\u00b0. The printer stopped.", steps: tooHot, act: null, known: true, hot: true }
    // The first step is to switch the printer off here too, so Restart isn't the main button
    return { title: "Temperature sensor fault" + (p === "a sensor" ? "" : ": " + p.replace("the ", "")), what: measured + "The printer stopped.", steps: ["Switch the printer off.", "Look for a loose plug or a broken sensor wire.", "Switch the printer on. Then open Control and touch Home axes."], act: null, known: true, hot: true }
}
// { title, what, steps, known, hot }
function explain(text, list) {
    text = String(text || "").trim()
    var range = list === stops ? outOfRange(text) : null
    if (range) return range
    var plain = text.replace(/(T\d) \([^)]*\)/g, "$1")         // "T0 (at its sensors), T3 (empty)" is a list too
    var small = function(s) { return s.charAt(0).toLowerCase() + s.slice(1) }      // the screen writes the first letter large
    for (var i = 0; i < list.length; i++) {
        var m = list[i][0].exec(text) || list[i][0].exec(small(text)) || list[i][0].exec(plain) || list[i][0].exec(small(plain))
        if (!m) continue
        var one = (m[1] || m[2] || "").replace(/ \([^)]*\)/g, "")
        if (list === stops) one = heater(one)
        var put = function(s) { return s.replace(/\$1/g, one).replace("for T0 into the AFS", "into the T0 hole at the left") }      // T0 has no feeder
        return { title: put(list[i][1]), what: put(list[i][2]), steps: list[i][3].map(put), act: list[i][4] || null, known: true, hot: list[i][5] === true }
    }
    var cut = /^(.{8,70}?)(?:[.!?:] +|\s*\n\s*)([\s\S]+)$/.exec(text)
    return { title: cut ? cut[1] : text.length > 70 ? "The printer reported a problem" : text, what: cut ? cut[2] : text.length > 70 ? text : "", steps: [], act: null, known: false }
}
