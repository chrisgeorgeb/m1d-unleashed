import QtQuick 2.12

// What happens with a head now, or a head that ran out. LoadMark.qml shows loaded and not loaded, without words
Rectangle {
    property var head: ({})
    property bool printing: false
    property string doing: ""       // Loading, Unloading or Waiting, in place of the rest
    readonly property int s: head.state
    readonly property bool needed: doing !== "" || printing || s === 3 || (s === 4 && ui.settling)     // no words for a head that nobody checked
    visible: needed
    height: 34
    radius: 8
    color: (doing === "Waiting" || doing === "Next") ? T.button : printing || doing !== "" ? T.main : s === 2 ? T.okBack : s === 1 || s === 3 ? T.warnBack : "transparent"
    Txt {
        anchors.fill: parent
        horizontalAlignment: Text.AlignHCenter
        size: 18
        bold: parent.printing || parent.doing !== "" || (parent.s > 0 && parent.s < 4) ? 600 : 400
        color: (parent.doing === "Waiting" || parent.doing === "Next") ? T.text : parent.printing || parent.doing !== "" ? T.mainText : parent.s === 2 ? T.okText : parent.s === 1 || parent.s === 3 ? T.warnText : T.text
        text: parent.doing !== "" ? parent.doing : parent.printing ? "Printing" : ["Empty", "Not loaded", "Loaded", "Ran out", "Starting"][parent.s] || ""
    }
}
