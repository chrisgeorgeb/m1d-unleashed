import QtQuick 2.12

// How much filament is left on each spool, against what the print still needs
Item {
    id: page
    property int head: 0
    property var drafts: ({})       // by toolhead: what the buttons say, until it is saved. -2: no amount
    readonly property real wanted: drafts[head] === undefined ? -1 : drafts[head]
    readonly property var changed: Object.keys(drafts)
    readonly property var spools: (ui.ahead.spools || []).map(function(g, n) { var v = ui.shown("spool" + n, g); return v === "OFF" ? null : v })
    readonly property var needs: ui.ahead.needs || []
    readonly property var known: spools[head]
    readonly property real shown: wanted === -2 ? 0 : wanted >= 0 ? wanted : known != null ? known : 0
    function low(n) { return (ui.ahead.low || []).indexOf(n) >= 0 }
    // Back to the amount that the printer has: no change
    function set(v) { var d = Object.assign({}, drafts); if (v === (known != null ? Math.round(known) : -2)) delete d[head]; else d[head] = v; drafts = d }
    function save() {
        var d = drafts; drafts = {}
        Object.keys(d).forEach(function(n) { var v = d[n] === -2 ? "OFF" : Math.round(d[n]); ui.want("spool" + n, "the filament amount of T" + n, v, "SPOOL_LEFT HEAD=" + n + " GRAMS=" + v) })
    }
    onVisibleChanged: { drafts = {}; if (visible) { head = ui.leftHead >= 0 ? ui.leftHead : Math.max(0, ui.activeHead); ui.leftHead = -1 } }
    // The back arrow and the menu: a change is not lost without a question. Another toolhead keeps all changes
    function leaving(go) {
        if (!visible || !changed.length) { go(); return }
        ask.choose("Save the new amounts?", "You changed " + T.names(changed.map(function(n) { return "T" + n })) + ".", "Save", function() { page.save(); go() }, "Discard", function() { page.drafts = {}; go() }, "Stay here")
        ask.still = function() { return page.visible }
    }

    Head { title: "Set Filament Amounts"; back: function() { page.leaving(ui.back) } }
    Btn { anchors.right: parent.right; width: 160; kind: "main"; label: "Save"; idle: !page.changed.length; enabled: ui.ready; onTapped: page.save() }
    Row {
        y: 80; spacing: 8
        Repeater {
            model: 7
            Rectangle {
                id: card
                readonly property bool on: page.head === index
                readonly property bool fresh: page.drafts[index] !== undefined       // changed, and not saved yet
                readonly property var grams: fresh ? (page.drafts[index] === -2 ? null : page.drafts[index]) : page.spools[index]
                width: 98.5; height: 148; radius: 14
                color: tap.pressed || on ? T.pressed : T.panel; border.width: on ? 2 : 0; border.color: T.text
                LoadMark { head: ui.heads[index]; nameY: 77 }
                Spool { opacity: ui.fadeOf(ui.heads[index]); share: ui.shareOf(index); x: 26; y: 14; width: 46; full: ui.heads[index].fed; filament: ui.heads[index].color }
                Txt { opacity: ui.dimOf(ui.heads[index]); y: 60; width: parent.width; horizontalAlignment: Text.AlignHCenter; size: 22; bold: 600; text: "T" + index }
                Txt { y: 90; width: parent.width; horizontalAlignment: Text.AlignHCenter; size: 20; bold: 500; color: page.low(index) && !card.fresh ? T.hot : T.text; text: card.grams != null ? Math.round(card.grams) + " g" : "Not set" }
                Txt { y: 116; width: parent.width; horizontalAlignment: Text.AlignHCenter; size: 18; bold: card.fresh ? 600 : 400; color: card.fresh ? T.text : T.muted; text: card.fresh ? "Not saved" : page.needs[index] > 0 ? "needs " + Math.ceil(page.needs[index]) + " g" : "" }
                MouseArea { id: tap; anchors.fill: parent; onClicked: page.head = index }
            }
        }
    }
    Rectangle {
        y: 238; width: 738; height: 132; radius: 14; color: T.panel
        Txt { x: 18; y: 10; size: 19; color: page.low(page.head) && page.wanted === -1 ? T.hot : T.muted
              text: page.wanted === -2 ? "Not saved yet. The printer does not warn you when filament is low" : page.wanted !== -1 ? "Not saved yet" : page.low(page.head) ? "Toolhead " + page.head + " may run out: this print still needs " + Math.ceil(page.needs[page.head]) + " g"
                    : page.known != null ? "Left on toolhead " + page.head + ". The printer counts it down" : "Toolhead " + page.head + " has no amount. The printer does not warn you when filament is low" }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter; y: 46; spacing: 8
            Repeater {
                model: [-100, -10, 0, 10, 100]
                Item {
                    width: modelData ? 96 : 200; height: 74
                    Btn {
                        visible: modelData !== 0; width: 96; height: 74; label: (modelData > 0 ? "+" : "−") + Math.abs(modelData)
                        onTapped: page.set(Math.max(0, Math.min(10000, modelData > 0 ? (Math.floor(page.shown / modelData) + 1) * modelData : (Math.ceil(page.shown / -modelData) - 1) * -modelData)))
                    }
                    // A touch on the number opens the number pad
                    Rectangle { visible: modelData === 0; anchors.fill: parent; radius: 10; color: number.pressed ? T.pressed : "transparent" }
                    MouseArea { id: number; visible: modelData === 0; anchors.fill: parent; enabled: ui.ready
                        onClicked: ui.askAmount(page.head, page.wanted === -2 || (page.wanted === -1 && page.known == null) ? "" : Math.round(page.shown) + " g", function(v) { page.set(v >= 0 ? v : -2) }) }
                    Txt { visible: modelData === 0; anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 38; bold: 600; text: page.wanted === -2 || (page.wanted === -1 && page.known == null) ? "Not set" : Math.round(page.shown) + " g" }
                }
            }
            Btn { width: 96; height: 74; label: "Clear"; enabled: ui.ready && page.wanted !== -2 && (page.known != null || page.wanted >= 0); onTapped: page.set(-2) }
        }
    }
    Row {
        y: 384; spacing: 10
        Repeater {
            model: [1000, 750, 500, 250]
            Btn { width: 177; height: 72; label: modelData + " g"; on: page.wanted === modelData; enabled: ui.ready; onTapped: page.set(modelData) }
        }
    }
}
