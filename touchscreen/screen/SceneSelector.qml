import QtQuick 2.12

// The filament selector, inside the AFS. It is the AFS of ScenePull.qml: six inlets, 6 at the top, filament from the right.
// The selector goes up and down along them. Its end switch is below inlet 1. In the Filament Selector Test
// (quick_change, SELECTOR_TEST) it makes the same moves as the printer, in the same order and at the speed in test.
Item {
    id: s
    readonly property var test: (ui.s.quick_change || {}).selector_test || null
    readonly property string phase: test ? test.phase || "homing" : /^Homing the filament selector/.test(ui.message) ? "homing" : "moving"
    readonly property real speed: test && test.speed > 0 ? test.speed : 30
    readonly property real accel: test && test.accel > 0 ? test.accel : 100
    readonly property var order: [1, 6, 1, 5, 1, 4, 1, 3, 1, 2, 6, 2, 5, 2, 4, 2, 3, 6, 3, 5, 3, 4, 6, 4, 5, 6, 5, 4, 3, 2, 1]
    property real from: 0
    onPhaseChanged: from = art.t
    onSpeedChanged: from = art.t
    // One move of d inlets (10 mm each): seconds, and how far it is after c seconds
    function lasts(d, v, a) { d = Math.abs(d) * 10; return d <= v * v / a ? 2 * Math.sqrt(d / a) : d / v + v / a }
    function gone(d, v, a, c) {
        d = Math.abs(d) * 10
        var all = lasts(d / 10, v, a), top = Math.min(v, Math.sqrt(d * a)), up = top / a
        return c >= all ? d / 10 : (c < up ? a * c * c / 2 : c < all - up ? top * up / 2 + top * (c - up) : d - a * (all - c) * (all - c) / 2) / 10
    }
    readonly property var starts: { var l = [0]; for (var i = 1; i < order.length; i++) l.push(l[i - 1] + lasts(order[i] - order[i - 1], speed, accel) + 0.05); return l }
    readonly property real c: (art.t - from) % (phase === "moving" ? starts[starts.length - 1] : phase === "checking" ? 5 : 6)
    readonly property int leg: { if (phase !== "moving") return 0; var i = 0; while (i < starts.length - 2 && c >= starts[i + 1]) i++; return i }
    // Where the selector is: 1 to 6 at an inlet, 0.5 at the end switch
    readonly property real at: {
        if (phase === "moving") { var a = order[leg], b = order[leg + 1]; return a + (b > a ? 1 : -1) * gone(b - a, speed, accel, c - starts[leg]) }
        // To compare the position: from inlet 2 slowly to the switch, and back
        if (phase === "checking") return c < 3 ? 2 - 0.5 * c : 0.5 + 1.5 * art.step(c, 3.2, 4)
        // Homing: down to the switch, a short move back, slowly to the switch again, then to inlet 1
        return c < 2.2 ? 3 - 2.5 * c / 2.2 : c < 2.5 ? 0.5 + 0.25 * (c - 2.2) / 0.3 : c < 3.3 ? 0.75 - 0.25 * (c - 2.5) / 0.8 : 0.5 + 0.5 * art.step(c, 3.6, 4.2)
    }
    readonly property int near: Math.abs(at - Math.round(at)) < 0.12 ? Math.round(at) : 0
    readonly property bool touches: at < 0.53
    function place(n) { return 212 - 30 * n }

    Rectangle { x: 120; y: 4; width: 260; height: 228; radius: 12; color: T.hollow; border.width: 2; border.color: T.frame }
    Repeater {
        model: 6
        Item {
            readonly property int n: 6 - index
            readonly property bool on: s.near === n
            y: s.place(n)
            Rectangle { x: 60; y: -4; width: 380; height: 8; color: parent.on ? T.ok : T.button; border.width: 1; border.color: T.frame }
            Rectangle { x: 366; y: -11; width: 26; height: 22; radius: 8; color: T.hollow; border.width: 2; border.color: T.frame }
            Rectangle { x: 314; y: -12; width: 36; height: 24; radius: 12; color: parent.on ? T.ok : T.hollow; border.width: parent.on ? 0 : 1; border.color: T.frame }
            Txt { x: 314; y: -12; width: 36; height: 24; horizontalAlignment: Text.AlignHCenter; size: 18; bold: 600; color: parent.on ? (T.lit ? T.white : T.dark) : T.muted; text: parent.n }
        }
    }
    // The rail, and the end switch at its lower end
    Rectangle { x: 217; y: 12; width: 6; height: 206; radius: 3; color: T.frame }
    Rectangle { x: 196; y: 211; width: 48; height: 14; radius: 4; color: s.touches ? T.hot : T.button; border.width: 2; border.color: T.frame }
    // The selector
    Rectangle { x: 184; y: s.place(s.at) - 13; width: 72; height: 26; radius: 8; color: T.hot; border.width: 2; border.color: T.frame }
    Rectangle { x: 212; y: s.place(s.at) - 8; width: 16; height: 16; radius: 8; color: T.hollow; border.width: 2; border.color: T.frame }
}
