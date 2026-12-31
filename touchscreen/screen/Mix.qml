import QtQuick 2.12

// A custom filament colour: with a wheel, with sliders or as a code. All three change the same colour
Rectangle {
    id: mix
    property real hue: 0
    property real strong: 1
    property real bright: 1
    property var action: null
    property int way: 0             // 0 wheel, 1 sliders, 2 code
    property string typed: ""       // the code, while it is typed
    readonly property bool whole: way !== 2 || typed.length === 6
    readonly property color made: Qt.hsva(hue, strong, bright, 1)
    readonly property string code: String(made).slice(1).toUpperCase()
    function take(from) { var c = Qt.darker(from, 1); hue = Math.max(0, c.hsvHue); strong = c.hsvSaturation; bright = c.hsvValue }
    function show(from, f) { take(from || "#ffffff"); way = 0; action = f; visible = true }
    function press(k) {
        var t = k === "del" ? typed.slice(0, -1) : typed.length >= 6 ? k : typed + k       // after a full code, a key begins a new one
        typed = t
        if (t.length === 6) take("#" + t)
    }
    visible: false; color: T.shade
    MouseArea { anchors.fill: parent }
    Rectangle {
        anchors.centerIn: parent; width: 740; height: 456; radius: 18; color: T.panel
        Txt { x: 20; y: 16; height: 60; size: 26; bold: 600; text: "Custom Colour" }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 20; y: 14; spacing: 8
            Repeater {
                model: ["Wheel", "Sliders", "Code"]
                Btn { width: 124; height: 62; on: mix.way === index; label: modelData; onTapped: { mix.way = index; mix.typed = mix.code } }
            }
        }
        Rectangle { x: 20; y: 92; width: 190; height: 190; radius: 14; color: mix.made; border.width: 1; border.color: T.line }
        Txt { x: 20; y: 290; width: 190; height: 28; horizontalAlignment: Text.AlignHCenter; bold: 600; text: T.colourName(mix.made) }
        Txt { visible: mix.way !== 2; x: 20; y: 318; width: 190; height: 26; horizontalAlignment: Text.AlignHCenter; size: 19; color: T.muted; text: "#" + mix.code }
        // The angle is the colour, the distance from the centre is the strength. The brightness only darkens the ready picture, so a move costs almost nothing
        Item {
            visible: mix.way === 0; x: 242; y: 90; width: 264; height: 264
            Image { anchors.fill: parent; source: mix.visible ? "icons/wheel.png" : ""; smooth: true }
            Rectangle { anchors.fill: parent; radius: 132; color: "#000000"; opacity: 1 - mix.bright }
            Rectangle {
                x: 132 + 131 * mix.strong * Math.cos(mix.hue * 2 * Math.PI) - 18; y: 132 - 131 * mix.strong * Math.sin(mix.hue * 2 * Math.PI) - 18; width: 36; height: 36; radius: 18
                color: mix.made; border.width: 4; border.color: T.white
                Rectangle { anchors.fill: parent; anchors.margins: -2; radius: 20; color: "transparent"; border.width: 2; border.color: "#121518" }
            }
            MouseArea {
                anchors.fill: parent; anchors.margins: -14; preventStealing: true
                function pick(m) {
                    var x = m.x - 146, y = 146 - m.y, a = Math.atan2(y, x) / (2 * Math.PI)
                    if (mix.bright < 0.05) mix.bright = 1
                    mix.strong = Math.min(1, Math.sqrt(x * x + y * y) / 131); mix.hue = Math.min(0.999, a < 0 ? a + 1 : a)
                }
                onPressed: pick(mouse)
                onPositionChanged: pick(mouse)
            }
        }
        Txt { visible: mix.way === 0; x: 560; y: 84; width: 140; height: 24; horizontalAlignment: Text.AlignHCenter; size: 19; color: T.muted; text: "Brightness" }
        MixStrip { visible: mix.way === 0; x: 590; y: 126; width: 80; height: 222; upright: true; key: "bright" }
        Column {
            visible: mix.way === 1; x: 234; y: 92; spacing: 10
            Repeater {
                model: [["Colour", "hue"], ["Strength", "strong"], ["Brightness", "bright"]]
                Item {
                    width: 486; height: 78
                    Txt { height: 24; size: 19; color: T.muted; text: modelData[0] }
                    MixStrip { y: 30; width: 486; height: 42; key: modelData[1] }
                }
            }
        }
        Item {
            visible: mix.way === 2; x: 234; y: 92; width: 486; height: 262
            Rectangle {
                width: 400; height: 60; radius: 10; color: T.bg; border.width: 2; border.color: T.line
                Txt { x: 18; height: 60; size: 30; bold: 600; text: "#" + mix.typed + "______".slice(mix.typed.length) }
            }
            Btn { typed: true; x: 408; width: 78; height: 60; icon: "delete"; enabled: mix.typed !== ""; onTapped: mix.press("del") }
            Grid {
                y: 68; columns: 6; spacing: 6
                Repeater {
                    model: ["1", "2", "3", "A", "B", "C", "4", "5", "6", "D", "E", "F", "7", "8", "9", "0"]
                    Btn { typed: true; width: 76; height: 60; size: 24; label: modelData; onTapped: mix.press(modelData) }
                }
            }
        }
        Btn { x: 234; y: 366; width: 238; height: 74; kind: "cancel"; label: "Cancel"; onTapped: mix.visible = false }
        Btn { x: 482; y: 366; width: 238; height: 74; kind: "main"; label: "Use this colour"; enabled: mix.whole; onTapped: { mix.visible = false; if (mix.action) mix.action(String(mix.made)) } }
    }
}
