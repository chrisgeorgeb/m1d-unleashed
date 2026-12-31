import QtQuick 2.12

// Which heads take over from each other when one runs out
Item {
    id: page
    property var picks: []
    onVisibleChanged: picks = []
    function heads(list) { return T.wide(T.names(list.map(function(n) { return "T" + n }))) }
    function flip(n) { var p = picks.slice(), i = p.indexOf(n); if (i >= 0) p.splice(i, 1); else p.push(n); picks = p.sort() }
    function pair() {
        var p = picks, a = ui.heads[p[0]], same = true
        for (var i = 1; i < p.length; i++) {
            var b = ui.heads[p[i]]
            if (b.type !== a.type || String(b.color).toLowerCase() !== String(a.color).toLowerCase()) same = false
        }
        function go() { qmlWebSocketClient.sendGcode("BACKUP_SPOOL HEADS=" + p.join(",")); page.picks = [] }
        if (same) go()
        else ask.show("Pair different filaments?", heads(p) + " are not set to the same type and colour. If one runs out, the print continues with the other.", "Pair them", "Cancel", go)
    }
    readonly property var pairs: {
        var out = [], hand = ui.spoolGroups, typed = [], i, k
        for (i = 0; i < hand.length; i++) { out.push({ heads: hand[i], text: "Set by hand", hand: true, on: true }); typed = typed.concat(hand[i]) }
        // From version 5 the printer also matches by type, maker and colour
        var partners = ui.spoolMatch.partners
        if (ui.spoolMatch.auto && partners) for (i = 0; i < 7; i++) for (k = i + 1; k < 7; k++) {
            var a = ui.heads[i], b = ui.heads[k]
            if (typed.indexOf(i) >= 0 || typed.indexOf(k) >= 0 || !a.fed || !b.fed || a.type !== b.type || a.maker !== b.maker || String(a.color).toLowerCase() !== String(b.color).toLowerCase()) continue
            var on = (partners[i] || []).indexOf(k) >= 0
            out.push({ heads: [i, k], text: on ? "Same make, type and colour" : "Look the same. Are they?", hand: false, on: on })
        }
        return out
    }

    Head { title: "Backup Spools"; back: ui.back }
    Btn {
        anchors.right: parent.right; kind: "main"; label: page.picks.length > 1 ? "Pair " + page.heads(page.picks) : "Pair"
        size: page.picks.length > 4 ? 18 : 21; enabled: ui.ready && page.picks.length > 1; onTapped: page.pair()
    }
    Row {
        y: 80; spacing: 8
        Repeater {
            model: 7
            Rectangle {
                id: card
                readonly property var head: ui.heads[index]
                readonly property bool on: page.picks.indexOf(index) >= 0
                width: 98.5; height: 138; radius: 14; opacity: head.fed ? 1 : T.faint
                color: tap.pressed || on ? T.pressed : T.panel; border.width: on ? 2 : 0; border.color: T.text
                LoadMark { head: card.head; nameY: 79 }
                Spool { opacity: ui.fadeOf(card.head); x: 26; y: 14; width: 46; full: card.head.fed; filament: card.head.color }
                Txt { y: 62; width: parent.width; horizontalAlignment: Text.AlignHCenter; size: 22; bold: 600; text: "T" + index }
                Txt { x: 4; y: 94; width: parent.width - 8; horizontalAlignment: Text.AlignHCenter; size: 18; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13; color: T.muted; text: card.head.fed ? card.head.type : "Empty" }
                MouseArea { id: tap; anchors.fill: parent; enabled: card.head.fed; onClicked: page.flip(index) }
            }
        }
    }
    Txt { y: 226; width: 738; height: 30; size: 19; color: T.muted; text: "If a spool runs out, its partner continues. Touch toolheads with the same filament." }
    ListView {
        y: 264; width: 738; height: 192; spacing: 6; clip: true; boundsBehavior: Flickable.StopAtBounds
        model: page.pairs.length
        delegate: Rectangle {
            readonly property var p: page.pairs[index] || ({ heads: [], text: "" })
            width: 738; height: 72; radius: 14; color: T.panel
            Column {
                x: 18; anchors.verticalCenter: parent.verticalCenter
                Txt { bold: 500; text: page.heads(p.heads) }
                Txt { size: 19; color: p.on ? T.muted : T.hot; text: p.text }
            }
            Btn {
                anchors.right: parent.right; anchors.rightMargin: 3; y: 1; width: 150; height: 70; enabled: ui.ready
                label: ui.changing("pair" + p.heads.join(""), true) || (p.hand ? "Forget" : p.on ? "On" : "Pair them")
                onTapped: {
                    if (!p.hand) ui.flip("pair" + p.heads.join(""), "the pair", !p.on, "BACKUP_SPOOL_" + (p.on ? "NO" : "YES") + " HEADS=" + p.heads.join(","))
                    else if (ui.spoolGroups.length < 2) qmlWebSocketClient.sendGcode("BACKUP_SPOOL_CLEAR")
                    else ask.sure("Forget every pair set by hand?", "The printer can only forget them all at once. You can pair toolheads again here.", "Forget all", "Cancel", function() { qmlWebSocketClient.sendGcode("BACKUP_SPOOL_CLEAR") })
                }
            }
        }
        Txt { visible: !page.pairs.length; width: 738; height: 100; horizontalAlignment: Text.AlignHCenter; color: T.muted; text: "No pairs yet. A toolhead that runs out pauses the print." }
    }
}
