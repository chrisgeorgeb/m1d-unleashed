import QtQuick 2.12

// The left side of Print Details while it prints: how far it is, what comes next, and the filament that is left.
// Lists are read by their length, so that a new answer of the printer does not build all rows again
Rectangle {
    id: card
    property var source: ""
    property color tint: T.ok
    property string status: ""
    signal steps()
    radius: 14; color: T.panel
    readonly property var needs: (ui.aheadReady ? ui.ahead.needs : null) || []
    readonly property var heads: { var l = []; for (var n = 0; n < 7; n++) if (needs[n] > 0 || (n === ui.activeHead && needs.length)) l.push(n); return l }
    readonly property string headKey: heads.join("")
    readonly property bool low: (ui.ahead.low || []).length > 0
    readonly property int pauseAt: ui.aheadReady ? ui.ahead.pause_at || 0 : 0
    // At the end of a change the next toolhead is on the carriage already. It stays here until the printer gives a new one
    readonly property int next: ui.aheadReady && !ui.finishing && !ui.oneHead && ui.ahead.next_head != null ? ui.ahead.next_head : -1
    readonly property bool changes: next >= 0
    readonly property bool last: ui.finishing || (ui.aheadReady && (ui.oneHead || ui.changesLeft === "0"))      // no change comes any more
    readonly property int rows: Math.ceil(headKey.length / 2)
    readonly property int lineTall: rows > 3 ? 24 : 28
    readonly property int spoolY: 318 - (rows ? 34 + rows * lineTall : 0)
    readonly property int nextY: spoolY - 38 - 32 * ((changes ? 1 : 0) + (pauseAt ? 1 : 0) || 1)
    readonly property int tall: nextY - 40              // for the picture and the name
    readonly property bool named: tall >= 116
    readonly property int side: Math.min(170, tall - (named ? 28 : 0))
    readonly property bool tight: side < 70          // seven colours and a pause: one line, without the picture
    Rectangle {
        id: frame
        visible: picture.source != "" && !card.tight; x: 14; y: 14; width: card.side; height: card.side; radius: 10; color: T.bg; clip: true
        Image { id: picture; anchors.fill: parent; anchors.margins: 4; fillMode: Image.PreserveAspectFit; asynchronous: true; smooth: true; mipmap: true
            source: card.source !== "" && !big ? card.source : ui.picture
            property bool big: false        // the large one can't be read, so use Sovol's copy
            onStatusChanged: if (status === Image.Error) { ui.forgetPicture(source); if (!big) big = true } }
    }
    Txt { visible: card.tight; x: 16; y: 14; height: card.side; size: 34; bold: 600; text: ui.percent + "%" }
    Txt { visible: card.tight; anchors.right: parent.right; anchors.rightMargin: 16; y: 14; height: card.side; size: 20; bold: 600; color: card.tint; text: card.status }
    Column {
        visible: !card.tight; x: frame.visible ? card.side + 30 : 16; y: 14 + (card.side - height) / 2; width: card.width - x - 14
        Txt { height: 48; size: 42; bold: 600; text: ui.percent + "%" }
        Txt { width: parent.width; height: 28; size: 20; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; color: card.tint; text: card.status }
    }
    Txt { visible: card.named; x: 16; y: 16 + card.side; width: card.width - 32; height: 28; size: 19; bold: 500; elide: Text.ElideRight; text: ui.fileName }
    Rectangle { x: 16; y: card.nextY - 16; width: card.width - 32; height: 8; radius: 4; color: T.line
        Rectangle { visible: ui.percent > 0; width: Math.max(8, parent.width * ui.percent / 100); height: 8; radius: 4; color: card.tint } }

    Item {
        y: card.nextY; width: parent.width
        Txt { visible: card.changes || card.pauseAt > 0 || card.last; x: 16; y: 2; height: 28; size: 18; color: T.muted; text: "Next" }
        Txt { visible: card.changes && Number(ui.changesLeft) > 0; anchors.right: parent.right; anchors.rightMargin: 16; y: 2; height: 28; size: 18; color: T.muted; text: ui.changesLeft + (ui.changesLeft === "1" ? " change left" : " changes left") }
        Item {
            visible: card.changes; x: 16; y: 32; width: card.width - 32; height: 30
            readonly property var head: ui.heads[card.next] || ({})
            Spool { y: 3; width: 26; filament: parent.head.color || T.line }
            Txt { x: 36; height: 30; size: 20; bold: 600; text: "Toolhead " + Math.max(0, card.next) }
            Txt { anchors.right: parent.right; height: 30; size: 20; bold: 600; color: T.timeTint; text: ui.paused ? "" : card.next === ui.activeHead ? "Now" : ui.ahead.next_in == null ? "" : ui.ahead.next_in < 15 ? "Soon" : "In " + (ui.ahead.next_in < 100 ? Math.round(ui.ahead.next_in / 10) * 10 + " s" : T.time(ui.ahead.next_in)) }
        }
        Item {
            visible: card.pauseAt > 0; x: 16; y: card.changes ? 64 : 32; width: card.width - 32; height: 30
            Image { y: 2; width: 26; height: 26; source: visible ? T.icon("pause", "") : ""; smooth: true; mipmap: true }
            Txt { x: 36; height: 30; size: 20; bold: 600; text: "Pause before layer " + card.pauseAt }
        }
        Txt { visible: card.last && !card.changes && !card.pauseAt; x: 16; y: 32; height: 30; size: 20; bold: 600; text: "Parking and cooling" }
    }
    Item {
        visible: card.rows > 0; y: card.spoolY; width: parent.width; height: 34 + card.rows * card.lineTall
        Rectangle { x: 16; width: card.width - 32; height: 1; color: T.line }
        Txt { x: 16; y: 5; height: 26; size: 18; color: card.low ? T.hot : T.muted; text: card.low ? "Filament left: not enough" : "Filament left" }
        Repeater {
            model: card.headKey.length
            Item {
                readonly property int n: Number(card.headKey.charAt(index))
                readonly property var rest: (ui.ahead.spools || [])[n]
                readonly property bool low: (ui.ahead.low || []).indexOf(n) >= 0
                x: 16 + index % 2 * 144; y: 31 + Math.floor(index / 2) * card.lineTall; width: card.headKey.length > 1 ? 124 : 268; height: card.lineTall
                Rectangle { y: (parent.height - 14) / 2; width: 14; height: 14; radius: 7; color: (ui.heads[parent.n] || {}).color || T.line; border.width: 1; border.color: T.frame }
                Txt { x: 21; height: parent.height; size: 19; bold: parent.n === ui.activeHead ? 600 : 400; text: "T" + parent.n }
                Txt { x: 50; width: parent.width - 50; height: parent.height; size: 19; bold: 600; horizontalAlignment: Text.AlignRight; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; color: parent.low ? T.hot : parent.rest == null ? T.muted : T.text; text: parent.rest == null ? "Not set" : Math.round(parent.rest) + " g" }
            }
        }
    }
    Rectangle {
        y: 322; width: parent.width; height: 54; radius: 14; color: area.pressed ? T.pressed : "transparent"
        Rectangle { x: 16; width: card.width - 32; height: 1; color: T.line }
        Txt { x: 16; height: 54; size: 20; text: "Start steps" }
        Txt { anchors.right: arrow.left; anchors.rightMargin: 6; height: 54; size: 20; bold: 600; color: T.timeTint; text: ui.startTook > 0 ? T.shortTime(ui.startTook) : "" }
        Image { id: arrow; anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; width: 24; height: 24; source: T.icon("chevron-right-m"); smooth: true; mipmap: true }
        MouseArea { id: area; anchors.fill: parent; onClicked: card.steps() }
    }
}
