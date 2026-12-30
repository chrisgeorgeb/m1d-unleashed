import QtQuick 2.12

// File Details while the printer works. It only reads: Print Setup would give the file to the printer's own program and
// set the toolheads back, and the print that runs still needs both. It gives FileInfo.qml the values that it needs
Item {
    id: look
    readonly property var f: ui.looked || ({})
    readonly property var raw: f
    readonly property string own: String(f.path || "")
    readonly property string making: ""
    readonly property bool onlyShows: true
    readonly property bool runs: ui.printing && own !== "" && !!ui.fileOf(ui.file) && ui.fileOf(ui.file).path === own      // the file that prints now
    property var needs: null
    readonly property var types: listOf(f.filament_type)
    readonly property var colours: listOf(f.filament_color)
    readonly property var lengths: listOf(f.filament_used_mm)
    readonly property var job: ({ name: f.name, time: f.time, weight: f.weight, nozzle_diameter: f.nozzle_diameter })
    function listOf(v) { return Array.isArray(v) ? v : v && v.length !== undefined && typeof v !== "string" ? Array.prototype.slice.call(v) : typeof v === "string" && v !== "" ? v.split(/[;,]/) : v ? [v] : [] }
    readonly property var used: {
        var main = Number(f.mode_head) || 0, l = [], grams = (needs || {}).grams || []
        if (f.print_mode === "SINGLE_NOZZLE_PRINT") return [main]
        if (f.print_mode === "MIRROR_PRINT" || f.print_mode === "COPY_PRINT") return main ? [0, main] : [0]
        for (var i = 0; i < Math.max(colours.length, types.length); i++) if (grams.length ? grams[i] > 0 : lengths.length ? Number(lengths[i]) > 0 : true) l.push(i)
        return l
    }
    readonly property string picture: { var p = String(f.png_path || ""); return p === "" || !qmlWebSocketClient.isFile(p) ? "" : p.charAt(0) === "/" ? "file://" + p : p }
    readonly property string large: { var p = needs && needs.picture ? "/home/sovol/printer_data/gcodes/" + needs.picture : ""; return p !== "" && qmlWebSocketClient.isFile(p) ? "file://" + p : picture }
    function colourOf(i) { return colours[i] || "#000000" }
    function typeOf(i) { return types[i] || "" }
    function needOf(i) { var g = (needs || {}).grams || []; if (used.length === 1 && g.length) return g.reduce(function(a, b) { return a + b }, 0); return g[i] || (used.length === 1 ? parseFloat(f.weight) || 0 : 0) }
    function lookUp() { var p = visible ? own : ""; if (p === "") return; needs = null; ui.readNeeds(p, function(n) { if (look.own === p) look.needs = n }) }
    onVisibleChanged: lookUp()
    onOwnChanged: lookUp()
    FileInfo { page: look }
}
