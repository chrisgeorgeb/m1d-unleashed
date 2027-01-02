import QtQuick 2.12

// A setting with a few choices. Closed, it is one line with the choice that is on. A tap opens it: then each
// choice has its own explanation. choices: [[value, name, what it does, how long it takes], ...]
Rectangle {
    id: pick
    property string title: ""
    property string help: ""
    property var choices: []
    property string value: ""
    property string key: ""         // its name among the changes that wait for the printer
    property var allowed: null      // function(value), for choices that can't be used now
    property string wanted: ""      // the tapped one shows at once, the printer's own takes over a little later
    property bool other: false      // off because of another setting on this page: then the reason of ui.whyNot is a wrong one
    property bool open: false
    signal chosen(string value)
    signal opened()
    readonly property string note: key === "" ? "" : ui.changing(key)
    readonly property string shown: wanted !== "" ? wanted : value
    readonly property string nowName: { for (var i = 0; i < choices.length; i++) if (String(choices[i][0]) === shown) return String(choices[i][1]); return "" }
    readonly property bool explained: { for (var i = 0; i < choices.length; i++) if (choices[i][2]) return true; return false }
    readonly property int longest: { var n = 0; for (var i = 0; i < choices.length; i++) n = Math.max(n, String(choices[i][1]).length); return n }
    readonly property int columns: explained ? 1 : Math.max(1, Math.min(choices.length <= 6 ? choices.length : 5, Math.floor(698 / (Math.max(70, longest * 10 + 58) + 8))))
    onValueChanged: if (value === wanted) wanted = ""
    Timer { id: settle; interval: 5000; onTriggered: pick.wanted = "" }
    width: 726; height: head.height + (open ? grid.height + 14 : 0); radius: 14; color: enabled ? T.panel : "transparent"; border.width: enabled ? 0 : 2; border.color: T.line

    Item {
        id: head
        width: parent.width; height: Math.max(76, words.height + 24)
        Column {
            id: words
            x: 18; anchors.verticalCenter: parent.verticalCenter; width: 640 - now.width
            Txt { width: parent.width; bold: 500; color: pick.enabled ? T.text : T.muted; text: pick.title }
            Txt { visible: text !== ""; width: parent.width; size: 19; wrapMode: Text.WordWrap; elide: Text.ElideNone; color: pick.note !== "" ? T.hot : T.muted; text: pick.note || (!pick.enabled && !pick.other && ui.whyNot !== "" ? ui.whyNot.replace(/^Not /, "You cannot change this ") + ". " + pick.help : pick.help) }
        }
        Txt { id: now; anchors.right: parent.right; anchors.rightMargin: 50; height: parent.height; bold: 500; color: pick.enabled ? T.text : T.muted; text: pick.nowName }
        Image { x: 686; anchors.verticalCenter: parent.verticalCenter; width: 26; height: 26; rotation: pick.open ? 180 : 0; source: T.icon("chevron-down-m"); smooth: true; mipmap: true }
        MouseArea { anchors.fill: parent; onClicked: { pick.open = !pick.open; if (pick.open) pick.opened() } }
    }
    Grid {
        id: grid
        visible: pick.open
        x: 18; y: head.height; columns: pick.columns; spacing: 6
        Repeater {
            model: pick.open ? pick.choices.length : 0
            Rectangle {
                id: item
                readonly property var c: pick.choices[index] || ["", ""]
                readonly property bool on: String(c[0]) === pick.shown
                width: (690 - (pick.columns - 1) * 6) / pick.columns; height: Math.max(66, says.height + 18); radius: 12
                enabled: pick.enabled && (pick.allowed === null || pick.allowed(String(c[0])))
                opacity: enabled ? 1 : 0.55
                color: on || area.pressed ? T.pressed : T.button
                Rectangle {
                    x: 14; anchors.verticalCenter: parent.verticalCenter; width: 26; height: 26; radius: 6; color: item.on ? T.ok : "transparent"; border.width: item.on ? 0 : 2; border.color: T.muted
                    Image { visible: item.on; anchors.centerIn: parent; width: 20; height: 20; source: T.lit ? "icons/check.png" : "icons/check-d.png"; smooth: true; mipmap: true }
                }
                Txt { id: time; anchors.right: parent.right; anchors.rightMargin: 16; height: parent.height; bold: 500; size: 20; color: T.timeTint; text: String(item.c[3] || "") }
                Column {
                    id: says
                    x: 52; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 60 - (time.text !== "" ? time.width + 24 : 0)
                    Txt { width: parent.width; bold: 600; size: 20; text: String(item.c[1]) }
                    Txt { visible: text !== ""; width: parent.width; size: 19; color: T.muted; wrapMode: time.text !== "" ? Text.WordWrap : Text.NoWrap; text: String(item.c[2] || "") }
                }
                MouseArea { id: area; anchors.fill: parent; onClicked: if (!item.on) { if (pick.key === "") { pick.wanted = String(item.c[0]); settle.restart() } pick.chosen(String(item.c[0])) } }
            }
        }
    }
}
