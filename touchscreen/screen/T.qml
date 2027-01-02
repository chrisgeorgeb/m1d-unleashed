pragma Singleton
import QtQuick 2.12

// Every colour, and small helpers shared by every page
QtObject {
    readonly property string version: "65.1"

    // Light mode, or one of the dark sets. Another one shows at once.
    property string set: "black"
    property bool box: false        // the printer has a chamber heater. Without one no text names the chamber or its fans
    readonly property var sets: [["black", "Black"], ["blue", "Blue"], ["grey", "Grey"]]
    readonly property var common: ({ ok: "#5bd898", hot: "#ffbd73", bad: "#ff7a70", stop: "#d12f2f", stopDown: "#a02424", okBack: "#0f5a37", okText: "#c4ffe0",
                                     shade: "#d8000000", shadeMore: "#ec000000", hollow: "#121518", frame: "#8b949d", faded: "#66727f", timeTint: "#a5dbff" })
    readonly property var all: ({
        black: { bg: "#000000", panel: "#262c33", button: "#46505b", pressed: "#5c6874", line: "#56616d", muted: "#d3d9de", text: "#ffffff",
                 main: "#ffffff", mainDown: "#c9ced3", mainText: "#121518", menu: "#262c33", menuOn: "#ffffff", menuOnText: "#121518", menuText: "#e6eaed" },
        blue: { bg: "#0a1424", panel: "#1f3557", button: "#365787", pressed: "#48699b", line: "#4a6a9b", muted: "#cddbee", text: "#ffffff",
                main: "#4da6ff", mainDown: "#2f86dd", mainText: "#04101f", menu: "#040a14", menuOn: "#4da6ff", menuOnText: "#04101f", menuText: "#dce8f7" },
        grey: { bg: "#15181b", panel: "#343b43", button: "#525c67", pressed: "#647180", line: "#66717d", muted: "#dde2e6", text: "#ffffff",
                main: "#46d68c", mainDown: "#2fb470", mainText: "#06180f", menu: "#000000", menuOn: "#46d68c", menuOnText: "#06180f", menuText: "#e6eaed" },
        light: { bg: "#e1e6ea", panel: "#ffffff", button: "#bcc8d2", pressed: "#9bacb9", line: "#8494a1", muted: "#3d4852", text: "#121518",
                 main: "#1b2229", mainDown: "#3c4650", mainText: "#ffffff", menu: "#ffffff", menuOn: "#1b2229", menuOnText: "#ffffff", menuText: "#121518",
                 ok: "#0b7a43", hot: "#8f4700", bad: "#c0261c", okBack: "#0f6b40", okText: "#ffffff", hollow: "#ffffff", frame: "#66727f", faded: "#a9b4be", timeTint: "#0d3f7a" }
    })
    readonly property var now: all[set] || all.black
    function pick(name) { return now[name] || common[name] }
    readonly property color bg: pick("bg")
    readonly property color panel: pick("panel")
    readonly property color button: pick("button")
    readonly property color pressed: pick("pressed")
    readonly property color line: pick("line")
    readonly property color muted: pick("muted")
    readonly property color text: pick("text")
    readonly property color main: pick("main")
    readonly property color mainDown: pick("mainDown")
    readonly property color mainText: pick("mainText")
    readonly property color menu: pick("menu")
    readonly property color menuOn: pick("menuOn")
    readonly property color menuOnText: pick("menuOnText")
    readonly property color menuText: pick("menuText")
    readonly property color ok: pick("ok")
    readonly property color hot: pick("hot")
    readonly property color push: lit ? "#8418c8" : "#cf7bff"       // filament that a person must push in
    readonly property color bad: pick("bad")
    readonly property color stop: pick("stop")
    readonly property color stopDown: pick("stopDown")
    readonly property color okBack: pick("okBack")
    readonly property color okText: pick("okText")
    readonly property color shade: pick("shade")
    readonly property color shadeMore: pick("shadeMore")
    readonly property color hollow: pick("hollow")
    readonly property color frame: pick("frame")
    readonly property color faded: pick("faded")
    readonly property color updateTint: lit ? "#1f62c9" : "#3d86f0"           // an update that is available, and nothing else
    readonly property color updateTintText: lit ? "#1f62c9" : "#6fadff"
    readonly property color timeTint: pick("timeTint")     // how long something takes, in every list
    readonly property color coolTint: lit ? "#0b67b5" : "#5cc8ff"             // hotter than its temperature, it cools down
    readonly property color dark: "#121518"         // on bright colours
    readonly property color white: "#ffffff"
    readonly property color off: "#7b8794"
    readonly property color arrow: button           // the arrow buttons for moves by hand
    readonly property color warnBack: "#ffb020"
    readonly property color warnText: "#1b1200"
    readonly property real faint: 0.42              // what can't be pressed now

    // Filament nearly as light or as dark as the panel under it gets an edge
    function light(c) { return 0.3 * c.r + 0.59 * c.g + 0.11 * c.b }
    function hides(c) { var l = light(c); return Math.abs(l - light(panel)) < 0.14 || Math.abs(l - light(button)) < 0.14 }
    // A name for a colour: people compare "yellow" with "light purple" faster than two small areas
    function colourName(value) {
        var c = Qt.darker(value, 1), r = c.r, g = c.g, b = c.b, most = Math.max(r, g, b), least = Math.min(r, g, b), d = most - least, l = (most + least) / 2
        if (d < 0.08 || (l > 0.9 && d < 0.14)) return l > 0.9 ? "White" : l > 0.68 ? "Light grey" : l > 0.3 ? "Grey" : l > 0.14 ? "Dark grey" : "Black"
        var h = 60 * (most === r ? ((g - b) / d + 6) % 6 : most === g ? (b - r) / d + 2 : (r - g) / d + 4), full = d / (1 - Math.abs(2 * l - 1))
        if (l < 0.1) return "Black"
        if (h >= 12 && h < 48 && (l < 0.4 || full < 0.45)) return l > 0.75 ? "Beige" : l > 0.55 ? "Light brown" : "Brown"
        var name = h < 12 || h >= 345 ? (l > 0.7 ? "Pink" : "Red") : h < 42 ? "Orange" : h < 70 ? "Yellow" : h < 165 ? "Green" : h < 195 ? "Turquoise" : h < 250 ? "Blue" : h < 320 ? "Purple" : "Pink"
        return name === "Pink" || name === "Yellow" || name === "Orange" ? name : (l > 0.72 ? "Light " : l < 0.24 ? "Dark " : "") + (l > 0.72 || l < 0.24 ? name.toLowerCase() : name)
    }
    // The moving marks on filament: white, and black on very light filament (white, yellow, pale pink)
    function marks(c) { return light(c) > 0.72 ? "#000000" : "#ffffff" }

    // Icons come in white, in dark (-d) and in the quiet colour (-m)
    readonly property bool lit: set === "light"
    readonly property string okIcon: lit ? "icons/check-gd.png" : "icons/check-ok.png"
    function icon(name, on) {       // on: the colour of what it is on, "" for a page or a plain button
        if (on === "main") return "icons/" + name + (lit ? "" : "-d") + ".png"
        if (on === "stop" || on === "menu") return "icons/" + name + ".png"
        return "icons/" + (lit ? name.replace(/-m$/, "") + "-d" : name) + ".png"
    }

    // "T3" in full where there is room: "Toolhead 3", "toolheads 1 to 6". The number stays as in the printer's commands
    function wide(words) {
        return tools(words).replace(/\bT([0-6])((?:(?:, | and | to | or )T[0-6]\b)*)(?!\w)/g, function(all, first, rest, at, whole) {
            var opens = at === 0 || /(^|[.!?\n])["\s]*$/.test(whole.slice(0, at))
            return (opens ? "Toolhead" : "toolhead") + (rest !== "" ? "s " : " ") + first + rest.replace(/T(?=[0-6])/g, "")
        })
    }
    // Texts of the add-ons: one word for a toolhead on all pages
    function tools(words) { return String(words === undefined || words === null ? "" : words).replace(/\bfeeder (?=[1-6]\b)/gi, "AFS inlet ").replace(/\bfeeders?\b/gi, "AFS").replace(/\b[Hh]ead change test\b/g, "Toolhead Change Test").replace(/([Tt]ool|[Pp]rint|[Hh]ot)?([ -]?)\b([Hh])ead(s?)\b/g, function(all, kind, gap, first, more) { return kind ? all : gap + (first === "H" ? "Toolhead" : "toolhead") + more }) }
    // The same for a narrow place: only if the full words fit
    function wideIf(words, most) { var w = wide(words); return w.length <= most ? w : String(words) }
    function names(list) {
        if (list.length < 2) return list.join("")
        return list.slice(0, -1).join(", ") + " and " + list[list.length - 1]
    }

    function time(seconds) {
        var m = Math.max(0, Math.round(seconds / 60))
        return m < 60 ? m + " min" : Math.floor(m / 60) + " h " + (m % 60) + " min"
    }

    // Sovol's "2h57m" in the form of time()
    function fileTime(text) {
        var m = /^\s*(?:(\d+)\s*d)?\s*(?:(\d+)\s*h)?\s*(?:(\d+)\s*m(?:in)?)?\s*(?:(\d+)\s*s)?\s*$/.exec(String(text || ""))
        return !text ? "" : !m || !/\d/.test(text) ? String(text) : time((m[1] || 0) * 86400 + (m[2] || 0) * 3600 + (m[3] || 0) * 60 + (m[4] || 0) * 1)
    }
    function sentence(text) { return String(text || "").replace(/([^.])$/, "$1.") }
    function minus(n) { return String(n).replace("-", "\u2212") }

    function shortTime(seconds) {
        var s = Math.max(0, Math.round(seconds))
        if (s < 60) return s + " s"
        return Math.floor(s / 60) + " min" + (s % 60 ? " " + (s % 60) + " s" : "")
    }

    // The printer's clock runs in UTC. The zone, in minutes, comes from the settings.
    property int zone: 0
    readonly property var months: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    function local(date) { return new Date(date.getTime() + zone * 60000) }
    // The day of a time in the future: "" today, "tomorrow", then the name of the day, and a date after a week
    function dayAhead(date) {
        var to = local(date), days = Math.floor(to.getTime() / 86400000) - Math.floor(local(new Date()).getTime() / 86400000)
        return days < 1 ? "" : days === 1 ? "tomorrow" : days < 7 ? ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"][to.getUTCDay()] : to.getUTCDate() + " " + months[to.getUTCMonth()]
    }
    // A clock time in the future, with the number of days until it: "07:30 +1" is tomorrow
    function clockAhead(date) {
        var days = Math.floor(local(date).getTime() / 86400000) - Math.floor(local(new Date()).getTime() / 86400000)
        return clock(date) + (days > 0 ? " +" + days : "")
    }
    function clock(date) {
        var d = local(date)
        return ("0" + d.getUTCHours()).slice(-2) + ":" + ("0" + d.getUTCMinutes()).slice(-2)
    }
    function day(seconds) {
        var d = local(new Date(seconds * 1000)), n = local(new Date())
        var gone = Math.floor(n.getTime() / 86400000) - Math.floor(d.getTime() / 86400000)
        return gone === 0 ? "Today" : gone === 1 ? "Yesterday" : d.getUTCDate() + " " + months[d.getUTCMonth()] + (d.getUTCFullYear() === n.getUTCFullYear() ? "" : " " + d.getUTCFullYear())
    }
    function when(seconds) { return day(seconds) + " " + clock(new Date(seconds * 1000)) }

    // Regions: name for the printer, name, minutes from UTC in winter, the rule for summer time
    readonly property var zones: [["uk", "UK", 0, "eu"], ["ce", "Central Europe", 60, "eu"], ["ee", "Eastern Europe", 120, "eu"], ["et", "US Eastern", -300, "us"], ["ct", "US Central", -360, "us"], ["mt", "US Mountain", -420, "us"], ["pt", "US Pacific", -480, "us"],
                                  ["in", "India", 330, ""], ["cn", "China", 480, ""], ["jp", "Japan", 540, ""], ["au", "Sydney", 600, "au"], ["nz", "New Zealand", 720, "nz"], ["own", "Other", 0, ""]]
    // The given Sunday of a month (0 the first, 1 the second, -1 the last), in ms, at an hour in UTC
    function sunday(year, month, which, hours) {
        if (which < 0) { var end = new Date(Date.UTC(year, month + 1, 0)); return Date.UTC(year, month, end.getUTCDate() - end.getUTCDay(), 0) + hours * 3600000 }
        return Date.UTC(year, month, 1 + (7 - new Date(Date.UTC(year, month, 1)).getUTCDay()) % 7 + 7 * which, 0) + hours * 3600000
    }
    // Minutes from UTC in a region at a moment (ms)
    function offset(region, at) {
        var z = null
        for (var i = 0; i < zones.length; i++) if (zones[i][0] === region) z = zones[i]
        if (!z) return 0
        var y = new Date(at).getUTCFullYear(), h = z[2] / 60, s = false
        if (z[3] === "eu") s = at >= sunday(y, 2, -1, 1) && at < sunday(y, 9, -1, 1)
        if (z[3] === "us") s = at >= sunday(y, 2, 1, 2 - h) && at < sunday(y, 10, 0, 1 - h)
        if (z[3] === "au") s = at >= sunday(y, 9, 0, 2 - h) || at < sunday(y, 3, 0, 2 - h)
        if (z[3] === "nz") s = at >= sunday(y, 8, -1, 2 - h) || at < sunday(y, 3, 0, 2 - h)
        return z[2] + (s ? 60 : 0)
    }

    // "Heating T0: 80 of 130 C" is the stage "Heating T0"
    function stage(message) {
        return String(message).replace(/^(\/\/|echo:)\s*/, "").replace(/:\s*-?\d+(\.\d+)?( of|, waiting for) .*$/, "").trim()
    }

    // The printer's own names for two filament steps, in the words of the buttons
    // What the printer does, from its own message: [title, moving picture]. Null if the message isn't known: then
    // the page has a plain title, and the message itself is only in the details
    readonly property var works: [
        [/^(Phase correction|Motor noise)/i, "Motor Noise Cancellation", "x0"],
        [/^Homing the filament selector/, "Homing the filament selector", "selector"],
        [/^Levell?ing the (gantry|bed)/, "Levelling the bed", "bed"],
        [/^(?:Scanning the bed|Full bed scan)/, "Full scan of the bed", "scan"], [/^Quick bed check/, "Quick scan of the bed", "scan"],
        [/^Measuring T(\d)/, "Measuring the T$1 height", "bed"],
        [/^Selecting T0/, "Selecting T0", "x0"],       // T0 stays on its carriage
        [/^Selecting T(\d)/, "Selecting T$1", "heads"],
        [/^(?:Changing (?:T\d )?to|Fetching|Getting) (?:T|toolhead )(\d)/, "Fetching T$1", "heads"],
        [/^(?:Putting|Docking) T(\d)(?: back)?/, "Docking T$1", "heads"],
        [/^Checking the head heights/, "Checking the toolhead heights", "bed"], [/^Measuring where the heads sit/, "Measuring where the toolheads sit", "tips"],
        [/^Tuning a heater/, "Tuning a heater", "heat"], [/^Clearing T(\d) after a clog/, "Clearing the blocked nozzle of T$1", "out"],
        [/^Cleaning T(\d)/, "Cleaning T$1", "clean"], [/^Cleaning/, "Cleaning the nozzle", "clean"],
        [/^Heating T(\d)/, "Heating T$1", "heat"], [/^Heating the bed/, "Heating the bed", "warm"], [/^Heating the chamber/, "Heating the chamber", "warm"], [/^Heating the (nozzle|head)/, "Heating the toolhead", "heat"],
        [/^Cooling T(\d)/, "Cooling T$1", "cool"], [/^Cooling/, "Cooling", "cool"],
        [/^Loading T(\d)/, "Loading T$1", "in"], [/^Unloading T(\d)/, "Unloading T$1", "out"],
        [/^(?:Pushing (?:out|more|old)|Extruding).*T(\d)/, "Extruding from T$1", "in"], [/^(?:Pushing|Extruding|Feeding)/, "Extruding filament", "in"], [/^(?:Pulling|Retracting|Winding)/, "Retracting filament", "out"],
        [/^Measuring vibration/, "Measuring the vibration", "shake"],
        [/^Rendering/, "Making the time-lapse video", "camera"], [/^Storing the empty bed/, "Storing the empty bed", "camera"]]
    // The usual toolhead temperature of each filament type, one table for all pages
    readonly property var hots: ({ PLA: 220, PETG: 245, PCTG: 255, TPU: 225, ABS: 255, ASA: 255, HIPS: 240, PC: 270, PA: 270, PVA: 215 })
    function hotOf(type) { var m = /^(PLA|PETG|PCTG|TPU|ABS|ASA|HIPS|PC|PA|PVA)/i.exec(String(type || "")); return m ? hots[m[1].toUpperCase()] : 220 }
    function workOf(text) {
        for (var i = 0; i < works.length; i++) { var m = works[i][0].exec(String(text || "")); if (m) return [works[i][1].replace("$1", m[1]), works[i][2]] }
        return null
    }
    function action(text) {
        // The two bed measurements, in one way everywhere
        text = String(text).replace(/^Quick bed check\b/, "Quick scan of the bed").replace(/^(Full bed scan|Scanning the bed)$/, "Full scan of the bed").replace(/^Heating the bed, cleaning /, "Heating the bed and cleaning ").replace(/\bLetting the bed settle\b/, "Bed heat stabilisation")
        return text.replace(/^(?:Changing|Getting) (?:the )?head$/, "Fetching the toolhead").replace(/^(?:Changing (?:T\d )?to|Picking up|Getting) (?:T|toolhead )(\d)$/, "Fetching T$1").replace(/^Shaping (the )?(filament )?tip\b/, "Extrude and retract").replace(/^Pushing (?:(?:out )?old filament(?: out)?|filament through)/, "Extruding").replace(/^Pushing out/, "Extruding").replace(/^Pulling out of the/, "Retracting from the").replace(/^Pulling back/, "Retracting")
            // Each temperature in one style: now / set
            .replace(/^Cooling (?:the )?tip,? (\d+) of (\d+) °C/, "Cooling the tip $1 / $2°").replace(/:? (\d+) of (\d+) ?°C?/, " $1 / $2°")
    }

    // Without the temperature, for a page that shows it at another place
    function noHeat(text) { return String(text).replace(/,? \d+ ?\/ ?\d+\u00b0/, "").replace(/^(Heating|Cooling the tip|Heating the bed),? \d+\u00b0$/, "$1") }
    function isStage(text) {
        return /^(Homing|Homing the filament selector|Levelling the gantry|Measuring T0's height|Scanning the bed|(Cleaning|Loading|Unloading|Heating|Cooling) (T\d|the \w+))$/.test(text)
    }

    // Sovol's messages in plain words. What isn't here shows as it is.
    readonly property var plainer: [
        [/^Printing can continue, but the final product/i, "The camera sees loose filament or too much plastic on the print.\n\nThe print can continue. Later, look at the retraction, temperature and flow in the slicer."],
        [/^Immediate intervention is required/i, "The camera sees a problem with the print, such as cracks or loose strands.\n\nLook at the print now. If it came off the bed or is a tangle, stop it."],
        [/Communication timeout during homing/i, "The homing stopped, because a control board answered too late.\n\nStart the print or the homing again. If this occurs again, restart the printer."],
        [/^Password input error/i, "The password is wrong. Try again."],
        [/^Restarting Klipper, please wait/i, "Restarting the printer software. This takes about 20 seconds."],
        [/^The (firmware|klipper) is restarting, please wait/i, "Restarting the printer software. This takes about 20 seconds."],
        [/^Performing SAVE_CONFIG, please wait/i, "Saving. The printer software restarts. This takes about 20 seconds."],
        [/^Calibration has been completed/i, "Calibration is finished and saved."],
        [/^Picture clear failed/i, "The photos could not be cleared."],
        [/^Picture clear success/i, "The photos are cleared."],
        [/^Moonraker failed to connect to Klipper/i, "The printer's software is not answering. If this stays, switch the printer off and on."],
        [/^Copying files from USB drive to local, please wait/i, "Copying the file from the USB stick"],
        [/^WiFi connection in progress, please wait/i, "Connecting to Wi-Fi"],
        [/^Returning to factory, please wait/i, "Resetting the printer"],
        [/^Recovering, please wait/i, "Getting ready to continue"],
        [/^Power off and restart the machine/i, "Now switch the printer off and on."],
        [/^Checking all nozzle orifices, please wait/i, "Checking all the nozzles"],
        [/^No filament was detected at the nozzle position/i, "The filament did not reach the nozzle."],
        [/^Still detected filament/i, "There is still filament in the toolhead."],
        [/^Please insert the Filament first\.?\s*\((T\d)\)/i, "Put filament into $1 first."],
        [/^Please insert the Filament first/i, "Put filament in first."],
        [/^Feeding complete\. Please check/i, "The load is complete. Make sure that filament comes out of the nozzle. If it does not, load it again."],
        [/^Connection successful/i, "Connected to Wi-Fi."],
        [/^Connection failed\W*Code: 1\b/i, "The password is wrong, or the network refused it."],
        [/^Connection failed\W*Code: 2\b/i, "The printer did not find this network."],
        [/^Connection failed\W*Code: 3\b/i, "The network did not give the printer an address. Try again."],
        [/^Connection failed/i, "The Wi-Fi connection did not work. Try again."],
        [/^Failed to copy files from USB/i, "The file could not be copied from the USB stick. Put the stick in again, then try again."],
        [/^(Retry \d+:\s*)?Bluetooth pairing in progress/i, "Pairing the toolhead cameras. This takes about 3 minutes."],
        [/^Recovery failed/i, "The print cannot continue."],
        [/^Error while cleaning resume print file/i, "The old print could not be removed."],
        [/^Filament missing, auto retracting/i, "A spool is empty. The printer removes the rest of the filament."],
        [/^Switching material head to resume/i, "The backup toolhead continues the print."],
        [/^Abnormal power loss detected/i, "The power went off during a print. Continue the print?"],
        [/^Check the nozzle\. If it has fallen off/i, "A toolhead is not in its place.\n\nIf it fell off, put it back in its dock and touch \"It fell off\". If it is only loose, touch \"It is loose\"."],
        [/^Cancelling printing/i, "Stopping the print"],
        [/^Pausing, please wait/i, "Pausing the print"],
        [/^Resuming print/i, "The print continues"],
        [/^Replacing the print head/i, "Fetching the toolhead"],
        [/^Switching to (\S+) nozzle/i, "Fetching $1"],
        [/^Homeing required first/i, "Home the printer first."],
        [/^please wait, home all/i, "Homing"],
        [/^(Pause or exit|Exit) printing first/i, "Not during a print."],
        [/^OTA upgrade unavailable while printing/i, "No update during a print."],
        [/^Chamber heating module not installed/i, "This part is not installed."],
        [/^(Cannot enter in current state|The current status does not allow)/i, "This is not possible now."],
        [/^(Save|Setup) failed/i, "The change was not saved. Try again."]
    ]
    // Messages where the print goes on and there is nothing to do: no window, only the bell and the console
    readonly property var notes: [
        [/(profile|saved calibration) does not match the driver/, "Motor Noise Cancellation needs a new calibration, because a motor setting changed. Open Tools, then Calibrate."],
        [/^Filament check skipped: found no head/, "The filament check did not run, because this file has no usual print moves. The print continues."],
        [/^Filament check skipped/, "The filament check did not run, because the print was already past its start."],
        [/^Filament check could not run/, "The filament check did not run. The print continues."],
        [/^Filament check: no sensor reading for (.+), so not checked/, "The filament in $1 was not checked, because the sensor gave no answer. The print continues."],
        [/^(T\d) has run out\. (T\d) is taking over/, "$1 has no more filament. $2 continues the print in a few minutes."],
        [/^(T\d) ran out\. (T\d) has taken over/, "$1 has no more filament. $2 continues the print now."],
        [/^FILAMENT RUNOUT on (T\d): continue printing on (T\d)/, "$1 has no more filament. $2 continues the print."]
    ]
    function note(text) {
        var t = String(text || "").replace(/^\s*(##|!!|\/\/|echo:)\s*/, "").trim()
        for (var i = 0; i < notes.length; i++) { var m = notes[i][0].exec(t); if (m) return notes[i][1].replace("$1", m[1]).replace("$2", m[2]) }
        return ""
    }
    // The printer writes most errors with "!!", but those of the toolheads and the AFS with "##". news: it goes to the bell.
    // fault: the job had an error
    function news(text) { return /^\s*(!!|##(?!\s*(The )?[Pp]rint (is already|already|is not|isn.t) paused))/.test(String(text || "")) }
    function fault(text) { return news(text) && (/^\s*!!/.test(text) || (note(text) === "" && !/^\s*##\s*T0 may not be laying/.test(text))) }
    // The printer's own names of the fans
    function fanName(n) {
        var m = /^Nozzle_fan_([1-6])$/i.exec(n)
        return m ? "The nozzle fan of toolhead " + m[1] : ({ extruder_fan: "The nozzle fan of toolhead 0", fan0: "The part fan of toolhead 0", fan1: "The part fan of toolheads 1 to 6", fan2: box ? "The chamber fan" : "An optional fan", fan3: box ? "The exhaust fan" : "An optional fan" })[n.toLowerCase()] || ""
    }
    function plain(text) {
        var t = String(text || "").replace(/^\s*(!+|##)\s*/, "").trim()
        t = t.replace(/Do the short test: PHASE_CORRECTION_CALIBRATE( [A-Z]+=\w+)*/, "Do the \"Motor Noise Cancellation\" calibration").replace(/\bRestart Klipper\b/, "Restart the printer software")
        t = t.replace(/^(?:Error: )?Fan (\w+) (?:RPM ?= ?0 but fan is running|(isn't turning))/i, function(x, n, said) { var name = fanName(n); return name === "" ? x : name + " isn't turning" + (said ? "" : " although it is switched on. Check its plug and blades.") })
        for (var i = 0; i < plainer.length; i++) { var m = plainer[i][0].exec(t); if (m) return plainer[i][1].replace("$1", m[1] || "") }
        return t.replace(/,? please wait\s*(\.\.\.|\u2026)?$/i, "").replace(/(\.\.\.|\u2026)$/, "")
    }
    function word(text) { var t = String(text || ""); return ({ "Confirm": "Yes", "Anew load": "Load again", "Anew unload": "Unload again", "Mode 1": "It fell off", "Mode 2": "It is loose" })[t] || t }
}
