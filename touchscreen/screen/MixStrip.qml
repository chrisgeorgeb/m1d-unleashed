import QtQuick 2.12

// One value of a colour, on a bar with all its colours: hue, strong or bright. Sideways or upright
Rectangle {
    id: strip
    property string key: "bright"
    property bool upright: false
    readonly property real span: upright ? height : width
    radius: 10
    function at(p) { return key === "hue" ? Qt.hsva(Math.min(0.999, p), 1, 1, 1) : key === "strong" ? Qt.hsva(mix.hue, p, mix.bright, 1) : Qt.hsva(mix.hue, mix.strong, p, 1) }
    function from(p) { return at(upright ? 1 - p : p) }
    gradient: Gradient {        // it runs down unless told otherwise
        orientation: strip.upright ? Gradient.Vertical : Gradient.Horizontal
        GradientStop { position: 0; color: strip.from(0) } GradientStop { position: 0.17; color: strip.from(0.17) } GradientStop { position: 0.33; color: strip.from(0.33) }
        GradientStop { position: 0.5; color: strip.from(0.5) } GradientStop { position: 0.67; color: strip.from(0.67) } GradientStop { position: 0.83; color: strip.from(0.83) } GradientStop { position: 1; color: strip.from(1) }
    }
    Rectangle {
        readonly property real way: (strip.upright ? 1 - mix[strip.key] : mix[strip.key]) * strip.span - 12
        x: strip.upright ? -5 : way; y: strip.upright ? way : -5; width: strip.upright ? strip.width + 10 : 24; height: strip.upright ? 24 : strip.height + 10
        radius: 8; color: "transparent"; border.width: 4; border.color: T.text
    }
    MouseArea {
        anchors.fill: parent; anchors.margins: -12; preventStealing: true
        function pick(m) {
            var p = Math.max(0, Math.min(1, ((strip.upright ? m.y : m.x) - 12) / strip.span))
            if (strip.upright) p = 1 - p
            if (strip.key === "hue") { if (mix.strong < 0.05) mix.strong = 1; if (mix.bright < 0.05) mix.bright = 1; p = Math.min(0.999, p) }
            mix[strip.key] = p
        }
        onPressed: pick(mouse)
        onPositionChanged: pick(mouse)
    }
}
