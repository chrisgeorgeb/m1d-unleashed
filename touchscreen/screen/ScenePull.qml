import QtQuick 2.12

// New filament that was put into the AFS: from the spool into its inlet, through the AFS, then along the tube. It stops
// before the head, and nothing heats. The job page shows the real way (ui.pulls), Home the general one (Art.qml sets "general").
Item {
    id: s
    readonly property bool fails: art.failed >= 0          // the result of a load that failed: it runs to the place where it stopped
    readonly property var p: fails ? { head: art.failed, distance: null, total: null } : ui.backNow || ui.pulls || ({ head: -1, distance: null, total: null })
    readonly property color c: p.head >= 0 && ui.heads[p.head] ? ui.heads[p.head].color || "#ffffff" : "#ffffff"
    readonly property bool general: art.general === true
    readonly property bool far: fails ? true : general ? ui.pullsFar : p.total !== null && p.total > 0
    readonly property real first: 0.08      // of the tube: Sovol's first 100 mm
    readonly property real most: 0.86       // of the tube: it waits here
    // Where the end of the filament must be. distance and total include the first 100 mm. "real" follows it softly, because the printer tells it in steps of 50 mm
    readonly property real goal: p.total > 100 ? first + (most - first) * (p.over ? 1 : Math.max(0, Math.min(1, (p.distance - 100) / (p.total - 100)))) : first * Math.min(1, art.t / 3)
    property real real: 0
    readonly property real turn: art.t % (fails ? 5 : far ? 6.5 : 4)
    readonly property real stop: art.early === true ? 0.02 : most
    readonly property real tip: fails ? stop * Math.max(0, Math.min(1, turn / 2.4)) : general ? (far ? most : first) * Math.max(0, Math.min(1, turn / (far ? 5 : 2.5))) : real
    readonly property bool runs: fails ? turn < 2.4 : general ? turn < (far ? 5 : 2.5) : p.over !== true
    property real way: 0                    // how far the filament has moved
    Component.onCompleted: real = goal
    Connections { target: art; onTChanged: { s.real += (s.goal - s.real) * 0.06; if (s.runs) s.way = ui.backs ? (s.way > 1.6 ? s.way - 1.6 : s.way + 4800) : s.way + 1.6 } }

    // The way of the filament: spool, inlet, AFS, tube, head. Points every 4 px, with the direction in each
    readonly property int feeder: ((ui.s.auxiliary_feed || {}).nozzle_to_channel || {})[p.head] || p.head      // usually the same number
    readonly property int row: feeder >= 1 && feeder <= 6 ? feeder : 3
    readonly property int inlet: 200 - 26 * row
    readonly property var points: {
        function curve(a, b, c, d, n) { var out = []; for (var i = 0; i < n; i++) { var f = i / n, g = 1 - f; out.push([0, 1].map(function(k) { return g * g * g * a[k] + 3 * g * g * f * b[k] + 3 * g * f * f * c[k] + f * f * f * d[k] })) } return out }
        var l = curve([440, 134], [404, 134], [408, inlet], [372, inlet], 60).concat([[372, inlet]], curve([292, inlet], [180, inlet], [50, -58], [50, 138], 160), [[50, 138]])
        var out = [], gone = 0, next = 0
        for (var i = 1; i < l.length; i++) {
            var dx = l[i][0] - l[i - 1][0], dy = l[i][1] - l[i - 1][1], d = Math.sqrt(dx * dx + dy * dy)
            while (next <= gone + d) { var f = (next - gone) / d; out.push({ px: l[i - 1][0] + dx * f, py: l[i - 1][1] + dy * f, a: Math.atan2(dy, dx) * 57.296 }); next += 4 }
            gone += d
        }
        return out
    }
    readonly property int tubeFrom: { for (var i = 0; i < points.length; i++) if (points[i].px <= 292) return i; return 0 }
    readonly property int tubeSize: points.length - tubeFrom
    readonly property real end: tubeFrom + tip * tubeSize
    readonly property int shown: Math.floor(end)        // a whole number, so that the points look at it only when it changes
    function point(i) { return points[Math.max(0, Math.min(points.length - 1, Math.round(i)))] }

    // The spool. It turns while it gives filament
    Item {
        x: 382; y: 116; width: 112; height: 112
        Rectangle { width: 112; height: 112; radius: 56; color: T.hollow; border.width: 3; border.color: T.frame }
        Rectangle { x: 13; y: 13; width: 86; height: 86; radius: 43; color: s.c; border.width: 1; border.color: T.frame }
        Repeater { model: 2; Rectangle { x: 21 + index * 8; y: x; width: 112 - 2 * x; height: width; radius: width / 2; color: "transparent"; border.width: 1; border.color: T.marks(s.c); opacity: 0.35 } }
        Item {
            width: 112; height: 112; rotation: -s.way * 1.3 % 360
            Rectangle { x: 36; y: 36; width: 40; height: 40; radius: 20; color: T.hollow; border.width: 3; border.color: T.frame }
            Repeater { model: 3; Rectangle { x: 54; y: 39; width: 4; height: 34; color: T.frame; rotation: index * 60; antialiasing: true } }
            Rectangle { x: 49; y: 49; width: 14; height: 14; radius: 7; color: T.hollow; border.width: 3; border.color: T.frame }
        }
    }
    // The tube, empty at first, and the place where the filament waits
    Rectangle { visible: s.far && !s.fails; readonly property var at: s.point(s.tubeFrom + s.most * s.tubeSize + 2); x: at.px - 2; y: at.py - 17; width: 4; height: 34; radius: 2; rotation: at.a; antialiasing: true; color: T.ok }
    Repeater { model: s.tubeSize; Rectangle { readonly property var at: s.point(s.tubeFrom + index); x: at.px - 10; y: at.py - 10; width: 20; height: 20; radius: 10; color: T.frame } }
    Repeater { model: s.tubeSize; Rectangle { readonly property var at: s.point(s.tubeFrom + index); x: at.px - 8; y: at.py - 8; width: 16; height: 16; radius: 8; color: T.hollow } }
    // The filament, with marks that run along it
    Repeater { model: T.hides(s.c) || T.lit ? s.points.length : 0; Rectangle { readonly property var at: s.point(index); visible: index <= s.shown; x: at.px - 6.5; y: at.py - 6.5; width: 13; height: 13; radius: 6.5; color: T.frame } }
    Repeater { model: s.points.length; Rectangle { readonly property var at: s.point(index); visible: index <= s.shown; x: at.px - 5.5; y: at.py - 5.5; width: 11; height: 11; radius: 5.5; color: s.c } }
    Repeater {
        model: Math.ceil(s.points.length / 6)
        Rectangle {
            readonly property real i: index * 6 + s.way / 4 % 6
            readonly property int low: Math.min(s.points.length - 2, Math.floor(i))
            readonly property var at: s.point(low)
            readonly property var then: s.point(low + 1)
            visible: i < s.end - 0.6 && i < s.points.length - 1
            x: at.px + (then.px - at.px) * (i - low) - 4.5; y: at.py + (then.py - at.py) * (i - low) - 5.5
            width: 9; height: 11; rotation: at.a; antialiasing: true; color: T.marks(s.c)
        }
    }
    Head2 { x: 21; y: 134; k: 0.76 }
    // Where it stopped
    Item {
        readonly property var at: s.point(s.tubeFrom + s.stop * s.tubeSize)
        visible: s.fails; opacity: Math.max(0, Math.min(1, (s.turn - 2.3) * 5)); z: 5
        x: at.px - 21; y: at.py - 21; width: 42; height: 42
        Rectangle { anchors.centerIn: parent; width: 42 + 12 * Math.abs(Math.sin(art.t * 3)); height: width; radius: width / 2; color: T.bad; opacity: 0.25 }
        Rectangle { anchors.fill: parent; radius: 21; color: T.panel; border.width: 3; border.color: T.bad }
        Repeater { model: 2; Rectangle { x: 19; y: 10; width: 4; height: 22; radius: 2; color: T.bad; rotation: index ? 45 : -45; antialiasing: true } }
    }

    // The AFS: six inlets, 6 at the top, with a number beside each. The number of this filament is lit
    Rectangle { x: 292; y: 6; width: 80; height: 224; radius: 10; color: T.hollow; border.width: 2; border.color: T.frame }
    Rectangle { x: 304; y: 12; width: 36; height: 212; radius: 8; color: "transparent"; border.width: 1; border.color: T.frame }
    Txt { x: 304; y: 13; width: 36; height: 20; horizontalAlignment: Text.AlignHCenter; size: 18; bold: 600; color: T.muted; text: "\u00ab" }
    Repeater {
        model: 6
        Item {
            readonly property int n: 6 - index
            readonly property bool on: s.feeder === n
            y: 200 - 26 * n
            Rectangle { visible: parent.on; x: 303; y: -15; width: 38; height: 30; radius: 15; color: T.ok; opacity: 0.25 + 0.2 * Math.sin(art.t * 4) }
            Rectangle { x: 308; y: -10; width: 28; height: 20; radius: 10; color: parent.on ? T.ok : "transparent" }
            Txt { x: 304; y: -11; width: 36; height: 22; horizontalAlignment: Text.AlignHCenter; size: 17; bold: 600; color: parent.on ? (T.lit ? T.white : T.dark) : T.muted; text: parent.n }
            Rectangle { x: 352; y: -10; width: 14; height: 20; radius: 7; color: T.hollow; border.width: 2; border.color: T.frame }
            Rectangle { visible: parent.on; x: 357; y: -5.5; width: 18; height: 11; color: s.c; border.width: T.hides(s.c) || T.lit ? 1 : 0; border.color: T.frame }
        }
    }
    Column { x: 304; y: 186; Repeater { model: ["A", "F", "S"]; Txt { width: 36; height: 12; horizontalAlignment: Text.AlignHCenter; size: 13; bold: 600; color: T.text; text: modelData } } }
}
