import QtQuick 2.12

// Find a name in a long list: the list gets shorter with each letter. If there is no such name, it can be added
Rectangle {
    id: finder
    property string title: ""
    property string word: ""            // Make or Type, for the button that adds
    property var names: []
    property string now: ""
    property string text: ""
    property var chosen: null
    property var added: null
    property bool digits: false
    readonly property var found: {
        var t = text.trim().toLowerCase(), p = t.replace(/[^a-z0-9+]/g, "")
        if (p === "") return names
        var l = []
        names.forEach(function(n, i) {
            var a = String(n).toLowerCase(), b = a.replace(/[^a-z0-9+]/g, "")
            var r = b.indexOf(p) === 0 ? 0 : a.split(/[ -]/).some(function(w) { return w.indexOf(p) === 0 }) ? 1 : b.indexOf(p) > 0 ? 2 : -1
            if (r >= 0) l.push([r, i, n])
        })
        return l.sort(function(a, b) { return a[0] - b[0] || a[1] - b[1] }).map(function(x) { return x[2] })
    }
    readonly property string fresh: ui.cleanMaker(text)
    readonly property bool none: found.length === 0
    function show(t, w, list, value, pick, add) { title = t; word = w; names = list; now = value; chosen = pick; added = add; text = ""; digits = false; grid.contentY = 0; visible = true }
    function key(k) { if (text.length < 20) text += k; grid.contentY = 0 }
    function close() { visible = false; text = "" }
    visible: false; color: T.bg
    MouseArea { anchors.fill: parent }
    Btn { x: 12; y: 10; width: 70; icon: "chevron-left"; onTapped: finder.close() }
    Rectangle {
        x: 92; y: 10; width: 750; height: 70; radius: 12; color: T.panel; border.width: 2; border.color: T.line
        Image { x: 18; anchors.verticalCenter: parent.verticalCenter; width: 28; height: 28; source: T.icon("search"); smooth: true; mipmap: true }
        Txt { x: 60; width: 600; height: 70; size: 26; bold: 600; color: finder.text === "" ? T.muted : T.text; text: finder.text === "" ? finder.title : finder.text }
        Rectangle { visible: !ui.dark; x: 60 + (finder.text === "" ? -6 : ruler.width + 4); y: 18; width: 3; height: 34; color: T.text }
        Txt { id: ruler; visible: true; opacity: 0; size: 26; bold: 600; elide: Text.ElideNone; text: finder.text.replace(/ $/, "\u00a0") }
        Btn { visible: finder.text !== ""; anchors.right: parent.right; anchors.rightMargin: 6; y: 6; width: 58; height: 58; icon: "x"; onTapped: finder.text = "" }
    }
    GridView {
        id: grid
        visible: !finder.none
        x: 12; y: 90; width: 836; height: 136; clip: true; cellWidth: 278.6; cellHeight: 68
        model: finder.visible ? finder.found : []
        delegate: Item {
            width: grid.cellWidth; height: 68
            readonly property bool on: modelData === finder.now
            Btn { width: 272; height: 60; label: modelData; on: parent.on; check: on; onTapped: { var f = finder.chosen; finder.close(); f(modelData) } }
        }
    }
    Rectangle { visible: grid.visible && grid.contentHeight > grid.height; x: 847; width: 5; radius: 3; color: T.line; y: 90 + grid.visibleArea.yPosition * grid.height; height: grid.visibleArea.heightRatio * grid.height }
    Item {
        visible: finder.none; x: 12; y: 90; width: 830; height: 128
        Txt { y: 4; width: 830; height: 34; horizontalAlignment: Text.AlignHCenter; color: T.muted; text: "\"" + finder.text.trim() + "\" is not in the list" }
        Btn { x: 215; y: 46; width: 400; height: 72; kind: "main"; icon: "plus"; enabled: finder.fresh.length >= 2; label: "Add " + (finder.fresh || finder.word); onTapped: { var f = finder.added, n = finder.fresh; finder.close(); f(n) } }
    }
    Column {
        x: 8; y: 234; spacing: 6
        Repeater {
            model: finder.digits ? ["1234567890", "+-.", ""] : ["qwertyuiop", "asdfghjkl", "zxcvbnm"]
            Row {
                readonly property int line: index
                readonly property string keys: modelData
                spacing: 6; x: line === 1 ? 42 : 0
                Item { visible: line === 2; width: 78; height: 54 }
                Repeater { model: keys.length; Btn { readonly property string k: keys.charAt(index); typed: true; width: 78; height: 54; size: 26; label: k.toUpperCase(); onTapped: finder.key(finder.text === "" || / $/.test(finder.text) ? k.toUpperCase() : k) } }
                Btn { typed: true; visible: line === 2; width: 162; height: 54; icon: "delete"; enabled: finder.text !== ""; onTapped: finder.text = finder.text.slice(0, -1) }
            }
        }
        Row {
            spacing: 6
            Btn { width: 162; height: 54; label: finder.digits ? "ABC" : "123"; onTapped: finder.digits = !finder.digits }
            Btn { typed: true; width: 670; height: 54; label: "Space"; onTapped: finder.key(" ") }
        }
    }
}
