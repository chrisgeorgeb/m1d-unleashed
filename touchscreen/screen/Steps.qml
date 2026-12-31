import QtQuick 2.12

// The steps of a job: [{ name, state: "done", "now", "you" (it waits for the person) or "", side, tint: the colour of side, if any }]
Column {
    id: steps
    property var list: []
    property int tall: 56
    property int size: 21
    // Long titles of tests and calibrations are shorter here: the list is narrow
    readonly property var briefly: ({ "Object Detection Test": "Object Detection", "Axis Movement Test": "Axis Movement", "Motor Noise Cancellation": "Motor Noise", "Toolhead Change Test": "Toolhead Change", "Filament Selector Test": "Filament Selector", "X Carriage Alignment": "X Carriage" })
    function named(o) { return briefly[o.name] || T.action(o.name) }
    function beside(o) { return !o.side || o.side === "Now" ? "" : o.side }
    function said(o) { return T.wideIf(named(o), beside(o) !== "" ? 20 : 27) }
    // One size for all names: the longest one sets it
    FontMetrics { id: big; font.family: ui.fontName(600); font.pixelSize: steps.size }
    readonly property int same: {
        // Room for "Passed" beside each name from the start, so that the size stays the same during a run
        var least = 1, some = list.some(function(x) { return x && beside(x) !== "" })
        for (var i = 0; i < list.length; i++) if (list[i]) {
            var b = beside(list[i]), room = width - 35 - (some ? Math.max(big.advanceWidth(b), big.advanceWidth("Passed")) * (size - 2) / size + 9 : 0)
            least = Math.min(least, room / Math.max(1, big.advanceWidth(said(list[i]))))
        }
        return Math.max(15, Math.floor(size * least))
    }
    Repeater {
        model: steps.list.length
        Item {
            readonly property var o: steps.list[index] || ({ name: "", state: "", side: "" })
            readonly property bool past: o.state === "done"
            readonly property bool you: o.state === "you"
            readonly property bool now: o.state === "now" || you
            readonly property color tint: you ? T.push : T.hot
            width: steps.width; height: steps.tall
            Image { visible: parent.past; y: (steps.tall - 24) / 2; width: 24; height: 24; source: T.okIcon; smooth: true; mipmap: true }
            Rectangle { visible: !parent.past; x: 3; y: (steps.tall - 18) / 2; width: 18; height: 18; radius: 9; color: parent.now ? parent.tint : "transparent"; border.width: 2; border.color: parent.now ? parent.tint : T.line }
            Txt { x: 34; width: steps.width - 34 - (aside.width > 0 ? aside.width + 8 : 0); height: steps.tall; bold: parent.now ? 600 : 400; color: parent.you ? T.push : parent.now ? T.text : T.muted; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; size: steps.same; text: steps.said(parent.o) }
            Txt { id: aside; anchors.right: parent.right; height: steps.tall; size: steps.size - 2; color: parent.o.tint ? parent.o.tint : /^\d/.test(String(parent.o.side)) ? T.timeTint : parent.past ? T.ok : T.muted; text: steps.beside(parent.o) }
        }
    }
}
