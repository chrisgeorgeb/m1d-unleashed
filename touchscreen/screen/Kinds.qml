import QtQuick 2.12

// The filament types. Sovol's program knows a few, and takes the temperatures for a load and an unload from them. Every other type is told
// to it as the nearest one that it knows, so its temperatures are always in the range of the maker. The name itself is kept by the printer
// beside the toolhead, with the type and the colour it belongs to: if those change somewhere else, the name goes too
Item {
    id: kinds
    // Roughly by how much each one is used: the name, and the nearest types of Sovol's program, the best one first
    readonly property var all: [
        ["PLA", []], ["PLA+", ["PLA"]], ["PLA Matte", ["PLA"]], ["PLA-Silk", ["PLA"]], ["PLA High Speed", ["PLA"]], ["PETG", []], ["PETG High Speed", ["PETG"]],
        ["TPU", ["TPU 95A"]], ["TPU 95A", ["TPU"]], ["TPU 90A", ["TPU", "TPU 95A"]], ["TPU 85A", ["TPU"]], ["TPU High Speed", ["TPU 95A", "TPU"]], ["ABS", []], ["ASA", ["ABS"]],
        ["PLA-CF", ["PLA"]], ["PETG-CF", ["PETG"]], ["PLA Wood", ["PLA"]], ["PLA Marble", ["PLA"]], ["PLA Metal", ["PLA"]], ["PLA Glow", ["PLA"]], ["PLA Sparkle", ["PLA"]],
        ["PCTG", ["PETG"]], ["PC", []], ["PA", []], ["PA-CF", ["PA"]], ["PA-GF", ["PA"]], ["PET-CF", ["PA-CF", "PA"]], ["ABS-GF", ["ABS"]], ["ASA-CF", ["ASA"]], ["HIPS", ["ASA"]],
        ["PVA", ["PLA"]], ["BVOH", ["PVA", "PLA"]], ["PLA Support", ["PLA"]], ["PP", ["PETG"]]]
    property var own: []                // the types that were added here: { name, like, heat }: heat is the owner's nozzle temperature for a load and an unload, like is the type that Sovol's program is told
    // The temperature of Sovol's program for a load and an unload
    readonly property var warm: ({ pla: 220, plasilk: 240, placf: 230, petg: 250, abs: 280, asa: 260, tpu: 250, tpu80a: 250, tpu85a: 250, tpu90a: 250, tpu95a: 250, pc: 300, pa: 270, pacf: 270, pva: 220 })
    readonly property int coldest: 180
    readonly property int hottest: 300
    function warmOf(type) { var t = told("Generic", type); return t ? warm[plain(t.type)] || 0 : 0 }
    // "PLA Rainbow" is probably like PLA
    function guess(word) {
        var m = /\b(PLA|PETG|PCTG|TPU|ABS|ASA|HIPS|PC|PA|PVA|PP)\b/i.exec(word), g = m ? m[1].toUpperCase() : /\b(TP[AE]|PEBA|FLEX)/i.test(word) ? "TPU" : /NYLON|\bPA(HT|\d)/i.test(word) ? "PA" : ""
        if (g === "PA" && /\bCF|CF\b|CARBON/i.test(word)) g = "PA-CF"
        return g !== "" && told("Generic", g) ? g : ""
    }
    // A name that says nothing: the usual type with the nearest temperature
    function nearest(name, heat) {
        var g = guess(name), l = ["PLA", "PETG", "ASA", "PA", "ABS", "PC"], best = "PLA", far = 1000
        if (g !== "") return g
        l.forEach(function(t) { var w = warmOf(t); if (w && Math.abs(w - heat) < far) { far = Math.abs(w - heat); best = t } })
        return best
    }
    // The owner's temperature for a toolhead, 0 if there is none, or if the printer cannot use it
    function heatOf(n) { var o = (ui.filamentSteps || {}).own_temps === true && ui.heads[n] ? ownOf(ui.heads[n].type) : null; return o ? o.heat : 0 }
    readonly property var known: qmlWebSocketParseProfiles.parseStaticProfile() || {}
    readonly property var sovols: (known.filament_supplier || []).map(function(x) { return String(x.name || x) })
    function sovolTypes(maker) { return ((known.filament_supplier_data || {})[maker] || []).map(function(x) { return String(x[0]) }).filter(function(x) { return x !== "N/A" }) }
    function plain(t) { return String(t || "").toLowerCase().replace(/[^a-z0-9+]/g, "") }
    function find(list, t) { var p = plain(t); for (var i = 0; i < list.length; i++) if (plain(list[i]) === p) return list[i]; return "" }
    function entry(t) { var p = plain(t); for (var i = 0; i < all.length; i++) if (plain(all[i][0]) === p) return all[i]; return null }
    function ownOf(t) { var p = plain(t); for (var i = 0; i < own.length; i++) if (plain(own[i].name) === p) return own[i]; return null }
    // What Sovol's program is told: { maker, type }, or null if it knows nothing near it
    function told(maker, type) {
        var makes = (sovols.indexOf(maker) >= 0 ? [maker] : []).concat(["Generic"]), o = ownOf(type), t = o ? o.like : type, e = entry(t)
        var names = [t].concat(e ? e[1] : [])
        for (var i = 0; i < names.length; i++) for (var k = 0; k < makes.length; k++) { var s = find(sovolTypes(makes[k]), names[i]); if (s !== "") return { maker: makes[k], type: s } }
        return null
    }
    // The types to choose from: the usual ones, others of Sovol's program, and those that were added here
    function list(maker) {
        var out = [], seen = {}
        function put(t) { var p = plain(t); if (!seen[p]) { seen[p] = true; out.push(t) } }
        if (!ui.moreMakers) return sovolTypes(maker)
        all.forEach(function(e) { var t = told(maker, e[0]); if (t) put(plain(t.type) === plain(e[0]) ? t.type : e[0]) })
        sovolTypes(maker).concat(sovolTypes("Generic")).forEach(put)
        own.forEach(function(o) { if (told(maker, o.name)) put(o.name) })
        return out
    }
    // The groups on the page: 34 names are too many for one list
    readonly property var groups: ["PLA", "PETG and PET", "TPU", "ABS and ASA", "Nylon and PC", "Support", "Other"]
    function groupOf(t) {
        var p = plain(t)
        if (ownOf(t)) return "Your Types"
        if (/support|^pva|^bvoh|^hips/.test(p)) return "Support"
        if (/^pla/.test(p)) return "PLA"
        if (/^(pet|pctg)/.test(p)) return "PETG and PET"
        if (/^tp[uea]/.test(p)) return "TPU"
        if (/^(abs|asa)/.test(p)) return "ABS and ASA"
        if (/^(pa|pc|ppa|nylon)/.test(p)) return "Nylon and PC"
        return "Other"
    }
    function named(name) { return find(list("Generic"), name) || name }
    function typeOf(n, info) {
        var t = String(info.filament_type || ""), o = String(ui.kept["head_type_t" + n] || "").split("/")
        return o.length === 3 && o[0] !== "" && o[1] === t && o[2] === ui.plainColour(info.filament_color) ? o[0] : t
    }
    function keep(n, type, base, colour) {
        var v = type === base || type === "" ? "" : type + "/" + base + "/" + ui.plainColour(colour)
        if (v !== String(ui.kept["head_type_t" + n] || "")) ui.keep("head_type_t" + n, v)
    }
    // Is this toolhead right for a type in a print file: the slicer knows the type of Sovol's program, or the name itself. A type that is
    // another material is told as one that only needs a similar temperature, so it fits its own name and no other
    function fits(h, t) {
        var o = ownOf(h.type), p = plain(o ? o.like : h.type)
        if (plain(h.type) === plain(t) || (/^tpu/.test(p) && plain(t) === "tpu")) return true
        return h.kind === t && (p === plain(t) || !/^(hips|pp|pctg|petcf|pva|bvoh|plasupport)$/.test(p))
    }

    // The owner's own names, for both lists. A new name goes to the toolheads and to My Filaments too
    function read(v) { if (Array.isArray(v)) own = v.filter(function(o) { return o && o.name && o.like }).map(function(o) { return { name: ui.cleanMaker(o.name), like: String(o.like), heat: Math.max(coldest, Math.min(hottest, Math.round(Number(o.heat)) || warmOf(o.like) || 220)) } }) }
    function store(l) { own = l; ui.post("/server/database/item", { namespace: "m1d_screen", key: "own_types", value: l }) }
    // Not before the names are read: the whole list is written
    function change(old, name, like, heat) {
        if (!ui.spoolsRead) return
        var l = own.filter(function(o) { return o.name !== old && plain(o.name) !== plain(name) }).concat([{ name: name, like: like, heat: heat }])
        store(l.slice(-40))
        if (old === "") return
        for (var n = 0; n < 7; n++) if (ui.heads[n].type === old) { var t = told(ui.heads[n].maker, name), h = ui.heads[n]; if (t && t.type === h.kind) keep(n, name, h.kind, h.color) }
        if (old !== name) moved("type", old, name)
    }
    function drop(name) { if (ui.spoolsRead) store(own.filter(function(o) { return o.name !== name })) }
    function renameMaker(old, name) {
        ui.keep("head_makers_own", ui.ownMakers.filter(function(m) { return m !== old && m.toLowerCase() !== name.toLowerCase() }).concat([name]).join("/"))
        for (var n = 0; n < 7; n++) { var h = ui.heads[n]; if (h.maker === old) ui.keepMaker(n, name, h.kind, h.color) }
        moved("maker", old, name)
    }
    function dropMaker(name) { ui.keep("head_makers_own", ui.ownMakers.filter(function(m) { return m !== name }).join("/")) }
    function moved(key, old, name) {
        if (ui.ownSpools.some(function(o) { return o[key] === old })) ui.changeSpools(function(o) { var c = {}; if (o[key] === old) c[key] = name; return c })
        ui.renameFlow(key === "maker" ? 0 : 1, old, name)
    }
    // Where a type is used: it cannot go away there, because its temperature comes from here
    function usedBy(name) {
        var l = []
        for (var n = 0; n < 7; n++) if (ui.heads[n].type === name) l.push("toolhead " + n)
        var k = ui.ownSpools.filter(function(o) { return o.type === name && o.head < 0 }).length
        if (k) l.push(k === 1 ? "a filament in My Filaments" : k + " filaments in My Filaments")
        return l
    }
}
