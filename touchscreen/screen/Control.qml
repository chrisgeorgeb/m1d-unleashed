import QtQuick 2.12

Item {
    id: page
    readonly property bool idle: !ui.ready || ui.phase !== "printing"     // the pages open while the printer starts, too
    readonly property var w: ui.work
    readonly property bool homing: ui.homesNow
    readonly property int warm: ui.hotNow("hotbed", ui.bed.target)
    readonly property bool closed: ui.hasChamber && !ui.printing       // the chamber takes the place of the speed when nothing prints
    readonly property int box: ui.hotNow("hotbox", ui.chamber.target_temp || 0)

    Title { text: "Control"; note: ui.moveJob ? ui.homesNow ? "Homing" : ui.moveWork.title.length < 18 ? T.wide(ui.moveWork.title) : "Operating" : ui.notReady !== "" ? ui.silent ? "No answer" : ui.notReady.replace("The printer is starting", "Starting").replace("The printer has stopped", "Stopped") : ui.printing ? ui.paused ? "Print is paused" : "Printing" : ""; noteColor: T.hot }
    Btn {
        x: ui.showQuiet ? 188 : 374; width: 170; icon: "house"; label: ui.homesNow ? "Homing" : "Home axes"; size: 20; kind: ui.homed || !enabled ? "plain" : "main"
        enabled: ui.canHome; onTapped: ui.run("G28", "Homing", 600)
    }
    Repeater {
        model: 2
        Rectangle {
            readonly property bool lamp: index === 0
            readonly property bool on: lamp ? ui.light : ui.quiet
            visible: lamp || ui.showQuiet
            x: lamp ? (ui.showQuiet ? 368 : 554) : 554; width: lamp && ui.showQuiet ? 176 : 184; height: 70; radius: 12; color: flip.pressed ? T.pressed : T.panel; border.width: on ? 1.5 : 0; border.color: T.ok
            Image { x: 12; y: 22; width: 26; height: 26; source: on ? "icons/" + (lamp ? "lightbulb" : "moon") + (T.lit ? "-gd" : "-g") + ".png" : T.icon(lamp ? "lightbulb" : "moon", ""); smooth: true; mipmap: true }
            Txt { x: 45; height: 70; bold: 600; size: 20; text: parent.lamp ? "Light" : "Quiet" }
            Toggle { anchors.right: parent.right; anchors.rightMargin: 10; y: (70 - height) / 2; small: true; on: parent.on }
            MouseArea { id: flip; anchors.fill: parent; enabled: ui.ready; onClicked: parent.lamp ? ui.setLight(!ui.light) : ui.setQuiet(!ui.quiet) }
        }
    }
    // Three doors: the toolheads, the axes and the fans
    Rectangle {
        id: heads
        // The toolhead in use. In a head change there is none for a moment: the last one stays
        property int now: 0
        readonly property int used: ui.activeHead
        onUsedChanged: if (used >= 0) now = used
        Component.onCompleted: if (used >= 0) now = used
        y: 80; width: 239.3; height: 376; radius: 14; color: toHeads.pressed ? T.pressed : T.panel
        Txt { x: 16; y: 14; size: 23; bold: 600; text: "Toolheads" }
        Image { visible: page.idle; anchors.right: parent.right; anchors.rightMargin: 8; y: 16; width: 26; height: 26; source: T.icon("chevron-right", ""); smooth: true; mipmap: true }
        Item {
            id: big
            readonly property int index: heads.now
            readonly property var h: ui.heads[index]
            y: 56; width: 239; height: 112
            Spool { opacity: ui.fadeOf(big.h); x: 16; y: 8; width: 88; full: big.h.state === 1 || big.h.state === 2; share: ui.shareOf(big.index); filament: big.h.color }
            Txt { x: 122; y: 0; height: 40; size: 30; bold: 600; text: "T" + big.index }
            Item { x: 178; LoadMark { head: big.h; nameY: 21; beside: 0 } }
            Txt { x: 122; y: 38; width: 110; height: 28; size: 20; color: ui.warmth("T" + big.index, big.h.target, T.text); text: ui.heat(big.h) }
            Txt { x: 122; y: 66; width: 110; height: 28; size: 18; color: T.muted; text: ui.place(big.index) }
        }
        Rectangle { x: 16; y: 172; width: 207; height: 1; color: T.line }
        Repeater {
            model: 6
            Item {
                id: cell
                readonly property int n: index < heads.now ? index : index + 1
                readonly property var h: ui.heads[n]
                x: 10 + index % 3 * 73; y: 184 + Math.floor(index / 3) * 94; width: 73; height: 90; opacity: ui.active(n) || !ui.ready ? 1 : T.faint
                Spool { opacity: ui.fadeOf(cell.h); x: 15; y: 4; width: 44; full: cell.h.state === 1 || cell.h.state === 2; share: ui.shareOf(cell.n); filament: cell.h.color }
                Txt { opacity: ui.dimOf(cell.h); y: 50; width: 73; height: 26; horizontalAlignment: Text.AlignHCenter; size: 20; bold: 600; text: "T" + cell.n }
                LoadMark { head: cell.h; nameY: 63; beside: 21 }
            }
        }
        MouseArea { id: toHeads; anchors.fill: parent; enabled: page.idle; onClicked: { if (ui.activeHead >= 0) ui.selected = ui.activeHead; ui.go(2, 21) } }
    }
    Rectangle {
        x: 249.3; y: 80; width: 239.3; height: 242; radius: 14; opacity: page.idle ? 1 : T.faint; color: moves.pressed ? T.pressed : T.panel
        Txt { x: 16; y: 14; size: 23; bold: 600; text: "Move" }
        Txt { visible: ui.homesNow && text !== ""; anchors.right: parent.right; anchors.rightMargin: 38; y: 18; height: 24; size: 17; color: T.muted; text: (ui.work || {}).step || "" }
        Plate { x: 16; y: 56; width: 207; height: 122; docks: false
            Turn { visible: ui.homesNow; anchors.centerIn: parent }
            Txt { visible: !ui.homed && !ui.homesNow; anchors.centerIn: parent; size: 34; bold: 600; text: "?" } }
        Txt { x: 16; y: 186; width: 207; height: 38; size: 19; bold: page.idle ? 600 : 400; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; color: !page.idle || !ui.ready ? T.muted : ui.homesNow || !ui.homed ? T.hot : T.ok
              text: !page.idle ? "Not during a print" : !ui.ready ? (ui.silent ? "No answer" : "Starting") : ui.homesNow ? ui.homeWords : ui.homed ? "Homed" : "Not homed" }
        Rectangle { visible: ui.homesNow; x: 16; y: 226; width: 207; height: 6; radius: 3; color: T.button; Rectangle { width: Math.max(6, 207 * ui.homeShare); height: 6; radius: 3; color: T.hot } }
        Image { visible: page.idle; anchors.right: parent.right; anchors.rightMargin: 8; y: 16; width: 26; height: 26; source: T.icon("chevron-right", ""); smooth: true; mipmap: true }
        MouseArea { id: moves; anchors.fill: parent; enabled: page.idle; onClicked: ui.go(2, 20) }
    }
    Rectangle {
        x: 498.6; y: 80; width: 239.4; height: 242; radius: 14; color: blows.pressed ? T.pressed : T.panel
        Txt { x: 16; y: 14; size: 23; bold: 600; text: "Fans" }
        Repeater {
            model: 2
            Item {
                readonly property var it: ui.blower(index)
                x: 6 + index * 114; y: 62; width: 114; height: 170
                Fan { x: 29; y: 4; width: 56; height: 56; speed: parent.it.run; hot: parent.it.hot }
                Count { fan: index; y: 76; width: 114; height: 36; horizontalAlignment: Text.AlignHCenter; size: 26 }
                Txt { y: 114; width: 114; height: 30; horizontalAlignment: Text.AlignHCenter; size: 19; color: T.muted; text: index ? "T1 to T6" : "T0" }
            }
        }
        Txt { readonly property string one: ui.blower(0).note; readonly property string two: ui.blower(1).note
              x: 8; y: 206; width: 223; height: 28; horizontalAlignment: Text.AlignHCenter; size: 18; color: T.hot; text: one !== "" && two !== "" && one !== two ? "Both change after homing" : one || two }
        Image { anchors.right: parent.right; anchors.rightMargin: 8; y: 16; width: 26; height: 26; source: T.icon("chevron-right", ""); smooth: true; mipmap: true }
        MouseArea { id: blows; anchors.fill: parent; onClicked: ui.go(2, 23) }
    }
    Dial {
        x: 249.3; y: 332; width: 239.3; label: "Bed"; key: "hotbed"; heater: "bed"; icon: "heater"; enabled: ui.ready; downs: page.warm > 0
        onLess: ui.stepBed(-5); onMore: ui.stepBed(5); onTyped: ui.askBed()
    }
    Dial {
        visible: !page.closed; x: 498.6; y: 332; width: 239.4; label: "Print speed"; key: "speed"; enabled: ui.ready && !ui.paused && !ui.finishing; side: ui.nextWaits && !ui.printing ? "Next print" : ""
        says: Math.round(ui.speed * 100) + "%"; downs: ui.speed > 0.501; ups: ui.speed < 1.499
        onLess: ui.stepSpeed(-0.05); onMore: ui.stepSpeed(0.05); onTyped: if (ui.printing) ui.go(2, 22); else ui.askSpeed()
    }
    Dial {
        visible: page.closed; x: 498.6; y: 332; width: 239.4; label: "Chamber"; key: "hotbox"; heater: "box"; icon: "box"; enabled: ui.ready; downs: page.box > 0
        onLess: ui.stepBox(-5); onMore: ui.stepBox(5); onTyped: ui.askChamber()
    }
}
