import QtQuick 2.12

// Every setting. It opens with a large tile for each group, as Tools does, and each group is a page with a back button. A switch changes at a tap. A line with an arrow down opens its choices,
// and a line with an arrow right opens a page. A line shows only if the printer has it.
Item {
    id: page
    readonly property bool over: ui.sub === "settings"        // opened from another page, so it has a way back
    readonly property var v: qmlWebSocketParseProfiles.parseSaveVariablesProfile() || {}
    readonly property var sys: qmlWebSocketParseProfiles.parseSysConfigProfile() || {}
    // What each page is for
    readonly property var notes: ["", "Customise the pre-print startup routine", "Adjust speed, fans and problem detection", "Manage spools, loading and unloading", "Personalise the colours, light and time", "Manage the network and updates", "Adjust toolheads, docks, cameras and updates"]
    // The number of a page is its place here. 0: the tiles
    readonly property var groups: ["Settings", "Print Preparation Setup", "Printing", "Filament", "Screen", "System", "Advanced"]
    property int here: 0
    property bool direct: false     // opened at this page from somewhere else: back goes there
    property var openOne: null      // only one line shows its choices at a time
    function go(n) { shut(); direct = false; here = n; scroll.to(0) }
    function leave() { if (here === 6) go(5); else if (here > 0 && !direct) go(0); else ui.back() }
    function shut() { if (openOne) { if (openOne.shut) openOne.shut(); else openOne.open = false } openOne = null }
    function opened(line) {
        if (openOne && openOne !== line) shut()
        openOne = line; show.restart()
    }
    // The choices of the line that opens must be on the screen
    Timer { id: show; interval: 60; onTriggered: { var l = page.openOne; if (!l || !l.open) return; var y = l.mapToItem(list, 0, 0).y; if (l.peek > 0) scroll.to(y + l.peek); else if (y + l.height > scroll.at + scroll.height || y < scroll.at) scroll.to(Math.min(y - 4, y + l.height - scroll.height + 8) > scroll.at ? Math.min(y - 4, y + l.height - scroll.height + 8) : y - 4) } }
    // For when it is opened at one of its groups, and maybe at one line of it
    onVisibleChanged: if (!visible) sure = ""; else if (ui.settingsAt !== "") { var n = groups.indexOf(ui.settingsAt); go(Math.max(0, n)); direct = n > 0; ui.settingsAt = ""; if (ui.settingsLine !== "") toLine.restart() }
    Timer { id: toLine; interval: 80; onTriggered: { var l = ({ watch: watchLine, motors: motorLine })[ui.settingsLine]; ui.settingsLine = ""; if (l && l.visible) scroll.to(l.mapToItem(list, 0, 0).y - 4) } }
    Connections { target: ui; onSettingsHomeChanged: page.go(0) }        // a touch on Settings in the menu
    // An option of the printer by its name, and the ones that this page does not know
    readonly property var places: ["bed_scan", "settle", "purge_time", "purge_length", "purge_routine", "t0_heat", "light", "corners", "tidy", "safe_save", "unload_fan", "load_purge", "stop", "rewind", "put_back", "batch_heat", "nozzle_fans"]
    readonly property var options: ui.startOptions.concat(ui.dailyOptions, ui.loadOptions, ui.fanOptions, ui.wipeOptions)
    function find(id) { for (var i = 0; i < options.length; i++) if (options[i].id === id) return options[i]; return null }
    function others(l) { return l.filter(function(o) { return page.places.indexOf(o.id) < 0 }) }

    readonly property var sleepItems: {
        var p = qmlWebSocketParseProfiles.parseScreenSleepProfile() || {}, out = [["0", "Never"]]
        var l = (p.auto_sleep_items || []).map(function(o) { return Number(o && o.name !== undefined ? o.name : o) }).filter(function(n) { return n > 0 })
        l.forEach(function(n) { out.push([String(n), n + " min"]) })
        return out
    }
    readonly property int sleep: Number((qmlWebSocketParseProfiles.parseScreenSleepProfile() || {}).current_auto_sleep) || 0
    readonly property var languageNames: ({ en_US: "English", zh_CN: "\u4e2d\u6587", ja_JP: "\u65e5\u672c\u8a9e", de_DE: "Deutsch", es_ES: "Espa\u00f1ol", fr_FR: "Fran\u00e7ais", pt_BR: "Portugu\u00eas", it_IT: "Italiano" })
    readonly property var languages: (sys.languages || []).filter(function(l) { return l && l.lang }).map(function(l) { return [String(l.lang), languageNames[l.lang] || String(l.lang)] })
    readonly property string language: { var l = sys.languages || []; for (var i = 0; i < l.length; i++) if (l[i] && l[i].isChecked) return String(l[i].lang); return "" }
    readonly property int zoneNow: Number(sys.timezone_min) || 0
    readonly property int zone: ui.shown("zone", zoneNow)
    function setZone(z) { ui.setZone(z, 700) }
    readonly property string zoneName: "UTC" + (zone === 0 ? "" : (zone < 0 ? " \u2212 " : " + ") + Math.floor(Math.abs(zone) / 60) + (zone % 60 ? ":" + ("0" + Math.abs(zone % 60)).slice(-2) : "") + " h")
    readonly property string pairs: { var g = ui.spoolGroups.concat(ui.spoolMatch.groups || []); return !g.length ? "None" : g.length > 1 ? g.length + " pairs" : T.names(g[0].map(function(n) { return "T" + n })) }
    readonly property var motorChoices: ui.motorChoices
    readonly property bool jam: !v.print_jam_detection_disabled
    readonly property var offHeads: { var out = []; for (var n = 0; n < 7; n++) if (!ui.active(n)) out.push("T" + n); return out }
    property bool jamAsked: false
    Connections {
        target: qmlWebSocketClient
        ignoreUnknownSignals: true
        // Sovol's own page does this restart, but only when it has been opened
        onJamDetectionSetResult: (msg) => {
            if (!page.jamAsked) return
            page.jamAsked = false
            if (msg === "ok") { wait.show("Restarting the printer software"); ui.restartUnless() }
            else ask.show("That did not work", "Filament Jam Detection stays as it was.", "OK")
        }
    }

    Title { visible: page.here === 0 && !page.over; text: "Settings"; room: 330; noteColor: T.hot
        note: page.sure === "" ? "" : ui.hotNozzle ? "A nozzle is hot. Let it cool first" : page.sure === "reboot" ? "Ready again after about 2 minutes" : "Then set the power switch to off" }
    // Shut down and restart, without a window: the button asks for a second touch
    property string sure: ""        // "shutdown" or "reboot": touched one time
    onHereChanged: sure = ""
    property real sureAt: 0         // a double tap is one touch
    Timer { id: unsure; interval: 4000; onTriggered: page.sure = "" }
    readonly property bool canPower: !ui.printing && !ui.busy && ui.freeOfOurs
    onCanPowerChanged: sure = ""
    Row {
        id: powers
        visible: page.here === 0 && !page.over; anchors.right: parent.right; spacing: 8
        Repeater {
            model: [["shutdown", "power", "Shut down"], ["reboot", "refresh-cw", "Restart"]]
            Btn {
                readonly property bool asks: page.sure === modelData[0]
                width: index ? 156 : 176; implicitWidth: 0; size: 20; enabled: page.canPower; icon: modelData[1]; kind: asks ? "stop" : "plain"; label: asks ? "Touch again" : modelData[2]
                onTapped: { if (asks) { if (Date.now() - page.sureAt < 700) return; page.sure = ""; unsure.stop(); ui.power(modelData[0]) } else { page.sure = modelData[0]; page.sureAt = Date.now(); unsure.restart() } }
            }
        }
    }
    MouseArea { visible: powers.visible && !page.canPower; anchors.fill: powers; onClicked: ui.tell(ui.operating) }
    Head { visible: page.here > 0 || page.over; title: page.groups[page.here]; note: page.here === 1 && ui.printing ? "This print keeps its old settings" : page.notes[page.here]; back: page.leave }
    Column {
        visible: page.here === 0; y: 80; spacing: 8
        Door { height: 88; icon: "play"; title: page.groups[1]; why: page.notes[1]; onTapped: page.go(1) }
        Door { height: 88; icon: "printer"; title: "Printing"; why: page.notes[2]; onTapped: page.go(2) }
        Door { height: 88; icon: "disc-3"; title: "Filament"; why: page.notes[3]; onTapped: page.go(3) }
        Row {
            spacing: 8
            Door { width: 365; height: 88; icon: "monitor"; title: "Screen"; why: "Colours, light and time"; onTapped: page.go(4) }
            Door { width: 365; height: 88; icon: "cpu"; title: "System"; why: ui.sovolNew ? "New firmware version" : ui.newMod !== "" ? "Update available" : "Wi-Fi and updates"; onTapped: page.go(5) }
        }
    }
    Scroll {
        id: scroll
        visible: page.here > 0; y: 80; width: 732; height: 376; length: list.height
        Item {
            id: list
            width: 726; height: { var l = [g1, g1, g2, g3, g4, g5, g6]; return l[page.here].height + 8 }
            Column {        // Print Start
                id: g1; visible: page.here === 1; width: 726; spacing: 8
                Option { id: o_bed_scan; o: page.find("bed_scan"); more: ui.onceHelp("o:bed_scan"); enabled: ui.ready; wait: false; onOpened: page.opened(o_bed_scan) }
                Line { visible: ui.hasMaps && !ui.hasShapes; title: "Stored Bed Maps"; full: true; help: "The last full scan for each bed temperature"; value: String(((ui.s.print_start || {}).maps || []).length); onTapped: ui.open("maps") }
                Option { id: o_settle; o: page.find("settle"); enabled: ui.ready; wait: false; onOpened: page.opened(o_settle) }
                Option { id: o_t0_heat; o: page.find("t0_heat"); enabled: ui.ready; wait: false; onOpened: page.opened(o_t0_heat) }
                Option { id: o_purge_time; o: page.find("purge_time"); enabled: ui.ready; wait: false; onOpened: page.opened(o_purge_time) }
                Option { id: o_purge_routine; o: page.find("purge_routine"); more: ui.wipeWaits ? "The change starts after this print" : ""; enabled: ui.ready; wait: false; onOpened: page.opened(o_purge_routine) }
                Option { id: o_purge_length; more: ui.ownWipe ? "Optimised purge and wipe always uses 30 mm" : ""; o: page.find("purge_length"); enabled: ui.ready; wait: false; onOpened: page.opened(o_purge_length) }
                Repeater {
                    model: page.others(ui.startOptions).length
                    Option { id: extra; o: page.others(ui.startOptions)[index] || null; more: o && o.id === "t0_check" && ui.ownWipe ? "Optimised purge and wipe does not use this check" : ""; enabled: ui.ready; wait: false; onOpened: page.opened(extra) }
                }
            }
            Column {        // Printing
                id: g2; visible: page.here === 2; width: 726; spacing: 8
                Speed { enabled: ui.ready }
                Line { visible: ui.spoolsRead; title: "Quiet Hours"; full: true; help: ui.nightNow ? "Quiet now. Your normal settings come back at the end time" : "Makes less noise between two times of the day"
                    value: !ui.night.on ? "Off" : ("0" + ui.night.from).slice(-2) + ":00 to " + ("0" + ui.night.to).slice(-2) + ":00"
                    onTapped: ui.open("quiethours") }
                Line { visible: ui.hasStandby; title: "Toolhead Standby"; full: true; help: "Heats each toolhead just before its turn, and prevents drips"; value: ui.standby.on ? "On" : "Off"; onTapped: ui.open("standby") }
                Line { visible: ui.hasFastest; title: "Toolchange Swap Speed Test"; full: true; help: "Finds the fastest safe speed for toolhead changes"; value: { var l = ui.fastest.last; return !l || !l.state ? "Not done yet" : { limit: "Found the limit", passed: "Passed", failed: "Failed", stopped: "Stopped" }[l.state] || "" }
                    onTapped: ui.open("fastest") }
                Line { visible: ui.hasTest; title: "Toolhead Change Test"; full: true; help: "Checks 50 to 500 changes, or your own number, at the speed that you use"; value: { var l = ui.test.last; return !l || !l.state ? "Not done yet" : { passed: "Passed", check: "Look at this", failed: "Failed", stopped: "Stopped" }[l.state] || "" }
                    onTapped: ui.open("torture") }
                Option { id: o_corners; o: page.find("corners"); enabled: ui.ready; wait: false; onOpened: page.opened(o_corners) }
                Choices { id: watchLine; visible: ui.hasWatch; key: "watch"; title: "Spaghetti Detection"; help: "The camera finds a print that came off the bed and became loose filament"
                    choices: [["off", "Off", "The camera does not check the print"], ["record", "Save pictures only", "The camera checks each print and saves pictures, but does not pause it"], ["pause", "Pause the print", "The camera checks each print, and the print pauses if loose filament is found"]]
                    value: ui.shown("watch", String(ui.watch.mode)); enabled: ui.ready; onOpened: page.opened(watchLine); onChosen: (value) => { ui.onceDrop("watch"); ui.setWatch(value) } }
                Txt { visible: ui.hasWatch && text !== ""; x: 18; width: 690; size: 19; color: T.muted; text: ui.onceHelp("watch") }
                Txt { visible: ui.hasWatch && text !== ""; x: 18; width: 690; size: 19; color: T.hot; text: ui.watch.saved === false ? "This choice could not be saved, so a restart undoes it" : ui.watch.problem ? "The camera: " + ui.watch.problem : ui.watchNote !== "" ? T.sentence(ui.watch.notice) : ui.printing && ui.watch.state === "waiting" && ui.watch.start_height > 0 ? "It starts when the print is " + ui.watch.start_height + " mm high" : "" }
                Line { visible: ui.hasBedCheck; title: "Foreign Object Detection"; full: true; help: "Checks the bed before each print"; value: !ui.bedOn ? "Off" : (ui.bedCheck.learning || {}).mode === "ready" ? "On" : "Training"; onTapped: ui.open("bedlook") }
                Line { title: "Filament Jam Detection"; full: true; help: "The print pauses if the filament stops moving. A change restarts the printer software"; toggle: true; value: page.jam ? "On" : "Off"; enabled: ui.ready && !ui.printing && ui.free && !ui.busy && !page.jamAsked
                    onTapped: ask.show("Switch Filament Jam Detection " + (page.jam ? "off?" : "on?"), "The printer software restarts, and the printer homes again before it next moves.", page.jam ? "Switch off" : "Switch on", "Cancel", function() {
                        page.jamAsked = true; qmlWebSocketClient.sendGcode("SAVE_VARIABLE VARIABLE=print_jam_detection_disabled VALUE=" + (page.jam ? "True" : "False")) }) }
                Line { visible: ui.hasDockCheck; key: "dockcheck"; title: "Missing Toolhead Detection"; full: true; help: "The printer asks you to put a toolhead back if a print needs it"; toggle: true; value: ui.shown("dockcheck", ui.dockCheck.enabled ? "On" : "Off"); enabled: ui.ready && !ui.printing; onTapped: ui.want("dockcheck", "Missing Toolhead Detection", value === "On" ? "Off" : "On", "HEAD_DOCK_CHECK ENABLE=" + (value === "On" ? 0 : 1)) }
                Option { id: o_nozzle_fans; o: page.find("nozzle_fans"); enabled: ui.ready; wait: ui.fanTest !== ""; onOpened: page.opened(o_nozzle_fans) }
                Line { visible: ui.showQuiet; key: "quiet"; title: "Quiet Mode"; full: true; help: "The fans of docked toolheads turn 30% slower when the toolhead is cool"; toggle: true; value: ui.quiet ? "On" : "Off"; onTapped: ui.setQuiet(!ui.quiet) }
                Line { key: "noise"; visible: ui.noise !== null; title: "Motor Noise Cancellation"; full: true; help: "The X and Y motors make less noise. A restart keeps your choice"; toggle: true
                    value: ui.shown("noise", (ui.noise || {}).on ? "On" : "Off"); enabled: ui.ready && !ui.printing && !(ui.noise || {}).locked
                    onTapped: ui.want("noise", "Motor Noise Cancellation", value === "On" ? "Off" : "On", value === "On" ? "PHASE_CORRECTION_DISABLE" : "PHASE_CORRECTION_ENABLE") }
                // Some motors, or all, are off although the choice is on: which ones, why, and what to do
                Line { visible: ui.noiseLess; full: true; title: (ui.noise || {}).state === "partly" ? "Some motors are not quieter" : "The motors are not quieter"; act: ui.noiseTest ? "Calibrate" : ""; toggle: true; value: ""
                    help: ui.noiseWhy
                    onTapped: if (ui.noiseTest) ui.open("calibrate") }
                Txt { visible: text !== ""; x: 18; width: 690; size: 19; color: T.hot; wrapMode: Text.WordWrap; text: (ui.noise || {}).problem ? "This choice could not be saved, so a restart undoes it" : "" }
                Repeater {
                    model: page.others(ui.fanOptions).length
                    Option { id: extra; o: page.others(ui.fanOptions)[index] || null; enabled: ui.ready; wait: ui.fanTest !== ""; onOpened: page.opened(extra) }
                }
                Line { key: "timelapse"; title: "Time-Lapse"; full: true; help: ui.onceHelp("timelapse") || "The camera takes a photo at each layer and makes a video of the print"; toggle: true; value: ui.timelapse ? "On" : "Off"; onTapped: { ui.onceDrop("timelapse"); ui.setTimelapse(!ui.timelapse) } }
                Repeater {
                    model: page.others(ui.dailyOptions).length
                    Option { id: extra; o: page.others(ui.dailyOptions)[index] || null; enabled: ui.ready; wait: false; onOpened: page.opened(extra) }
                }
            }
            Column {        // Filament
                id: g3; visible: page.here === 3; width: 726; spacing: 8
                Line { visible: ui.spoolSwitch; key: "spool"; title: "Backup Spool"; full: true; help: "Continues with another toolhead that has the same make, type and colour"; toggle: true; value: ui.shown("spool", ui.spoolMatch.auto === false ? "Off" : "On"); enabled: ui.ready
                    onTapped: ui.want("spool", "Backup Spool", value === "On" ? "Off" : "On", "BACKUP_SPOOL_AUTO ENABLE=" + (value === "On" ? 0 : 1)) }
                Line { visible: ui.hasSpools && !ui.spoolSwitch; title: "Backup Spools"; full: true; help: "If a spool runs out, a toolhead with the same filament continues the print"; value: page.pairs; onTapped: ui.open("spools") }
                Txt { x: 4; height: 48; size: 26; bold: 600; text: "Load and Unload" }     // the only heading: larger than the names of the settings
                Option { id: o_stop; o: page.find("stop"); enabled: ui.ready; wait: ui.busy; onOpened: page.opened(o_stop) }
                Option { id: o_put_back; o: page.find("put_back"); enabled: ui.ready; wait: ui.busy; onOpened: page.opened(o_put_back) }
                Option { id: o_rewind; o: page.find("rewind"); enabled: ui.ready; wait: ui.busy; onOpened: page.opened(o_rewind) }
                Option { id: o_load_purge; o: page.find("load_purge"); enabled: ui.ready; wait: false; onOpened: page.opened(o_load_purge) }
                Option { id: o_batch_heat; o: page.find("batch_heat"); enabled: ui.ready; wait: ui.busy; onOpened: page.opened(o_batch_heat) }
                Option { id: o_unload_fan; o: page.find("unload_fan"); enabled: ui.ready; wait: false; onOpened: page.opened(o_unload_fan) }
                Repeater {
                    model: page.others(ui.loadOptions).length
                    Option { id: extra; o: page.others(ui.loadOptions)[index] || null; enabled: ui.ready; wait: ui.busy; onOpened: page.opened(extra) }
                }
            }
            Column {        // Screen
                id: g4; visible: page.here === 4; width: 726; spacing: 8
                Looks { }
                Choices { id: sleepLine; title: "Screen Timeout"; help: "The screen goes off after this time without a touch"; choices: page.sleepItems; value: String(page.sleep); onOpened: page.opened(sleepLine); onChosen: (value) => { qmlWebSocketClient.setScreenSleep(Number(value)) } }
                Option { id: o_light; o: page.find("light"); enabled: ui.ready; wait: false; onOpened: page.opened(o_light) }
                Choices { id: zoneLine; key: "zone"; title: "Time Zone"; help: ui.region === "own" ? "Sets the clock and the finish time of a print. Set the hours below" : "Sets the clock and the finish time of a print. Summer time changes automatically"
                    choices: T.zones.map(function(z) { return [z[0], z[1]] }); value: ui.region; onOpened: page.opened(zoneLine); onChosen: (value) => { ui.setRegion(value) } }
                Line {
                    visible: ui.region === "own"; title: "UTC Offset"; help: "The difference between your time and UTC"; toggle: true
                    Row {
                        anchors.right: parent.right; anchors.rightMargin: 4; y: 4
                        Btn { icon: "minus"; width: 72; height: 68; enabled: page.zone > -720; onTapped: page.setZone(page.zone - 30) }
                        Txt { width: 150; height: 68; horizontalAlignment: Text.AlignHCenter; bold: 600; text: page.zoneName }
                        Btn { icon: "plus"; width: 72; height: 68; enabled: page.zone < 840; onTapped: page.setZone(page.zone + 30) }
                    }
                }
                Choices { id: langLine; visible: page.languages.length > 1; title: "Language"; help: "Sets the language of the original pages. All other pages are in English"; choices: page.languages; value: page.language; onOpened: page.opened(langLine)
                    onChosen: (value) => { qmlWebSocketClient.setlanguage(value); translationManager.qmlLoadLanguage(value) } }
                Line { title: "Original Screen"; act: "Show"; full: true; help: "Shows the original pages until you switch the printer off and on"; onTapped: ui.askSovol() }
            }
            Column {        // System
                id: g5; visible: page.here === 5; width: 726; spacing: 8
                Line { title: "Wi-Fi"; full: true; help: "Connects the printer to your network"; value: ui.wifi ? "Connected" : "Not connected"; onTapped: ui.openWifi() }
                Line { title: "Firmware Updates"; full: true; help: ui.sovolOff ? "Updates only M1D Unleashed. Sovol firmware updates are off" : ui.modBack ? "Updates the Sovol firmware and M1D Unleashed" : "Installs new firmware. This removes M1D Unleashed"; value: ui.sovolNew || ui.newMod !== "" ? "New version" : ""; onTapped: ui.open("updates") }
                ModUpdates { }
                ReportLine { id: reportLine; onOpened: page.opened(reportLine) }
                Line { visible: ui.hasLogs; title: "Send Logs to M1D Unleashed"; full: true; help: "Helps us to find the cause of a fault on your printer"; onTapped: ui.open("sendlogs") }
                Line { visible: ui.s.upgrade_backup != null; title: "Settings Backup"; full: true; help: "Keeps a copy of your settings and calibration values"; value: (ui.s.upgrade_backup || {}).time > 0 ? T.when(ui.s.upgrade_backup.time) : "None yet"; onTapped: ui.open("backup") }
                Line { title: "Storage and Logs"; full: true; help: "Shows the free space, and removes old files"; onTapped: ui.open("storage") }
                Choices { id: motorLine; visible: ui.hasMotors; key: "motors"; title: "Motor Timeout"; help: "The motors go off after this time without movement. A print starts sooner while they are on"
                    choices: page.motorChoices; value: ui.shown("motors", ui.motorTime); onOpened: page.opened(motorLine); onChosen: (value) => { ui.setMotors(value) } }
                Line { title: "Account and Privacy"; full: true; help: "Shows your account and the data that the printer sends"; onTapped: ui.open("account") }
                Line { title: "About This Printer"; full: true; help: "Shows the versions, the serial number and the web page of the printer"; onTapped: ui.open("about") }
                Line { title: "Advanced"; full: true; help: "Settings that you seldom need"; onTapped: page.go(6) }
                Line { title: "Factory Reset"; act: "Reset"; full: true; help: "Removes your settings, Wi-Fi and calibration, and can remove the added upgrades. You cannot undo this"; enabled: !ui.printing && !ui.busy && ui.free
                    onTapped: ask.sure("Reset the printer to how it left the factory?", "It removes your settings, Wi-Fi and calibration, and can remove the added upgrades. You cannot undo this.", "Reset it all", "Cancel", function() {
                        ui.go(1, 1); wait.show("Resetting the printer"); qmlWebSocketClient.restoreFactory() }, function() { return !ui.printing }) }
            }
            Column {        // Advanced: opened from System
                id: g6; visible: page.here === 6; width: 726; spacing: 8
                Line { title: "Disable Toolheads"; full: true; help: "The printer does not use a disabled toolhead"; value: page.offHeads.length ? T.names(page.offHeads) + " disabled" : "All enabled"; enabled: ui.ready && !ui.printing; onTapped: ui.open("blocked") }
                Line { visible: ui.hasSwap && ui.swap.limits != null; title: "Custom Toolhead Change Speed"; full: true; help: "Sets your own travel speed, acceleration and docking speed"; value: { var t = ui.swapSeconds("tuned"); return !ui.swap.tuned ? "Not set" : t === null ? "Set" : "About " + t.toFixed(1) + " s" }
                       onTapped: ui.open("swaplimits") }
                Line { title: "Toolhead Offsets"; full: true; help: "The distance of toolheads 1 to 6 from toolhead 0. Calibration sets these values"; enabled: ui.ready && !ui.printing; onTapped: ui.open("places") }
                Choices { id: runsLine; visible: ui.runsChoices.length > 1; key: "offsetruns"; title: "Toolhead Offsets Runs"; help: "How often a calibration measures each nozzle. The middle value counts"
                    choices: ui.runsChoices; value: String(ui.runsWanted); enabled: ui.ready && !ui.printing; onOpened: page.opened(runsLine); onChosen: (value) => { ui.setRuns(Number(value)) } }
                Line { title: "Dock Positions"; full: true; help: "Where the printer fetches each toolhead. A wrong value can cause a crash"; enabled: ui.ready && !ui.printing; onTapped: ui.open("docks") }
                Line { title: "Toolhead Cameras"; act: "Pair again"; full: true; toggle: true; enabled: !ui.printing
                    help: (page.sys.cam1_connected && page.sys.cam2_connected ? "Both connected" : page.sys.cam1_connected || page.sys.cam2_connected ? "One connected" : "Not connected") + ". Pair the cameras again if one does not connect"
                    onTapped: ask.show("Pair the cameras again?", "After this the printer has to be switched off and on.", "Pair again", "Cancel", function() {
                        qmlWebSocketClient.startBluetoothPairing(); ask.show("Now switch the printer off and on", "The cameras pair while it starts.", "OK") }) }
                Line { title: "Sovol Firmware Updates"; full: true; help: "Off: this screen updates only M1D Unleashed"; toggle: true; enabled: ui.spoolsRead; value: ui.sovolOff ? "Off" : "On"
                    onTapped: if (ui.sovolOff) ui.setSovol(true); else ui.askSovolOff() }
                Option { id: o_safe_save; o: page.find("safe_save"); enabled: ui.ready; wait: false; onOpened: page.opened(o_safe_save) }
            }
        }
    }
}
