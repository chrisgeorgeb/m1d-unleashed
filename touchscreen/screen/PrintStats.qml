import QtQuick 2.12

// The last prints: how they ended, their times and filament, from the printer's own list. Below: the toolhead changes, for the
// prints that have their times (head_change_stats). The totals of the printer are on Printer Stats
Item {
    id: page
    readonly property int most: 10
    readonly property var list: (ui.changeStats.prints || []).filter(function(p) { return !!p }).slice(0, most)
    property var jobs: null             // the last prints, the newest first. null: no answer yet
    function start() { ui.get("/server/history/list?limit=60&order=desc", function(r) { if (r && r.jobs) page.jobs = r.jobs; else if (page.jobs === null) page.jobs = [] }) }
    readonly property bool waits: jobs === null
    // { name, path, at, ended, seconds, mm, grams (-1: not known), job }. Tests of the printer are not in it. Without the list of the printer, the prints of head_change_stats
    readonly property var prints: {
        var l = (jobs || []).filter(function(j) { return j.status !== "in_progress" && ui.testKind(j.filename) === "" }).slice(0, most).map(function(j) {
            return { name: ui.shortName(j.filename), at: j.end_time || j.start_time || 0, ended: page.ended({ state: j.status }), seconds: Number(j.total_duration) || 0, mm: Number(j.filament_used) || 0, grams: ui.jobGrams(j), job: j }
        })
        return l.length || waits ? l : list.map(function(p) { return { name: ui.shortName(p.file), at: p.finished > 1e9 ? p.finished : 0, ended: page.ended(p), seconds: Number(p.print_seconds) || 0, mm: Number(p.filament_mm) || 0, grams: -1, job: null } })
    }
    readonly property var newest: prints[0] || null
    readonly property var good: prints.filter(function(p) { return p.ended === "Completed" })
    function add(l, key) { return l.reduce(function(a, p) { return a + Math.max(0, p[key]) }, 0) }
    // Grams of several prints. A print whose weight is not known makes it "At least"
    function weight(l) { var g = add(l, "grams"); return g < 0.5 ? "" : (l.some(function(p) { return p.grams < 0 }) ? "At least " : "") + ui.thousands(g) + " g" }
    readonly property string badly: { var c = 0, f = 0; prints.forEach(function(p) { if (p.ended === "Cancelled") c++; else if (p.ended !== "Completed") f++ }); return [c ? c + " cancelled" : "", f ? f + " failed" : ""].filter(String).join(", ") }
    readonly property var facts: [
        ["Completed", good.length + " of " + prints.length, badly || (prints.length === 1 ? "Last print" : "All of them")],
        ["Print Time", T.time(add(prints, "seconds")), prints.length === 1 ? "Last print" : "In these prints"],
        ["Filament", ui.metres(add(prints, "mm")), weight(prints)],
        ["Average Print", good.length ? T.time(add(good, "seconds") / good.length) : "-", good.length ? ui.metres(add(good, "mm") / good.length) + (good.every(function(p) { return p.grams >= 0 }) ? ", " + ui.thousands(add(good, "grams") / good.length) + " g" : "") : ""]]
    readonly property var times: prints.slice().reverse()
    readonly property real longest: times.reduce(function(m, p) { return Math.max(m, p.seconds) }, 1)
    readonly property bool more: swapped.length > 0 || (weighed && list.length > 0)
    readonly property int lastSwaps: { if (!newest) return 0; for (var i = 0; i < list.length; i++) if (Math.abs((list[i].finished || 0) - newest.at) < 600) return ui.realChanges(list[i]).changes; return 0 }
    function sum(key) { var n = 0; list.forEach(function(p) { n += Number(p[key]) || 0 }); return n }
    readonly property var proper: list.map(function(p) { return ui.realChanges(p) })
    readonly property var swapped: { var out = []; list.forEach(function(p) { var r = ui.realChanges(p); if (r.average > 0) out.push({ level: String(p.level || ""), r: r }) }); return out }
    // The times of two levels do not go together: the averages use the prints at the level of the newest one
    readonly property string level: swapped.length ? swapped[0].level : ""
    readonly property var same: swapped.filter(function(p) { return p.level === page.level })
    readonly property string at: { for (var i = 0; i < ui.swapLevels.length; i++) if (ui.swapLevels[i][0] === level) return "At " + ui.swapLevels[i][1]; return "" }
    readonly property real usual: { var n = 0, t = 0; same.forEach(function(p) { n += p.r.timed; t += p.r.average * p.r.timed }); return n ? t / n : 0 }
    readonly property var quick: { var w = null; same.forEach(function(p) { if (p.r.fastest > 0 && (!w || p.r.fastest < w.fastest)) w = p.r }); return w }
    readonly property var worst: { var w = null; same.forEach(function(p) { if (p.r.slowest > 0 && (!w || p.r.slowest > w.slowest)) w = p.r }); return w }
    readonly property int tries: sum("retries")
    readonly property var bars: swapped.slice().reverse()                 // the newest at the right
    readonly property real high: { var m = 1; bars.forEach(function(p) { m = Math.max(m, p.r.average) }); return m }
    readonly property int busiest: { var m = 0; proper.forEach(function(r) { m = Math.max(m, r.changes) }); return m }
    // For each toolhead: the average time, and the filament if the printer counted it in all of these prints
    readonly property bool weighed: list.length > 0 && list.every(function(p) { return p.filament_by_head != null })
    readonly property var heads: {
        var out = []
        for (var n = 0; n < 7; n++) {
            var c = 0, t = 0, mm = 0
            if (n) same.forEach(function(p) { var k = Number(p.r.per["T" + n]) || 0, s = Number((p.r.seconds || {})["T" + n]) || 0; if (s > 0) { c += k; t += k * s } })
            list.forEach(function(p) { mm += Number((p.filament_by_head || {})["T" + n]) || 0 })
            out.push({ seconds: c ? t / c : 0, mm: mm })
        }
        return out
    }
    function tint(p) { return p.ended === "Completed" ? T.ok : p.ended === "Cancelled" ? T.off : T.bad }
    function brief(s) { return s < 3570 ? Math.round(s / 60) + " min" : (s / 3600).toFixed(1) + " h" }
    // Grams in one mm, if all prints of the table have the same type of filament
    readonly property real each: {
        var d = 0
        for (var i = 0; i < list.length; i++) {
            var j = prints.filter(function(p) { return p.job && Math.abs(p.at - (page.list[i].finished || 0)) < 600 })[0], g = j ? ui.gramsPerMm((j.job.metadata || {}).filament_type) : 0
            if (!g || d && d !== g) return 0
            d = g
        }
        return d
    }
    function sec(v) { return v > 0 ? v.toFixed(1) + " s" : "-" }
    function way(a, b) { return a != null && b != null ? "T" + a + " to T" + b : "" }
    function ended(p) { return !p ? "" : p.state === "complete" || p.state === "completed" ? "Completed" : p.state === "cancelled" ? "Cancelled" : p.state === "error" ? "Failed" : "Interrupted" }
    function dated(at) { var d = T.local(new Date(at * 1000)); return d.getUTCDate() + " " + T.months[d.getUTCMonth()] + " " + ("0" + d.getUTCHours()).slice(-2) + ":" + ("0" + d.getUTCMinutes()).slice(-2) }

    readonly property var tiles: {
        var out = [["Average Change", sec(usual), at, false]]
        if (quick) out.push(["Fastest Change", sec(quick.fastest), way(quick.fastest_from, quick.fastest_to), false])
        if (worst) out.push(["Slowest Change", sec(worst.slowest), way(worst.slowest_from, worst.slowest_to), false])
        out.push(["Extra Tries", ui.thousands(tries), tries ? "To fetch or dock" : "Each worked first time", tries > 0])
        return out
    }

    Head { title: "Print Stats"; back: ui.back; note: !page.prints.length ? "" : page.prints.length === 1 ? "Last print" : "Last " + page.prints.length + " prints" }
    Btn { anchors.right: parent.right; kind: "tile"; opens: true; radius: 12; width: 200; label: "Printer Stats"; onTapped: if (ui.from[ui.sub] === "stats") ui.back(); else ui.open("stats") }
    Txt { visible: !page.prints.length && !page.waits; y: 80; width: 738; height: 376; horizontalAlignment: Text.AlignHCenter; color: T.muted; text: "No prints yet" }
    Scroll {
        visible: page.prints.length > 0; y: 80; width: 738; height: 376; length: all.height
        Column {
            id: all; width: 738; spacing: 10
            Row {
                spacing: 10
                Repeater {
                    model: 4
                    StatTile { readonly property var o: page.facts[index]; width: 177; name: o[0]; value: o[1]; note: o[2] }
                }
            }
            // A bar for each print, from zero. The newest is at the right
            Rectangle {
                id: chart
                visible: page.prints.length > 1; width: 738; height: page.more ? 122 : 148; radius: 14; color: T.panel
                readonly property int room: height - 90
                readonly property real wide: Math.min(100, (710 - 6 * (page.times.length - 1)) / Math.max(1, page.times.length))
                Txt { x: 14; y: 8; height: 24; size: 18; color: T.muted; text: "Time of each print" }
                Row {
                    anchors.right: parent.right; anchors.rightMargin: 14; y: 8; spacing: 16
                    Repeater {
                        model: [["Completed", T.ok], ["Cancelled", T.off], ["Failed", T.bad]].filter(function(k) { return page.badly !== "" && page.times.some(function(p) { return page.tint(p) === k[1] }) })
                        Row { spacing: 6; Rectangle { y: 5; width: 14; height: 14; radius: 4; color: modelData[1] } Txt { height: 24; size: 18; color: T.muted; text: modelData[0] } }
                    }
                }
                Repeater {
                    model: page.times.length
                    Item {
                        readonly property var p: page.times[index] || ({ seconds: 0, at: 0, ended: "" })
                        x: 14 + index * (chart.wide + 6); y: 32; width: chart.wide; height: chart.height - 32
                        Rectangle { id: bar; width: parent.width; height: Math.max(4, chart.room * parent.p.seconds / page.longest); y: 24 + chart.room - height; radius: 5; color: page.tint(parent.p) }
                        Txt { x: -3; y: bar.y - 23; width: parent.width + 6; height: 22; horizontalAlignment: Text.AlignHCenter; size: 17; bold: 600; text: page.brief(parent.p.seconds) }
                        Txt { x: -3; y: 26 + chart.room; width: parent.width + 6; height: 24; horizontalAlignment: Text.AlignHCenter; size: 17; color: T.muted; text: parent.p.at > 0 ? page.dated(parent.p.at).replace(/ \S+$/, "") : "" }
                    }
                }
            }
            // The last print. Alone it is as high as the page
            Rectangle {
                id: last
                readonly property var p: page.newest || ({ name: "", ended: "", at: 0, seconds: 0, mm: 0, grams: -1, job: null })
                readonly property bool tall: page.prints.length === 1 && !page.more
                readonly property int part: tall ? 170 : page.more ? 76 : 84
                width: 738; height: tall ? 262 : page.more ? 92 : 104; radius: 14; color: T.panel
                Image { id: shot; onStatusChanged: if (status === Image.Error) ui.forgetPicture(source); x: 14 + (last.part - width) / 2; anchors.verticalCenter: parent.verticalCenter; width: last.part; height: last.part; fillMode: Image.PreserveAspectFit; asynchronous: true; smooth: true; sourceSize.height: 300; source: last.p.job ? ui.jobPicture(last.p.job) : "" }
                Image { visible: shot.status === Image.Null || shot.status === Image.Error; anchors.centerIn: shot; width: 56; height: 56; source: T.icon("box-m"); smooth: true; mipmap: true }
                Column {
                    x: 28 + last.part; anchors.verticalCenter: parent.verticalCenter; width: 710 - x; spacing: last.tall ? 10 : 0
                    Txt { width: parent.width; height: 26; size: 19; color: T.muted; text: "Last Print" + (last.p.at > 0 ? "    " + page.dated(last.p.at) : "") }
                    Txt { width: parent.width; height: 34; size: 24; bold: 600; text: last.p.name }
                    Row {
                        spacing: 26
                        Txt { height: 28; size: 20; bold: 600; color: last.p.ended === "Completed" ? T.ok : last.p.ended === "Cancelled" ? T.muted : T.bad; text: last.p.ended }
                        Txt { height: 28; size: 20; text: T.time(last.p.seconds) }
                        Txt { height: 28; size: 20; text: ui.metres(last.p.mm) + (last.p.grams >= 0.5 ? ", " + ui.thousands(last.p.grams) + " g" : "") }
                        Txt { visible: page.lastSwaps > 0 && !last.tall; height: 28; size: 20; text: ui.thousands(page.lastSwaps) + (page.lastSwaps === 1 ? " change" : " changes") }
                    }
                }
            }
            Item {
                visible: page.more; width: 738; height: 28
                Txt { x: 4; height: 28; size: 22; bold: 600; text: page.swapped.length ? "Toolhead Changes" : "Toolheads" }
                Txt { anchors.right: parent.right; anchors.rightMargin: 4; height: 28; size: 19; color: T.muted; text: page.busiest > 0 ? "Most in a print: " + ui.thousands(page.busiest) : "" }
            }
            Row {
                visible: page.swapped.length > 0; spacing: 10
                Repeater {
                    model: page.tiles.length
                    StatTile { readonly property var o: page.tiles[index] || ["", "", "", false]; width: (738 - 10 * (page.tiles.length - 1)) / page.tiles.length; name: o[0]; value: o[1]; note: o[2]; warns: o[3] }
                }
            }
            // The toolheads, side by side
            Rectangle {
                id: table
                visible: page.more; width: 738; height: rows * 36 + 20; radius: 14; color: T.panel
                readonly property bool timed: page.swapped.length > 0
                readonly property int rows: 1 + (timed ? 1 : 0) + (page.weighed ? page.each > 0 ? 2 : 1 : 0)
                readonly property int at: 10 + (timed ? 72 : 36)
                Txt { visible: table.timed; x: 14; y: 46; height: 36; size: 19; color: T.muted; text: "Average" }
                Txt { visible: page.weighed; x: 14; y: table.at; height: 36; size: 19; color: T.muted; text: "Filament" }
                Repeater {
                    model: 7
                    Item {
                        readonly property var h: page.heads[index]
                        readonly property bool slow: h.seconds > 1.3 * page.usual        // its dock needs a look
                        x: 112 + index * 89; width: 85; height: table.height
                        Txt { y: 10; width: 85; height: 36; size: 20; bold: 600; color: T.muted; text: "T" + index }
                        Txt { visible: table.timed; y: 46; width: 85; height: 36; size: index ? 23 : 19; bold: index ? 600 : 400; color: !index ? T.muted : parent.slow ? T.hot : T.text; text: index ? page.sec(parent.h.seconds) : "Fixed" }
                        Txt { visible: page.weighed; y: table.at; width: 85; height: 36; size: 19; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; text: ui.metres(parent.h.mm) }
                        Txt { visible: page.weighed && page.each > 0; y: table.at + 36; width: 85; height: 36; size: 19; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; text: ui.thousands(parent.h.mm * page.each) + " g" }
                    }
                }
            }
            // Green: at the level of the newest
            Rectangle {
                id: swaps
                visible: page.bars.length > 1; width: 738; height: 132; radius: 14; color: T.panel
                readonly property real wide: Math.min(100, (710 - 6 * (page.bars.length - 1)) / Math.max(1, page.bars.length))
                Txt { x: 14; y: 8; height: 24; size: 18; color: T.muted; text: "Average change in each print" }
                Repeater {
                    model: page.bars.length
                    Item {
                        readonly property var p: page.bars[index] || { level: "", r: { average: 0 } }
                        readonly property bool newest: index === page.bars.length - 1
                        x: 14 + index * (swaps.wide + 6); y: 32; width: swaps.wide; height: 90
                        Rectangle { id: column; width: parent.width; height: Math.max(4, 66 * parent.p.r.average / page.high); y: 90 - height; radius: 5; color: parent.p.level === page.level ? T.ok : T.off }
                        Txt { x: -3; y: column.y - 23; width: parent.width + 6; height: 22; horizontalAlignment: Text.AlignHCenter; size: 17; bold: parent.newest ? 600 : 400; color: parent.newest ? T.text : T.muted; text: parent.p.r.average.toFixed(1) + " s" }
                    }
                }
            }
        }
    }
}
