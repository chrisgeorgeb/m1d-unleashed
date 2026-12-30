import QtQuick 2.12

// How fast the printer changes its heads. Only that: the other options that save time are in their own groups
Rectangle {
    id: speed
    readonly property var all: [
        { id: "stock", name: "Standard", help: "The original speed of the printer" },
        { id: "steady", name: "Extra Gentle", help: "Slow movement and slow docking" },
        { id: "middle", name: "Gentle", help: "Faster movement with gentle docking" },
        { id: "fast", name: "Fast", help: "Fast movement and fast docking" },
        { id: "tuned", name: "Custom", help: "The values from the test, or the values that you set in Advanced" }]
    function about(id) { var t = ui.swapSeconds(id); return t === null ? "" : t.toFixed(1) + " s" }
    // What the printer offers now
    readonly property var levels: all.filter(function(l) { return ui.swapChoices.some(function(c) { return c[0] === l.id }) && !(l.id === "stock" && ui.swap.stock_available === false) })
    function indexOf(id) { for (var i = 0; i < levels.length; i++) if (levels[i].id === id) return i; return -1 }
    readonly property int place: Math.max(0, indexOf(ui.shown("swap", String(ui.swap.level).toLowerCase())))
    readonly property int soft: Math.max(0, indexOf("middle"))         // above it: more load, so orange
    readonly property var seen: levels[Math.round(knob.at)] || levels[0] || all[0]
    // Fast and Custom: first the question, with what can go wrong
    function choose(n) { var l = levels[n]; if (l) ui.warnSwap(l.id, l.name, "", function() { ui.setSwap(l.id) }) }
    width: 726; height: 222; radius: 14; color: enabled ? T.panel : "transparent"; border.width: enabled ? 0 : 2; border.color: T.line
    Txt { x: 18; y: 10; height: 28; bold: 500; text: "Toolhead Change Speed" }
    Row {
        x: 18; y: 38; spacing: 12
        Txt { height: 44; size: 34; bold: 600; text: speed.seen.name }
        Image { visible: ui.swapWears(speed.seen.id); y: 10; width: 26; height: 26; source: "icons/triangle-alert" + (T.lit ? "-od" : "-o") + ".png"; smooth: true; mipmap: true }
        Txt { visible: ui.swapWears(speed.seen.id); height: 46; size: 21; color: T.hot; text: "Can wear parts faster" }
    }
    Txt { visible: text !== ""; anchors.right: parent.right; anchors.rightMargin: 18; y: 38; height: 44; size: 26; bold: 600; color: T.timeTint; text: speed.about(speed.seen.id) === "" ? "" : "About " + speed.about(speed.seen.id) }
    Txt { x: 18; y: 82; width: 690; height: 26; size: 19; color: held !== "" ? T.hot : T.muted; readonly property string held: ui.changing("swap"); text: held !== "" ? held : speed.seen.help }
    Txt { visible: !speed.enabled; anchors.right: parent.right; anchors.rightMargin: 18; y: 12; size: 18; color: T.muted; text: ui.whyNot }
    Slider {
        id: knob; bubble: false; x: 6; y: 118; width: 714; value: speed.place; least: 0; most: Math.max(1, speed.levels.length - 1); by: 1; normal: speed.soft; marks: speed.levels.map(function(l, n) { return n })
        words: function(v) { var l = speed.levels[Math.round(v)]; return !l ? "" : l.id === "tuned" ? l.name : speed.about(l.id) }
        brief: words; taker: function(v) { speed.choose(Math.round(v)) }
    }
}
