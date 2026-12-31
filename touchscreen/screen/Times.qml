import QtQuick 2.12

// How far a job is and how long it takes, the same on every page: "47%", "14 min left" and "Finishes at 04:21".
// All three stand on one line, which is the lower edge of the numbers. A note such as "Part 2 of 3" stands above the time
Item {
    id: times
    property string big: ""             // the percentage, or the step of a job that has no percentage
    property int bigSize: 58
    property int size: 22
    property string rest: ""
    property string ends: ""
    property string note: ""
    readonly property bool number: /%$/.test(big)
    readonly property int after: big === "" ? 0 : number ? Math.round(bigSize * 2.3) : Math.ceil(first.implicitWidth) + 14      // room for "88%": the time does not move
    readonly property int foot: Math.round(bigSize * 0.92)      // the common line. In this font it is 0.4 of the size below the middle of the text
    function top(size, tall) { return Math.round(foot - 0.4 * size - tall / 2) }
    height: foot + 6
    Txt { id: first; y: times.top(size, height); height: 60; size: times.bigSize; bold: 600; text: times.big }
    Txt { x: times.after; y: times.top(size, height) - times.size - 6; width: times.width - x; height: 28; size: times.size - 2; bold: 600; color: T.muted; text: times.note }
    Txt { x: times.after; y: times.top(size, height); width: times.width - x - (end.text !== "" ? end.implicitWidth + 12 : 0); height: 30; size: times.size; bold: 600; color: T.timeTint
          fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16; horizontalAlignment: times.number || times.big === "" || end.text !== "" ? Text.AlignLeft : Text.AlignRight; text: times.rest }
    Txt { id: end; anchors.right: parent.right; y: times.top(size, height); height: 30; size: times.size; bold: 600; color: T.timeTint; text: times.ends }
}
