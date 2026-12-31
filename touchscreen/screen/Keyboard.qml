import QtQuick 2.12

// Letters, for the Wi-Fi password and for a name of the owner
Rectangle {
    id: board
    property string title: ""
    property string text: ""
    property var action: null
    property string hint: ""
    property string go: ""
    property int least: 1
    property int most: 63
    property int mode: 0            // 0 letters, 1 numbers, 2 signs
    property bool big: false
    property bool lock: false       // capitals stay on
    readonly property var sets: [["qwertyuiop", "asdfghjkl", "zxcvbnm"], ["1234567890", "-/:;()$&@", "\".,?!'_"], ["[]{}#%^*+=", "\\|~<>\u20ac\u00a3\u00a5`", "\".,?!'_"]]
    function show(t, f, o) { o = o || { hint: "Password", go: "Connect", least: 8, most: 63 }; hint = o.hint; go = o.go; least = o.least; most = o.most; title = t; text = o.text || ""; mode = 0; big = o.caps === true; lock = false; action = f; visible = true }
    function key(k) { if (text.length < most) text += k; if (big && !lock) big = false }
    function done() { var t = text; visible = false; text = ""; if (action) action(t) }
    visible: false; color: T.bg
    MouseArea { anchors.fill: parent }
    Btn { x: 12; y: 12; width: 70; icon: "chevron-left"; onTapped: { board.text = ""; board.visible = false } }
    Txt { x: 98; y: 8; width: 560; height: 30; size: 19; color: T.muted; text: board.title }
    Rectangle { x: 98; y: 40; width: 560; height: 44; radius: 10; color: T.panel
        Txt { x: 14; width: 532; height: 44; size: 22; elide: Text.ElideLeft; color: board.text === "" ? T.muted : T.text; text: board.text === "" ? board.hint : board.text } }
    Btn { x: 670; y: 12; width: 172; height: 72; kind: "main"; label: board.go; enabled: board.text.trim().length >= board.least; onTapped: board.done() }
    Column {
        x: 8; y: 100; spacing: 8
        Repeater {
            model: 3
            Row {
                readonly property int line: index
                readonly property string keys: board.sets[board.mode][line]
                spacing: 6; x: line === 1 ? 42 : 0
                Btn { visible: line === 2; width: 118; height: 86; size: 20; on: board.mode === 0 && board.big; label: board.mode === 0 ? (board.lock ? "CAPS" : "Shift") : board.mode === 1 ? "#+=" : "123"
                    onTapped: { if (board.mode === 1) board.mode = 2; else if (board.mode === 2) board.mode = 1; else if (!board.big) board.big = true; else if (!board.lock) board.lock = true; else board.big = board.lock = false } }
                Repeater {
                    model: keys.length
                    Btn { readonly property string k: { var c = keys.charAt(index); return board.big && board.mode === 0 ? c.toUpperCase() : c } typed: true; width: 78; height: 86; size: 28; label: k; onTapped: board.key(k) }
                }
                Btn { typed: true; visible: line === 2; width: 118; height: 86; icon: "delete"; onTapped: board.text = board.text.slice(0, -1) }
            }
        }
        Row {
            spacing: 6
            Btn { width: 160; height: 80; label: board.mode === 0 ? "123" : "ABC"; onTapped: board.mode = board.mode === 0 ? 1 : 0 }
            Btn { typed: true; width: 672; height: 80; label: "Space"; onTapped: board.key(" ") }
        }
    }
}
