import QtQuick 2.12

// Guided cold pull: choose a toolhead, see what happens, start. The run itself is a job like the others (Main.qml full, Overlay.qml).
// cold_pull: { filaments: { PLA: { hot, solid, pull } }, not_with: { TPU: reason }, can: [{ ok, why }], active, head, stage, needs, last }
Item {
    id: page
    readonly property var c: ui.s.cold_pull || ({})
    property int n: -1
    function able(i) { return ((c.can || [])[i] || {}).ok === true && refused(i) === "" && known(i) }
    // As Sovol's program knows the type. HIPS told as ASA is a different material: no values for it
    function kind(i) { var h = ui.heads[i], f = /^[A-Z]+/i.exec(h.type), k = /^[A-Z]+/i.exec(h.kind); return named(String(f && k && f[0] !== k[0] && ui.kinds.entry(h.type) !== null ? h.type : h.kind || "").toUpperCase()) }
    // The printer's own rule: PLA-CF and PLA-SILK are pulled like PLA, but PET-CF is not like PETG
    function named(t) {
        var l = Object.keys(c.filaments || {}).concat(Object.keys(c.not_with || {})).sort(function(a, b) { return b.length - a.length })
        for (var i = 0; i < l.length; i++) if (t.indexOf(l[i]) === 0 && !/[A-Z]/.test(t.charAt(l[i].length))) return l[i]
        return t
    }
    function known(i) { return !!(c.filaments || {})[kind(i)] }
    function refused(i) { return String((c.not_with || {})[kind(i)] || "") }
    function reason(i) {
        var o = (c.can || [])[i] || {}
        return o.ok !== true && o.why ? T.wide(String(o.why).replace("isn't", "is not")) : refused(i) || (known(i) ? "" : "No values for this filament. Load PLA first")
    }
    function start() { n = -1; if (able(ui.selected)) n = ui.selected; else for (var i = 0; i < 7 && n < 0; i++) if (able(i)) n = i }
    readonly property var v: n >= 0 ? (c.filaments || {})[kind(n)] || null : null
    readonly property var facts: v === null ? [] : [["heater", "Heat to " + Math.round(v.hot) + "\u00b0", "The filament fills the nozzle"], ["snowflake", "Cool to " + Math.round(v.solid) + "\u00b0", "The dirt sticks to it"], ["toolhead-unload", "Pull out at " + Math.round(v.pull) + "\u00b0", "The dirt comes out with it"]]
    Head { title: "Cold Pull"; note: "Clean a nozzle that is partly blocked"; back: ui.back; works: true }
    Row {
        y: 80; spacing: 7
        Repeater {
            model: 7
            Rectangle {
                id: tile
                readonly property var head: ui.heads[index]
                readonly property bool can: page.able(index)
                width: 99; height: 156; radius: 14; color: tap.pressed && can ? T.pressed : page.n === index ? T.button : T.panel; border.width: page.n === index ? 2 : 0; border.color: T.text
                Txt { y: 8; width: parent.width; horizontalAlignment: Text.AlignHCenter; opacity: tile.can ? 1 : T.faint; size: 22; bold: 600; text: "T" + index }
                Spool { x: 20; y: 46; width: 60; opacity: tile.can ? 1 : T.faint; full: head.state === 1 || head.state === 2; filament: head.color }
                Txt { x: 4; y: 118; width: parent.width - 8; horizontalAlignment: Text.AlignHCenter; opacity: tile.can ? 1 : T.faint; size: 19; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13; text: head.type }
                MouseArea { id: tap; anchors.fill: parent; onClicked: if (tile.can) page.n = index; else ui.tell(page.reason(index)) }
            }
        }
    }
    Rectangle {
        y: 246; width: 738; height: 118; radius: 14; color: T.panel
        Row {
            Repeater {
                model: page.facts.length
                Item {
                    readonly property var f: page.facts[index] || ["", "", ""]
                    width: 246; height: 118
                    Image { x: 16; y: 18; width: 34; height: 34; fillMode: Image.PreserveAspectFit; source: parent.f[0] ? T.icon(parent.f[0]) : ""; smooth: true; mipmap: true }
                    Txt { x: 58; y: 18; width: 184; height: 34; size: 22; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16; text: parent.f[1] }
                    Txt { x: 16; y: 62; width: 222; height: 44; size: 18; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 2; verticalAlignment: Text.AlignTop; text: parent.f[2] }
                }
            }
        }
        Txt { visible: page.facts.length === 0; x: 18; width: 702; height: 118; size: 22; wrapMode: Text.WordWrap; maximumLineCount: 2; text: "Load filament into the toolhead first. PLA is the best for a cold pull." }
    }
    Txt { y: 376; width: 300; height: 80; size: 22; bold: 600; color: T.timeTint; visible: page.n >= 0; text: "About 5 min" }
    MouseArea { anchors.fill: go; visible: !go.enabled && go.why !== ""; onClicked: ui.tell(go.why) }
    Btn {
        id: go
        anchors.right: parent.right; y: 376; width: 430; height: 80; size: 24; kind: "main"; label: ui.coldAsked ? "Starting" : page.n < 0 ? "Start" : "Start with toolhead " + page.n
        why: ui.whyNot !== "" ? ui.whyNot : page.n < 0 ? "No toolhead is ready. Touch one to see why" : ""
        enabled: why === "" && !ui.coldAsked; onTapped: ui.startCold(page.n, page.kind(page.n))
    }
}
