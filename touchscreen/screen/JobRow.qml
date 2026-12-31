import QtQuick 2.12

// One calibration or check: a tick (or its picture, if it runs alone), what it does, how long it takes, and when it was last done
Rectangle {
    id: row
    property var o: null
    property bool ticks: true
    property bool on: false
    readonly property var j: o || ({ id: "", name: "", icon: "", seconds: 0, due: "", bad: "", last: "", off: "", help: "", when: "" })
    signal flipped()
    width: 726; height: Math.max(70, Math.max(says.height, times.height) + 18); radius: 14; color: area.pressed ? T.pressed : T.panel
    Rectangle {
        visible: row.ticks; opacity: row.j.off ? T.faint : 1; x: 20; anchors.verticalCenter: parent.verticalCenter; width: 28; height: 28; radius: 6; color: row.on ? T.ok : "transparent"; border.width: row.on ? 0 : 2; border.color: T.muted
        Image { visible: row.on; anchors.centerIn: parent; width: 20; height: 20; source: T.lit ? "icons/check.png" : "icons/check-d.png"; smooth: true; mipmap: true }
    }
    Image { visible: !row.ticks; x: 21; anchors.verticalCenter: parent.verticalCenter; width: 26; height: 26; source: row.j.icon ? T.icon(row.j.icon) : ""; smooth: true; mipmap: true }
    readonly property string state1: j.off || j.bad || (j.due ? "Due: " + j.due : j.busy ? j.last : "")     // only what needs attention
    Column {
        id: says
        x: 68; anchors.verticalCenter: parent.verticalCenter; width: 444
        Txt { width: parent.width; bold: 600; text: row.j.name }
        Txt { width: parent.width; size: 19; color: T.muted; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: row.j.help || "" }
        Txt { visible: text !== ""; width: parent.width; size: 19; color: row.j.bad ? T.bad : row.j.off ? T.muted : T.hot; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: row.state1 }
    }
    Column {
        id: times
        anchors.right: parent.right; anchors.rightMargin: 46; anchors.verticalCenter: parent.verticalCenter; width: 150
        Txt { width: parent.width; horizontalAlignment: Text.AlignRight; size: 20; bold: 600; color: T.timeTint; text: jobs.lasts(row.j.seconds) }
        Txt { visible: text !== "" && !row.j.bad; width: parent.width; horizontalAlignment: Text.AlignRight; size: 18; wrapMode: Text.WordWrap; elide: Text.ElideNone; color: row.j.good ? T.ok : T.muted; text: row.j.when || "" }
    }
    Image { anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; width: 24; height: 24; source: T.icon("chevron-right-m"); smooth: true; mipmap: true }
    MouseArea { id: area; anchors.fill: parent; onClicked: if (row.o) jobs.show(row.o) }
    MouseArea { visible: row.ticks; width: 64; height: parent.height; onClicked: if (!row.j.off) row.flipped() }
}
