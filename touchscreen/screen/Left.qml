import QtQuick 2.12

// How much filament is left on each spool, against what the print still needs. It covers the full screen
Rectangle {
    id: full
    readonly property var leaving: page.leaving
    color: T.bg
    MouseArea { anchors.fill: parent }
    Item {
    id: page
    x: 58; y: 12; width: 738; height: 456
    property int head: 0
    property real wanted: -1        // what the buttons say, until it is saved. -2: no counting
    readonly property var spools: (ui.ahead.spools || []).map(function(g, n) { var v = ui.shown("spool" + n, g); return v === "OFF" ? null : v })
    readonly property var needs: ui.ahead.needs || []
    readonly property var known: spools[head]
    readonly property real shown: wanted === -2 ? 0 : wanted >= 0 ? wanted : known != null ? known : 0
    function low(n) { return (ui.ahead.low || []).indexOf(n) >= 0 }
    function send(value) { ui.want("spool" + head, "the filament amount of T" + head, value, "SPOOL_LEFT HEAD=" + head + " GRAMS=" + value); wanted = -1 }
    onVisibleChanged: { wanted = -1; if (visible) { head = ui.leftHead >= 0 ? ui.leftHead : Math.max(0, ui.activeHead); ui.leftHead = -1 } }
    onHeadChanged: wanted = -1
    // Another toolhead, the back arrow and the menu: a change is not lost without a question
    function leaving(go) {
        if (!visible || wanted === -1) { go(); return }
        ask.choose("Save the amount of T" + head + "?", wanted === -2 ? "You selected: Do not count." : "You changed it to " + Math.round(wanted) + " g.", "Save", function() { page.send(page.wanted === -2 ? "OFF" : Math.round(page.wanted)); go() }, "Discard", function() { page.wanted = -1; go() }, "Stay here")
        ask.still = function() { return page.visible }
    }

    Head { title: "Set Filament Amounts"; back: function() { page.leaving(ui.back) } }
    Row {
        y: 80; spacing: 8
        Repeater {
            model: 7
            Rectangle {
                id: card
                readonly property bool on: page.head === index
                readonly property var grams: page.spools[index]
                width: 98.5; height: 148; radius: 14
                color: tap.pressed || on ? T.pressed : T.panel; border.width: on ? 2 : 0; border.color: T.text
                LoadMark { head: ui.heads[index]; nameY: 77 }
                Spool { opacity: ui.fadeOf(ui.heads[index]); share: ui.shareOf(index); x: 26; y: 14; width: 46; full: ui.heads[index].fed; filament: ui.heads[index].color }
                Txt { opacity: ui.dimOf(ui.heads[index]); y: 60; width: parent.width; horizontalAlignment: Text.AlignHCenter; size: 22; bold: 600; text: "T" + index }
                Txt { y: 90; width: parent.width; horizontalAlignment: Text.AlignHCenter; size: 20; bold: 500; color: page.low(index) ? T.hot : T.text; text: card.grams != null ? Math.round(card.grams) + " g" : "Not set" }
                Txt { y: 116; width: parent.width; horizontalAlignment: Text.AlignHCenter; size: 18; color: T.muted; text: page.needs[index] > 0 ? "needs " + Math.ceil(page.needs[index]) + " g" : "" }
                MouseArea { id: tap; anchors.fill: parent; onClicked: if (index !== page.head) page.leaving(function() { page.head = index }) }
            }
        }
    }
    Rectangle {
        y: 238; width: 738; height: 132; radius: 14; color: T.panel
        Txt { x: 18; y: 10; size: 19; color: page.low(page.head) && page.wanted === -1 ? T.hot : T.muted
              text: page.wanted === -2 ? "Not saved yet. The printer will not count this spool" : page.wanted !== -1 ? "Not saved yet" : page.low(page.head) ? "Toolhead " + page.head + " may run out: this print still needs " + Math.ceil(page.needs[page.head]) + " g"
                    : page.known != null ? "Left on toolhead " + page.head + ". The printer counts it down" : "Toolhead " + page.head + " is not counted yet. Set what is on the spool" }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter; y: 46; spacing: 8
            Repeater {
                model: [-100, -10, 0, 10, 100]
                Item {
                    width: modelData ? 110 : 200; height: 74
                    Btn {
                        visible: modelData !== 0; width: 110; height: 74; label: (modelData > 0 ? "+" : "−") + Math.abs(modelData)
                        onTapped: page.wanted = Math.max(0, Math.min(10000, modelData > 0 ? (Math.floor(page.shown / modelData) + 1) * modelData : (Math.ceil(page.shown / -modelData) - 1) * -modelData))
                    }
                    // A touch on the number opens the number pad
                    Rectangle { visible: modelData === 0; anchors.fill: parent; radius: 10; color: number.pressed ? T.pressed : "transparent" }
                    MouseArea { id: number; visible: modelData === 0; anchors.fill: parent; enabled: ui.ready
                        onClicked: ui.askAmount(page.head, page.wanted === -2 || (page.wanted === -1 && page.known == null) ? "" : Math.round(page.shown) + " g", function(v) { page.wanted = v >= 0 ? v : page.known != null ? -2 : -1 }) }
                    Txt { visible: modelData === 0; anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 38; bold: 600; text: page.wanted === -2 || (page.wanted === -1 && page.known == null) ? "Not set" : Math.round(page.shown) + " g" }
                }
            }
        }
    }
    Row {
        y: 384; spacing: 10
        Btn { width: 239; height: 72; label: "New 1 kg spool"; onTapped: page.wanted = 1000 }
        Btn { width: 239; height: 72; label: "Do not count"; on: page.wanted === -2; enabled: ui.ready && page.known != null; onTapped: page.wanted = page.wanted === -2 ? -1 : -2 }
        Btn { width: 240; height: 72; kind: "main"; label: "Save toolhead " + page.head; idle: page.wanted === -1; enabled: ui.ready; onTapped: page.send(page.wanted === -2 ? "OFF" : Math.round(page.wanted)) }
    }
}
}
