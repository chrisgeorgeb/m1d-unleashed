import QtQuick 2.12

Item {
    Item {
        width: parent.width; height: 72
        Column {
            x: 14; anchors.verticalCenter: parent.verticalCenter
            width: parent.width - buttons.width - 24
            Txt { width: parent.width; size: 34; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 24; text: ui.homeIsFile ? ui.homeTitle : T.wide(ui.homeTitle); color: ui.titleColor }
            Txt { width: parent.width; color: ui.watchNote !== "" && !ui.restarting ? T.hot : T.muted; text: T.wide(ui.homeSubtitle) }
        }
        MouseArea { width: parent.width - buttons.width - 10; height: parent.height; enabled: ui.busy; onClicked: ui.openHead(Math.max(0, ui.jobHead)) }
        Row {
            id: buttons
            anchors.right: parent.right
            spacing: 10
            readonly property bool test: !!ui.trial && !ui.busy
            EStop { visible: parent.test && ui.trial.moves }
            Btn {                       // only when maintenance is due
                visible: ui.careDue > 0 && !parent.test; icon: "list-checks"; width: 70; height: 72; onTapped: ui.open("care")
                Rectangle {
                    x: 40; y: 8; width: 24; height: 24; radius: 12; color: T.hot
                    Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 18; bold: 600; color: T.lit ? T.white : T.dark; text: ui.careDue }
                }
            }
            Btn {                       // only during a print
                visible: ui.canOpenSkip && !parent.test; icon: "package-x"; label: ui.careDue > 0 ? "" : "Skip Objects"; size: 20; width: ui.careDue > 0 ? 70 : 174; height: 72; onTapped: ui.openSkip()
                Rectangle {             // how many are skipped
                    visible: ui.skips.skipped > 0; x: 27; y: 4; width: Math.max(24, many.implicitWidth + 12); height: 24; radius: 12; color: T.main
                    Txt { id: many; height: 24; anchors.horizontalCenter: parent.horizontalCenter; size: 18; bold: 600; color: T.mainText; text: ui.skips.skipped || 0 }
                }
            }
            Btn { visible: !parent.test; icon: "hard-drive"; width: 70; height: 72; onTapped: ui.sovol(1, 17) }       // the files, also while the printer works
            Btn { visible: !parent.test; icon: ui.wifi ? "wifi" : "wifi-m"; width: 70; height: 72; onTapped: ui.openWifi() }
            Btn {
                visible: !parent.test; icon: "bell"; width: 70; height: 72; onTapped: ui.open("messages")
                Rectangle { visible: ui.bell === 0 && ui.newMod !== ""; x: 42; y: 12; width: 16; height: 16; radius: 8; color: T.updateTint }       // a new version, and no errors
                Rectangle {
                    visible: ui.bell > 0; x: 38; y: 8; width: Math.max(24, number.implicitWidth + 12); height: 24; radius: 12; color: T.bad
                    Txt { id: number; height: 24; anchors.horizontalCenter: parent.horizontalCenter; size: 18; bold: 600; color: T.lit ? T.white : T.dark; text: ui.bell > 99 ? "99+" : ui.bell }
                }
            }
        }
    }
    PrintCard { y: 82 }
    Item {
        x: 370; y: 82
        // Toolhead 0 has a carriage of its own: one tall tile. Beside it, T4 to T6 are below T1 to T3
        readonly property real w: 86
        function across(i) { return i === 0 ? 0 : 94 * (1 + (i - 1) % 3) }
        function down(i) { return i > 3 ? 142 : 0 }
        id: grid
        Repeater {
            model: 7
            Rectangle {
                id: card
                readonly property var head: ui.heads[index]
                readonly property bool tall: index === 0
                readonly property string doing: tried ? (!ui.trial.moves ? "" : ui.activeHead === index ? (index ? "Selected" : "In use") : ui.trial.next === index ? "Next" : "") : ui.doingTo(index) || (ui.nextHead === "T" + index && ui.printing && !ui.starting && !ui.paused ? "Next" : "")
                readonly property bool tried: !!ui.trial && !ui.busy
                readonly property bool on: tried ? ui.trial.moves && ui.activeHead === index : ui.busy ? ui.jobHead === index : ui.printing && !ui.starting && ui.firstHeat === "" && ui.activeHead === index
                x: grid.across(index); y: grid.down(index); width: grid.w; height: tall ? 276 : 134; radius: 14; opacity: ui.active(index) || !ui.ready ? 1 : T.faint      // a disabled toolhead is faint, as on Control
                color: press.pressed ? T.pressed : on ? T.button : T.panel
                border.width: on ? 2 : 0; border.color: T.text
                Spool { opacity: (pill.needed ? 1 : ui.fadeOf(card.head)); share: ui.shareOf(index); x: (parent.width - width) / 2; y: card.tall ? 56 : pill.needed ? 7 : 14; width: card.tall ? 68 : pill.needed ? 42 : 52; full: card.head.state === 1 || card.head.state === 2; filament: card.head.color }
                Txt { opacity: (pill.needed ? 1 : ui.dimOf(card.head)); y: card.tall ? 134 : pill.needed ? 48 : 69; width: parent.width; height: 24; horizontalAlignment: Text.AlignHCenter; size: 20; bold: 600; text: "T" + index }
                Txt {
                    opacity: (pill.needed ? 1 : ui.dimOf(card.head)); y: card.tall ? 162 : pill.needed ? 71 : 95; x: 7; width: parent.width - 14; height: 22; horizontalAlignment: Text.AlignHCenter; size: 18; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 14
                    color: ui.warmth("T" + index, card.head.target, T.text); text: ui.heat(card.head)
                }
                LoadMark { head: card.head; nameY: card.tall ? 146 : pill.needed ? 60 : 81; beside: 21 }
                Pill { id: pill; x: 3; y: parent.height - 34; width: parent.width - 6; height: 30; head: card.head; doing: card.doing; printing: card.on && ui.phase === "printing" && !ui.finishing }
                MouseArea { id: press; anchors.fill: parent; onClicked: ui.openTile(index) }
            }
        }

    }
    Row {
        y: 368; spacing: 10
        // Five do not fit. With a chamber heater, Quiet is on Control only
        readonly property int n: ui.showQuiet || ui.hasChamber ? 4 : 3
        readonly property real w: (738 - (n - 1) * 10) / n
        Btn {
            kind: "tile"; icon: "heater"; label: "Bed"; width: parent.w; height: 88
            sub: ui.degrees(ui.bedNow, ui.bed.target, "bed"); subColor: ui.warmth("bed", ui.bed.target, T.muted); heats: ui.isHeating("bed", ui.bed.target); runs: ui.isWarm("bed", ui.bed.target); cools: ui.isCooling("bed", ui.bed.target); opens: true
            onTapped: ui.askBed()
        }
        Btn {
            visible: ui.hasChamber
            kind: "tile"; icon: "box"; label: "Chamber"; width: parent.w; height: 88
            sub: ui.degrees(ui.knows ? ui.chamber.current_temp : null, ui.chamber.target_temp, "box")
            subColor: ui.warmth("box", ui.chamber.target_temp, T.muted); heats: ui.isHeating("box", ui.chamber.target_temp); runs: ui.isWarm("box", ui.chamber.target_temp); cools: ui.isCooling("box", ui.chamber.target_temp); opens: true
            onTapped: ui.askChamber()
        }
        Btn {
            kind: "tile"; icon: "lightbulb"; flips: ui.light; label: "Light"; sub: ui.changing("light", true) || (ui.light ? "On" : "Off"); width: parent.w; height: 88
            onTapped: ui.setLight(!ui.light)
        }
        Btn {
            visible: ui.showQuiet && !ui.hasChamber
            kind: "tile"; icon: "moon"; flips: ui.knows ? ui.quiet : null; label: "Quiet"; sub: ui.changing("quiet", true) || (!ui.knows ? "-" : ui.quiet ? "On" : "Off"); width: parent.w; height: 88
            onTapped: ui.setQuiet(!ui.quiet)
        }
        Btn {
            kind: "tile"; opens: true; icon: "fan"; runs: ui.fans > 0; label: "Part fans"; sub: !ui.knows ? "-" : ui.fans > 0 ? Math.round(ui.fans * 100) + "%" : "Off"; width: parent.w; height: 88
            onTapped: ui.sovol(2, 23)
        }
    }
}
