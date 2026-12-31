import QtQuick 2.12

// The last bed scan as a map or in 3D. rows[0] is the front of the bed, in mm.
Heights {
    id: page
    readonly property var self: page
    property string mark: ""        // so that it is drawn again only when it changed
    property bool inUse: false
    property bool asked: false      // the printer has answered
    property bool solid: true       // 3D comes first, then the map, then the level
    property bool levels: false     // the result of the levelling in place of the map
    property bool applied: false    // still level: the motors have held it since
    readonly property var lv: ui.lastLevel
    readonly property bool alone: levels ? lv === null : !known     // nothing for the right side yet
    readonly property var before: lv ? lv.rounds[0] : null
    readonly property var after: lv ? lv.rounds[lv.rounds.length - 1] : null
    property bool levelled: false   // levelled since this scan
    property var spot: null         // where it was tapped, [0..1, 0..1] from the front left
    property var about: null        // { time, bed } of this scan, if it was seen or kept
    // The printer can measure at a bed temperature that is selected here, and keeps a map for each of them
    readonly property bool byTemp: ui.hasShapes
    readonly property var temps: [45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100].filter(function(t) { return t <= ui.topBed() })
    property int temp: 60
    property int misses: 0          // the printer has this map, but did not send it
    property int asOf: 0            // the temperature that the map on the page is for
    readonly property var maps: (ui.s.print_start || {}).maps || []
    readonly property string mapMark: maps.map(function(m) { return m.bed + ":" + m.time }).join()
    onMapMarkChanged: if (visible && byTemp) read()
    function mapOf(t) { return maps.filter(function(m) { return Math.abs(m.bed - t) < 1.1 })[0] || null }
    property bool choosing: false   // the temperatures cover the page: one to look at, or several to measure
    property bool several: false
    property var picks: []
    readonly property var times: (ui.s.print_start || {}).bed_shape_times || ({})
    // How long a run takes: it goes from the lowest temperature up
    function lasts(l) {
        var at = ui.bed.temperature || 20, all = times.home || 60
        l.slice().sort(function(a, b) { return a - b }).forEach(function(t) { all += Math.abs(t - at) * (times.heat_per_degree || 2.8) + (times.settle || 120) + (times.level || 60) + (times.scan || 45); at = t })
        return all + (times.height || 0)
    }
    function drop(m) {
        ask.sure("Delete the bed map for " + Math.round(m.bed) + "\u00b0?", "The next print at this temperature scans the full bed again. You cannot undo this.", "Delete", "Keep",
                 function() { ui.want("map", "the bed map", "", "PRINT_START_MAPS DELETE=" + m.bed + (m.plate ? " PLATE=\"" + m.plate + "\"" : "")) }, function() { return page.can })
    }
    function choose(t) { temp = t; ui.shapeTemp = t; choosing = false; spot = null; misses = 0; read() }
    function touch(t) { if (!several) { choose(t); return } var i = picks.indexOf(t); picks = i < 0 ? picks.concat([t]) : picks.filter(function(x) { return x !== t }) }
    function measure(l, levels, scans) {
        var t = l.slice().sort(function(a, b) { return a - b }), one = t.length === 1
        ask.show("Is the bed empty?", (one ? "The bed goes to " + t[0] + "\u00b0. " + (scans ? "Then the printer makes the bed level and measures its shape." : "Then the printer makes the bed level.") : "The bed goes to " + t.length + " temperatures, the lowest first. At each one, the printer makes the bed level and measures its shape.")
            + " This takes about " + T.time(lasts(t)) + ".", one ? (scans ? "Scan" : "Level") : "Start", "Cancel", function() { page.choosing = false; if (one) ui.shapeTemp = t[0]; if (page.can) ui.startShape(t, levels, scans) })
    }
    readonly property bool scanning: ui.doing === "Scanning the bed" || ui.message === "Scanning the bed"
    readonly property bool working: ui.doing !== "" || scanning || ui.bedJob !== null
    readonly property bool can: ui.ready && !ui.printing && ui.free && !ui.busy
    readonly property string job: ui.doing
    onJobChanged: if (job === "Levelling the bed") { levelled = true; levels = true } else if (job === "Scanning the bed") { levelled = false; levels = false }
    function start() {
        choosing = false; several = false
        if (!working) { solid = true; levels = false }
        hill.restart()
        // First the map that the prints use now, or else the usual bed temperature
        if (ui.printing) {
            var used = temps.filter(function(t) { return Math.abs(t - ui.bed.target) < 1.1 && mapOf(t) })[0]
            if (used) { temp = used; read(); return }
        }
        // The temperature of the last visit or of the last scan
        if (temps.indexOf(ui.shapeTemp) >= 0) { temp = ui.shapeTemp; read(); return }
        var near = temps.filter(function(t) { return mapOf(t) })
        temp = near.indexOf(ui.bedUsual) >= 0 || !near.length ? Math.min(100, Math.max(45, Math.round(ui.bedUsual / 5) * 5)) : near[0]
        read()
    }
    onWorkingChanged: if (!working) read()
    Timer { interval: 4000; repeat: true; running: page.visible && !page.working; onTriggered: page.read() }
    function read() {
        if (!ui.ready) return       // the printer software starts: the maps are not lost, they come again after it
        ui.get("/printer/objects/query?quad_gantry_level=applied", function(r) { var q = ((r || {}).status || {}).quad_gantry_level; if (q) page.applied = q.applied === true })
        if (byTemp && maps.length) {
            var t = temp, m = mapOf(t)
            if (asOf !== t && m) { mark = ""; rows = []; about = null }     // never the map of another temperature
            if (!m) { asked = true; asOf = t; mark = ""; spot = null; rows = []; about = null; inUse = false; return }
            ui.get("/printer/print_start/bed_map?bed:float=" + m.bed, function(b) {
                if (t !== page.temp) return
                if (!b || !b.points) { page.misses++; return }
                page.misses = 0
                var k = t + JSON.stringify(b.points)
                page.asked = true; page.asOf = t; page.inUse = !!b.in_use; page.about = { time: b.time, bed: b.bed }
                if (k === page.mark) return
                page.mark = k; page.spot = null; page.rows = b.points
                map.requestPaint()
            })
            return
        }
        ui.get("/printer/objects/query?bed_mesh=profile_name,probed_matrix,profiles", function(r) {
            var b = ((r || {}).status || {}).bed_mesh
            if (!b) return
            var live = b.probed_matrix && b.probed_matrix.length > 1, kept = (b.profiles || {})["default"], m = live ? b.probed_matrix : kept ? kept.points : []
            page.asked = true
            page.inUse = !!live
            var k = JSON.stringify(m)
            if (k === page.mark) return
            page.mark = k; page.spot = null; page.rows = m; page.about = null
            map.requestPaint()
            ui.whenScanned(m, function(a) { if (page.mark === k) page.about = a })
        })
    }
    // Both ask for an empty bed, and offer to heat it first, because the bed changes its shape as it gets warm
    function begin(name, commands, text, button) {
        var now = Math.round(ui.bed.temperature || 0), body = text + "\n\nEach print does this by itself. "
        if (ui.bedWarm) ask.show("Is the bed empty?", body + "The bed is hot now, at " + now + "°.", button, "Cancel", function() { page.go(commands, name) })
        else ask.choose("Is the bed empty?", body + "The bed changes its shape when it gets hot. Heat it first to get the shape that it has in a print. It is at " + now + "° now.",
                        "Heat to " + ui.bedUsual + "° first", function() { ui.warmThen(commands, name, 1200); ui.open("working") }, "Scan it cold", function() { page.go(commands, name) }, "Cancel")
    }
    function go(commands, name) { ui.run(commands, name, 1200); ui.open("working") }
    function scan() { begin("Scanning the bed", "BED_MESH_CALIBRATE", "T0 moves over the full bed and measures its height.", "Scan") }

    readonly property bool there: ui.ready
    onThereChanged: if (there && visible) read()
    Head { works: true; title: page.several ? "Select the temperatures" : page.choosing ? "Select a temperature" : "Bed Mesh"; back: page.choosing ? function() { page.choosing = false; page.several = false } : ui.back }
    Row {
        visible: page.byTemp && !page.choosing; anchors.right: parent.right; spacing: 10
        Btn { width: 126; icon: "chevron-down"; label: page.temp + "\u00b0"; onTapped: { page.several = false; page.choosing = true } }
        Btn { width: 176; size: 20; kind: "main"; icon: "scan-search"; label: "Scan at " + page.temp + "\u00b0"; enabled: page.can; onTapped: page.measure([page.temp], true, true) }
    }
    Btn { visible: page.choosing && page.several; anchors.right: parent.right; width: 160; label: page.picks.length === page.temps.length ? "Select none" : "Select all"; onTapped: page.picks = page.picks.length === page.temps.length ? [] : page.temps.slice() }
    // The temperatures: green is measured
    Item {
        visible: page.choosing; y: 80; width: 738; height: 376
        TempGrid {
            width: 738; columns: 4; tallness: 88; many: page.several; picks: page.several ? page.picks : [page.temp]
            list: page.temps.map(function(t) { var m = page.mapOf(t); return { bed: t, name: t + "\u00b0", state: m ? "done" : "", side: m ? "Map of " + page.day(m.time) : "No map" } })
            onPicked: (bed) => { page.touch(bed) }
        }
        Txt { visible: page.several; y: 292; width: 420; height: 84; size: 20; wrapMode: Text.WordWrap; maximumLineCount: 3; color: page.picks.length ? T.text : T.muted; text: page.picks.length ? page.picks.length + (page.picks.length === 1 ? " temperature" : " temperatures") + "    About " + T.time(page.lasts(page.picks)) + ". The lowest is first" : "Touch each temperature that you want to measure" }
        Txt { visible: !page.several; y: 292; width: 420; height: 84; size: 20; wrapMode: Text.WordWrap; maximumLineCount: 3; color: T.muted; text: "The bed changes its shape when it gets hotter. The printer keeps one map for each temperature" }
        Btn { visible: !page.several; x: 440; y: 294; width: 298; height: 82; icon: "list-checks"; label: "Measure several"; enabled: page.can; onTapped: { page.picks = []; page.several = true } }
        Btn { visible: page.several; x: 440; y: 294; width: 298; height: 82; kind: "main"; size: 24; label: "Start"; enabled: page.can && page.picks.length > 0; onTapped: page.measure(page.picks, true, true) }
    }
    function day(t) { var d = new Date(t * 1000), x = Qt.formatDate(d, "d MMM"); return x === Qt.formatDate(new Date(), "d MMM") ? "today" : x }
    Row {
        visible: !page.byTemp
        anchors.right: parent.right; spacing: 10
        Btn { visible: ui.bedJob !== null; kind: "stop"; icon: "square"; label: "Stop"; onTapped: ui.stopWarm() }
        Btn { visible: ui.bedJob === null; kind: "main"; icon: "scan-search"; label: page.known ? "Scan again" : "Scan"; enabled: page.can; onTapped: page.scan() }
    }
    Rectangle {
        visible: !page.choosing; y: 80; width: page.alone ? 738 : 430; height: 376; radius: 14; color: T.panel
        Canvas {
            id: map; visible: page.known && !page.solid && !page.levels && !page.working; x: 14; y: 30; width: 330; height: 304
            onVisibleChanged: if (visible) requestPaint()
            onPaint: {
                var c = getContext("2d"), n = 44, m = 40, a = width / n, b = height / m
                c.clearRect(0, 0, width, height)
                if (page.known) for (var j = 0; j < m; j++) for (var i = 0; i < n; i++) { c.fillStyle = page.tint(page.at((i + .5) / n, 1 - (j + .5) / m)); c.fillRect(i * a, j * b, a + 1, b + 1) }
            }
            MouseArea { anchors.fill: parent; onPressed: (mouse) => { page.spot = [Math.max(0, Math.min(1, mouse.x / width)), Math.max(0, Math.min(1, 1 - mouse.y / height))] } }
            Rectangle { visible: page.spot !== null; x: (page.spot ? page.spot[0] : 0) * 330 - 9; y: (1 - (page.spot ? page.spot[1] : 0)) * 304 - 9; width: 18; height: 18; radius: 9; color: "transparent"; border.width: 3; border.color: T.dark }
            Rectangle {
                visible: page.spot !== null; width: 112; height: 34; radius: 8; color: T.dark
                readonly property real sy: (1 - (page.spot ? page.spot[1] : 0)) * 304
                x: Math.max(0, Math.min(218, (page.spot ? page.spot[0] : 0) * 330 - 56)); y: sy < 56 ? sy + 16 : sy - 50
                Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 19; bold: 600; color: T.white; text: page.spot && page.known ? page.mm(page.at(page.spot[0], page.spot[1])) : "" }
            }
        }
        Mesh3D { id: hill; page: page.self; visible: page.known && page.solid && !page.levels && !page.working; x: 2; y: 8; width: 346; height: 306; onLarger: ui.meshFull.show(page.self, hill) }
        Txt { visible: map.visible || corners.visible; x: 14; y: 2; width: 330; height: 26; horizontalAlignment: Text.AlignHCenter; size: 18; color: T.muted; text: corners.visible ? page.lv && page.lv.rounds.length > 1 ? "Heights at the last measurement" : "Heights at the measurement" : "Back" }
        Txt { visible: map.visible || corners.visible; x: 14; y: 338; width: 330; height: 30; horizontalAlignment: Text.AlignHCenter; size: 18; color: T.muted; text: "Front" }
        Txt { visible: hill.visible; x: 20; y: 318; size: 18; color: T.muted; text: "Heights are " + hill.times + " times larger" }
        Txt { visible: hill.visible; x: 20; y: 342; size: 18; color: T.muted; text: "The flat plane is at 0.00 mm" }
        Column {
            visible: (page.known || page.lv !== null) && !page.working; x: page.alone ? 658 : 354; y: 12; spacing: 8
            Btn { label: "3D"; width: 66; implicitWidth: 66; height: 64; on: page.solid && !page.levels; onTapped: { page.solid = true; page.levels = false } }
            Btn { label: "Map"; width: 66; implicitWidth: 66; height: 64; on: !page.solid && !page.levels; onTapped: { page.solid = false; page.levels = false } }
            Btn { label: "Level"; width: 66; implicitWidth: 66; height: 64; on: page.levels; onTapped: page.levels = true }
            Btn { visible: hill.visible; width: 66; implicitWidth: 66; height: 64; icon: "maximize"; onTapped: ui.meshFull.show(page.self, hill) }
            Btn { visible: hill.visible; width: 66; implicitWidth: 66; height: 64; icon: "rotate-ccw"; enabled: hill.turned; onTapped: hill.restart() }
        }
        Rectangle {
            id: corners; visible: page.levels && page.lv !== null && !page.working
            x: 14; y: 30; width: 330; height: 304; radius: 10; color: "transparent"; border.width: 2; border.color: T.line
            Repeater {
                model: 4            // front left, back left, back right, front right
                Column {
                    readonly property real now: page.after ? page.after.corners[index] : 0
                    x: index < 2 ? 14 : 174; y: index === 1 || index === 2 ? 14 : 176; width: 142; spacing: 0
                    Txt { width: 142; size: 18; color: T.muted; text: ["Front left", "Back left", "Back right", "Front right"][index] }
                    Txt { width: 142; height: 42; size: 28; bold: 600; text: page.mm(parent.now) }
                    Txt { visible: page.lv !== null && page.lv.rounds.length > 1; width: 142; size: 18; color: T.muted; text: "First " + (page.before ? page.mm(page.before.corners[index]) : "") }
                }
            }
            Rectangle { x: 14; y: 151; width: 302; height: 2; color: T.button }
            Rectangle { x: 164; y: 14; width: 2; height: 276; color: T.button }
        }
        Txt { visible: page.levels && page.lv === null && !page.working; anchors.fill: parent; anchors.leftMargin: 50; anchors.rightMargin: 100; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; elide: Text.ElideNone; color: T.muted; text: "There is no result yet. The printer makes the bed level before each scan and at each print start." }
        Scan { visible: page.scanning; anchors.horizontalCenter: parent.horizontalCenter; y: 60 }
        Column {
            visible: ui.bedJob !== null; x: 24; y: 24; spacing: 16
            Txt { width: page.alone ? 690 : 382; size: 24; bold: 600; color: T.hot; text: ui.bedJob && ui.work ? T.wide(ui.work.title) : "" }
            Rectangle { width: page.alone ? 690 : 382; height: 14; radius: 7; color: T.button; Rectangle { width: Math.max(14, parent.width * (ui.bedJob && ui.work ? ui.work.share : 0)); height: 14; radius: 7; color: T.hot } }
            Steps { width: page.alone ? 690 : 382; list: ui.bedJob && ui.work ? ui.work.list : []; tall: 52 }
            Txt { width: page.alone ? 690 : 382; size: 19; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 3; text: ui.bedJob ? (ui.bedJob.even ? ui.warmLeft + " s left. " : "The bed is at " + Math.round(ui.bed.temperature || 0) + "°. ") + "Then it continues by itself." + (ui.bedJob.was ? "" : " After that, the bed heat goes off.") : "" }
        }
        Txt { visible: page.working && ui.bedJob === null; x: 20; y: page.scanning ? 300 : 150; width: page.alone ? 698 : 390; height: 60; horizontalAlignment: Text.AlignHCenter; size: 22; bold: 600; color: T.hot; wrapMode: Text.WordWrap; text: ui.scanStarted ? "Full scan of the bed" : ui.doing !== "" ? ui.doingText : ui.message }
        Txt { visible: !page.known && !page.levels && !page.working; anchors.fill: parent; anchors.leftMargin: 50; anchors.rightMargin: 100; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; elide: Text.ElideNone; color: T.muted
            text: !ui.ready ? ui.notReady + ". Your maps are still stored" : page.byTemp && page.mapOf(page.temp) ? (page.misses > 2 ? "The printer did not send the map at " + page.temp + "\u00b0" : "Loading the map at " + page.temp + "\u00b0") : page.byTemp && page.maps.length ? "There is no map at " + page.temp + "\u00b0 yet. Touch Scan at " + page.temp + "\u00b0 to make one." : page.asked ? "There is no scan yet. The printer makes one before a print, or you can touch Scan" + (page.byTemp ? " at " + page.temp + "\u00b0" : "") + "." : "Reading the last scan" }
    }
    Rectangle {
        visible: !page.alone && !page.choosing; x: 440; y: 80; width: 298; height: 376; radius: 14; color: T.panel
        Btn { visible: page.known && !page.levels && page.byTemp; x: 214; y: 12; width: 70; height: 70; icon: "trash-2"; enabled: page.can && page.mapOf(page.temp) !== null; onTapped: page.drop(page.mapOf(page.temp)) }
        Column {
            visible: page.known && !page.levels; opacity: page.working ? T.faint : 1
            x: 18; y: 12; spacing: 6
            Txt { size: 19; color: T.muted; text: "High to low" }
            Txt { size: 36; bold: 600; text: (page.ends[1][0] - page.ends[0][0]).toFixed(2) + " mm" }
            Repeater {
                model: [["Highest", 1], ["Lowest", 0]]
                Item { width: 262; height: 50
                    Rectangle { y: 7; width: 14; height: 14; radius: 7; color: page.known ? page.tint(page.ends[modelData[1]][0]) : "transparent" }
                    Txt { x: 26; height: 28; text: modelData[0] }
                    Txt { anchors.right: parent.right; height: 28; bold: 600; text: page.mm(page.ends[modelData[1]][0]) }
                    Txt { x: 26; y: 26; size: 18; color: T.muted; text: page.known ? page.place(page.ends[modelData[1]][1], page.ends[modelData[1]][2]) : "" } }
            }
            Rectangle { width: 262; height: 12; radius: 6
gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0.0; color: page.shade(0.0) } GradientStop { position: 0.1; color: page.shade(0.1) } GradientStop { position: 0.2; color: page.shade(0.2) } GradientStop { position: 0.3; color: page.shade(0.3) } GradientStop { position: 0.4; color: page.shade(0.4) } GradientStop { position: 0.5; color: page.shade(0.5) } GradientStop { position: 0.6; color: page.shade(0.6) } GradientStop { position: 0.7; color: page.shade(0.7) } GradientStop { position: 0.8; color: page.shade(0.8) } GradientStop { position: 0.9; color: page.shade(0.9) } GradientStop { position: 1.0; color: page.shade(1.0) } } }
            Item { width: 262; height: 24; Txt { size: 18; color: T.muted; text: page.mm(-page.most) } Txt { anchors.right: parent.right; size: 18; color: T.muted; text: page.mm(page.most) } }
        }
        Column {
            visible: page.known && !page.levels; x: 18; anchors.bottom: parent.bottom; anchors.bottomMargin: 12; spacing: 2
            Txt { width: 262; size: 19; color: T.muted; text: page.about ? "Scanned " + page.when(page.about.time) : page.nx * page.ny + " points measured" }
            Txt { visible: !!page.about && page.about.bed > 0; width: 262; size: 19; color: T.muted; text: page.about ? "Bed at " + Math.round(page.about.bed) + "°    " + page.nx * page.ny + " points" : "" }
            Txt { width: 262; height: 50; size: 19; wrapMode: Text.WordWrap; maximumLineCount: 2; verticalAlignment: Text.AlignTop; color: page.levelled && !page.byTemp ? T.hot : page.inUse ? T.ok : T.muted
                text: page.levelled && !page.byTemp ? "The bed is level now. Scan it again" : page.byTemp && page.maps.length ? (page.inUse ? "In use now" : "Stored for prints at this temperature") : page.inUse ? "The printer corrects this shape in each print" : "Last scan. The next print makes a new one" }
        }
        Column {
            visible: page.levels && page.lv !== null; opacity: page.working ? T.faint : 1
            x: 18; y: 12; spacing: 6
            Txt { size: 19; color: T.muted; text: "High to low" }
            Txt { size: 36; bold: 600; color: page.lv && page.lv.ok ? T.text : T.bad; text: page.after ? page.after.range.toFixed(2) + " mm" : "" }
            Txt { width: 262; height: 50; size: 19; wrapMode: Text.WordWrap; maximumLineCount: 2; verticalAlignment: Text.AlignTop; color: page.lv && page.lv.ok ? T.ok : T.bad
                text: !page.lv ? "" : page.lv.ok ? "Good. The limit is " + page.lv.tolerance.toFixed(2) + " mm" : "Not level. The limit is " + page.lv.tolerance.toFixed(2) + " mm" }
            Repeater {
                model: !page.lv || !page.before ? [] : (page.lv.rounds.length > 1 ? [["First measurement", page.before.range.toFixed(2) + " mm"]] : []).concat([["Measured", page.lv.rounds.length === 1 ? "1 time" : page.lv.rounds.length + " times"]]).concat(page.lv.bed > 0 ? [["Bed", page.lv.bed + "°"]] : [])
                Item { width: 262; height: 34; Txt { height: 34; size: 20; color: T.muted; text: modelData[0] } Txt { anchors.right: parent.right; height: 34; size: 20; bold: 600; text: modelData[1] } }
            }
        }
        Column {
            visible: page.levels && page.lv !== null; x: 18; anchors.bottom: parent.bottom; anchors.bottomMargin: 12; spacing: 2
            Txt { width: 262; size: 19; color: T.muted; text: page.lv ? (page.lv.print ? "Print start " : page.lv.ok ? "Levelled " : "Tried ") + page.when(page.lv.time) : "" }
            Txt { width: 262; height: 74; size: 19; wrapMode: Text.WordWrap; maximumLineCount: 3; verticalAlignment: Text.AlignTop; color: page.applied ? T.ok : T.muted
                text: page.applied ? "After this, the motors corrected the bed one more time" : "The next print levels the bed again" }
        }
    }
    function when(t) { var d = new Date(t * 1000), day = Qt.formatDate(d, "d MMM"); return (day === Qt.formatDate(new Date(), "d MMM") ? "today" : day) + " at " + T.clock(d) }
}
