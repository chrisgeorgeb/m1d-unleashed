import QtQuick 2.12

// A line in a list of options: name, what it does, and what it is set to
Rectangle {
    id: line
    property string title: ""
    property string help: ""
    property string value: ""
    property string key: ""         // its name among the changes that wait for the printer
    readonly property string note: key === "" ? "" : ui.changing(key)
    readonly property string why: enabled || !visible || other ? "" : ui.whyNot       // off now, and the reason
    property bool other: false      // off because of another setting on this page: then the reason of ui.whyNot is a wrong one
    property bool toggle: false     // changes at a tap, so no arrow
    readonly property bool flips: toggle && (value === "On" || value === "Off")
    property string act: ""         // for something that is done here and now: a button with this word
    property bool full: false       // the whole explanation, on two lines if necessary
    signal tapped()
    width: 726; height: full ? Math.max(76, words.height + 24) : 76; radius: 14; color: !enabled ? "transparent" : area.pressed ? T.pressed : T.panel; border.width: enabled ? 0 : 2; border.color: T.line
    Column {
        id: words
        x: 18; anchors.verticalCenter: parent.verticalCenter; width: (line.act !== "" ? doit.x : line.flips ? 640 * line.width / 726 : now.x) - 34
        Txt { width: parent.width; bold: 500; color: line.enabled ? T.text : T.muted; text: T.wide(line.title) }
        Txt { visible: text !== ""; width: parent.width; size: 19; wrapMode: line.full ? Text.WordWrap : Text.NoWrap; elide: line.full ? Text.ElideNone : Text.ElideRight; color: line.note !== "" ? T.hot : T.muted; text: T.wide(line.note || (line.why !== "" ? line.full ? line.why.replace(/^Not /, "You cannot change this ") + ". " + line.help : line.why : line.help)) }
    }
    Txt { id: now; visible: !line.flips && line.act === ""; anchors.right: parent.right; anchors.rightMargin: line.toggle ? 18 : 48; height: parent.height; bold: 500; color: T.text; text: line.value }
    Toggle { visible: line.flips; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter; on: line.value === "On"; waits: line.note !== "" }
    Image { visible: !line.toggle && line.act === ""; anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; width: 26; height: 26; source: T.icon("chevron-right-m"); smooth: true; mipmap: true }
    Rectangle {
        id: doit
        visible: line.act !== ""; anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; width: Math.max(120, word.width + 36); height: 50; radius: 12; color: T.button; opacity: line.enabled ? 1 : 0.4
        Txt { id: word; anchors.centerIn: parent; size: 20; bold: 600; text: line.act }
    }
    MouseArea { id: area; anchors.fill: parent; onClicked: line.tapped() }
}
