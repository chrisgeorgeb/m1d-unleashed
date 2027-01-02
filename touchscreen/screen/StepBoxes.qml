import QtQuick 2.12

// One box for each step of the part that runs: [{ name, state: "good", "limit", "now" or "", off: mm or null }]
// A colour never stands alone: a good step has a tick, the limit has a warning sign
Grid {
    id: boxes
    property var list: []
    property bool values: false         // with the mm under the name
    property int tall: 28
    property bool beside: false         // one box under the other: the name at the left and the mm at the right
    spacing: 6
    Repeater {
        model: boxes.list.length
        Rectangle {
            readonly property var o: boxes.list[index] || ({ name: "", state: "" })
            readonly property bool good: o.state === "good"
            readonly property bool limit: o.state === "limit"
            readonly property color tint: good ? T.ok : limit ? T.hot : o.state === "now" ? T.hot : T.line
            width: (boxes.width - (boxes.columns - 1) * boxes.spacing) / boxes.columns; height: boxes.tall; radius: 7
            color: good || limit ? Qt.rgba(tint.r, tint.g, tint.b, 0.16) : "transparent"; border.width: o.state === "" ? 1 : 2; border.color: tint
            Row {
                x: boxes.beside ? 9 : (parent.width - width) / 2; y: boxes.values && !boxes.beside && parent.o.off != null ? 3 : (boxes.tall - 26) / 2; spacing: 3
                Image { visible: parent.parent.good || parent.parent.limit; y: 5; width: 16; height: 16; source: !visible ? "" : parent.parent.good ? T.okIcon : "icons/triangle-alert" + (T.lit ? "-od" : "-o") + ".png"; smooth: true; mipmap: true }
                Txt { height: 26; size: 18; bold: parent.parent.o.state ? 600 : 400; color: parent.parent.o.state ? T.text : T.muted; text: parent.parent.o.name }
            }
            Txt { visible: boxes.values && parent.o.off != null; y: boxes.beside ? (boxes.tall - 26) / 2 : 26; width: parent.width - (boxes.beside ? 9 : 0); height: boxes.beside ? 26 : 20; horizontalAlignment: boxes.beside ? Text.AlignRight : Text.AlignHCenter; size: 16; color: T.text; text: visible ? Number(parent.o.off).toFixed(2) + " mm" : "" }
        }
    }
}
