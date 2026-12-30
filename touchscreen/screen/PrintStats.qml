import QtQuick 2.12

// The last prints: the times of the toolhead changes, the filament of each toolhead, and how the prints ended.
// The totals of the printer are on Printer Stats. The printer keeps the figures in head_change_stats
Item {
    id: page
    readonly property int most: 10
    readonly property var list: (ui.changeStats.prints || []).filter(function(p) { return !!p }).slice(0, most)
    readonly property bool one: list.length === 1
    function sum(key) { var n = 0; list.forEach(function(p) { n += Number(p[key]) || 0 }); return n }
    readonly property var proper: list.map(function(p) { return ui.realChanges(p) })
    readonly property var swapped: { var out = []; list.forEach(function(p, i) { if (page.proper[i].average > 0) out.push({ level: String(p.level || ""), r: page.proper[i] }) }); return out }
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
    readonly property int complete: list.filter(function(p) { return p.state === "complete" || p.state === "completed" }).length
    readonly property int busiest: { var m = 0; proper.forEach(function(r) { m = Math.max(m, r.changes) }); return m }
    readonly property real slowHead: { var m = 1; heads.forEach(function(h) { m = Math.max(m, h.seconds) }); return m }
    // For each toolhead: the average time, and the filament if the printer counted it in all of these prints
    readonly property bool weighed: list.length > 0 && list.every(function(p) { return p.filament_by_head != null })
    readonly property var heads: {
        var out = []
        for (var n = 0; n < 7; n++) {
            var c = 0, t = 0, mm = 0
            if (n) same.forEach(function(p) { var k = Number(p.r.per["T" + n]) || 0, s = Number((p.r.seconds || {})["T" + n]) || 0; if (s > 0) { c += k; t += k * s } })
            list.forEach(function(p) { mm += Number((p.filament_by_head || {})["T" + n]) || 0 })
            out.push({ seconds: c ? t / c : 0, metres: mm / 1000 })
        }
        return out
    }
    function sec(v) { return v > 0 ? v.toFixed(1) + " s" : "-" }
    function way(a, b) { return a != null && b != null ? "T" + a + " to T" + b : "" }
    function metres(v) { return v >= 99.95 ? ui.thousands(v) + " m" : v.toFixed(1) + " m" }
    readonly property string worked: sum("print_seconds") > 0 ? T.time(sum("print_seconds")) : "-"
    readonly property string plastic: sum("filament_mm") > 0 ? metres(sum("filament_mm") / 1000) : "-"
    function ended(p) { return !p ? "" : p.state === "complete" || p.state === "completed" ? "Completed" : p.state === "cancelled" ? "Cancelled" : p.state === "error" ? "Failed" : "Interrupted" }
    function dated(at) { var d = T.local(new Date(at * 1000)); return d.getUTCDate() + " " + T.months[d.getUTCMonth()] + " " + ("0" + d.getUTCHours()).slice(-2) + ":" + ("0" + d.getUTCMinutes()).slice(-2) }

    readonly property var tiles: {
        var out = [["Average Change", sec(usual), at, false]]
        if (quick) out.push(["Fastest Change", sec(quick.fastest), way(quick.fastest_from, quick.fastest_to), false])
        if (worst) out.push(["Slowest Change", sec(worst.slowest), way(worst.slowest_from, worst.slowest_to), false])
        out.push(["Extra Tries", ui.thousands(tries), tries ? "To fetch or dock" : "Each worked first time", tries > 0])
        return out
    }

    Head { title: "Print Stats"; back: ui.back; note: !page.list.length ? "" : page.one ? "Last print" : "Last " + page.list.length + " prints" }
    Btn { anchors.right: parent.right; kind: "tile"; opens: true; radius: 12; width: 200; label: "Printer Stats"; onTapped: if (ui.from[ui.sub] === "stats") ui.back(); else ui.open("stats") }
    Txt { visible: !page.list.length; y: 80; width: 738; height: 376; horizontalAlignment: Text.AlignHCenter; color: T.muted; text: "No prints yet" }
    Row {
        visible: page.swapped.length > 0; y: 80; spacing: 10
        Repeater {
            model: page.tiles.length
            StatTile { readonly property var o: page.tiles[index] || ["", "", "", false]; width: (738 - 10 * (page.tiles.length - 1)) / page.tiles.length; name: o[0]; value: o[1]; note: o[2]; warns: o[3] }
        }
    }
    Rectangle {
        visible: page.list.length > 0 && !page.swapped.length; y: 80; width: 738; height: 104; radius: 14; color: T.panel
        Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; color: T.muted; text: (page.list.some(function(p) { return p.changes > 0 }) ? "No toolhead change times for " : "No toolhead changes in ") + (page.one ? "this print" : "these prints") }
    }
    // The toolheads, side by side
    Rectangle {
        id: table
        visible: page.list.length > 0 && (page.swapped.length > 0 || page.weighed); y: 194; width: 738; height: page.bars.length > 1 ? 120 : 148; radius: 14; color: T.panel
        readonly property int step: page.bars.length > 1 ? 34 : 42
        readonly property int upper: (height - 3 * step) / 2
        Txt { x: 14; y: table.upper + table.step; height: table.step; size: 19; color: T.muted; text: "Average" }
        Txt { visible: page.weighed; x: 14; y: table.upper + 2 * table.step; height: table.step; size: 19; color: T.muted; text: "Filament" }
        Repeater {
            model: 7
            Item {
                readonly property var h: page.heads[index]
                readonly property bool slow: h.seconds > 1.3 * page.usual        // its dock needs a look
                x: 112 + index * 89; y: table.upper; width: 85; height: 3 * table.step
                Txt { width: 85; height: table.step; size: 20; bold: 600; color: T.muted; text: "T" + index }
                Txt { y: table.step; width: 85; height: table.step; size: index ? 23 : 19; bold: index ? 600 : 400; color: !index ? T.muted : parent.slow ? T.hot : T.text; text: index ? page.sec(parent.h.seconds) : "Fixed" }
                Txt { visible: page.weighed; y: 2 * table.step; width: 85; height: table.step; size: 19; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; text: page.metres(parent.h.metres) }
                Rectangle { visible: !page.weighed && index > 0 && parent.h.seconds > 0; y: 2 * table.step + 8; width: 72; height: 8; radius: 4; color: T.line
                    Rectangle { visible: parent.parent.h.seconds > 0; width: Math.max(8, 72 * parent.parent.h.seconds / page.slowHead); height: 8; radius: 4; color: parent.parent.slow ? T.hot : T.ok } }
            }
        }
    }
    // One print: its own figures. More: a bar for each, from zero, with its average. Green: at the level of the newest
    Row {
        visible: page.list.length > 0 && page.bars.length < 2; y: table.visible ? 352 : 194; spacing: 10
        Repeater {
            model: page.one ? [[page.ended(page.list[0]), page.list[0].finished > 1e9 ? page.dated(page.list[0].finished) : "-"], ["Print Time", page.worked], ["Filament", page.plastic]]
                            : [["Completed", page.complete + " of " + page.list.length], ["Print Time", page.worked], ["Filament", page.plastic]]
            Rectangle {
                width: 239; height: 104; radius: 14; color: T.panel
                Txt { x: 14; y: 16; height: 28; size: 19; color: T.muted; text: modelData[0] }
                Txt { x: 14; y: 48; width: parent.width - 24; height: 38; size: 26; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 18; text: modelData[1] }
            }
        }
    }
    Rectangle {
        visible: page.bars.length > 1; y: 324; width: 440; height: 132; radius: 14; color: T.panel
        readonly property real wide: Math.min(76, (412 - 6 * (page.bars.length - 1)) / Math.max(1, page.bars.length))
        id: chart
        Txt { x: 14; y: 8; height: 24; size: 18; color: T.muted; text: "Average change in each print" }
        Repeater {
            model: page.bars.length
            Item {
                readonly property var p: page.bars[index] || { level: "", r: { average: 0 } }
                readonly property bool newest: index === page.bars.length - 1
                x: 14 + index * (chart.wide + 6); y: 32; width: chart.wide; height: 90
                Rectangle { id: bar; width: parent.width; height: Math.max(4, 66 * parent.p.r.average / page.high); y: 90 - height; radius: 5; color: parent.p.level === page.level ? T.ok : T.off }
                Txt { x: -3; y: bar.y - 23; width: parent.width + 6; height: 22; horizontalAlignment: Text.AlignHCenter; size: 17; bold: parent.newest ? 600 : 400; color: parent.newest ? T.text : T.muted; text: parent.p.r.average.toFixed(1) }
            }
        }
    }
    Rectangle {
        visible: page.bars.length > 1; x: 450; y: 324; width: 288; height: 132; radius: 14; color: T.panel
        Repeater {
            model: [["Completed", page.complete + " of " + page.list.length], ["Print time", page.worked], ["Most changes in a print", ui.thousands(page.busiest)], ["Filament", page.plastic]]
            Item {
                x: 16; y: 6 + index * 30; width: 256; height: 30
                Txt { height: 30; size: 19; color: T.muted; text: modelData[0] }
                Txt { anchors.right: parent.right; height: 30; size: 20; bold: 600; text: modelData[1] }
            }
        }
    }
}
