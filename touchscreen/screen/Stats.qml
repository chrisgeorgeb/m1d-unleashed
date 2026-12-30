import QtQuick 2.12

// The printer as a machine: its computer, its boards, and what it has done in all. The last prints are on Print Stats
Item {
    id: page
    property var proc: ({})
    property var disk: ({})
    property var totals: ({})
    property var boards: []             // the names of the boards that Klipper knows
    property var first: ({})            // lost bytes for each board when the page opened
    property real grams: 0              // of all prints
    property bool allWeighed: true      // false: the weight of a print is not known, so the total is higher
    property string hostSensor: ""      // the names in Klipper, "" if it has none
    property string boardSensor: ""
    property var heat: ({})
    property real since: 0              // the first print in the printer's list
    property int asked: 0
    readonly property var s: ui.s
    function start() {
        ui.poll(); look()
        ui.get("/server/files/directory?path=gcodes", function(r) { if (r && r.disk_usage) page.disk = r.disk_usage })
        ui.get("/server/history/totals", function(r) { if (r && r.job_totals) page.totals = r.job_totals })
        ui.get("/printer/objects/list", function(r) { page.boards = ((r || {}).objects || []).filter(function(o) { return /^mcu( |$)/.test(o) }); ui.boards = page.boards
            function named(re) { var l = ((r || {}).objects || []).filter(function(o) { return /^(temperature_sensor|temperature_fan) /.test(o) && re.test(o) }); return l[0] || "" }
            page.boardSensor = named(/ .*(main ?_?board|mother ?board|\bmcu|mcu\b|board_temp)/i); page.hostSensor = named(/ .*(host|\bcpu|\bsoc|\bpi\b)/i); page.look() })
        asked++; weigh(asked, 0, 0)
    }
    // The weight of the filament: each print's own, for the part of it that was printed
    function weigh(id, from, sum) {
        ui.get("/server/history/list?order=asc&limit=100&start=" + from, function(r) {
            if (id !== page.asked || !r || !r.jobs) return
            var g = sum
            if (from === 0) page.allWeighed = true
            r.jobs.forEach(function(j) {
                var w = ui.jobGrams(j)
                if (w >= 0) g += w; else page.allWeighed = false
            })
            if (from === 0 && r.jobs.length) page.since = Number(r.jobs[0].start_time) || 0
            if (r.jobs.length === 100 && from < 2000) page.weigh(id, from + 100, g)
            else { page.grams = g; if (r.jobs.length === 100) page.allWeighed = false }
        })
    }
    function look() {
        ui.get("/machine/proc_stats", function(r) { if (r) page.proc = r })
        var l = [hostSensor, boardSensor].filter(function(n) { return n !== "" })
        if (l.length) ui.get("/printer/objects/query?" + l.map(encodeURIComponent).join("&"), function(r) { if (r && r.status) page.heat = r.status })
    }
    // The computer: from Klipper, or from the computer itself. The board: only if Klipper has a sensor for it
    function degrees(v) { return v > 0 && v < 200 ? Number(v) : 0 }
    readonly property real hostHeat: degrees((heat[hostSensor] || {}).temperature) || degrees(proc.cpu_temp)
    readonly property real boardHeat: degrees((heat[boardSensor] || {}).temperature)
    Timer { interval: 4000; repeat: true; running: page.visible; onTriggered: page.look() }
    readonly property int cpu: Math.round((proc.system_cpu_usage || {}).cpu || 0)
    readonly property var mem: proc.system_memory || ({})
    readonly property int memory: mem.total ? Math.round(100 * mem.used / mem.total) : 0
    readonly property int room: disk.total ? Math.round(100 * disk.used / disk.total) : 0
    readonly property int heard: ui.answers
    onHeardChanged: {
        var f = first, more = false
        boards.forEach(function(b) { var l = (s[b] || {}).last_stats; if (l && f[b] === undefined) { f[b] = lost(l); more = true } })
        if (more) { first = f; firstChanged() }
    }
    function lost(l) { return (l.bytes_retransmit || 0) + (l.bytes_invalid || 0) }
    // The chamber board is optional: it counts only when it answers
    readonly property var here: boards.filter(function(b) { return b !== "mcu hot_mcu" || (s[b] || {}).last_stats })
    readonly property int answers: here.filter(function(b) { return !!(s[b] || {}).last_stats }).length
    readonly property int losses: { var n = 0; here.forEach(function(b) { var l = (s[b] || {}).last_stats; if (l && first[b] !== undefined) n += Math.max(0, lost(l) - first[b]) }); return n }

    // The real toolhead changes, see realChanges in Main.qml. The printer counts them from version 2 of head_change_stats on
    readonly property var all: ui.changeStats.total || ({})
    readonly property bool counted: all.real_per_head != null
    readonly property var counts: { var out = [0]; for (var n = 1; n < 7; n++) out.push(Number((all.real_per_head || {})["T" + n]) || 0); return out }
    readonly property int changes: Number(all.real_changes) || 0
    readonly property int peak: Math.max.apply(null, counts)
    readonly property real from: Number(all.real_since) || 0
    function day(at) { var d = T.local(new Date(at * 1000)); return d.getUTCDate() + " " + T.months[d.getUTCMonth()] }
    readonly property string on: !proc.system_uptime ? "" : "On for " + (proc.system_uptime > 172800 ? Math.floor(proc.system_uptime / 86400) + " days" : T.time(proc.system_uptime))

    Head { title: "Printer Stats"; back: ui.back; note: page.on }
    Btn { visible: ui.hasChangeStats; anchors.right: parent.right; kind: "tile"; opens: true; radius: 12; width: 190; label: "Print Stats"; onTapped: ui.open("printstats") }
    Row {
        y: 80; spacing: 10
        StatTile { width: 177; name: "Processor"; value: page.proc.system_cpu_usage ? page.cpu + "%" : "-"; share: page.cpu / 100; warns: page.cpu > 90; note: !page.proc.system_cpu_usage ? "" : warns ? "High" : "Normal" }
        StatTile { width: 177; name: "Memory"; value: page.mem.total > 0 ? page.memory + "%" : "-"; share: page.memory / 100; warns: page.memory > 90; note: !(page.mem.total > 0) ? "" : warns ? "High" : "Normal" }
        StatTile { width: 177; name: "Storage"; value: page.disk.total > 0 ? page.room + "%" : "-"; share: page.room / 100; warns: page.room > 90; note: page.disk.free ? (page.disk.free / 1e9).toFixed(1) + " GB free" : "" }
        StatTile { width: 177; name: "Boards"; value: page.here.length ? page.answers + " of " + page.here.length : "-"; warns: page.here.length > 0 && (page.answers < page.here.length || page.losses > 0); noteColor: T.ok
                   note: !page.here.length ? "" : page.answers < page.here.length ? "No answer from " + (page.here.length - page.answers) : page.losses ? "Lost messages" : "No lost messages" }
    }
    Rectangle {
        visible: ui.hasChangeStats; y: 194; width: 738; height: 148; radius: 14; color: T.panel
        Txt { x: 14; y: 10; height: 26; size: 19; color: T.muted; text: "Toolhead Changes" }
        Txt { visible: !page.counted; x: 14; y: 40; width: 700; height: 90; color: T.muted; wrapMode: Text.WordWrap; elide: Text.ElideNone; verticalAlignment: Text.AlignTop; text: "The printer counts them after the next update of the added upgrades" }
        Txt { visible: page.counted; x: 14; y: 40; width: 180; height: 56; size: 42; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 26; text: ui.thousands(page.changes) }
        Txt { visible: page.counted; x: 14; y: 100; height: 28; size: 19; color: T.muted; text: page.from > 0 ? "Since " + page.day(page.from) : "In prints" }
        Repeater {
            model: page.counted ? 6 : 0
            Item {
                readonly property int count: page.counts[index + 1]
                x: 204 + index * 88; y: 10; width: 80; height: 128
                Txt { width: 80; height: 26; size: 20; bold: 600; color: T.muted; text: "T" + (index + 1) }
                Txt { y: 34; width: 80; height: 38; size: 26; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; text: ui.thousands(parent.count) }
                Rectangle { y: 90; width: 72; height: 8; radius: 4; color: T.line
                    Rectangle { visible: parent.parent.count > 0; width: Math.max(8, 72 * parent.parent.count / Math.max(1, page.peak)); height: 8; radius: 4; color: T.ok } }
            }
        }
    }
    Row {
        y: ui.hasChangeStats ? 352 : 194; spacing: 10
        StatTile { width: 177; name: "Print Time"; value: page.totals.total_print_time != null ? Math.round(page.totals.total_print_time / 3600) + " h" : "-"; note: page.totals.total_jobs ? page.totals.total_jobs + (page.totals.total_jobs === 1 ? " print" : " prints") + (page.since > 0 ? " since " + page.day(page.since) : "") : "" }
        StatTile { width: 177; name: "Filament"; value: page.totals.total_filament_used > 0 ? ui.thousands(page.totals.total_filament_used / 1000) + " m" : "-"; note: page.grams >= 0.5 ? (page.allWeighed ? "" : "At least ") + ui.thousands(page.grams) + " g" : "" }
        StatTile { width: 177; name: "Longest Print"; value: page.totals.longest_print > 0 ? T.time(page.totals.longest_print) : "-"; note: "Of all prints" }
        StatTile { visible: !(page.hostHeat > 0 && page.boardHeat > 0); width: 177; name: "Temperature"; readonly property real t: page.boardHeat || page.hostHeat; value: t > 0 ? Math.round(t) + "°" : "-"; warns: t > 80; note: t > 0 ? page.boardHeat > 0 ? "Mainboard" : "Mainboard computer" : "" }
        Rectangle {
            visible: page.hostHeat > 0 && page.boardHeat > 0; width: 177; height: 104; radius: 14; color: T.panel; border.width: page.hostHeat > 80 || page.boardHeat > 80 ? 2 : 0; border.color: T.hot
            Txt { x: 14; y: 8; width: 153; size: 19; color: T.muted; text: "Temperature" }
            Repeater {
                model: 2
                Item {
                    readonly property real t: index ? page.hostHeat : page.boardHeat
                    x: 14; y: 36 + index * 30; width: 149; height: 30
                    Txt { width: 100; height: 30; size: 19; text: index ? "Computer" : "Mainboard" }
                    Txt { anchors.right: parent.right; height: 30; size: 22; bold: 600; color: parent.t > 80 ? T.hot : T.text; text: Math.round(parent.t) + "°" }
                }
            }
        }
    }
}
