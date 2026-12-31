import QtQuick 2.12

// Print set-up. The checks are the ones Sovol's pages make when Print is pressed, but
// shown beforehand, plus heads that aren't loaded. Sovol has a page for each kind of
// file: 14 several heads, 13 one head, 12 mirror and 11 copy (T0 and one other).
Item {
    id: setup
    readonly property var raw: qmlWebSocketParseProfiles.parseJobGcodeData() || {}
    // The numbers in a file are toolheads (direct: SovolSlicer sent it, and its commands say MAP=0) or the
    // filaments of the slicer (an exported file). In a direct file the end says which toolhead each filament is for.
    property var needs: null        // { grams, map, direct } from the file, or null
    property string asked: ""
    property string copy: ""        // the copy with other toolheads that this page started. The page stays with the file itself
    property string origin: ""
    readonly property string own: copy !== "" && String(raw.path || "") === copy ? origin : String(raw.path || "")
    readonly property bool direct: !!needs && needs.direct === true
    readonly property var to: needs && needs.direct !== false && needs.map.length === needs.grams.length && needs.map.every(function(n) { return n >= 1 && n <= 7 }) ? needs.map.map(function(n) { return n - 1 }) : [0, 1, 2, 3, 4, 5, 6]
    readonly property var job: {
        var plain = to.every(function(n, i) { return n === i })
        if (!several || plain || !raw.fil_used) return raw
        var out = {}, used = [0, 0, 0, 0, 0, 0, 0], type = used.slice(), colour = used.slice()
        for (var k in raw) out[k] = raw[k]
        for (var i = 0; i < to.length; i++) if (raw.fil_used[i] > 0) { used[to[i]] += Number(raw.fil_used[i]); type[to[i]] = raw.fil_type[i]; colour[to[i]] = raw.fil_color[i] }
        out.fil_used = used; out.fil_type = type; out.fil_color = colour
        return out
    }
    function lookUp() {
        var path = visible ? own : ""
        if (path === asked) return
        asked = path; needs = null; answered = path === ""; again = 0
        if (path !== "") ui.readNeeds(path, function(n) { if (setup.asked === path && !(setup.needs && (n === null || n.direct === null))) { setup.needs = n; setup.answered = true; setup.propose() } })
    }
    property bool answered: false
    // No answer about the file: ask one more time, then go on without it. The toolheads of the file then stay
    property int again: 0
    Timer {
        interval: 6000; repeat: true; running: setup.visible && !setup.answered && setup.asked !== ""
        onTriggered: { if (setup.again < 1) { var p = setup.asked; setup.asked = ""; setup.lookUp(); if (setup.asked === p) setup.again = 1 } else setup.answered = true }
    }
    onRawChanged: lookUp()
    // Grams for each number in the file
    readonly property var need: {
        var out = [0, 0, 0, 0, 0, 0, 0], u = raw.fil_used || [], all = 0, weight = parseFloat(raw.weight) || 0
        if (!several) { var one = needs && needs.grams.length ? needs.grams.reduce(function(a, b) { return a + b }, 0) : weight; used.forEach(function(h) { out[h] = one }); return out }
        if (needs) needs.grams.forEach(function(g, i) { if (i < to.length && g > 0) out[to[i]] += g })
        else { u.forEach(function(x) { all += Number(x) || 0 }); if (all > 0) u.forEach(function(x, i) { if (i < 7) out[i] += weight * (Number(x) || 0) / all }) }
        return out
    }
    readonly property var grams: { var out = [0, 0, 0, 0, 0, 0, 0]; used.forEach(function(i) { out[map[i]] += need[i] }); return out }      // for each toolhead of the printer
    readonly property var saved: qmlWebSocketParseProfiles.parseSaveVariablesProfile() || {}
    readonly property bool several: ui.page === 14
    readonly property bool pair: ui.page === 12 || ui.page === 11
    readonly property int main: Number(job.mode_head) || 0          // the head in a one-head file, or T0's partner
    // Which toolhead of the printer prints each number of the file. It is only here until Print
    readonly property var same: [0, 1, 2, 3, 4, 5, 6]
    property var map: same
    property var base: same             // the map before the person changed it
    property bool touched: false        // the person chose a toolhead
    readonly property int mine: { var c = 0; for (var i = 0; i < used.length; i++) if (map[used[i]] !== base[used[i]]) c++; return c }
    // A frame on a tile: the person changed it, or, before that, the printer chose it. The line says which of the two
    function framed(i) { return mine > 0 ? map[i] !== base[i] : proposed && map[i] !== i }
    property bool proposed: false       // the printer changed a toolhead, because its filament does not match
    readonly property int changes: { var c = 0; for (var i = 0; i < used.length; i++) if (map[used[i]] !== used[i]) c++; return c }
    // A direct file needs the part file_heads for a different toolhead. Without it, the print would use the old one
    readonly property bool fixed: (!answered && raw.path !== undefined) || (needs === null || needs.direct === null) || (direct && ((ui.s.file_heads || {}).state === undefined || onStick))
    // The file did not say which toolhead prints which colour. The page shows a guess then, so nothing gets a tick
    readonly property bool unsure: answered && several && raw.path !== undefined && (needs === null || needs.direct === null)
    readonly property bool onStick: String(raw.path || "").indexOf("/home/sovol/printer_data/gcodes/sda1/") === 0
    readonly property bool free: { var r = job.models_range || []; return !pair && r[0] > 60 && r[2] < 300 }
    readonly property string picture: { var p = job.png_path || ""; return p === "" || !qmlWebSocketClient.isFile(p) ? "" : p.charAt(0) === "/" ? "file://" + p : p }
    // The large one: a square picture of the slicer. Sovol's can be 400 x 300, and that one is stretched
    readonly property string large: { var p = needs && needs.picture ? "/home/sovol/printer_data/gcodes/" + needs.picture : ""; return p !== "" && qmlWebSocketClient.isFile(p) ? "file://" + p : picture }

    property bool lowStart: false        // without version 7 of print_start, a copy or mirror print can start low over a corner guide
    function askStart() { if (visible && pair) ui.partVersion("print_start", function(v) { setup.lowStart = v >= 0 && v < 7 }) }
    onVisibleChanged: { if (!visible) { chooser.visible = false; checker.visible = false } if (opened !== ui.setups) fresh(); lookUp(); askStart(); propose() }
    onPairChanged: { askStart(); propose() }
    // A file was opened: start again with the toolheads of the file
    property int opened: -1
    property int step: 1            // 1 the details of the file, 2 the filaments. The third step is the window CheckPrint
    function fresh() { opened = ui.setups; map = same; base = same; touched = false; proposed = false; making = ""; step = 1; chooser.visible = false; checker.visible = false }
    Connections { target: ui; onSetupsChanged: if (setup.visible) { setup.fresh(); setup.lookUp(); setup.propose() } }

    readonly property var used: { if (!job.fil_type) return []; if (!several) return pair && main !== 0 ? [0, main] : [main]; var u = job.fil_used || [], out = []; for (var i = 0; i < 7; i++) if (u[i] > 0) out.push(i); return out }
    readonly property var problems: {
        if (!visible) return { stop: [], warn: [], all: [] }
        var stop = [], warn = [], size = Number(job.nozzle_diameter || 0).toFixed(1)
        var fitted = (qmlWebSocketParseProfiles.getPrinterHeatProfile("T0") || {}).size
        if (size !== "0.0" && fitted !== size) stop.push({ title: "Wrong nozzle size", text: "The file is for " + size + " mm, the printer is set to " + fitted + " mm", head: 0, button: "Edit", page: true })
        // Sovol's one-pair "filament resume" works with these files
        var from = map[main], to = saved.continue_printing_nozzle_tgt
        if (!several && saved.continue_printing_nozzle_enabled && to !== from && to !== undefined) {
            if (!free && (from === 0 || to === 0)) stop.push({ title: "T0 cannot be a backup spool here", text: pair ? "T0 prints its own copy" : "This print reaches too close to the sides", head: -1, button: "Options", page: true })
            else if (!ui.active(to)) stop.push({ title: "T" + to + ", the backup spool, is disabled", text: "Select another one, or enable it in Settings > System > Advanced", head: -1, button: "Options", page: true })
        }
        for (var k = 0; k < used.length; k++) {
            var i = used[k], n = map[i], h = ui.heads[n]
            if (!ui.active(n)) stop.push({ title: "T" + n + " is disabled", text: "Enable it in Settings > System > Advanced, or choose another toolhead", head: n, button: "" })
            else if (!ui.kinds.fits(h, job.fil_type[i])) stop.push({ title: "T" + n + " has " + h.type + ". The file needs " + job.fil_type[i], text: fixed ? "Change the filament, or set its type" : "Choose another toolhead, or change the filament", head: n, button: "Edit" })
            else if (!several && !h.fed && (n === 0 || saved.auxiliary_feed_online)) stop.push({ title: "T" + n + " has no filament", text: n === 0 ? "Put filament into the sensor on the left, then load it" : "Put filament in the AFS, then load it", head: n, button: "Load" })
            else {
                if (h.state !== 2) warn.push({ title: "T" + n + " " + (h.unsure ? "may not be loaded" : ["is empty", "is not loaded", "", "has run out", "has not been checked"][h.state]),
                    text: h.unsure ? "Load it to be sure" : h.inside ? (h.state === 1 ? "Its filament is in, but not loaded yet" : "Its filament is in, but it may not be loaded") : n === 0 && h.pushes ? "Push its filament into the toolhead" : n === 0 && h.state === 0 ? "Put filament into the sensor on the left" : ["Put filament in the AFS first", "Its filament is in the AFS, ready to load", "", "Put new filament in the AFS", "It gets checked when it is picked up"][h.state], head: n, button: h.state === 4 ? "" : "Load" })
                if (!qmlWebSocketClient.isColorSimilar(job.fil_color[i], h.color)) warn.push({ title: T.colourName(h.color) === T.colourName(job.fil_color[i]) ? "T" + n + " has a different " + T.colourName(h.color).toLowerCase() : "T" + n + " has " + T.colourName(h.color).toLowerCase() + ". The file has " + T.colourName(job.fil_color[i]).toLowerCase(), text: fixed ? "The slicer chose this toolhead" : "Choose another toolhead, or edit its filament", head: n, button: "Edit" })
            }
        }
        // Only a warning. The amount is a count, not a measurement.
        for (var p = 0; p < 7; p++) {
            var have = ui.shown("spool" + p, (ui.ahead.spools || [])[p])
            if (grams[p] > 0 && have != null && have !== "OFF" && grams[p] + 3 > have) warn.push({ title: "T" + p + " has too little filament", text: "The print needs " + Math.ceil(grams[p]) + " g. The spool has " + Math.round(have) + " g left", head: p, button: "Set amount" })
        }
        if (pair && lowStart) warn.push({ title: "The print start upgrade is too old", text: "T0 can hit a corner guide of the bed", head: -1, button: "", page: true })
        return { stop: stop, warn: warn, all: stop.concat(warn) }
    }
    // For the pages: the colour, type and weight that the file wants, and how a toolhead agrees with them
    function colourOf(i) { return (job.fil_color || [])[i] || "#000000" }
    function typeOf(i) { return (job.fil_type || [])[i] || "" }
    function needOf(i) { return need[i] || 0 }
    function usedBy(n) { for (var k = 0; k < used.length; k++) if (map[used[k]] === n) return used[k]; return -1 }
    function leftOf(n) { var g = ui.shown("spool" + n, (ui.ahead.spools || [])[n]); return g == null || g === "OFF" ? null : Number(g) }
    function matchOf(i, n) {        // level 0 good, 1 a caution, 2 cannot print
        var h = ui.heads[n], left = leftOf(n)
        if (!ui.kinds.fits(h, typeOf(i))) return { level: 2, word: h.type }
        if (unsure) return { level: 1, word: "Not known" }
        if (h.state === 0 || h.state === 4) return { level: 1, word: h.state === 4 ? "Not checked" : "Empty" }
        if (h.state !== 2) return { level: 1, word: h.state === 3 ? "Ran out" : "Not loaded" }
        if (!qmlWebSocketClient.isColorSimilar(colourOf(i), h.color)) return { level: 1, word: "Other colour" }
        if (left !== null && need[i] + 3 > left) return { level: 1, word: "Too little" }
        return { level: 0, word: "Match" }
    }
    // What is wrong with a toolhead, for its page. null if nothing
    function problemOf(n) { var l = problems.all; for (var k = 0; k < l.length; k++) if (l[k].head === n && !l[k].page) return l[k]; return null }
    // How far two colours are apart, 0 to 1
    function apart(a, b) { var c = Qt.darker(a, 1), d = Qt.darker(b, 1); return Math.sqrt((Math.pow(c.r - d.r, 2) + Math.pow(c.g - d.g, 2) + Math.pow(c.b - d.b, 2)) / 3) }
    // Why this toolhead can never print this colour, "" if it can
    function never(i, n) {
        if (map[i] === n) return ""
        if (!ui.active(n)) return "Disabled"
        if (!ui.kinds.fits(ui.heads[n], typeOf(i))) return "Not " + typeOf(i)
        if (n === 0 || i === 0 || map[i] === 0) { if (pair) return "T0 prints its copy"; if (!free) return "Too near the side" }
        return ""
    }
    // Each toolhead prints one colour of the file, so two colours change places
    function pickMap(i, n) { var m = map.slice(), other = m.indexOf(n); m[other] = m[i]; m[i] = n; map = m; touched = true; if (mine === 0) { touched = false; proposed = changes > 0 } else proposed = false }
    function cost(i, n) {
        if (n !== i && (!ui.active(n) || ((n === 0 || i === 0) && (pair || !free)))) return 1e6
        var m = matchOf(i, n)
        // The right colour that needs a load, or new filament, is better than a different colour. If no colour is right, the nearest one is best
        var ready = m.level === 1 && ui.heads[n].state !== 2 && qmlWebSocketClient.isColorSimilar(colourOf(i), ui.heads[n].color)
        return (m.level === 2 || !ui.active(n) ? 1000 : m.level === 0 ? 0 : ready ? 50 : m.word === "Too little" ? 60 : m.word === "Other colour" ? 100 + Math.round(19 * apart(colourOf(i), ui.heads[n].color)) : 120) + (n === i ? 0 : 1)
    }
    // Nobody has looked where the purge tower stands, so T0 does not take or give a colour by itself
    function far(i, h) { return several && h !== i && (h === 0 || i === 0) && (ui.s.file_heads || {}).check === undefined }
    // The start proposal. The toolheads of the file stay, unless a different toolhead matches better
    function propose() {
        if (!visible || touched || !answered || fixed || !used.length || !ui.ready || chooser.visible || checker.visible || making !== "") return
        var m = best()
        if (m) { map = m; proposed = changes > 0 }
        base = map
    }
    // A colour, a type or a load changed while the page is open: match again, unless the person chose a toolhead
    readonly property string printerHas: ui.heads.map(function(h, n) { return h.type + h.color + h.state + ui.active(n) }).join()
    onPrinterHasChanged: Qt.callLater(propose)
    // The colours of the file can come after its name
    readonly property string fileHas: [job.fil_color, job.fil_type, used].join()
    onFileHasChanged: Qt.callLater(propose)
    function best() {
        var n = used.length, best = 1e9, found = null, taken = {}, at = [], costs = used.map(function(i) { return setup.same.map(function(h) { return setup.far(i, h) ? 1e6 : setup.cost(i, h) }) })
        function go(k, sum) {
            if (sum >= best) return
            if (k === n) { best = sum; found = at.slice(); return }
            var first = setup.used[k]
            for (var j = 0; j < 7; j++) { var h = (first + j) % 7; if (!taken[h]) { taken[h] = true; at[k] = h; go(k + 1, sum + costs[k][h]); taken[h] = false } }
        }
        go(0, 0)
        if (!found || best >= 1e6) return null
        // The numbers that the file does not use get the toolheads that are left
        var m = [-1, -1, -1, -1, -1, -1, -1], rest = []
        used.forEach(function(i, k) { m[i] = found[k] })
        for (var h = 0; h < 7; h++) if (m.indexOf(h) < 0 && m[h] < 0) m[h] = h
        for (h = 0; h < 7; h++) if (m.indexOf(h) < 0) rest.push(h)
        return m.map(function(v) { return v < 0 ? rest.shift() : v })
    }
    // Back to the proposal, or to the toolheads of the file if there is none
    function undo() { map = same; touched = false; proposed = false; propose(); base = map }
    function tapHead(i) { if (!answered) return; ui.pickColour.setup = setup; ui.pickColour.show(i) }
    // What a button beside a problem does
    function act(p) {
        if (p.button === "Options") options()
        else if (p.button === "Read again") { asked = ""; lookUp() }
        else if (p.button === "Set amount") ui.amount.show(p.head)
        else if (p.button === "Edit") ui.editHead(p.head)
        else if (p.button === "Load" && ui.canLoad(p.head)) ui.askLoad([p.head])       // this page is still here after the load
        else ui.openFrom(p.head)
    }
    function options() {
        ui.printOptions = { src: several ? -1 : map[main], used: used.map(function(i) { return map[i] }), strict: !free }
        ui.open("printing")
    }
    // Print, in the window with all toolheads. A direct file with a changed toolhead needs a copy first. The file itself does not change.
    // For the other files Sovol's mapping changes the toolheads. Then file_heads only looks if they reach the print
    property string making: ""      // the file that the printer makes a copy of, or looks through
    property bool looks: false      // it only looks
    function begin() {
        var changed = map.join("") !== "0123456", looker = (ui.s.file_heads || {}).check !== undefined
        if (direct ? changes > 0 : changed && looker) {
            looks = !direct
            making = own.replace(/^\/home\/sovol\/printer_data\/gcodes\//, "")
            var name = making, order = map.join("")
            if (looks) ui.wait.show("Checking the toolheads", "Each toolhead must reach its part of the print")
            else ui.wait.show("Preparing the file", "The new toolheads go into a copy of the file")
            ui.command("FILE_HEADS FILE=\"" + name + "\" MAP=" + order + (looks ? " CHECK=1" : ""), function(ok, why) { if (setup.making !== name) return; if (ok) repeat2.restart(); else setup.failed(why || "The printer did not accept the command") })
            tooLong.restart()
        } else mapped()
    }
    function mapped() {
        // The printer must have the toolheads before the print starts
        var want = direct ? same : map, now = saved.map_nozzles || []
        if (saved.map_nozzles_enabled && want.every(function(h, i) { return now[i] === h })) { sendIt(); return }
        making = "map"
        ui.command("SAVE_VARIABLE VARIABLE=map_nozzles VALUE='\"" + want.join("") + "\"'\nSAVE_VARIABLE VARIABLE=map_nozzles_enabled VALUE=True", function(ok, why) {
            if (setup.making !== "map") return
            if (!ok) { setup.failed(why || "The printer did not accept the command"); return }
            setup.making = ""; tooLong.stop(); setup.sendIt()
        })
        tooLong.restart()
    }
    Timer { id: tooLong; interval: 130000; onTriggered: if (setup.making !== "") setup.failed("It took too long") }
    function failed(why, asIs) { making = ""; tooLong.stop(); ui.wait.visible = false; ask.show("The print did not start", T.sentence(T.wide(why)) + (asIs ? "" : " Try again, or choose the toolheads in the slicer."), "OK") }
    readonly property var copied: ui.s.file_heads || ({})
    onCopiedChanged: came()
    // The same file and toolheads a second time: the answer can be the same as before, and then nothing changes
    Timer { id: repeat2; interval: 3000; onTriggered: setup.came() }
    function came() {
        if (making === "" || copied.file !== making || copied.map !== map.join("") || !!copied.check !== looks) return
        if (copied.state === "failed") failed(copied.why, true)
        else if (copied.state === "done") {
            making = ""; tooLong.stop(); ui.wait.visible = false
            if (looks) { mapped(); return }
            var j = raw, c = qmlWebSocketClient
            origin = own; copy = "/home/sovol/printer_data/gcodes/" + copied.path
            c.updateJobGcodeData(j.name, copy, j.png_path, j.time, j.weight)
            c.updateJobGcodeNozzleData(j.mode, several ? j.mode_head : String(map[main]), j.fil_used, j.fil_type, j.fil_color, j.nozzle_diameter, j.models_range)
            sendIt()
        }
    }
    function sendIt() {
        // The same steps as Sovol's pages. The one-pair "filament resume" doesn't work with several heads.
        if (saved.continue_printing_nozzle_enabled && !several && saved.continue_printing_nozzle_tgt !== map[main]) {
            if (saved.continue_printing_nozzle_src !== map[main]) qmlWebSocketClient.sendGcode("SAVE_VARIABLE VARIABLE=continue_printing_nozzle_src VALUE=" + map[main])
        } else if (saved.continue_printing_nozzle_enabled) qmlWebSocketClient.sendGcode("SAVE_VARIABLE VARIABLE=continue_printing_nozzle_enabled VALUE=False")
        if (String(job.path).indexOf("/home/sovol/printer_data/gcodes/sda1/") === 0) {
            qmlWebSocketClient.usbGcodeCopyToLocal(job.path)
            ui.host.getDialogOpen({ layout: 8, data: { tipText: "Copying the file from the USB stick" } })
        } else ui.startPrint()
    }

    readonly property bool can: ui.ready && !ui.ownJob && ui.free && !ui.pullNow && answered && making === "" && used.length > 0 && !problems.stop.length
    readonly property int wrong: { var c = 0; for (var k = 0; k < used.length; k++) if (matchOf(used[k], map[used[k]]).level > 0 || !ui.active(map[used[k]])) c++; return c }
    readonly property bool locked: ui.ready && !ui.printing && (ui.ownJob || !ui.free || !!ui.pullNow)
    // One line below the name of the file: why Print is off, a problem that no tile can show, or what the printer chose
    readonly property var line: {
        if (locked) return { text: ui.operating, level: 1, more: null }
        if (unsure) return { text: "The toolheads in this file are not known", level: 1, more: { title: "The toolheads in this file are not known", text: "The screen could not read them. The file can use other toolheads than this page shows", button: "Read again", head: -1 } }
        var l = problems.stop.filter(function(p) { return p.page }).concat(problems.stop, problems.warn.filter(function(p) { return p.page }))
        if (l.length) return { text: T.wide(l[0].title), level: problems.stop.length ? 2 : 1, more: l[0].page ? l[0] : null }
        if (mine > 0) return { text: mine === 1 ? "You changed 1 toolhead" : "You changed " + mine + " toolheads", level: 0, more: null }
        if (proposed) return { text: changes === 1 ? "The printer chose 1 other toolhead" : "The printer chose " + changes + " other toolheads", level: 0, more: null }
        return null
    }

    FileInfo { visible: setup.step === 1; page: setup }
    Item {
    id: second
    visible: setup.step === 2; width: 738; height: 456
    Head { title: ui.page === 12 ? "Mirror Print" : ui.page === 11 ? "Copy Print" : setup.used.length === 1 ? "Check the Filament" : "Check the Filaments"; back: function() { setup.step = 1 }; note: !setup.answered ? "Reading the file" : setup.locked ? "" : setup.wrong > 1 ? setup.wrong + " toolheads to check" : setup.wrong === 1 ? "1 toolhead to check" : setup.fixed ? (setup.used.length === 1 ? "The slicer chose the toolhead" : "The slicer chose the toolheads") : "Touch a toolhead to change it" }
    Row {
        anchors.right: parent.right; spacing: 8
        Btn { visible: setup.mine > 0; label: "Undo"; width: 110; onTapped: setup.undo() }
        Btn { kind: "main"; label: "Next"; width: 130; enabled: setup.can; onTapped: ui.checkPrint.show(setup) }
    }
    // The file
    Image { id: thumb; y: 78; width: 84; height: 56; source: setup.picture; fillMode: Image.PreserveAspectFit; asynchronous: true; cache: false }
    Image { visible: thumb.status === Image.Null || thumb.status === Image.Error; anchors.centerIn: thumb; width: 48; height: 48; source: ui.fileIcon(setup.job.name); smooth: true; mipmap: true }
    Txt { x: 96; y: 78; width: 446; height: setup.line ? 28 : 56; size: 21; bold: 500; wrapMode: setup.line ? Text.NoWrap : Text.Wrap; maximumLineCount: setup.line ? 1 : 2; lineHeight: 0.95; text: ui.shortName(setup.job.name).replace(/_/g, " ").replace(/^flow ?rate( \S+)?$/i, "Flow Rate") }
    Row {
        anchors.right: parent.right; anchors.rightMargin: 4; y: 78; height: setup.line ? 28 : 56; spacing: 18
        Txt { height: parent.height; size: 21; bold: 500; color: T.timeTint; text: T.fileTime(setup.job.time) }
        Txt { height: parent.height; size: 21; bold: 500; text: setup.job.weight ? String(setup.job.weight).replace(/\s*g$/, "") + " g" : "" }
    }
    Item {
        visible: !!setup.line; x: 96; y: 106; width: 642; height: 28
        Txt { id: said; height: 28; width: Math.min(implicitWidth, 610); size: 20; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16; color: !setup.line || setup.line.level === 0 ? T.muted : setup.line.level === 2 ? T.bad : T.hot; text: setup.line ? setup.line.text : "" }
        Image { visible: !!setup.line && !!setup.line.more; x: said.width + 4; y: 3; width: 22; height: 22; source: T.icon("chevron-right-m"); smooth: true; mipmap: true }
        // The rest of the words, and the button for it
        MouseArea { y: -28; width: parent.width; height: 64; enabled: !!setup.line && !!setup.line.more; onClicked: { var p = setup.line.more; if (p.button === "") ask.show(p.title, p.text + ".", "OK"); else ask.show(p.title, p.text + ".", p.button, "Cancel", function() { setup.act(p) }) } }
    }
    // One colour, or two: a wide row for each. The words have room
    Column {
        visible: setup.used.length > 0 && setup.used.length < 3; y: 144; spacing: 8
        Repeater {
            model: setup.used.length < 3 ? setup.used.length : 0
            Rectangle {
                id: wide
                readonly property int i: setup.used[index] === undefined ? 0 : setup.used[index]
                readonly property int n: setup.map[i]
                readonly property var head: ui.heads[n]
                readonly property var match: setup.matchOf(i, n)
                width: 738; height: setup.used.length === 1 ? 200 : 152; radius: 14; color: T.panel
                Rectangle { id: big; x: 12; y: 12; width: 128; height: parent.height - 24; radius: 10; color: setup.colourOf(wide.i); border.width: T.hides(color) ? 2 : 0; border.color: T.frame }
                Column {
                    x: 154; width: 176; anchors.verticalCenter: parent.verticalCenter
                    Txt { width: parent.width; size: 18; color: T.muted; text: "In the file" }
                    Txt { width: parent.width; size: 24; bold: 600; text: T.colourName(setup.colourOf(wide.i)); fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17 }
                    Txt { width: parent.width; size: 20; text: setup.typeOf(wide.i) + (setup.needOf(wide.i) > 0 ? "    " + Math.ceil(setup.needOf(wide.i)) + " g" : "") }
                }
                Mark { x: 340; anchors.verticalCenter: parent.verticalCenter; width: 34; height: 34; level: wide.match.level }
                Rectangle {
                    x: 384; y: 6; width: 348; height: parent.height - 12; radius: 12; color: hit.pressed ? T.pressed : T.button; border.width: setup.framed(wide.i) ? 2 : 0; border.color: T.text
                    Spool { x: 12; anchors.verticalCenter: parent.verticalCenter; width: 92; opacity: ui.fadeOf(wide.head); full: wide.head.state === 1 || wide.head.state === 2; filament: wide.head.color }
                    Column {
                        x: 118; width: 192; anchors.verticalCenter: parent.verticalCenter
                        Txt { width: parent.width; size: 18; color: T.muted; text: "On the printer" }
                        Item { width: parent.width; height: 28
                            Txt { id: word; height: 28; size: 22; bold: 600; text: "Toolhead " + wide.n }
                            LoadMark { head: wide.head; x: word.implicitWidth + 12; nameY: 15 } }
                        Txt { width: parent.width; size: 20; text: wide.head.state === 0 ? "Empty" : T.colourName(wide.head.color) + "    " + wide.head.type + (ui.gramsOf(wide.n) !== "" ? "    " + ui.gramsOf(wide.n) : ""); fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15 }
                        Txt { visible: wide.match.level > 0; width: parent.width; size: 20; color: wide.match.level === 2 ? T.bad : T.hot; text: wide.match.level === 2 ? "Not " + setup.typeOf(wide.i) : wide.match.word }
                    }
                    Image { anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter; width: 26; height: 26; visible: !setup.fixed; source: T.icon("chevron-right"); smooth: true; mipmap: true }
                    MouseArea { id: hit; anchors.fill: parent; onClicked: setup.tapHead(wide.i) }
                }
            }
        }
    }
    // Three colours or more: a tile for each, down to the edge of the page. The words for the two halves are at the left
    Item {
        visible: setup.used.length > 2; y: 144; width: 738; height: 312
        Txt { y: 10; width: 74; height: 54; size: 18; color: T.muted; wrapMode: Text.WordWrap; text: "In the\nfile" }
        Txt { y: 178; width: 74; height: 60; size: 18; color: T.muted; wrapMode: Text.WordWrap; text: "On the\nprinter" }
        Row {
            x: 70; spacing: 6
            Repeater {
                model: setup.used.length > 2 ? setup.used.length : 0
                Rectangle {
                    id: card
                    readonly property int i: setup.used[index] === undefined ? 0 : setup.used[index]
                    readonly property int n: setup.map[i]
                    readonly property var head: ui.heads[n]
                    readonly property var match: setup.matchOf(i, n)
                    width: (668 - (setup.used.length - 1) * 6) / Math.max(1, setup.used.length); height: 312; radius: 14; color: T.panel
                    Rectangle { x: 6; y: 6; width: parent.width - 12; height: 54; radius: 9; color: setup.colourOf(card.i); border.width: T.hides(color) ? 2 : 0; border.color: T.frame }
                    Txt { x: 4; y: 62; width: parent.width - 8; height: 24; horizontalAlignment: Text.AlignHCenter; size: 18; text: T.colourName(setup.colourOf(card.i)); fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13 }
                    Txt { x: 4; y: 84; width: parent.width - 8; height: 24; horizontalAlignment: Text.AlignHCenter; size: 18; text: setup.typeOf(card.i) + (setup.needOf(card.i) > 0 ? "  " + Math.ceil(setup.needOf(card.i)) + " g" : ""); fontSizeMode: Text.HorizontalFit; minimumPixelSize: 14 }
                    Mark { x: (parent.width - 28) / 2; y: card.match.level === 0 ? 121 : 111; width: 28; height: 28; level: card.match.level }
                    Txt { visible: card.match.level > 0; x: 3; y: 139; width: parent.width - 6; height: 22; horizontalAlignment: Text.AlignHCenter; size: 17; color: card.match.level === 2 ? T.bad : T.hot; text: card.match.level === 2 ? "Not " + setup.typeOf(card.i) : card.match.word; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13 }
                    Rectangle {
                        x: 4; y: 164; width: parent.width - 8; height: 144; radius: 11; color: press.pressed ? T.pressed : T.button; border.width: setup.framed(card.i) ? 2 : 0; border.color: T.text
                        Spool { x: (parent.width - 62) / 2; y: 6; width: 62; opacity: ui.fadeOf(card.head); full: card.head.state === 1 || card.head.state === 2; filament: card.head.color }
                        Txt { y: 65; width: parent.width; height: 28; horizontalAlignment: Text.AlignHCenter; size: 23; bold: 600; text: "T" + card.n }
                        LoadMark { head: card.head; nameY: 79; beside: 27 }
                        Txt { x: 3; y: 93; width: parent.width - 6; height: 24; horizontalAlignment: Text.AlignHCenter; size: 18; opacity: ui.dimOf(card.head); text: card.head.state === 0 ? "Empty" : T.colourName(card.head.color); fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13 }
                        Txt { x: 3; y: 115; width: parent.width - 6; height: 24; horizontalAlignment: Text.AlignHCenter; size: 18; opacity: ui.dimOf(card.head); text: card.head.type + (ui.gramsOf(card.n) !== "" ? "  " + ui.gramsOf(card.n) : ""); fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13 }
                    }
                    MouseArea { id: press; anchors.fill: parent; onClicked: setup.tapHead(card.i) }
                }
            }
        }
    }
    }
    readonly property var chooser: ui.pickColour
    readonly property var checker: ui.checkPrint
    // A colour that changed while a window was open
    Connections { target: ui.checkPrint; onVisibleChanged: if (!ui.checkPrint.visible) Qt.callLater(setup.propose) }
    Connections { target: ui.pickColour; onVisibleChanged: if (!ui.pickColour.visible) Qt.callLater(setup.propose) }
}
