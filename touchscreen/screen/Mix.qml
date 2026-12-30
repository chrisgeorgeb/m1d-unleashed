import QtQuick 2.12

// Mix a filament colour: which colour, how strong, how bright
Rectangle {
    id: mix
    property real hue: 0
    property real strong: 1
    property real bright: 1
    property var action: null
    readonly property color made: Qt.hsva(hue, strong, bright, 1)
    function show(from, f) {
        var c = Qt.darker(from || "#ffffff", 1)
        hue = Math.max(0, c.hsvHue); strong = c.hsvSaturation; bright = c.hsvValue; action = f; visible = true
    }
    visible: false; color: T.shade
    MouseArea { anchors.fill: parent }
    Rectangle {
        anchors.centerIn: parent; width: 740; height: 420; radius: 18; color: T.panel
        Txt { x: 20; y: 16; size: 26; bold: 600; text: "Mix a colour" }
        Rectangle { x: 20; y: 70; width: 170; height: 170; radius: 14; color: mix.made; border.width: 1; border.color: T.line }
        Txt { x: 20; y: 250; width: 170; horizontalAlignment: Text.AlignHCenter; color: T.muted; text: String(mix.made).toUpperCase() }
        Column {
            x: 214; y: 62; spacing: 4
            Repeater {
                model: [["Colour", "hue"], ["Strength", "strong"], ["Brightness", "bright"]]
                Item {
                    readonly property string key: modelData[1]
                    width: 506; height: 78
                    Txt { height: 24; size: 19; color: T.muted; text: modelData[0] }
                    Rectangle {         // a gradient runs down in this Qt unless told otherwise
                        id: strip
                        y: 30; width: 506; height: 40; radius: 10
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop { position: 0; color: strip.at(0) } GradientStop { position: 0.17; color: strip.at(0.17) } GradientStop { position: 0.33; color: strip.at(0.33) }
                            GradientStop { position: 0.5; color: strip.at(0.5) } GradientStop { position: 0.67; color: strip.at(0.67) } GradientStop { position: 0.83; color: strip.at(0.83) } GradientStop { position: 1; color: strip.at(1) }
                        }
                        function at(p) { return key === "hue" ? Qt.hsva(Math.min(0.999, p), 1, 1, 1) : key === "strong" ? Qt.hsva(mix.hue, p, mix.bright, 1) : Qt.hsva(mix.hue, mix.strong, p, 1) }
                        Rectangle { x: mix[key] * 506 - 12; y: -5; width: 24; height: 50; radius: 8; color: "transparent"; border.width: 4; border.color: T.text }
                        MouseArea {
                            anchors.fill: parent; anchors.margins: -12; preventStealing: true
                            function pick(x) { if (key === "hue") { if (mix.strong < 0.05) mix.strong = 1; if (mix.bright < 0.05) mix.bright = 1 } mix[key] = Math.max(0, Math.min(key === "hue" ? 0.999 : 1, (x - 12) / 506)) }
                            onPressed: (mouse) => { pick(mouse.x) }
                            onPositionChanged: (mouse) => { pick(mouse.x) }
                        }
                    }
                }
            }
        }
        Btn { x: 214; y: 324; width: 248; height: 78; kind: "cancel"; label: "Cancel"; onTapped: mix.visible = false }
        Btn { x: 472; y: 324; width: 248; height: 78; kind: "main"; label: "Use this colour"; onTapped: { mix.visible = false; if (mix.action) mix.action(mix.made) } }
    }
}
