import QtQuick 2.12

// The print head of the large animations, with the cover of the M1D. lit: 0 rests, 1 works. k: its size
Item {
    id: head
    property bool docked: false     // in its dock: the cover stays on the carriage
    property bool empty: false      // the carriage without a head: the cover alone
    property real k: 1
    property real lit: 0
    property bool heats: false      // a picture about heat. In the others the nozzle is orange only if it is hot on the printer
    readonly property real glow: heats || ui.headHot ? lit : 0
    readonly property string name: docked ? "tool" : "head"
    width: 76 * k; height: 124 * k
    Pic { pic: head.name + (head.empty ? "-empty" : ""); width: parent.width; height: parent.height; visible: head.glow < 1 || head.empty }
    Pic { pic: head.name + "-on"; width: parent.width; height: parent.height; opacity: head.glow; visible: head.glow > 0 && !head.empty }
}
