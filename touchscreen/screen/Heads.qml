import QtQuick 2.12

Item {
    id: page
    readonly property int n: ui.selected
    readonly property bool inUse: ui.activeHead === n
    readonly property bool can: ui.canMove
    readonly property bool fixed: (page.inUse && ui.measures) || ui.printHeats(n)       // a print controls the heat of all toolheads that it uses
    readonly property bool held: n > 0 && ui.onCarriage === n
    readonly property int hot: ui.hotNow("hot" + n, ui.heads[n].target)
    readonly property string runs: ui.moveWork ? ui.moveWork.loose ? ui.operating : ui.moveWork.line || ui.moveWork.title : ""

    Head { works: true; title: "Toolheads"; beside: tops; back: ui.leaveControl; note: ui.ready && ui.phase === "printing" ? "" : page.held && !page.inUse ? ui.moveJob ? ui.operating : "" : /^(Extruding|Retracting)/.test(ui.doing) ? "" : page.runs !== "" ? page.runs : ui.moveWhy.replace("Not ", "You cannot change toolheads "); noteColor: T.hot }
    Why { row: tops }
    Row {
        id: tops; anchors.right: parent.right; spacing: 10
        Btn { visible: page.held; label: page.inUse ? "Dock toolhead " + page.n : "Dock T" + page.n; enabled: page.can && ui.active(page.n); onTapped: ui.putBack(page.n) }
        Btn { visible: !page.inUse; width: 214; kind: "main"; label: ui.useWord(page.n); enabled: page.can && ui.active(page.n); onTapped: ui.useHead(page.n) }
        Btn { icon: "snowflake"; label: "Cool all"; size: 20; enabled: ui.ready && ui.warm.length > 0 && !ui.printing && !ui.busy && ui.freeOfOurs; why: ui.ready && !ui.warm.length ? "The toolhead heaters are off" : ui.lockWhy || "The print controls the heat"; onTapped: ui.coolAll() }
    }
    Rectangle { x: 105; y: 90; width: 2; height: 110; color: T.line }
    Item {
        y: 80
        Repeater {
            model: 7
            Rectangle {
                readonly property var head: ui.heads[index]
                readonly property bool mark: ui.activeHead === index
                x: index === 0 ? 0 : 114.5 + (index - 1) * 104.5; width: 97; height: 150; radius: 14; opacity: ui.active(index) || seen || !ui.ready ? 1 : T.faint
                readonly property bool seen: page.n === index
                color: press.pressed && !seen ? T.pressed : seen ? T.panel : T.lit ? "#cfd8df" : T.hollow
                // The head that you look at is joined to its own settings below
                Rectangle { visible: parent.seen; y: 130; width: parent.width; height: 32; color: T.panel }
                Spool { opacity: ui.fadeOf(parent.head); x: 31; y: 14; width: 36; full: head.state === 1 || head.state === 2; share: ui.shareOf(index); filament: head.color }
                LoadMark { head: parent.head; nameY: 69 }
                Txt { opacity: ui.dimOf(parent.head); y: 52; width: parent.width; horizontalAlignment: Text.AlignHCenter; size: 22; bold: 600; text: "T" + index }
                Txt { x: 7; y: 81; width: parent.width - 14; horizontalAlignment: Text.AlignHCenter; size: 19; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; color: ui.warmth("T" + index, head.target, T.text); text: ui.heat(head) }
                Rectangle {
                    x: 4; y: 113; width: parent.width - 8; height: 32; radius: 8; color: index === 0 && ui.active(0) ? T.button : parent.mark ? T.main : "transparent"      // toolhead 0 is always there: a colour of its own
                    Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 18; bold: mark || index === 0 ? 600 : 400; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; color: index === 0 && ui.active(0) ? T.text : mark ? T.mainText : T.muted
                          text: ui.place(index) }
                }
                MouseArea { id: press; anchors.fill: parent; onClicked: ui.selected = index }
            }
        }
    }
    // Heat, and short moves of the filament. The tile above says which toolhead it is
    Rectangle {
        y: 240; width: 738; height: 103; radius: 14; color: T.panel; enabled: ui.ready && ui.active(page.n)
        // Straight where the tile of T0 or T6 joins it
        Rectangle { visible: page.n === 0 || page.n === 6; x: page.n ? parent.width - 14 : 0; width: 14; height: 14; color: T.panel }
        // The reading, with the set value while it heats. A touch opens the number pad
        Plain { x: 6; y: 16; width: 60; icon: "minus"; enabled: page.hot > 0 && !page.fixed; onTapped: { ui.warmed = -1; ui.stepHead(page.n, -5) } }
        Rectangle {
            x: 66; y: 16; width: 112; height: 70; radius: 10; color: number.pressed ? T.pressed : "transparent"
            Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 24; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 18; color: ui.warmth("T" + page.n, page.hot, T.text); text: ui.readingOf("T" + page.n) }
            MouseArea { id: number; anchors.fill: parent; enabled: !page.fixed; onClicked: ui.askHead(page.n) }
        }
        Plain { x: 178; y: 16; width: 60; icon: "plus"; enabled: !page.fixed; onTapped: { ui.warmed = -1; ui.stepHead(page.n, 5) } }
        Row {
            x: 244; y: 16; spacing: 6
            Repeater { model: [ui.hotFor(page.n) - 20, ui.hotFor(page.n)]; Btn { width: 62; size: 20; label: modelData + "\u00b0"; on: page.hot === modelData; enabled: !page.fixed; onTapped: { ui.warmed = -1; ui.setHead(page.n, modelData, 0) } } }
            Btn { width: 62; size: 20; label: "Off"; on: page.hot === 0; enabled: !ui.printHeats(page.n); onTapped: { ui.warmed = -1; ui.setHead(page.n, 0, 0) } }
        }
        Rectangle { x: 451; y: 16; width: 1; height: 70; color: T.line }
        Why { row: feeds }
        Row {
            id: feeds
            anchors.right: parent.right; anchors.rightMargin: 12; y: 16; spacing: 8
            Feed { way: -1; head: page.n; enabled: page.can && page.inUse; why: ui.lockWhy || "Select toolhead " + page.n + " first"; onTapped: ui.feed(page.n, -10) }
            Feed { way: 1; head: page.n; enabled: page.can && page.inUse; why: ui.lockWhy || "Select toolhead " + page.n + " first"; onTapped: ui.feed(page.n, 10) }
        }
    }
    // Its filament, as on the Filament page
    Rectangle {
        y: 353; width: 738; height: 103; radius: 14; color: T.panel
        readonly property var head: ui.heads[page.n]
        id: spool
        Spool { x: 14; y: 25; width: 56; share: ui.shareOf(page.n); full: spool.head.inside || spool.head.state === 1 || spool.head.state === 2; filament: spool.head.color }
        Column {
            x: 84; anchors.verticalCenter: parent.verticalCenter; width: jobs3.x - x - 10
            Txt { width: parent.width; size: 22; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; text: ui.isEmpty(spool.head) ? "T" + page.n + " Is Empty" : spool.head.maker + " " + spool.head.type }
            Txt { width: parent.width; size: text.length > 34 ? 17 : 19; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 2; lineHeight: 0.9; text: filamentPage.about(page.n) }
        }
        Why { row: jobs3 }
        Row {
            id: jobs3
            anchors.right: parent.right; anchors.rightMargin: 12; y: 16; spacing: 8
            Btn { width: 112; icon: "toolhead-load"; iconWidth: 16; kind: "main"; label: "Load"; enabled: ui.canLoad(page.n); why: ui.loadWhy(page.n); onTapped: ui.askLoad([page.n]) }
            Btn { width: 134; icon: "toolhead-unload"; iconWidth: 16; kind: "main"; label: "Unload"; enabled: ui.canUnload(page.n); why: ui.unloadWhy(page.n); onTapped: ui.startJob([page.n], "Unload") }
            Btn { width: 104; icon: "pencil"; label: "Edit"; enabled: !ui.busy; why: ui.lockWhy; onTapped: ui.editHead(page.n) }
        }
    }
}
