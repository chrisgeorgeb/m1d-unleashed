import QtQuick 2.12

Item {
    id: pad
    property int size: 10
    readonly property bool works: ui.moveJob
    readonly property bool can: ui.canStep
    readonly property bool canHome: ui.canHome
    readonly property var at: (ui.s.gcode_move || {}).gcode_position || [0, 0, 0]
    readonly property bool toHome: !ui.homed || ui.homesNow        // the button at the top right
    readonly property var w: ui.moveWork || ({ title: "", line: "", share: -1, list: [], homing: false })
    readonly property color state3: works ? T.hot : ui.homed ? T.ok : T.hot

    // The position updates a few times a second at most, so quick taps are added up here
    property var goals: [null, null, null]
    Timer { id: settle; interval: 2500; onTriggered: pad.goals = [null, null, null] }
    function send(i, to, now) {
        var g = goals.slice(), step = to - now
        g[i] = to
        goals = g
        settle.restart()
        if (Math.abs(step) > 0.0001) ui.markOurs()
        if (Math.abs(step) > 0.0001) qmlWebSocketClient.moveRelative("XYZ"[i], String(Math.round(step * 1000) / 1000))
    }
    // The bed moves, not the heads: raising it brings Z down, towards the nozzle.
    // Big steps stop 1 mm short of the nozzle. Only the 1 mm button goes closer.
    function height(by) {
        var now = goals[2] === null ? Math.max(0, at[2]) : goals[2]
        send(2, by < 0 ? Math.min(now, Math.max(by < -1 ? 1 : 0, now + by)) : Math.max(now, Math.min(ui.topZ, now + by)), now)
    }
    // How far the selected toolhead goes in X. The printer gives the limits that count now: T0 and T1 to T6 have a carriage each,
    // and one stops before the other. axis_maximum is only for T0. The ends are the parking places, 2 mm before the frame.
    // The limits are for the machine position, the page shows the position with the offsets
    function range(i) {
        if (i) return [0, 295]                       // at the back it stops before the docks
        var a = ui.s.axis_limit || {}, m = (ui.s.gcode_move || {}).position, off = m && at[0] != null ? m[0] - at[0] : 0
        if (typeof a.X_min !== "number" || typeof a.X_max !== "number") return [0, ((ui.s.toolhead || {}).axis_maximum || [300])[0]]
        return [Math.ceil(Math.max(-11, a.X_min) - off), Math.floor(Math.min(370, a.X_max) - off)]
    }
    // To the edges and no further
    function go(i, by) {
        var now = goals[i] === null ? at[i] : goals[i], ends = range(i)
        send(i, by < 0 ? Math.min(now, Math.max(ends[0], now + by)) : Math.max(now, Math.min(ends[1], now + by)), now)
    }
    function place(i) { return !ui.homed && !pad.works ? "?" : T.minus(Math.round(pad.at[i])) }

    Head { works: true; title: "Move"; back: ui.leaveControl; note: ui.phase === "printing" ? ui.moveWhy : !ui.homed && ui.canMove ? "Home the axes first" : ui.activeHead >= 0 ? "Toolhead " + ui.activeHead + (ui.activeHead ? " is selected" : " is in use") : "No toolhead is selected"; noteColor: ui.phase === "printing" || !ui.homed && ui.canMove ? T.hot : T.muted }
    Btn { visible: pad.toHome; anchors.right: parent.right; width: 176; kind: "main"; icon: "house"; label: "Home axes"; enabled: pad.canHome; onTapped: ui.run("G28", "Homing", 600) }
    // One button for the motors: off now, or how long they stay on
    Btn {
        visible: !pad.toHome; anchors.right: parent.right; width: 176; icon: "power"; label: "Motors off"; enabled: pad.canHome
        readonly property string stay: ui.motorTime === "ALWAYS" ? "They stay on until you switch them off." : ui.motorTime === "NEVER" || ui.motorTime === "" ? "" : "Without this, they switch off after " + ui.motorName(ui.motorTime) + "."
        function off() { qmlWebSocketClient.sendGcode("M84") }
        onTapped: {
            var words = "The printer must home again before the next movement or toolhead change. " + stay, holds = function() { return ui.canHome }
            if (ui.hasMotors) { ask.choose("Switch the motors off?", words, "Switch off", off, "Change the time", function() { ui.openSettings("System", "motors") }, "Cancel"); ask.still = holds }
            else ask.sure("Switch the motors off?", words, "Switch off", "Cancel", off, holds)
        }
    }

    // All movement is in one panel: the head, the bed, and how far each touch goes
    Rectangle {
        id: panel
        y: 82; width: 552; height: 374; radius: 14; color: T.panel
        Txt { x: 12; y: 22; width: 112; height: 30; horizontalAlignment: Text.AlignHCenter; size: 20; bold: 600; text: "X " + pad.place(0) }
        Txt { x: 12; y: 52; width: 112; height: 30; horizontalAlignment: Text.AlignHCenter; size: 20; bold: 600; text: "Y " + pad.place(1) }
        Txt { x: 264; y: 22; width: 112; height: 30; horizontalAlignment: Text.AlignHCenter; size: 20; bold: 600; color: pad.state3; text: !ui.ready ? "" : ui.homesNow ? "Homing" : pad.works ? ui.doing !== "" ? "Moving" : "Busy" : ui.homed ? "Homed" : "" }
        Arrow { x: 132; y: 12; width: 124; height: 82; icon: "arrow-up"; label: "Y +"; enabled: pad.can; onTapped: pad.go(1, pad.size) }
        Arrow { x: 12; y: 102; width: 112; height: 82; icon: "arrow-left"; label: "X \u2212"; enabled: pad.can; onTapped: pad.go(0, -pad.size) }
        Arrow { x: 144; y: 106; width: 100; height: 74; home: true; icon: "house"; label: ""; enabled: pad.canHome; onTapped: ui.run("G28", "Homing", 600) }
        Arrow { x: 264; y: 102; width: 112; height: 82; icon: "arrow-right"; label: "X +"; enabled: pad.can; onTapped: pad.go(0, pad.size) }
        Arrow { x: 132; y: 192; width: 124; height: 82; icon: "arrow-down"; label: "Y \u2212"; enabled: pad.can; onTapped: pad.go(1, -pad.size) }
        Item {
            x: 394; width: 146; height: 280
            Rectangle { y: 16; width: 2; height: 254; color: T.line }
            Arrow { x: 18; y: 12; width: 128; height: 82; icon: "arrow-up"; label: "Bed up"; enabled: pad.can; onTapped: pad.height(-pad.size) }
            Txt { x: 18; y: 106; width: 128; height: 26; horizontalAlignment: Text.AlignHCenter; size: 18; opacity: pad.can ? 1 : 0.55; color: pad.can ? T.muted : T.text; text: "Gap" }
            Txt { x: 18; y: 132; width: 128; height: 30; horizontalAlignment: Text.AlignHCenter; size: ui.homed ? 23 : 20; bold: 600; opacity: pad.can ? 1 : 0.55; text: ui.homed ? Math.round(pad.at[2] * 10) / 10 + " mm" : "Not known" }
            Arrow { x: 18; y: 192; width: 128; height: 82; icon: "arrow-down"; label: "Bed down"; enabled: pad.can; onTapped: pad.height(pad.size) }
        }
        Txt { x: 18; y: 292; width: 56; height: 70; size: 20; color: T.muted; text: "Step" }
        // One dark bar with three parts, so that the choice does not look like the buttons that move something
        Rectangle { x: 78; y: 296; width: 463; height: 62; radius: 31; color: T.bg
            Row { x: 5; y: 5
                Repeater { model: [1, 10, 50]
                    Rectangle { property bool on: pad.size === modelData; width: 151; height: 52; radius: 26; color: on ? T.menuOn : "transparent"; opacity: ui.canMove ? 1 : 0.5
                        Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 23; bold: 600; color: parent.on ? T.menuOnText : T.muted; text: modelData + " mm" }
                        MouseArea { anchors { fill: parent; topMargin: -9; bottomMargin: -9 } enabled: ui.canMove; onClicked: pad.size = modelData } } } } }
    }
    // The heads as on Home. Touch one to use it. A word shows only for what is not normal
    Grid {
        x: 562; y: 82; columns: 2; spacing: 8
        Repeater {
            model: 7
            Rectangle {
                id: card
                readonly property var head: ui.heads[index]
                readonly property bool mark: ui.activeHead === index
                readonly property bool open: ui.canMove && ui.active(index)
                readonly property string word: ["Missing", "Disabled"].indexOf(ui.place(index)) < 0 ? "" : ui.place(index)
                readonly property bool gone: word === "Missing"
                width: 84; height: 87.5; radius: 14; opacity: mark || open ? 1 : 0.55
                color: press.pressed && open ? T.pressed : mark ? T.button : T.panel
                border.width: mark || gone ? 2 : 0; border.color: gone ? T.bad : T.text
                Spool { opacity: ui.fadeOf(card.head); share: ui.shareOf(index); x: 42 - width / 2; y: card.word === "" ? 9 : 6; width: card.word === "" ? 42 : 28; full: card.head.state === 1 || card.head.state === 2; filament: card.head.color }
                Txt { opacity: ui.dimOf(card.head); y: card.word === "" ? 54 : 33; width: 84; height: 26; horizontalAlignment: Text.AlignHCenter; size: 20; bold: 600; text: "T" + index }
                LoadMark { head: card.head; nameY: card.word === "" ? 67 : 46; beside: 22 }
                Txt { visible: card.word !== ""; x: 3; y: 58; width: 78; height: 24; horizontalAlignment: Text.AlignHCenter; size: 18; bold: card.gone ? 600 : 400; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 14; color: card.gone ? T.bad : T.muted; text: card.word }
                MouseArea { id: press; anchors.fill: parent; enabled: card.open && !card.mark; onClicked: ui.touchHead(index) }
            }
        }
        Rectangle {
            width: 84; height: 87.5; radius: 14; color: more.pressed ? T.pressed : T.button
            Image { x: 29; y: 14; width: 26; height: 26; source: T.icon("chevron-right"); smooth: true; mipmap: true }
            Txt { x: 7; y: 46; width: 70; height: 26; horizontalAlignment: Text.AlignHCenter; size: 16; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 14; bold: 600; text: "Toolheads" }
            MouseArea { id: more; anchors.fill: parent; onClicked: ui.sovol(2, 21) }
        }
    }
    // What runs now has its own place at the top. All buttons stay where they are, in grey
    Rectangle {
        visible: pad.works; x: 272; width: 280; height: 70; radius: 14; color: T.panel
        Txt { x: 14; y: 6; width: pad.w.share >= 0 ? 252 : 210; height: 28; size: 20; bold: 600; color: T.hot; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; text: pad.w.homing ? ui.homeWords : T.wide(pad.w.title || "Moving") }
        Txt { x: 14; y: 32; width: 252; height: 24; size: 18; color: T.timeTint; text: T.wide(ui.countText || pad.w.line || "Wait until it is finished") }
        Rectangle { visible: pad.w.share >= 0; x: 14; y: 57; width: 252; height: 6; radius: 3; color: T.button
            Rectangle { width: Math.max(6, 252 * pad.w.share); height: 6; radius: 3; color: T.hot } }
        Turn { visible: pad.works && pad.w.share < 0; x: 232; y: 18; width: 34; height: 34 }
    }
}
