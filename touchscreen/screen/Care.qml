import QtQuick 2.12

// Maintenance jobs, the nearest to due first
Item {
    id: page
    Head { title: "Maintenance"; back: ui.back }
    Btn { visible: ui.hasCold; x: 330; icon: "nozzle"; label: "Cold Pull"; onTapped: ui.open("coldpull") }
    Txt {
        anchors.right: parent.right; height: 70; color: T.muted
        text: typeof ui.care.hours_printed !== "number" ? "" : Math.round(ui.care.hours_printed) + " hours printed" + (ui.care.history_read === false ? " so far" : "")
    }
    ListView {
        y: 80; width: 738; height: 376; spacing: 8; clip: true; boundsBehavior: Flickable.StopAtBounds
        // By number, so that new figures each second don't move the list
        model: ui.careJobs.length
        delegate: Rectangle {
            readonly property var j: (ui.careJobs[index] || {}).job || ({})
            readonly property bool due: j.state === "due" && !j.postponed
            readonly property bool near: j.state === "soon" || j.state === "due"
            width: 738; height: due ? 112 : 78; radius: 14; color: tap.pressed ? T.pressed : T.panel; opacity: j.state === "off" ? 0.6 : 1; border.width: due ? 2 : 0; border.color: T.hot
            Txt { x: 18; y: due ? 14 : 12; width: due ? 670 : 672 - left.width; size: due ? 22 : 20; bold: 600; text: T.tools(T.wide(j.title)) }
            Txt { id: left; visible: !due; anchors.right: parent.right; anchors.rightMargin: 48; y: 12; size: 19; bold: 500; color: near ? T.hot : j.state === "off" ? T.muted : T.timeTint; text: ui.careLeft(j) }
            Txt { visible: due; x: 18; y: 44; width: 660; bold: 500; size: 20; color: T.hot; text: ui.careLeft(j) }
            Txt { visible: due; x: 18; y: 74; width: 660; size: 19; color: T.muted; text: "Touch here to see how to do it" }
            Rectangle {
                visible: j.state !== "off" && !due; x: 18; y: 54; width: 702; height: 8; radius: 4; color: T.line
                Rectangle { height: 8; radius: 4; width: parent.width * Math.min(100, j.percent_used || 0) / 100; color: near ? T.hot : T.ok }
            }
            Image { anchors.right: parent.right; anchors.rightMargin: 14; y: due ? 43 : 11; width: 26; height: 26; source: T.icon("chevron-right-m"); smooth: true; mipmap: true }
            MouseArea { id: tap; anchors.fill: parent; onClicked: { ui.careJob = ui.careJobs[index].id; ui.open("job") } }
        }
    }
}
