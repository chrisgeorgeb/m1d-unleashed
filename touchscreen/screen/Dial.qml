import QtQuick 2.12

// A panel with a value that changes here: - and + in steps, or type it after a touch on the number.
// With "heater" it looks as the tile on Home: its icon, the reading with the set value one time, and an edge while it is on
Rectangle {
    id: dial
    property string label: ""
    property string heater: ""      // "bed", "box" or "T3"
    property string icon: ""
    property string key: ""
    property string side: ""        // a short word at the right of the title
    property string says: ""        // the value in words
    property bool downs: true
    property bool ups: true
    signal less()
    signal more()
    signal typed()
    readonly property real target: heater !== "" ? (ui.heaters[heater] || [0, 0])[1] || 0 : 0
    readonly property bool heats: heater !== "" && ui.isHeating(heater, target)
    readonly property bool runs: heater !== "" && ui.isWarm(heater, target)
    readonly property bool cools: heater !== "" && ui.isCooling(heater, target)
    readonly property color edge: heats ? T.hot : cools ? T.coolTint : T.ok
    height: 124; radius: 14; color: T.panel
    border.width: heats || runs || cools ? 1.5 : 0; border.color: Qt.rgba(edge.r, edge.g, edge.b, 0.75)
    Item {
        id: sign
        visible: dial.icon !== ""; x: 16; y: 11; width: 26; height: 26
        readonly property bool moves: dial.heats && dial.icon === "heater"
        HeatIcon { visible: sign.moves && sign.visible; anchors.fill: parent }
        Image { anchors.fill: parent; source: !sign.visible || sign.moves ? "" : dial.heats || dial.runs || dial.cools ? "icons/" + dial.icon + (dial.heats ? "-o" : dial.cools ? "-b" : "-g") + (T.lit ? "d" : "") + ".png" : T.icon(dial.icon, ""); smooth: true; mipmap: true }
    }
    Txt { x: sign.visible ? 52 : 14; y: 10; width: dial.width - x - 14; size: 20; bold: 600; text: T.wideIf(dial.label, 11) }
    Txt { anchors.right: parent.right; anchors.rightMargin: 14; y: 11; size: 18; color: T.muted; text: dial.side }
    // The signs are 78 wide, and only the middle of the number opens the pad. A long number can lie over their empty edges
    Plain { x: 2; y: 44; width: 78; icon: "minus"; enabled: dial.enabled && dial.downs; onTapped: dial.less() }
    Plain { x: dial.width - 80; y: 44; width: 78; icon: "plus"; enabled: dial.enabled && dial.ups; onTapped: dial.more() }
    Rectangle {
        x: 80; y: 44; width: dial.width - 160; height: 70; radius: 10; color: number.pressed ? T.pressed : "transparent"
        Txt { x: -18; width: parent.width + 36; height: parent.height; horizontalAlignment: Text.AlignHCenter; size: 24; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 18
              color: !dial.enabled ? T.muted : dial.heater !== "" ? ui.warmth(dial.heater, dial.target, T.text) : ui.pending(dial.key) ? T.hot : T.text; text: dial.heater !== "" ? ui.readingOf(dial.heater) : dial.says }
        MouseArea { id: number; anchors.fill: parent; enabled: dial.enabled; onClicked: dial.typed() }
    }
}
