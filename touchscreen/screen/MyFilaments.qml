import QtQuick 2.12

// The filaments that the person keeps. A spool keeps its weight when it leaves the printer. Flow and K are the last test results
// of that filament: they belong to the make, type and colour (ui.flowKept). It lies on Edit, which keeps what is not saved yet
Item {
    id: page
    property var owner: null
    property string pick: ""        // the spool that is selected
    readonly property int n: owner.n
    readonly property var list: ui.ownSpools
    readonly property var chosen: { for (var i = 0; i < list.length; i++) if (list[i].id === pick) return list[i]; return null }
    readonly property bool here: owner.spoolFits || ui.spoolIn(n) !== null && !owner.moved       // the filament on Edit is in the list already
    onVisibleChanged: if (visible) { ui.noteSpools(true); var o = ui.spoolIn(n); pick = owner.spoolFits ? owner.spool : o ? o.id : "" }
    function use() {
        var o = chosen
        owner.put("maker", o.maker); owner.put("type", o.type); owner.put("colour", o.colour)
        if (ui.hasAhead) { var g = ui.spoolGrams(o); owner.put("grams", g === null ? "OFF" : g) }
        owner.spool = o.id; owner.choosing = ""
    }
    Head { title: "My Filaments"; note: page.list.length ? "Select a filament for toolhead " + page.n : ""; back: function() { page.owner.choosing = "" } }
    Btn {
        anchors.right: parent.right; icon: "plus"; label: page.here ? "Saved" : "Save this filament"; enabled: !page.here && page.owner.is.type !== "" && page.list.length < 60
        onTapped: page.pick = ui.addSpool(page.owner)
    }
    Txt {
        visible: !page.list.length; y: 80; width: 738; height: 290; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; color: T.muted
        text: "No filaments yet.\nTouch \"Save this filament\" to add the filament of toolhead " + page.n + "."
    }
    Scroll {
        y: 80; width: 740; height: 292; length: cards.height
        Grid {
            id: cards; columns: 3; spacing: 8
            Repeater {
                model: page.visible ? page.list.length : 0
                Rectangle {
                    id: card
                    readonly property var o: page.list[index] || ({ id: "", maker: "", type: "", colour: "#ffffff", head: -1 })
                    readonly property var grams: ui.spoolGrams(o)
                    readonly property var tests: ui.flowKept.fil[ui.spoolKey(o)] || ({})
                    readonly property bool on: page.pick === o.id
                    width: 239; height: 141; radius: 14; color: on ? T.button : area.pressed ? T.pressed : T.panel; border.width: on ? 2 : 0; border.color: T.text
                    Spool { x: 12; y: 16; width: 68; full: true; share: card.grams === null ? 1 : Math.min(1, card.grams / 1000); filament: card.o.colour }
                    Txt { x: 90; y: 10; width: 142; height: 28; size: 21; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; text: card.o.type }
                    Txt { x: 90; y: 37; width: 142; height: 24; size: 18; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 14; color: T.muted; text: card.o.maker }
                    Txt { visible: card.grams !== null; x: 90; y: 62; width: 80; height: 26; size: 20; bold: 600; text: card.grams + " g" }
                    Txt { visible: card.o.head >= 0; anchors.right: parent.right; anchors.rightMargin: 14; y: 62; height: 26; size: 19; bold: 600; color: T.ok; text: "In T" + card.o.head }
                    Txt { x: 14; y: 104; height: 26; size: 18; color: T.muted; text: card.tests.flowResult ? "Flow " + Number(card.tests.flowResult.v).toFixed(2) : card.tests.kResult ? "" : "Not calibrated" }
                    Txt { visible: !!card.tests.kResult; x: card.tests.flowResult ? 118 : 14; y: 104; height: 26; size: 18; color: T.muted; text: card.tests.kResult ? "K " + Number(card.tests.kResult.v).toFixed(3) : "" }
                    MouseArea { id: area; anchors.fill: parent; onClicked: page.pick = card.o.id }
                }
            }
        }
    }
    Row {
        y: 384; spacing: 8
        Btn { width: 90; height: 72; icon: "trash-2"; enabled: page.chosen !== null
            onTapped: { var o = page.chosen; ask.sure("Remove " + o.maker + " " + o.type + " from the list?", "Its weight goes too. You cannot undo this.", "Remove", "Cancel", function() { ui.dropSpool(o.id); if (page.owner.spool === o.id) page.owner.spool = ""; page.pick = "" }) } }
        Btn { width: 640; height: 72; kind: "main"; enabled: page.chosen !== null && page.owner.is.type !== undefined; label: "Use for toolhead " + page.n; onTapped: page.use() }
    }
}
