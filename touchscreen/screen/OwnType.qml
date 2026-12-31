import QtQuick 2.12

// A type that is not in the list: its name, and the one value that the printer needs, the nozzle temperature for a load and an unload.
// A print takes its temperatures from the slicer. It lies on Edit
Item {
    id: page
    property var owner: null
    property string old: ""             // the name before, "" for a new one
    property string name: ""
    property int heat: 0                // 0: not chosen yet
    property bool typed: false          // the owner chose it, so another name does not change it
    readonly property bool ready: name !== "" && heat > 0 && !(old === name && (ui.kinds.ownOf(old) || {}).heat === heat)
    function open(from, word) { old = from; name = from || word || ""; typed = from !== ""; heat = from !== "" ? (ui.kinds.ownOf(from) || {}).heat || 0 : usual(word || "") }
    function usual(word) { var g = ui.kinds.guess(word); return g !== "" ? ui.kinds.warmOf(g) : 0 }
    function write() {
        ui.keys.show("Name of the type", function(t) { var n = ui.cleanMaker(t); if (n === "") return; page.name = n; if (!page.typed) page.heat = page.usual(n) }, { hint: "Type the name", go: "Use this", least: 2, most: 20, caps: true, text: name })
    }
    function askHeat() {
        ui.askLoadHeat(heat, function(v) {
            if (v < ui.kinds.coldest) { ui.tell("The lowest load temperature is " + ui.kinds.coldest + "\u00b0"); return }
            page.heat = v; page.typed = true
        })
    }
    function save() {
        var there = ui.kinds.find(ui.kinds.list("Generic"), name)
        if (there !== "" && ui.kinds.plain(there) !== ui.kinds.plain(old)) { ui.tell(there + " is in the list already"); return }
        // A toolhead that has it keeps the type that Sovol's program was told
        var o = old !== "" ? ui.kinds.ownOf(old) : null, like = o && ui.kinds.usedBy(old).length ? o.like : ui.kinds.nearest(name, heat)
        ui.kinds.change(old, name, like, heat)
        if (old === "" || owner.is.type === old) owner.put("type", name)
        owner.choosing = old === "" ? "" : "ownType"
    }
    Head { title: page.old === "" ? "Add Type" : "Edit Type"; back: function() { page.owner.choosing = page.old === "" ? "type" : "ownType" } }
    Btn { anchors.right: parent.right; width: 160; kind: "main"; idle: !page.ready; label: "Save"; onTapped: page.save() }
    Column {
        y: 80; spacing: 8
        Repeater {
            model: [["Name", page.name || "Enter a name"], ["Load Temperature", page.heat > 0 ? page.heat + "\u00b0" : "Enter a temperature"]]
            Btn {
                width: 738; height: 84; kind: "tile"; label: modelData[0]; onTapped: if (index === 0) page.write(); else page.askHeat()
                Row {
                    anchors.right: parent.right; anchors.rightMargin: 14; height: parent.height; spacing: 10
                    Txt { height: parent.height; color: T.muted; text: modelData[1] }
                    Image { anchors.verticalCenter: parent.verticalCenter; width: 26; height: 26; source: T.icon("chevron-right-m"); smooth: true; mipmap: true }
                }
            }
        }
        Rectangle {
width: 738; height: 108; radius: 14; color: T.panel
            Image { x: 18; anchors.verticalCenter: parent.verticalCenter; width: 40; height: 40; source: "icons/thermometer" + (T.lit ? "-od" : "-o") + ".png"; smooth: true; mipmap: true }
            Txt { x: 76; y: 18; width: 640; height: 34; size: 22; bold: 600; text: "For loads and unloads only" }
            Txt { x: 76; y: 54; width: 640; height: 28; size: 19; color: T.muted; text: "A print uses the temperatures from the slicer" }
        }
    }
}
