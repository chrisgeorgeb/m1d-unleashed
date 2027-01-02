import QtQuick 2.12

// The parts of the First Test side by side: a picture, the name, the reason, and the time or the result
Row {
    id: cards
    property real room: 826
    readonly property bool run: ui.full !== null && ui.full.first === true        // false: before the start
    readonly property var states: run && ui.full && ui.full.list || []       // as in Steps.qml
    readonly property bool early: !run
    readonly property real wide: (room - 10 * (jobs.firsts.length - 1)) / Math.max(1, jobs.firsts.length)
    readonly property var pictures: ({ home: "home", selector: "selector", each: "heads" })
    spacing: 10
    Repeater {
        model: jobs.firsts.length
        Rectangle {
            id: card
            readonly property var job: jobs.firsts[index] || ({ id: "", name: "", need: "", seconds: 0 })
            readonly property var o: cards.states[index] || ({ state: "", side: "" })
            readonly property bool now: !cards.early && o.state === "now"
            readonly property bool over: !cards.early && !now && /^(Passed|Failed|Look)/.test(o.side || "")
            readonly property bool good: over && o.side === "Passed"
            readonly property bool moves: cards.early || now        // all before the start, then only the test that runs
            width: cards.wide; height: 230; radius: 14; color: T.panel; clip: true
            Item {
                x: 2; y: 4; width: parent.width - 4; height: 92; clip: true
                opacity: cards.early || card.now ? 1 : 0.45
                Scene { visible: kind !== "any"; x: (parent.width - width) / 2; y: (parent.height - height) / 2; scale: parent.width / 500; kind: cards.pictures[card.job.id] || "any"; going: card.moves }
                LimitPic { visible: card.job.id === "limits"; anchors.centerIn: parent; going: card.moves }
            }
            Txt { x: 14; y: 100; width: parent.width - 24; height: 28; size: 21; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; text: card.job.name }
            Txt { x: 14; y: 129; width: parent.width - 24; height: 66; size: 18; lineHeight: 0.95; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 3; verticalAlignment: Text.AlignTop; text: card.job.need }
            Image { visible: card.good; x: 12; y: 200; width: 22; height: 22; source: visible ? T.okIcon : ""; smooth: true; mipmap: true }
            Txt {
                x: card.good ? 40 : 14; y: 197; width: parent.width - x - 10; height: 28; size: 20; bold: 600
                color: card.now ? T.hot : card.good ? T.ok : card.over ? T.bad : T.timeTint
                text: card.now ? "Running" : card.over ? card.o.side : card.job.seconds < 60 ? card.job.seconds + " s" : T.time(card.job.seconds)
            }
            Rectangle { visible: card.now; anchors.fill: parent; radius: 14; color: "transparent"; border.width: 2; border.color: T.hot }
        }
    }
}
