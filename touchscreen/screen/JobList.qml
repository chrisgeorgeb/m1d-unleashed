import QtQuick 2.12

// Every toolhead of a load or an unload, with its state, its time and its filament
Column {
    id: list
    property var job: null
    property int wide: 252
    Repeater {
        model: list.job ? list.job.heads.length : 0
        Item {
            id: row
            readonly property var all: list.job
            readonly property int n: all.heads[index] === undefined ? 0 : all.heads[index]
            readonly property bool past: all.good.indexOf(n) >= 0
            readonly property bool fault: all.bad[n] !== undefined
            // A person must still pull its filament out
            readonly property bool you: past && all.pulls.indexOf(n) >= 0
            readonly property bool push: all.on && n === 0 && ui.pushLast       // it loads after the others, with a push by the person
            readonly property bool busy: all.on && all.now === n && !fault
            readonly property bool feeds: all.on && !past && !fault && ui.doingTo(n) === "Feeding"        // it moves while the toolhead before it works
            readonly property color c: ui.heads[n].color || T.line
            width: list.wide; height: Math.min(44, 220 / all.heads.length)
            Image { visible: row.fault || (row.past && !row.you); y: (row.height - 24) / 2; width: 24; height: 24; source: row.fault ? T.icon("x") : T.okIcon; smooth: true; mipmap: true }
            Rectangle { visible: !row.fault && (!row.past || row.you); x: 3; y: (row.height - 18) / 2; width: 18; height: 18; radius: 9; color: row.you ? T.push : row.busy ? T.hot : "transparent"; border.width: 2; border.color: row.you || row.push ? T.push : row.busy ? T.hot : T.line }
            Txt { x: 34; width: 110; height: row.height; bold: row.busy || row.fault ? 600 : 400; color: row.busy || row.fault ? T.text : T.muted; text: "Toolhead " + row.n }
            Txt { x: 134; width: list.wide - 166; height: row.height; size: 18; horizontalAlignment: Text.AlignRight; color: row.fault ? T.bad : row.you || row.push ? T.push : row.busy ? T.hot : row.feeds ? T.muted : T.timeTint
                text: row.fault ? "Problem" : row.you ? "Pull out" : row.push ? "Push in" : row.past && row.all.took[row.n] > 0 ? T.shortTime(row.all.took[row.n]) : row.feeds ? "Feeding" : "" }
            Spool { x: list.wide - 26; y: (row.height - height) / 2; width: 28; filament: row.c }      // no circle: that is the sign of the state
        }
    }
}
