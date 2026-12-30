import QtQuick 2.12

// A line in a list of settings with all its choices as buttons: [[value, name, what it does], ...]
Rectangle {
    id: line
    property string title: ""
    property string help: ""
    property var choices: []
    property string value: ""
    property string key: ""         // its name among the changes that wait for the printer
    readonly property string note: key === "" ? "" : ui.changing(key)
    property string wanted: ""      // the tapped one shows at once, the printer's own takes over a little later
    property var allowed: null      // function(value), for choices that can't be used now
    signal chosen(string value)
    readonly property string shown: wanted !== "" ? wanted : value
    readonly property int longest: { var n = 0; for (var i = 0; i < choices.length; i++) n = Math.max(n, String(choices[i][1]).length); return n }
    // Words that need two lines have less width, so that three choices do not leave a hole
    readonly property bool tight: fits < choices.length && choices.length === 3
    readonly property int columns: tight ? 3 : fits
    readonly property int fits: Math.max(1, Math.min(choices.length <= 6 ? choices.length : 5, Math.floor(698 / (Math.max(70, longest * 10 + 58) + 8))))
    readonly property string detail: { for (var i = 0; i < choices.length; i++) if (String(choices[i][0]) === shown && choices[i][2]) return choices[i][2]; return help }
    onValueChanged: if (value === wanted) wanted = ""
    Timer { id: settle; interval: 5000; onTriggered: line.wanted = "" }
    width: 726; height: 78 + grid.height + 14; radius: 14; color: T.panel; border.width: enabled ? 0 : 2; border.color: T.line
    Txt { x: 18; y: 12; width: 690; bold: 500; text: line.title }
    Txt { x: 18; y: 42; width: 690; size: 19; color: line.note !== "" ? T.hot : T.muted; text: line.note || line.detail }
    Txt { visible: !line.enabled; anchors.right: parent.right; anchors.rightMargin: 18; y: 13; size: 18; color: T.muted; text: ui.whyNot }
    Grid {
        id: grid
        x: 18; y: 78; columns: line.columns; spacing: 8
        Repeater {
            model: line.choices.length
            Btn {
                readonly property var c: line.choices[index] || ["", ""]
                width: (690 - (line.columns - 1) * 8) / line.columns; height: 70; size: line.tight ? 18 : 20; label: String(c[1]); on: String(c[0]) === line.shown; check: on
                enabled: line.allowed === null || line.allowed(String(c[0]))
                onTapped: if (!on) { if (line.key === "") { line.wanted = String(c[0]); settle.restart() } line.chosen(String(c[0])) }
            }
        }
    }
}
