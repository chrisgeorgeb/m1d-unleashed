import QtQuick 2.12

// The makes or the types that the owner added: a new name, another load temperature, or away. It lies on Edit
Item {
    id: page
    property var owner: null
    property string which: "maker"      // or type
    readonly property bool makes: which === "maker"
    readonly property var list: makes ? ui.ownMakers : ui.kinds.own.map(function(o) { return o.name })
    onListChanged: if (visible && !list.length) owner.choosing = which
    function edit(name) {
        if (!makes) { owner.newType(name); return }
        ui.keys.show("Name of the make", function(t) {
            var n = ui.cleanMaker(t)
            if (n === "" || n === name) return
            if (ui.makeNamed(n, page.owner.sovols) !== n || page.list.indexOf(n) >= 0) { ui.tell(n + " is in the list already"); return }
            ui.kinds.renameMaker(name, n)
            if (page.owner.is.maker === name) page.owner.put("maker", n)
        }, { hint: "Type the name", go: "Save", least: 2, most: 20, caps: false, text: name })
    }
    function away(name) {
        var used = makes ? [] : ui.kinds.usedBy(name)
        if (used.length) { ask.show(name + " is in use", "It is the type of " + T.names(used) + ". Change that first.", "OK"); return }
        ask.sure("Remove " + name + "?", makes ? "It goes out of the list. A toolhead or a filament that has this make keeps it." : "It goes out of the list. You can add it again.", "Remove", "Cancel", function() { if (page.makes) ui.kinds.dropMaker(name); else ui.kinds.drop(name) })
    }
    Head { title: page.makes ? "Your Makes" : "Your Types"; note: page.makes ? "The makes that you added" : "The types that you added"; back: function() { page.owner.choosing = page.which } }
    Scroll {
        y: 80; width: 740; height: 376; length: rows.height
        Column {
            id: rows; spacing: 8; width: 726
            Repeater {
                model: page.list.length
                Rectangle {
                    readonly property string name: page.list[index] || ""
                    readonly property var o: page.makes ? null : ui.kinds.ownOf(name)
                    width: 726; height: 86; radius: 14; color: T.panel
                    Txt { x: 18; y: page.makes ? 0 : 14; width: 500; height: page.makes ? 86 : 32; size: 22; bold: 600; text: parent.name }
                    Txt { visible: !page.makes; x: 18; y: 46; width: 500; height: 26; size: 19; color: T.muted; text: parent.o ? "Loads at " + parent.o.heat + "\u00b0" : "" }
                    Row {
                        anchors.right: parent.right; anchors.rightMargin: 8; y: 8; spacing: 8
                        Btn { width: 86; icon: "pencil"; onTapped: page.edit(name) }
                        Btn { width: 86; icon: "trash-2"; onTapped: page.away(name) }
                    }
                }
            }
        }
    }
}
