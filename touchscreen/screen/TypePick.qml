import QtQuick 2.12

// The filament types in groups: a group at the left, its types at the right
Item {
    id: page
    property var choices: []
    property string now: ""
    property string picked: ""          // the group that was touched, "" for the one with the type of now
    signal chosen(string value)
    readonly property var groups: ui.kinds.groups.concat(["Your Types"]).filter(function(g) { return page.choices.some(function(t) { return ui.kinds.groupOf(t) === g }) })
    readonly property string group: groups.indexOf(picked) >= 0 ? picked : now !== "" && groups.indexOf(ui.kinds.groupOf(now)) >= 0 ? ui.kinds.groupOf(now) : groups[0] || ""
    readonly property var shown: choices.filter(function(t) { return ui.kinds.groupOf(t) === page.group })
    property bool open: true            // false when the page of the toolhead shows: then it forgets the group
    onOpenChanged: if (!open) picked = ""
    // Two columns, so that each one is large enough for a finger
    readonly property int lines: Math.max(1, Math.ceil(groups.length / 2))
    Grid {
        columns: 2; spacing: 8
        Repeater {
            model: page.groups
            Btn { width: 132; height: Math.min(120, (376 - (page.lines - 1) * 8) / page.lines); kind: "tile"; size: 20; label: modelData.replace(" and ", "\nand "); on: modelData === page.group; onTapped: page.picked = modelData }
        }
    }
    Rectangle {
        x: 282; width: 456; height: 376; radius: 14; color: T.panel
        Scroll {
            x: 10; y: 10; width: 442; height: 356; length: grid.height
            Grid {
                id: grid; columns: 2; spacing: 8
                Repeater {
                    model: page.shown
                    Btn { readonly property bool mine: String(modelData).toLowerCase() === page.now.toLowerCase(); width: 211; height: 70; label: modelData; on: mine; check: mine; onTapped: page.chosen(modelData) }
                }
            }
        }
    }
}
