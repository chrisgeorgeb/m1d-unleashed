import QtQuick 2.12
import "Fault.js" as F

// The files to print. Calibrations and tests have their own list, "Calibrations", so that they do not lie between the prints.
// Our own flow and K files are in no list: Tools starts them
Item {
    id: page
    property string view: "prints"          // "prints" or "calibrations" (both Device), "usb" or "history"
    readonly property bool past: view === "history"
    property string kept: "prints"          // the list that Device opens
    property bool onlyBad: false            // History: only the prints that did not finish
    property var jobs: null                 // the last prints, from the printer's own history
    readonly property bool usb: view === "usb"
    property bool opened: false             // a file of the list is open: the list comes back at the same place
    property bool scanning: false
    readonly property var all: { try { return JSON.parse(qmlWebSocketClient.gcodeDataMap.gcodes) } catch (e) { return {} } }
    property bool byName: false
    property var times: ({})        // when each file came, from the printer's own list
    function read() { readJobs(); ui.get("/server/files/list?root=gcodes", function(r) { if (!Array.isArray(r)) return; var t = {}; r.forEach(function(f) { t[f.path] = f.modified })
        // a new list sets the scroll back, so only if it is different
        if (JSON.stringify(t) !== JSON.stringify(page.times)) page.times = t
    }) }
    function readJobs() { ui.get("/server/history/list?limit=60&order=desc", function(r) { if (r && r.jobs && JSON.stringify(r.jobs) !== JSON.stringify(page.jobs)) page.jobs = r.jobs }) }
    // Each print of the history, in the same form as a file. file: the file, if it is still there
    readonly property var done: {
        return (jobs || []).filter(function(j) { return j.status !== "in_progress" && ui.testKind(j.filename) === "" }).map(function(j) {
            var f = ui.fileOf(j.filename), all = f ? parseFloat(f.weight) || 0 : 0, weighed = ui.jobGrams(j)
            return { path: j.filename, name: String(j.filename).replace(/^.*\//, ""), png_path: f ? f.png_path : "", file: f, at: j.start_time, took: j.total_duration || 0,
                     grams: weighed >= 0 ? weighed : j.status === "completed" ? all : 0, mm: Number(j.filament_used) || 0,
                     ended: j.status === "completed" ? "Completed" : j.status === "cancelled" ? "Cancelled" : j.status === "error" ? "Failed" : "Interrupted", why: ui.whyEnded(j) }
        })
    }
    onVisibleChanged: { if (visible) { opened = false; read(); stay() } else if (!opened) { stayAt = -1; view = "prints"; kept = "prints"; onlyBad = false } }
    onAllChanged: if (visible) read()
    readonly property real listY: usb ? 80 : 118
    readonly property bool rows: ui.filesInRows
    // The list can come new, in two parts: the files and then their times. The view stays at its place until a person moves it
    property int stayAt: -1
    function topAt() { return Math.max(0, grid.indexAt(20, grid.contentY + 20)) }
    function stay() { if (stayAt < 0) return; Qt.callLater(function() { if (page.stayAt < 0 || !grid.count) return; grid.forceLayout(); grid.positionViewAtIndex(Math.min(page.stayAt, grid.count - 1), GridView.Beginning) }) }
    // The first file in the view stays there
    function showRows(v) { if (v === rows) return; stayAt = -1; var at = topAt(); ui.keepRows(v); Qt.callLater(function() { grid.forceLayout(); grid.positionViewAtIndex(at, GridView.Beginning) }) }
    onViewChanged: { if (view === "prints" || view === "calibrations") kept = view; stayAt = -1; grid.positionViewAtBeginning() }
    onOnlyBadChanged: { stayAt = -1; grid.positionViewAtBeginning() }
    function pathOf(f) { return String(f.path || "").replace(/^\/home\/sovol\/printer_data\/gcodes\//, "") }
    function came(f) { return times[pathOf(f)] || 0 }
    // What a calibration prints, or "" for a print. The name is all that tells it
    function kindOf(f) {
        var n = String(f.path || f.name || "").replace(/^.*\//, "").replace(/^Sovol M1D_/i, "")
        return ui.testKind(f.path || f.name) !== "" ? "own" : /^first[-_ ]layer/i.test(n) ? "layer"
            : /^(flow[-_ ]?rate|flow[-_ ](test|calibration)|yolo(?![a-z]))/i.test(n) ? "flow"
            : /^(pa[-_ ](test|line|pattern|tower)|pressure[-_ ]advance|k[-_ ](factor|line|test)(?![a-z]))/i.test(n) ? "k"
            : /^(temp(erature)?[-_ ]tower|retraction[-_ ](test|tower)|max[-_ ]?(flow|volumetric)|vfa(?=_|[- ](test|tower|speed)|\.|$)|input[-_ ]shaping|tolerance[-_ ]test|blend-lift|purge-ways|m1d-7-head)/i.test(n) ? "other" : ""
    }
    readonly property var files: {
        if (past) {
            var d = done.filter(function(j) { return !page.onlyBad || j.ended !== "Completed" })
            return !byName ? d : d.map(function(j, i) { return [page.plain(j).toLowerCase(), i, j] }).sort(function(a, b) { return a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : a[1] - b[1] }).map(function(x) { return x[2] })
        }
        var l = ((usb ? all.usb_gcode : all.local_gcode) || []).filter(function(f) { if (String(f.path).indexOf("/m1d-changed/") >= 0) return false; var k = page.kindOf(f); return page.usb || (page.view === "prints" ? k === "" : k !== "" && k !== "own") })
        var k = l.map(function(f, i) { return [byName ? page.plain(f).toLowerCase() : -came(f), i, f] })
        return k.sort(function(a, b) { return a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : a[1] - b[1] }).map(function(x) { return x[2] })
    }
    // The name without the printer, the filament and the time, as on the other pages
    function plain(f) {
        var n = ui.shortName(f.name || f.path).replace(/^Sovol M1D_/i, "").replace(/_/g, " ").trim()
        if (/^flow ?rate( \S+)?$/i.test(n)) return "Flow Rate"
        if (kindOf(f) !== "") n = n.replace(/-(?!\d)/g, " ").replace(/ (?=\d)(\d+d)?(\d+h)?(\d+m)?(\d+s)?$/, "").replace(/^flow ?rate/i, "Flow Rate")          // not the minus of a number
        return n.charAt(0).toUpperCase() + n.slice(1)
    }
    // Can this file print now? The filament in the toolheads, as text: the list looks again only when it changes, not with each temperature
    readonly property string has: JSON.stringify(ui.heads.map(function(h, n) { return { on: ui.active(n), state: h.state, color: String(h.color), type: h.type, kind: h.kind, grams: ui.gramsOf(n) === "" ? null : parseFloat(ui.gramsOf(n)) } }))
    readonly property var spools: JSON.parse(has)
    readonly property bool tells: !past && ui.ready && !ui.printing
    function listOf(v) { return Array.isArray(v) ? v : v && v.length !== undefined && typeof v !== "string" ? Array.prototype.slice.call(v) : typeof v === "string" && v !== "" ? v.split(/[;,]/) : [] }
    function coloursOf(f) {         // the colours that the file uses: { i, color, type, grams }
        var colours = listOf(f.filament_color), types = listOf(f.filament_type), mm = listOf(f.filament_used_mm), main = Number(f.mode_head) || 0, l = []
        for (var i = 0; i < colours.length; i++) if (/SINGLE|MIRROR|COPY/.test(f.print_mode || "") ? i === main : mm.length ? Number(mm[i]) > 0 : true)
            l.push({ i: i, color: String(colours[i]), type: String(types[i] || ""), grams: (Number(mm[i]) || 0) * 0.00298 })        // 1.75 mm PLA: 2.98 g in each metre
        return l
    }
    // { level: 0 it can start, 1 a toolhead needs something, 2 a filament is not there; word }
    function canPrint(l) {
        if (!l.length || spools.length < 7) return null
        var taken = {}, load = [], low = [], missing = 0, wait = []
        function fits(c, h) { return !taken[h] && spools[h].on && ui.kinds.fits(spools[h], c.type) && qmlWebSocketClient.isColorSimilar(c.color, spools[h].color) && (h === c.i || l.length === 1 || (h > 0 && c.i > 0)) }
        function take(c, loaded) {
            for (var k = -1; k < 7; k++) { var h = k < 0 ? c.i : k; if (h > 6 || !fits(c, h) || (spools[h].state === 2) !== loaded) continue
                taken[h] = true; if (!loaded) load.push(h); else if (spools[h].grams !== null && spools[h].grams < c.grams) low.push(h); return true }
            return false
        }
        l.forEach(function(c) { if (!take(c, true)) wait.push(c) })
        wait.forEach(function(c) { if (!take(c, false)) missing++ })
        load.sort(); low.sort()
        return missing ? { level: 2, word: missing === 1 ? "1 filament missing" : missing + " filaments missing" }
             : load.length ? { level: 1, word: load.length === 1 ? "Load toolhead " + load[0] : "Load " + load.length + " toolheads" }
             : low.length ? { level: 1, word: low.length === 1 ? "Toolhead " + low[0] + " is low" : low.length + " toolheads are low" } : { level: 0, word: "Ready to print" }
    }
    // Two files with one name: what is different in the full names comes after it, but not the time, which the tile shows
    readonly property var names: {
        var l = files.map(function(f) { return page.plain(f) }), by = {}
        if (past) return l              // one file can be there many times
        l.forEach(function(n, i) { var k = "n" + n; (by[k] = by[k] || []).push(page.files[i]) })          // one time through the list: it can be long
        return l.map(function(n, i) {
            var same = by["n" + n]
            if (same.length < 2) return n
            function parts(f) { return ui.nameOf(f.name || f.path).split("_").filter(function(x) { return x !== "" && !/^flow ?rate$/i.test(x) && !/^(\d+d)?(\d+h)?(\d+m)?(\d+s)?$/.test(x) }) }
            var mine = parts(page.files[i]).filter(function(x) { return !same.every(function(f) { return parts(f).indexOf(x) >= 0 }) })
            return mine.length ? n + " " + mine.map(function(x) { return /^0\.\d+$/.test(x) ? x + "\u00a0mm" : x }).join(" ") : n
        })
    }
    Connections {
        target: qmlWebSocketClient
        onGcodeFileMsgUsbDiskAdd: page.scanning = true
        onGcodeFileMsgGcodesUpdate: page.scanning = false
    }

    Head { title: "Files"; back: function() { ui.go(1, ui.printing ? 16 : 1) } }
    Row {
        x: 182; spacing: 6
        Repeater {
            model: [["prints", "Device", 100], ["usb", "USB", 72], ["history", "History", 100]]
            Btn { width: modelData[2]; implicitWidth: 0; size: 20; label: modelData[1]; on: index === 0 ? !page.usb && !page.past : page.view === modelData[0]; onTapped: page.view = index === 0 ? page.kept : modelData[0] }
        }
    }
    // The small menu: its first word is in line with the left side of the list
    Row {
        visible: !page.usb; x: -14; y: 72; spacing: 0
        Repeater {
            model: page.past ? [["", "All"], ["bad", "Not completed"]] : [["prints", "Prints"], ["calibrations", "Calibrations"]]
            Item {
                readonly property bool on: page.past ? page.onlyBad === (index === 1) : page.view === modelData[0]
                width: word.implicitWidth + 28; height: 42
                Txt { id: word; x: 14; height: 36; size: 19; bold: parent.on ? 600 : 400; color: parent.on || part.pressed ? T.text : T.muted; text: modelData[1] }
                Rectangle { visible: parent.on; x: 14; y: 33; width: word.implicitWidth; height: 3; radius: 1.5; color: T.text }
                MouseArea { id: part; anchors.fill: parent; onClicked: if (page.past) page.onlyBad = index === 1; else page.view = modelData[0] }
            }
        }
    }
    // How the list shows: its order, and a grid with large pictures or a list with one file in each row
    Rectangle {
        anchors.right: parent.right; width: 244; height: 70; radius: 12; color: T.button
        Rectangle { visible: order.pressed; width: 124; height: 70; radius: 12; color: T.pressed }
        Row {
            anchors.verticalCenter: parent.verticalCenter; x: 12; spacing: 7
            Image { anchors.verticalCenter: parent.verticalCenter; width: 24; height: 24; source: T.icon("arrow-down-up", ""); smooth: true; mipmap: true }
            Txt { size: 20; bold: 600; text: page.byName ? "Name" : "Newest" }
        }
        MouseArea { id: order; width: 124; height: 70; onClicked: { page.stayAt = -1; page.byName = !page.byName; grid.positionViewAtBeginning() } }
        Rectangle { x: 124; y: 16; width: 1.5; height: 38; color: T.line }
        Repeater {
            model: ["layout-grid", "list"]
            Rectangle {
                readonly property bool on: page.rows === (index === 1)
                x: 129 + index * 57; y: 6; width: 55; height: 58; radius: 9; color: on ? T.main : side.pressed ? T.pressed : "transparent"
                Image { anchors.centerIn: parent; width: 26; height: 26; source: T.icon(modelData, parent.on ? "main" : ""); smooth: true; mipmap: true }
                MouseArea { id: side; anchors.fill: parent; anchors.margins: -6; anchors.leftMargin: -1; anchors.rightMargin: -1; onClicked: page.showRows(index === 1) }
            }
        }
    }
    Txt {
        visible: !page.files.length
        y: page.listY; width: parent.width; height: 456 - y; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; color: T.muted
        text: page.past ? (page.jobs === null ? "Reading the history" : page.onlyBad ? "All prints are completed" : "No prints yet") : page.usb ? (page.scanning ? "Reading the USB stick" : "Nothing to print on a USB stick.\nPut one in and it is read by itself.") : page.view === "calibrations" ? "No calibration files on the printer" : "No files on the printer yet"
    }
    GridView {
        id: grid
        y: page.listY; width: 746; height: 456 - y; clip: true
        cellWidth: page.rows ? 746 : 248.6; cellHeight: page.rows ? 75.2 : 169; snapMode: GridView.SnapToRow
        cacheBuffer: 376          // the rows near the view hold a picture, the others are made during the scroll
        model: page.files
        onModelChanged: page.stay()
        onMovementStarted: page.stayAt = -1
        delegate: Item {
            id: tile
            function show() { page.stayAt = page.topAt(); page.opened = true; ui.openFile(j ? j.file : modelData) }
            readonly property var j: page.past ? modelData : null
            readonly property string time: { if (j) return j.took >= 60 ? T.time(j.took) : j.took > 0 ? "Below 1 min" : ""; var t = T.fileTime(modelData.time); return /[1-9]/.test(t) ? t : "" }
            readonly property string grams: j ? (j.mm >= 50 ? ui.metres(j.mm) : "") + (j.mm >= 50 && j.grams >= 0.5 ? ", " : "") + (j.grams >= 0.5 ? ui.thousands(j.grams) + " g" : "") : parseFloat(modelData.weight) >= 0.5 ? Math.round(parseFloat(modelData.weight)) + " g" : ""
            readonly property string day: j ? T.day(j.at) : page.came(modelData) > 0 ? T.day(page.came(modelData)) : ""
            readonly property color how: !j || j.ended === "Cancelled" ? T.muted : j.ended === "Completed" ? T.ok : T.bad
            readonly property var paints: page.past ? [] : page.coloursOf(modelData)
            readonly property var can: page.tells ? page.canPrint(paints) : null
            readonly property color canTint: !can ? T.muted : can.level === 0 ? T.ok : T.hot
            width: grid.cellWidth; height: grid.cellHeight
            Rectangle {
                width: page.rows ? 738 : 240.6; height: tile.height - 8; radius: 14; color: press.pressed ? T.pressed : T.panel
                FilePic { x: 10; y: page.rows ? 4 : 6; transformOrigin: Item.TopLeft; scale: page.rows ? 0.7 : 1; path: modelData.png_path || ""; kind: page.kindOf(modelData) }
                Column {
                    visible: !page.rows
                    x: 124; y: 8; width: 108
                    Txt { visible: text !== ""; width: 108; height: 28; size: 20; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; text: tile.time }
                    Txt { visible: text !== ""; width: 108; height: 26; size: 18; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13; color: T.muted; text: tile.grams }
                    Txt { visible: !tile.j && !tile.can; width: 108; height: 26; size: 18; color: T.muted; text: tile.day }
                    Txt { visible: !!tile.j; width: 108; height: 26; size: 18; bold: 500; color: tile.how; text: tile.j ? tile.j.ended : "" }
                }
                Txt { visible: !page.rows; x: 12; y: 92; width: 218; height: tile.can ? 40 : 60; size: tile.can ? 17 : 18; bold: 600; lineHeight: 0.95; wrapMode: Text.Wrap; maximumLineCount: 2; verticalAlignment: Text.AlignVCenter; text: page.names[index] || "" }
                // The colours of the file, and what it needs before it can start
                Row {
                    readonly property int side: page.rows ? 18 : Math.min(18, Math.floor((108 - 2 * (tile.paints.length - 1)) / Math.max(1, tile.paints.length)))
                    id: dabs; visible: !tile.j; x: page.rows ? 94 : 124; y: page.rows ? 40 : 68; spacing: page.rows ? 6 : side < 18 ? 2 : 4
                    Repeater { model: tile.paints.length; Rectangle { width: dabs.side; height: 18; radius: 5; color: tile.paints[index].color; border.width: T.hides(color) || T.lit ? 1.5 : 0; border.color: T.frame } }
                }
                Txt { visible: !page.rows && !!tile.can; x: 12; y: 132; width: 218; height: 26; size: 18; bold: 600; color: tile.canTint; text: tile.can ? tile.can.word : "" }
                Txt { visible: page.rows && !!tile.can; anchors.right: parent.right; anchors.rightMargin: 16; width: 184; height: 67; size: 19; bold: 600; horizontalAlignment: Text.AlignRight; verticalAlignment: Text.AlignVCenter; color: tile.canTint; text: tile.can ? tile.can.word : "" }
                // In the list the three values have their own columns
                Txt { visible: page.rows; x: 94; y: 5; width: tile.j ? 256 : 262; height: 32; size: 19; bold: 600; lineHeight: 0.95; wrapMode: Text.NoWrap; maximumLineCount: 1; verticalAlignment: Text.AlignVCenter; text: page.names[index] || "" }
                Txt { visible: page.rows && !tile.j; x: 364; width: 106; height: 67; size: 19; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; verticalAlignment: Text.AlignVCenter; text: tile.time }
                Txt { visible: page.rows && !tile.j; x: 476; width: 62; height: 67; size: 18; color: T.muted; verticalAlignment: Text.AlignVCenter; text: tile.grams }
                Txt { visible: page.rows && !tile.j && !tile.can; x: 634; width: 96; height: 67; size: 18; color: T.muted; verticalAlignment: Text.AlignVCenter; text: tile.day }
                MouseArea {
                    id: press; anchors.fill: parent; enabled: !tile.j || !!tile.j.file
                    onClicked: tile.show()
                }
                // A print of the history: how it ended, how long, and when
                Txt { visible: page.rows && !!tile.j; x: 94; y: 36; width: 256; height: 26; size: 18; color: tile.how; text: !tile.j ? "" : tile.j.why !== "" ? T.wide(F.explain(tile.j.why, F.stops).title) : tile.j.ended }
                Txt { visible: page.rows && !!tile.j; x: 360; y: 5; width: 110; height: 32; size: 19; bold: 600; color: T.timeTint; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; text: tile.time }
                Txt { visible: page.rows && !!tile.j; x: 360; y: 36; width: 110; height: 26; size: 18; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13; color: T.muted; text: tile.grams }
                Txt { visible: page.rows && !!tile.j; x: 478; y: 5; width: 98; height: 32; size: 18; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 14; text: tile.day }
                Txt { visible: page.rows && !!tile.j; x: 478; y: 36; width: 98; height: 26; size: 18; color: T.muted; text: tile.j ? T.clock(new Date(tile.j.at * 1000)) : "" }
                MouseArea { visible: again.visible && !again.enabled; anchors.fill: again; onClicked: ui.tell(again.why) }
                Btn { id: again; visible: page.rows && !!tile.j; anchors.right: parent.right; anchors.rightMargin: 6; y: 5; width: 148; height: 57; size: 19; icon: "play"; label: "Print again"; enabled: !!tile.j && !!tile.j.file && ui.ready && !ui.printing
                    why: tile.j && !tile.j.file ? "The file is not on the printer" : ui.printing ? "Unavailable while printer is operating" : "The printer is not ready"; onTapped: tile.show() }
            }
        }
        Rectangle {
            visible: grid.contentHeight > grid.height
            anchors.right: parent.right; width: 5; radius: 3; color: T.line
            y: grid.visibleArea.yPosition * grid.height; height: grid.visibleArea.heightRatio * grid.height
        }
    }
}
