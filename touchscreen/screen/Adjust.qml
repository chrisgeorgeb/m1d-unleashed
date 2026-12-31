import QtQuick 2.12

// Speed, nozzle height and flow of the print, and the ways to its other choices
Item {
    id: page
    readonly property bool can: ui.ready && ui.phase === "printing" && !ui.starting && !ui.finishing && ui.homed
    readonly property real limit: ui.adjust.height_limit || 0.3
    readonly property int speed: Math.round(speeds.shown * 100)
    // The printer takes steps of 0.1 at most
    function lift(to) {
        var d = Number((to - (ui.adjust.height || 0)).toFixed(4)), out = []
        while (Math.abs(d) > 0.0005) { var part = Math.max(-0.1, Math.min(0.1, d)); out.push("NOZZLE_HEIGHT ADJUST=" + part.toFixed(3)); d = Number((d - part).toFixed(4)) }
        return out.join("\n")
    }
    Head { works: true; title: "Adjust"; note: ui.printing ? "" : "You can use this page during a print"; back: ui.sub === "adjust" ? ui.back : ui.leaveControl }
    Btn { anchors.right: parent.right; width: 142; kind: "tile"; height: 70; radius: 12; onTapped: ui.sovol(2, 23)
        Image { x: 14; y: 21; width: 28; height: 28; source: T.icon("fan", ""); smooth: true; mipmap: true }
        Txt { x: 50; height: 70; bold: 600; text: "Fans" }
        Image { x: 110; y: 24; width: 22; height: 22; source: T.icon("chevron-right", ""); smooth: true; mipmap: true } }
    Rectangle {
        y: 80; width: 738; height: 212; radius: 14; color: T.panel
        Txt { x: 20; y: 10; size: 20; color: T.muted; text: "Speed" }
        Txt { id: big; x: 20; y: 34; height: 64; size: 56; bold: 600; opacity: speeds.drags ? 0.6 : 1; color: page.speed > 100 && speeds.enabled ? T.hot : T.text; text: page.speed + "%" }
        Txt { visible: !speeds.drags; x: big.x + big.width + 20; y: 60; size: 19; color: ui.changing("speed") !== "" ? T.hot : T.muted
              text: ui.changing("speed") || (ui.paused ? "You can change it when the print continues" : !ui.printing ? "" : page.speed > 100 ? "Fast parts can print too thin" : page.speed === 100 ? "The speed in the file" : "Normal is 100%") }
        Txt { visible: speeds.drags; anchors.right: parent.right; anchors.rightMargin: 20; y: 10; size: 20; color: T.muted; text: "Lift your finger to set it" }
        Item {
            visible: !speeds.drags && page.speed !== 100 && speeds.enabled; anchors.right: parent.right; width: 180; height: 90
            Rectangle { anchors.fill: parent; anchors.margins: 6; radius: 12; color: T.pressed; visible: normal.pressed }
            Image { x: 14; y: 33; width: 24; height: 24; source: T.icon("rotate-ccw", ""); smooth: true; mipmap: true }
            Txt { x: 46; height: 90; size: 20; bold: 600; text: "Back to 100%" }
            MouseArea { id: normal; anchors.fill: parent; onClicked: speeds.put(1, 0) }
        }
        Slider { id: speeds; x: 6; y: 112; width: 726; key: "speed"; label: "the speed"; least: 0.5; most: 1.5; by: 0.05; normal: 1; marks: [0.5, 0.75, 1, 1.25, 1.5]; enabled: ui.ready && ui.printing && !ui.paused; value: ui.speedNow
                 script: function(v) { return "M220 S" + Math.round(v * 100) } }
    }
    Fine { visible: ui.hasAdjust; y: 302; key: "height"; label: "Nozzle height"; sub: Math.abs(shown) < 0.001 ? "Normal" : "Normal is 0"; enabled: page.can; least: -page.limit; most: page.limit; by: 0.02
           value: ui.adjust.height || 0; words: function(v) { return (v > 0.001 ? "+" : v < -0.001 ? "\u2212" : "") + (Math.abs(v) < 0.001 ? "0" : Math.abs(v).toFixed(2)) }
           script: function(v) { return page.lift(v) } }
    Fine { visible: ui.hasAdjust; x: 374; y: 302; key: "flow"; label: "Flow"; sub: Math.abs(shown - 1) < 0.001 ? "Normal" : "Normal is 100%"; enabled: page.can; least: 0.9; most: 1.1; by: 0.01
           value: (ui.adjust.flow || 100) / 100; script: function(v) { return "M221 S" + Math.round(v * 100) } }
    Row {
        visible: !ui.hasAdjust; y: 302; spacing: 10
        Btn { kind: "tile"; opens: true; width: 364; height: 74; icon: "heater"; label: "Bed"; sub: ui.degrees(ui.bedNow, ui.bed.target, "bed"); heats: ui.isHeating("bed", ui.bed.target); runs: ui.isWarm("bed", ui.bed.target); cools: ui.isCooling("bed", ui.bed.target); subColor: ui.warmth("bed", ui.bed.target, T.muted); onTapped: ui.askBed() }
        Btn { readonly property int n: Math.max(0, ui.activeHead); kind: "tile"; opens: true; width: 364; height: 74; icon: "thermometer"; label: "Toolhead " + n; sub: ui.heat(ui.heads[n]); heats: ui.isHeating("T" + n, ui.heads[n].target); runs: ui.isWarm("T" + n, ui.heads[n].target); cools: ui.isCooling("T" + n, ui.heads[n].target); subColor: ui.warmth("T" + n, ui.heads[n].target, T.muted); onTapped: ui.askHead(n) }
    }
    // The ways to the other choices
    Row {
        id: strip; y: 386; spacing: 10; visible: ways.length > 0
        readonly property var low: ui.ahead.low || []
        readonly property var ways: [
            ui.hasSkip ? ["Skip Objects", !ui.printing ? "" : ui.starting ? "After the start" : !ui.skips.labelled ? "Not available" : ui.skips.skipped ? ui.skips.skipped + " skipped" : ui.skipObjects === 1 ? "1 object" : ui.skipObjects + " objects", "skip", 162] : null,
            ui.hasAhead ? ["Pause at Layer", ui.ahead.pause_at ? "Before " + ui.ahead.pause_at : "", "layer", 172] : null,
            ui.hasWatch ? ["Spaghetti", "", "watch", 148] : null,
            ui.hasAhead ? ["Filament Amounts", low.length > 1 ? low.length + " may run out" : low.length ? "T" + low[0] + " may run out" : "", "left", 214] : null].filter(function(x) { return x !== null })
        readonly property int all: { var n = 0; ways.forEach(function(w) { n += w[3] }); return n }
        Repeater {
            model: strip.ways.length
            Btn {
                readonly property var way: strip.ways[index] || ["", "", "", 0]
                kind: "tile"; opens: true; size: 19; width: way[3] * (738 - 10 * (strip.ways.length - 1)) / Math.max(1, strip.all); height: 70
                label: way[0]; sub: way[1]; subColor: way[2] === "left" ? T.hot : T.muted
                enabled: way[2] !== "skip" || ui.canOpenSkip
                onTapped: way[2] === "skip" ? ui.openSkip() : way[2] === "watch" ? ui.openSettings("Printing", "watch") : ui.open(way[2])
            }
        }
    }
}
