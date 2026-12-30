import QtQuick 2.12

// The page of a toolhead that heats or cools: its picture with the temperature, the time left, its filament and the bed.
// Several together: one line for each. 738 x 376, below the title
Item {
    id: hot
    property bool cools: false
    property bool going: true
    property var heats: []          // ui.work.heats
    property var list: []           // with those that are ready already
    onHeatsChanged: keep()
    onVisibleChanged: { list = []; keep() }
    function keep() {
        var l = visible ? list.slice() : []
        for (var i = 0; i < heats.length; i++) if (l.indexOf(heats[i]) < 0) l.push(heats[i])
        if (l.length !== list.length) list = l.sort()
    }
    readonly property bool bed: ui.bed.target > 0
    readonly property int step: bed ? 98 : 140          // from one fact to the next
    readonly property int n: list.length === 1 ? list[0] : ui.artHead
    readonly property bool several: list.length > 1
    readonly property var h: n >= 0 ? ui.heads[n] || ({}) : ({})
    readonly property color tint: cools ? T.timeTint : T.hot
    width: 738; height: 376
    Rectangle {
        width: hot.several ? 218 : 430; height: 300; radius: 14; color: T.panel; clip: true
        HeatHead { anchors.centerIn: parent; scale: 1.35; head: hot.several ? -1 : hot.n; now: hot.h.temperature || 0; target: hot.h.target || 0; cools: hot.cools; going: hot.going }
    }
    Rectangle {                     // one toolhead: the facts
        visible: !hot.several; x: 440; width: 298; height: 300; radius: 14; color: T.panel
        Txt { x: 20; y: 16; height: 26; size: 19; color: T.muted; text: "Time left" }
        Txt { x: 20; y: 42; width: 258; height: 44; size: 32; bold: 600; color: T.timeTint; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 20; text: ui.countText === "" ? "-" : ui.countText.replace(/ left$/, "") }
        Rectangle { x: 20; y: 2 + hot.step; width: 258; height: 1; color: T.line }
        Txt { x: 20; y: 16 + hot.step; height: 26; size: 19; color: T.muted; text: "Filament" }
        Txt { x: 20; y: 42 + hot.step; width: 190; height: 40; size: 24; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; text: [hot.h.maker || "", hot.h.type || ""].join(" ").trim() || "-" }
        Spool { visible: !!hot.h.color; x: 224; y: 24 + hot.step; width: 54; filament: hot.h.color || T.line }
        Rectangle { visible: hot.bed; x: 20; y: 198; width: 258; height: 1; color: T.line }
        Txt { visible: hot.bed; x: 20; y: 212; height: 26; size: 19; color: T.muted; text: "Bed" }
        Txt { visible: hot.bed; x: 20; y: 238; width: 258; height: 40; size: 24; bold: 600; text: ui.degrees(ui.bedNow, ui.bed.target, "bed") }
    }
    Rectangle {                     // several toolheads
        id: rows
        visible: hot.several; x: 228; width: 510; height: 300; radius: 14; color: T.panel
        readonly property real tall: Math.min(66, 284 / Math.max(1, hot.list.length))
        Repeater {
            model: hot.several ? hot.list.length : 0
            Item {
                id: row
                readonly property int m: hot.list[index] === undefined ? 0 : hot.list[index]
                readonly property var o: ui.heads[m] || ({})
                readonly property real gap: (o.target || 0) - (o.temperature || 0)
                readonly property bool ready: hot.cools ? gap >= -2 : gap <= 2
                x: 16; y: 8 + index * rows.tall; width: 478; height: rows.tall
                Spool { y: (row.height - height) / 2; width: 32; filament: row.o.color || T.line }
                Txt { x: 46; width: 40; height: row.height; size: 22; bold: 600; text: "T" + row.m }
                Bar { visible: !row.ready; x: 92; y: (row.height - 10) / 2; width: 214; height: 10; tint: hot.tint; share: hot.cools ? 1 : ((row.o.temperature || 0) - 20) / Math.max(1, (row.o.target || 0) - 20) }
                Image { visible: row.ready; x: 92; y: (row.height - 26) / 2; width: 26; height: 26; source: T.okIcon; smooth: true; mipmap: true }
                Txt { visible: row.ready; x: 128; width: 170; height: row.height; size: 20; color: T.ok; text: "Ready" }
                Txt { x: 318; width: 160; height: row.height; size: 24; bold: 600; horizontalAlignment: Text.AlignRight; color: row.ready ? T.ok : hot.tint; text: Math.round(row.o.temperature || 0) + (row.ready ? "" : " / " + Math.round(row.o.target || 0)) + "\u00b0" }
            }
        }
    }
    Bar { visible: ui.countShare >= 0; y: 318; width: 738; height: 14; tint: hot.tint; share: ui.countShare }
    Txt { visible: hot.several; y: 340; width: 738; height: 34; size: 22; bold: 600; color: T.timeTint; text: ui.countText }
}
