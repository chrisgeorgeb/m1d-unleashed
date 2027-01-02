import QtQuick 2.12

// A small moving picture of the job that runs. One timer moves it, and only while it can be seen.
// kind: "x0" (T0's carriage), "x1" (the other carriage), "y" (front to back), "heads", "shake", "fan", "camera", "selector",
// "home", "sensor", "ruler", "tips", "bed", "scan", "heat", "cool", "clean", "in", "out", "get", "brush", "wipe", "any" (the axes move), "wait" (the printer is busy: nothing moves from place to place)
// look: how the first three are drawn. 1 from above, 2 from the front, 3 the vibration, 4 motor and belt
Item {
    id: art
    property string kind: "any"
    property int look: 1
    property bool going: true
    property bool early: false           // "tips": a first look at this head, no head is measured yet
    property int nth: -1                // "tips": the head that is measured now, 0 to 6
    property real t: 0                  // seconds
    readonly property bool motor: step === "x0" || step === "x1" || step === "y"
    // Homing: front to back, then each carriage, then the bed
    readonly property string step: kind === "home" ? ["y", "x0", "x1", "bed"][turn % 4] : kind
    readonly property real p: 0.5 - 0.5 * Math.cos(kind === "home" ? part * 6.2832 : t * 1.7)         // there and back, 0 to 1
    readonly property int turn: Math.floor(t / 2.4)                 // for pictures that go from one thing to the next
    readonly property real part: t / 2.4 - turn
    width: 304; height: 138
    Clock { on: art.visible && art.going && !warmth.visible && !art.placed && !art.waits; onMoved: art.t += seconds }
    // Unknown movement: both carriages where they really are. Without a position, only the sign for "busy"
    readonly property bool placed: kind === "any" && isFinite(ui.carriageX)
    readonly property bool waits: kind === "wait" || (kind === "any" && !placed)
    function along(x) { return 3 + 260 * Math.max(0, Math.min(1, (x + 9) / 378)) }          // the two rest places are at the ends of the beam
    onKindChanged: t = 0            // a new picture starts at its beginning
    function lift(x) { return x < 0.25 ? x * 4 : x > 0.75 ? (1 - x) * 4 : 1 }

    // 1. The printer from above: the beam goes front to back, the two carriages go left to right on it
    Item {
        visible: art.motor && art.look === 1; x: 42; width: 220; height: 138
        Rectangle { width: 220; height: 138; radius: 10; color: "transparent"; border.width: 3; border.color: T.line }
        Rectangle { x: 46; y: 22; width: 128; height: 94; radius: 6; color: T.button }
        Item {
            id: beam
            readonly property bool on: art.step === "y"
            y: on ? 12 + 88 * art.p : 56; width: 220; height: 26
            Rectangle { x: 6; y: 8; width: 208; height: 10; radius: 5; color: beam.on ? T.hot : T.frame }
            Rectangle { x: art.step === "x0" ? 10 + 140 * art.p : 10; width: 26; height: 26; radius: 7; color: art.step === "x1" ? T.frame : T.hot; border.width: 2; border.color: T.panel }
            Rectangle { x: art.step === "x1" ? 184 - 140 * art.p : 184; width: 26; height: 26; radius: 7; color: art.step === "x0" ? T.frame : T.hot; border.width: 2; border.color: T.panel }
        }
    }
    // 2. The printer from the front. The motor shakes the beam, and it is calm where the head has been.
    // Front to back shows as nearer and farther
    Item {
        id: front
        visible: art.motor && art.look === 2; width: 304; height: 138
        readonly property bool deep: art.step === "y"
        readonly property real go: Math.min(1, (art.t % 5) / 4)         // one way in 4 seconds, and a short wait
        readonly property real where: art.step === "x1" ? 1 - go : go
        readonly property real shiver: (1 - go) * 2.5 * Math.sin(art.t * 34)
        Rectangle { x: 20; y: 128; width: 264; height: 8; radius: 4; color: T.button }
        Repeater {
            model: front.visible ? 34 : 0
            Rectangle {
                readonly property real part: index / 33
                readonly property bool calm: front.deep ? front.go > 0.35 + 0.6 * Math.abs(part - 0.5) : art.step === "x1" ? part > front.where : part < front.where
                x: 21 + index * 7.9; width: 4; radius: 2; color: calm ? T.ok : T.hot; opacity: calm ? 0.9 : 0.75
                height: calm ? 5 + 5 * Math.abs(Math.sin(index * 0.9 + art.t * 2)) : 10 + 46 * Math.abs(Math.sin(index * 0.9 + art.t * 7)); y: 88 - height / 2
            }
        }
        Item {
            width: 304; height: 110; y: front.deep ? 16 * front.go - 6 : 0; scale: front.deep ? 0.84 + 0.2 * front.go : 0.95
            Rectangle { x: 20; y: 14; width: 264; height: 10; radius: 5; color: front.deep ? T.hot : T.frame }
            Hotend { x: (art.step === "x0" ? 22 + 186 * front.where : 22) + (art.step !== "x1" ? front.shiver : 0); y: 0; on: art.step !== "x1" }
            Hotend { x: (art.step === "x1" ? 58 + 186 * front.where : 244) + (art.step !== "x0" ? front.shiver : 0); y: 0; on: art.step !== "x0" }
        }
    }
    // 3. The vibration: rough before the head, calm behind it
    Item {
        id: wave
        visible: art.motor && art.look === 3; width: 304; height: 138
        readonly property real at: (art.t / 4) % 1.15
        Repeater {
            model: wave.visible ? 38 : 0
            Rectangle {
                readonly property bool calm: index / 38 < wave.at
                x: index * 8; width: 4; radius: 2; color: calm ? T.ok : T.hot
                height: calm ? 6 + 4 * Math.abs(Math.sin(index * 0.8)) : 12 + 62 * Math.abs(Math.sin(index * 0.8 + art.t * 3)); y: 92 - height / 2
            }
        }
        Hotend { x: Math.min(1, wave.at) * 304 - 20; y: -14; on: true }
    }
    // 4. A motor turns and pulls the belt with the carriage
    Item {
        visible: art.motor && art.look === 4; width: 304; height: 138
        Rectangle { x: 44; y: 41; width: 226; height: 4; color: T.frame }
        Rectangle { x: 44; y: 93; width: 226; height: 4; color: T.frame }
        Repeater {
            model: 2
            Rectangle {
                x: index ? 244 : 18; y: 43; width: 52; height: 52; radius: 26; color: T.button; border.width: 4; border.color: index ? T.frame : T.hot
                Item { anchors.centerIn: parent; width: 52; height: 52; rotation: art.p * 540
                    Rectangle { x: 23; y: 9; width: 6; height: 34; radius: 3; color: index ? T.frame : T.hot }
                    Rectangle { x: 9; y: 23; width: 34; height: 6; radius: 3; color: index ? T.frame : T.hot } }
            }
        }
        Hotend { x: 72 + 124 * art.p; y: 24; on: true }
    }
    // Head changes: one head after the other comes out of its dock and goes back
    Row {
        visible: art.kind === "heads"; x: 26; y: 2; spacing: 4       // T1 to T6: T0 has no dock
        Repeater {
            model: 6
            Item {
                readonly property bool on: (ui.swapHead > 0 ? ui.swapHead - 1 : art.turn * 5 % 6) === index
                width: 38; height: 134
                Rectangle { width: 38; height: 8; radius: 4; color: T.line }
                Hotend { k: 0.5; y: parent.on ? 50 * art.lift(art.part) - 6 : -6; on: parent.on }
            }
        }
    }
    // Vibration: the head shakes quicker and quicker. The bars show how much it moves at each speed
    Item {
        id: shaking
        visible: art.kind === "shake"; width: 304; height: 138
        readonly property real quick: Math.min(1, (art.t % 7) / 6)
        function size(n) { return Math.exp(-Math.pow((n - 11) / 2.6, 2)) + 0.25 * Math.exp(-Math.pow((n - 17) / 1.5, 2)) }
        Rectangle { x: 0; y: 22; width: 112; height: 10; radius: 5; color: T.frame }
        Hotend { x: 37 + (4 + 22 * shaking.size(shaking.quick * 21)) * Math.sin(art.t * (8 + 26 * shaking.quick)); on: true }
        Rectangle { x: 132; y: 126; width: 172; height: 4; radius: 2; color: T.line }
        Repeater {
            model: shaking.visible ? 21 : 0
            Rectangle {
                readonly property bool seen: index <= shaking.quick * 21
                x: 133 + index * 8.2; width: 5; radius: 2; height: seen ? 6 + 100 * shaking.size(index) : 4; y: 124 - height; color: !seen ? T.button : index === 11 && shaking.quick === 1 ? T.ok : T.hot }
        }
    }
    // Bed sensor: it measures the space to the bed, while the bed comes nearer
    Item {
        id: feeling
        visible: art.kind === "sensor"; width: 304; height: 138
        readonly property real low: 126 - 34 * art.p
        Hotend { x: 113; y: -14; on: false }
        Rectangle { x: 156; y: 26; width: 30; height: 32; radius: 6; color: T.hot }
        Repeater { model: 4; Rectangle { readonly property real f: (art.t * 0.8 + index / 4) % 1; x: 171 - width / 2; width: 24 + 46 * f; height: 4; radius: 2; y: 62 + (feeling.low - 68) * f; color: T.hot; opacity: 1 - 0.8 * f } }
        Rectangle { x: 52; y: feeling.low; width: 200; height: 12; radius: 4; color: T.frame }
        Rectangle { x: 226; y: 58; width: 4; height: feeling.low - 60; color: T.ok }
        Rectangle { x: 218; y: 58; width: 20; height: 4; radius: 2; color: T.ok }
        Rectangle { x: 218; y: feeling.low - 6; width: 20; height: 4; radius: 2; color: T.ok }
    }
    // Two X motors: each carriage drives along a ruler, so that both go equally far
    Item {
        id: measured
        visible: art.kind === "ruler"; width: 304; height: 138
        readonly property bool second: Math.floor(art.t / 4) % 2 === 1
        readonly property real go: Math.min(1, (art.t % 4) / 3.2)
        readonly property real where: second ? 1 - go : go
        Rectangle { x: 20; y: 14; width: 264; height: 10; radius: 5; color: T.frame }
        Hotend { x: measured.second ? 4 : 4 + 214 * measured.where; on: !measured.second }
        Hotend { x: measured.second ? 48 + 214 * measured.where : 262; on: measured.second }
        Repeater {
            model: measured.visible ? 23 : 0
            Rectangle { readonly property real part: index / 22; readonly property bool past: measured.second ? part >= measured.where : part <= measured.where
                x: (measured.second ? 66 : 22) + index * 9.75; y: 94; width: 3; height: index % 5 === 0 ? 34 : 20; radius: 1; color: past ? T.ok : T.line }
        }
    }
    // Head positions: what the camera below sees. The tip of each head moves to the middle of the cross
    Item {
        id: aiming
        visible: art.kind === "tips"; width: 304; height: 138
        readonly property int head: art.nth >= 0 ? art.nth : art.turn % 7
        readonly property real off: Math.max(0, 1 - art.part * 1.7)
        readonly property bool good: off === 0
        Rectangle { x: 99; y: 0; width: 106; height: 106; radius: 53; color: T.hollow; border.width: 4; border.color: aiming.good ? T.ok : T.frame }
        Rectangle { x: 151; y: 8; width: 2; height: 90; color: T.line }
        Rectangle { x: 107; y: 52; width: 90; height: 2; color: T.line }
        Item {
            x: 152 + 26 * aiming.off * Math.cos(aiming.head * 2.4 + 0.6); y: 53 + 26 * aiming.off * Math.sin(aiming.head * 2.4 + 0.6)
            Rectangle { x: -20; y: -20; width: 40; height: 40; radius: 20; color: aiming.good ? T.ok : T.hot }
            Rectangle { x: -7; y: -7; width: 14; height: 14; radius: 7; color: T.dark }
        }
        Row { x: 47; y: 114; spacing: 6
            Repeater { model: 7; Rectangle { width: 24; height: 24; radius: 12; color: index < aiming.head && !art.early ? T.ok : index === aiming.head ? T.hot : T.button
                Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 15; bold: 600; color: index < aiming.head && !art.early ? (T.lit ? T.white : T.dark) : index === aiming.head ? (T.lit ? T.white : T.dark) : T.muted; text: index } } }
        }
    }
    Image { visible: art.kind === "fan"; x: 92; y: 9; width: 120; height: 120; source: visible ? T.icon("fan-big") : ""; smooth: true; mipmap: true; rotation: art.t * 300 }
    // The camera looks at one part of the bed after the other
    Item {
        visible: art.kind === "camera"; width: 304; height: 138
        Image { x: 130; width: 44; height: 44; source: parent.visible ? T.icon("camera") : ""; smooth: true; mipmap: true }
        Grid {
            x: 84; y: 54; columns: 5; spacing: 4
            Repeater { model: 15; Rectangle { width: 24; height: 24; radius: 5; color: Math.floor(art.t * 3) % 15 === index ? T.hot : T.button } }
        }
    }
    // The selector goes along the six inlets in the order of the test. The end switch is at the side of inlet 1
    Item {
        id: feeders
        visible: art.kind === "selector"; width: 304; height: 138
        readonly property var order: [0, 5, 0, 4, 0, 3, 0, 2, 0, 1, 5, 1, 4, 1, 3, 1, 2, 5, 2, 4, 2, 3, 5, 3, 4, 5, 4, 3, 2, 1]
        readonly property real c: art.t / 1.2 % order.length
        readonly property real soft: { var f = Math.min(1, (c % 1) * 1.15); return f * f * (3 - 2 * f) }
        readonly property real at: order[Math.floor(c)] + (order[(Math.floor(c) + 1) % order.length] - order[Math.floor(c)]) * soft
        Rectangle { x: 8; y: 98; width: 10; height: 20; radius: 3; color: T.frame }
        Row { x: 29; y: 16; spacing: 12; Repeater { model: 6; Rectangle { width: 31; height: 56; radius: 7; color: Math.abs(feeders.at - index) < 0.5 ? T.hot : T.button } } }
        Rectangle { x: 20; y: 104; width: 264; height: 8; radius: 4; color: T.frame }
        Rectangle { x: 29 + 43 * feeders.at; y: 88; width: 31; height: 40; radius: 7; color: T.hot }
    }
    // The bed goes up to the nozzle and down
    Item {
        visible: art.step === "bed"; width: 304; height: 138
        Hotend { x: 133; y: -8; on: false }
        Rectangle { x: 52; y: 82 + 36 * art.p; width: 200; height: 12; radius: 4; color: T.hot }
        Rectangle { x: 82; y: 94 + 36 * art.p; width: 8; height: 44 - 36 * art.p; color: T.frame }
        Rectangle { x: 214; y: 94 + 36 * art.p; width: 8; height: 44 - 36 * art.p; color: T.frame }
    }
    // The bed heats, and the heat goes up from it
    Item {
        visible: art.step === "warm"; width: 304; height: 138
        Rectangle { x: 52; y: 104; width: 200; height: 14; radius: 4; color: T.hot }
        Rectangle { x: 82; y: 118; width: 8; height: 20; color: T.frame }
        Rectangle { x: 214; y: 118; width: 8; height: 20; color: T.frame }
        Repeater {
            model: 3
            Image {
                readonly property real c: (art.t * 0.32 + index * 0.37) % 1
                source: art.step === "warm" ? "icons/heatwave" + (T.lit ? "-od" : "-o") + ".png" : ""; smooth: true; mipmap: true
                x: 48 + index * 70; y: 60 - 34 * c; width: 70; height: 70; opacity: Math.min(1, 4 * c, 2.2 * (1 - c))
            }
        }
    }
    // The printer from above. The head goes over the bed, and the colour map of the page "Bed Mesh" fills behind it
    Item {
        id: scanned
        visible: art.kind === "scan"; width: 304; height: 138
        readonly property int wide: 12
        readonly property int rows: 7
        readonly property real at: Math.min(wide * rows, (art.t * 13) % (wide * rows + 24))       // cells done, then a wait with the whole map
        readonly property bool full: at >= wide * rows
        readonly property int row: Math.min(rows - 1, Math.floor(at / wide))
        readonly property real along: full ? 1 : at / wide - row
        // Low is blue, high is orange, as on the page
        function high(r, c) { return Math.max(0, Math.min(1, 0.5 + 0.34 * Math.sin(c * 0.5 - 0.9) + 0.26 * Math.cos(r * 0.75 + 2.6))) }
        function tint(v) { var a = v < 0.5 ? [47, 111, 214] : [240, 125, 30], k = Math.abs(v - 0.5) * 2, b = [214, 220, 226]; return Qt.rgba((b[0] + (a[0] - b[0]) * k) / 255, (b[1] + (a[1] - b[1]) * k) / 255, (b[2] + (a[2] - b[2]) * k) / 255, 1) }
        Rectangle { x: 50; y: 5; width: 204; height: 128; radius: 8; color: T.button }
        Repeater {
            model: scanned.visible ? scanned.wide * scanned.rows : 0
            Rectangle {
                readonly property int r: Math.floor(index / scanned.wide)
                readonly property int c: r % 2 ? scanned.wide - 1 - index % scanned.wide : index % scanned.wide
                readonly property bool seen: index < scanned.at
                x: 56 + c * 16; y: 13 + (scanned.rows - 1 - r) * 16; width: 16; height: 16
                color: seen ? scanned.tint(scanned.high(r, c)) : "transparent"
                Rectangle { visible: !parent.seen; anchors.centerIn: parent; width: 3; height: 3; radius: 1.5; color: T.line }
            }
        }
        Item {
            visible: !scanned.full; y: 13 + (scanned.rows - 1 - scanned.row) * 16 - 5; width: 304; height: 26
            Rectangle { x: 26; y: 9; width: 252; height: 8; radius: 4; color: T.frame }
            Rectangle { x: 43 + 192 * (scanned.row % 2 ? 1 - scanned.along : scanned.along); width: 26; height: 26; radius: 7; color: T.hot; border.width: 2; border.color: T.panel }
        }
    }
    HeatHead {
        id: warmth
        readonly property var o: head >= 0 ? ui.heads[head] || ({}) : ({})
        visible: art.kind === "heat" || art.kind === "cool"; head: ui.artHead; now: o.temperature || 0; target: o.target || 0; cools: art.kind === "cool"; going: art.going
    }
    Item {
        visible: art.kind === "clean"; width: 304; height: 138
        Hotend { x: 100 + 66 * (0.5 - 0.5 * Math.cos(art.t * 5)); y: 2; on: true }
        Row { x: 92; y: 82; spacing: 5; Repeater { model: 12; Rectangle { width: 5; height: 34; radius: 2; color: T.ok } } }
        Rectangle { x: 84; y: 114; width: 136; height: 14; radius: 5; color: T.frame }
    }
    // Filament goes through the head: in, or back out
    Item {
        visible: art.kind === "in" || art.kind === "out"; width: 304; height: 138
        Item {
            x: 145; y: 0; width: 14; height: 62; clip: true
            Rectangle { width: 14; height: 62; color: T.hot }
            Repeater { model: 5; Rectangle { width: 14; height: 7; color: T.panel; y: (((index * 16 + (art.kind === "in" ? 1 : -1) * art.t * 26) % 80) + 80) % 80 - 12 } }
        }
        Hotend { x: 133; y: 48; on: true }
    }
    // The wire brush: alone, or at work on the tip of a head. Old filament comes off
    Item {
        visible: art.kind === "get" || art.kind === "brush"; width: 304; height: 138
        readonly property bool works: art.kind === "brush"
        id: brushing
        Hotend { visible: brushing.works; x: 133; y: -16; on: true }
        Repeater {
            model: brushing.works ? 5 : 0
            Rectangle { readonly property real f: (art.t * 0.7 + index * 0.2) % 1; x: 150 + (index - 2) * (6 + 34 * f); y: 60 + 72 * f; width: 7; height: 7; radius: 3; color: T.hot; opacity: 1 - f } }
        Item {
            x: brushing.works ? 78 + 26 * Math.sin(art.t * 7) : 52; y: brushing.works ? 58 : 34 + 6 * Math.sin(art.t * 2); width: 200; height: 50
            Row { x: 16; spacing: 4; Repeater { model: 11; Rectangle { width: 5; height: 24; radius: 1; color: T.muted } } }
            Rectangle { x: 8; y: 22; width: 112; height: 16; radius: 6; color: T.frame }
            Rectangle { x: 112; y: 24; width: 86; height: 12; radius: 6; color: T.frame }
        }
    }
    // A cloth wipes the middle of the plate, from above
    Item {
        id: wiping
        visible: art.kind === "wipe"; x: 52; width: 200; height: 138
        Rectangle { width: 200; height: 138; radius: 10; color: T.button }
        Rectangle { x: 62; y: 44; width: 76; height: 50; radius: 25; color: T.line; opacity: 0.4 + 0.5 * Math.abs(Math.cos(art.t * 0.6)) }
        Rectangle { x: 72 + 42 * Math.cos(art.t * 3); y: 46 + 26 * Math.sin(art.t * 3); width: 56; height: 46; radius: 9; color: T.hot }
    }
    // New filament goes into the tube: the large picture, small and without its background
    readonly property bool general: true
    Loader { x: -98; y: -52; width: 500; height: 236; scale: 0.61; active: art.visible && art.kind === "pull"; source: active ? "ScenePull.qml" : "" }
    // Something that has no picture of its own
    Item {
        visible: art.placed; width: 304; height: 138
        Rectangle { x: 62; y: 122; width: 180; height: 10; radius: 4; color: T.button }
        Rectangle { x: 20; y: 22; width: 264; height: 10; radius: 5; color: T.frame }
        Hotend { on: ui.leftMoves; x: art.placed && ui.leftMoves ? art.along(ui.carriageX) : 3
            Behavior on x { enabled: art.visible && art.placed; XAnimator { duration: 900 } } }
        Hotend { on: !ui.leftMoves; x: art.placed && !ui.leftMoves ? art.along(ui.carriageX) : 263
            Behavior on x { enabled: art.visible && art.placed; XAnimator { duration: 900 } } }
    }
    Item {
        visible: art.waits; width: 304; height: 138
        Hotend { x: 133; y: 8; on: true }
        Repeater {
            model: 3
            Rectangle {
                id: dot
                x: 122 + index * 24; y: 112; width: 12; height: 12; radius: 6; color: T.hot; opacity: 0.25
                SequentialAnimation {
                    running: !ui.dark && art.visible && art.waits && art.going; loops: Animation.Infinite
                    PauseAnimation { duration: index * 300 }
                    OpacityAnimator { target: dot; from: 0.25; to: 1; duration: 450 }
                    OpacityAnimator { target: dot; from: 1; to: 0.25; duration: 450 }
                    PauseAnimation { duration: 900 - index * 300 }
                }
            }
        }
    }
}
