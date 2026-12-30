import QtQuick 2.12

// The keyboard of the console: capitals, numbers and the signs of commands, with suggestions
Rectangle {
    id: board
    property string text: ""
    property int mode: 0            // 0 capitals, 1 small letters, 2 signs
    property var help: ({})         // the printer's commands, with what they do
    property var recent: []
    signal sends(string text)
    readonly property var sets: [["1234567890", "QWERTYUIOP", "ASDFGHJKL_", "ZXCVBNM=."], ["1234567890", "qwertyuiop", "asdfghjkl_", "zxcvbnm=."], ["1234567890", "+*/\\()[]%#", "\"':;,<>!?_", "{}@&$|~=."]]
    readonly property var names: Object.keys(help).sort(function(a, b) { return a.length - b.length || (a < b ? -1 : 1) })
    readonly property var ideas: {
        var t = text.replace(/^\s+/, ""), out = [], up = t.toUpperCase()
        if (t === "") return ["G28", "M114", "M105"]
        function add(x) { if (out.length < 3 && x !== t.trim() && out.indexOf(x) < 0) out.push(x) }
        recent.forEach(function(x) { if (x.toUpperCase().indexOf(up) === 0) add(x) })
        if (t.indexOf(" ") < 0) { names.forEach(function(x) { if (x.indexOf(up) === 0) add(x) }); names.forEach(function(x) { if (up.length > 2 && x.indexOf(up) > 0) add(x) }) }
        return out
    }
    readonly property string says: help[text.trim().split(" ")[0].toUpperCase()] || ""
    function show(t) { text = t; mode = 0; visible = true }
    visible: false; color: T.bg
    MouseArea { anchors.fill: parent }
    Btn { x: 8; y: 8; width: 70; icon: "chevron-left"; onTapped: board.visible = false }
    Rectangle {
        x: 86; y: 8; width: 624; height: 70; radius: 12; color: T.hollow; border.width: 2; border.color: T.text
        Txt { id: typed; x: 16; y: board.says !== "" ? 4 : 0; width: Math.min(implicitWidth, 584); height: board.says !== "" ? 38 : 70; size: 22; bold: 600; elide: Text.ElideLeft; text: board.text }
        Rectangle { x: typed.x + typed.width + 2; y: typed.y + typed.height / 2 - 14; width: 2; height: 28; color: T.text }
        Txt { visible: board.says !== ""; x: 16; y: 40; width: 592; height: 26; size: 18; color: T.muted; text: board.says }
    }
    Btn { x: 718; y: 8; width: 128; kind: "main"; label: "Send"; enabled: board.text.trim() !== ""; onTapped: { var t = board.text.trim(); board.visible = false; board.sends(t) } }
    Repeater {
        model: 4
        Row {
            readonly property string keys: board.sets[board.mode][index]
            readonly property int line: index
            x: 8; y: 86 + index * 78; spacing: 6
            Repeater {
                model: keys.length
                Btn { readonly property string k: keys.charAt(index); typed: true; width: 78; size: 24; label: k; onTapped: if (board.text.length < 160) board.text += k }
            }
            Btn { typed: true; visible: line === 3; width: 78; icon: "delete"; onTapped: board.text = board.text.slice(0, -1) }
        }
    }
    Row {
        x: 8; y: 398; spacing: 6
        Btn { typed: true; width: 118; label: "Space"; onTapped: if (board.text !== "") board.text += " " }
        Btn { width: 78; size: 20; label: ["abc", "#+", "ABC"][board.mode]; onTapped: board.mode = (board.mode + 1) % 3 }
        Btn { typed: true; width: 78; size: 24; label: "-"; onTapped: board.text += "-" }
        Repeater {
            model: 3
            Btn {
                readonly property string idea: board.ideas[index] || ""
                visible: idea !== ""; width: 178; label: ""; onTapped: board.text = idea
                Txt { x: 8; width: 162; height: 70; horizontalAlignment: Text.AlignHCenter; size: 19; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 14; text: parent.idea }
            }
        }
    }
}
