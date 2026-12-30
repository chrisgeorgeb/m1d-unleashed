import QtQuick 2.12

// Print Setup: which toolhead prints one colour of the file. The colour of the file stays above the
// seven toolheads, so that both can be compared
Rectangle {
    id: pick
    property var setup: null
    property int file: 0            // the number of the colour in the file
    readonly property int now: setup && visible ? setup.map[file] : -1
    readonly property color wanted: setup && visible ? setup.colourOf(file) : "#000000"
    readonly property string type: setup && visible ? setup.typeOf(file) : ""
    readonly property real need: setup && visible ? setup.needOf(file) : 0
    readonly property bool fixed: setup && visible ? setup.fixed : false
    readonly property var problem: setup && visible ? setup.problemOf(now) : null
    // A touch marks a toolhead. The map changes only with the button, so that a touch by mistake does nothing
    property int chosen: -1
    readonly property int other: setup && visible && chosen >= 0 && chosen !== now ? setup.usedBy(chosen) : -1
    readonly property bool moved: chosen >= 0 && chosen !== now
    readonly property int level: !setup || !visible ? 0 : !moved ? setup.matchOf(file, now).level : Math.max(setup.matchOf(file, chosen).level, other >= 0 ? setup.matchOf(other, now).level : 0)
    function show(i) { file = i; chosen = setup.map[i]; visible = true }
    visible: false; color: T.bg
    MouseArea { anchors.fill: parent }
    Item {
        x: 12; y: 12; width: 830; height: 456
        Title { text: "Choose the Toolhead" }
        Row {
            anchors.right: parent.right; spacing: 8
            Btn { kind: "cancel"; label: pick.fixed ? "Close" : "Cancel"; onTapped: pick.visible = false }
            Btn { visible: !pick.fixed; kind: "main"; width: 130; enabled: pick.moved; label: pick.other >= 0 ? "Swap" : "Choose"; onTapped: { pick.visible = false; pick.setup.pickMap(pick.file, pick.chosen) } }
        }
        Rectangle {
            y: 80; width: 830; height: 96; radius: 14; color: T.panel
            Rectangle { x: 12; y: 12; width: 110; height: 72; radius: 10; color: pick.wanted; border.width: T.hides(pick.wanted) ? 2 : 0; border.color: T.frame }
            Txt { x: 136; y: 8; width: 170; size: 18; color: T.muted; text: "In the file" }
            Txt { x: 136; y: 32; width: 170; size: 23; bold: 600; text: T.colourName(pick.wanted); fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16 }
            Txt { x: 136; y: 61; width: 170; size: 19; text: pick.type + (pick.need > 0 ? "    " + Math.ceil(pick.need) + " g" : "") }
            Rectangle { x: 314; y: 14; width: 2; height: 68; radius: 1; color: T.line }
            // What is wrong with the toolhead that prints this colour now, and the button for it
            Mark { x: 332; anchors.verticalCenter: parent.verticalCenter; width: 32; height: 32; level: pick.level }
            Column {
                x: 378; anchors.verticalCenter: parent.verticalCenter; width: deed.visible ? 290 : 436
                Txt { width: parent.width; size: 20; bold: 600; wrapMode: Text.WordWrap; maximumLineCount: 2; text: T.wide(pick.moved ? T.colourName(pick.wanted) + " prints with T" + pick.chosen + (pick.other >= 0 ? ". " + T.colourName(pick.setup.colourOf(pick.other)) + " prints with T" + pick.now : "") : pick.problem ? pick.problem.title : pick.setup && pick.setup.unsure ? "The toolhead in the file is not known" : "T" + Math.max(0, pick.now) + " matches the file") }
                Txt { visible: text !== ""; width: parent.width; size: 17; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 2; text: pick.moved ? (pick.other >= 0 ? "The two toolheads change places" : "") : pick.problem ? pick.problem.text : "" }
            }
            Btn { id: deed; visible: !pick.moved && !!pick.problem && pick.problem.button !== ""; anchors.right: parent.right; anchors.rightMargin: 12; y: 13; width: 138; size: 20; label: pick.problem ? pick.problem.button : ""; onTapped: { var p = pick.problem; pick.visible = false; pick.setup.act(p) } }
        }
        Txt { x: 2; y: 186; width: 600; height: 28; size: 19; color: T.muted; text: pick.fixed ? "The slicer chose the toolheads. To change them, use the slicer" : "On the printer" }
        Repeater {
            model: 7
            Rectangle {
                id: tile
                readonly property var head: ui.heads[index]
                readonly property int other: pick.setup && pick.visible ? pick.setup.usedBy(index) : -1         // the colour of the file that it prints now
                readonly property string why: pick.setup && pick.visible ? pick.setup.never(pick.file, index) : ""
                readonly property var match: pick.setup && pick.visible ? pick.setup.matchOf(pick.file, index) : ({ level: 0, word: "" })
                // T0 is fixed on its carriage: a line stands between it and the others
                x: index === 0 ? 0 : 20 + index * 116; y: 218; width: index === 0 ? 114 : 110; height: 238; radius: 14
                opacity: why === "" && (!pick.fixed || pick.now === index) ? 1 : T.faint
                color: area.pressed ? T.pressed : T.button; border.width: pick.chosen === index ? 3 : 0; border.color: T.text
                Txt { y: 8; width: parent.width; height: 30; horizontalAlignment: Text.AlignHCenter; size: 22; bold: 600; text: "T" + index }
                LoadMark { head: tile.head; nameY: 23; beside: 27 }
                Spool { x: 24; y: 44; width: 66; opacity: ui.fadeOf(tile.head); full: tile.head.state === 1 || tile.head.state === 2; filament: tile.head.color }
                Txt { x: 4; y: 110; width: parent.width - 8; height: 24; horizontalAlignment: Text.AlignHCenter; size: 19; opacity: ui.dimOf(tile.head); text: tile.head.type + (ui.gramsOf(index) !== "" ? "  " + ui.gramsOf(index) : ""); fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15 }
                Mark { x: (parent.width - width) / 2; y: 142; level: tile.match.level; visible: tile.why === "" }
                Txt { x: 4; y: tile.why === "" ? 170 : 150; width: parent.width - 8; height: tile.why === "" ? 24 : 48; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter; size: 18; text: tile.why || tile.match.word; fontSizeMode: tile.why === "" ? Text.HorizontalFit : Text.FixedSize; minimumPixelSize: 14 }
                // It prints a different colour now: the two change places
                Row {
                    visible: tile.other >= 0 && tile.other !== pick.file && tile.why === "" && !pick.fixed; y: 204; anchors.horizontalCenter: parent.horizontalCenter; spacing: 6
                    Txt { height: 22; size: 17; color: T.muted; text: "Swap" }
                    Rectangle { width: 34; height: 20; y: 1; radius: 5; color: tile.other >= 0 && pick.setup ? pick.setup.colourOf(tile.other) : "#000000"; border.width: 1; border.color: T.frame }
                }
                Txt { visible: pick.now === index; y: 202; width: parent.width; height: 24; horizontalAlignment: Text.AlignHCenter; size: 17; color: T.muted; text: "Now" }
                MouseArea { id: area; anchors.fill: parent; enabled: tile.why === "" && !pick.fixed; onClicked: pick.chosen = index }
            }
        }
        Rectangle { x: 124; y: 228; width: 2; height: 218; radius: 1; color: T.line }
    }
}
