import QtQuick 2.12

// How far a job is and how long it takes, the same on every page: "47%" at the left with "Step 3 of 7" directly beside it, and at the
// right edge "14 min left" with "Finishes at 04:21" below it. All of it has one middle line
Item {
    id: times
    property string big: ""             // the percentage, or the step of a job that has no percentage
    property int bigSize: 58
    property int size: 22
    property string rest: ""
    property string ends: ""
    property string note: ""            // the step. Two lines of notes are smaller
    property bool narrow: false         // a small card has no room beside the percentage: the step stands above the time
    readonly property bool pair: note.indexOf("\n") >= 0
    readonly property string over: narrow && note !== "" ? note : ends !== "" ? rest : ""      // the upper line at the right
    readonly property string under: narrow && note !== "" ? rest : ends !== "" ? ends : rest
    readonly property int side: Math.ceil(Math.max(above.implicitWidth, below.implicitWidth))
    readonly property int row: Math.round(size * 1.25)
    height: Math.round(bigSize * 0.92) + 6
    Txt { id: first; height: times.height; size: times.bigSize; bold: 600; text: times.big }
    Txt {
        x: times.big === "" ? 0 : Math.ceil(first.implicitWidth) + 14; width: times.width - x - (times.side > 0 ? times.side + 14 : 0); height: times.height
        visible: !times.narrow; size: times.pair ? times.size - 3 : times.size + 3; bold: 600; lineHeight: times.pair ? 0.95 : 1; maximumLineCount: times.pair ? 2 : 1
        fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; text: times.note
    }
    Txt { id: above; visible: text !== ""; anchors.right: parent.right; y: times.height / 2 - times.row; height: times.row; size: times.size; bold: 600; color: times.narrow && times.note !== "" ? T.text : T.timeTint; text: times.over }
    Txt { id: below; anchors.right: parent.right; y: times.over !== "" ? times.height / 2 : (times.height - height) / 2; height: times.row; size: times.size; bold: 600; color: T.timeTint; text: times.under }
}
