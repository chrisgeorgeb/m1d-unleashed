import QtQuick 2.12

// A toolhead that heats or cools, with its real temperature and its target. 304 x 138, or 170 x 88 when small.
// head: 0 to 6, or -1 when the printer does not say which one: then the head alone
Item {
    id: hot
    property int head: -1
    property real now: 0
    property real target: 0
    property bool cools: false
    property bool small: false
    property bool going: true
    readonly property color tint: cools ? T.timeTint : T.hot
    readonly property real power: told && target > 25 ? Math.max(0, Math.min(1, (now - 25) / (target - 25))) : 1
    readonly property bool told: head >= 0 && now > 0
    readonly property real k: small ? 0.66 : 1
    width: small ? 170 : 304; height: small ? 88 : 138
    HeatFlow { x: tool.x; y: tool.y; k: hot.k; cools: hot.cools; going: hot.going; power: hot.power }
    Head2 { id: tool; k: hot.k; x: !hot.told ? (hot.width - width) / 2 : hot.small ? 36 : 56; y: hot.small ? 2 : 5; heats: true; lit: hot.cools ? 0 : 0.3 + 0.7 * hot.power }
    Column {
        visible: hot.told; x: hot.small ? 116 : 178; anchors.verticalCenter: parent.verticalCenter
        // Several heat together, and this is one of them
        Txt { visible: !hot.small && ui.work !== null && (ui.work.heats || []).length > 1; height: 28; size: 23; bold: 600; text: "T" + hot.head }
        Txt { height: hot.small ? 32 : 46; size: hot.small ? 28 : 42; bold: 600; color: hot.tint; text: Math.round(hot.now) + "\u00b0" }
        Txt { visible: hot.target > 0; height: hot.small ? 24 : 28; size: hot.small ? 19 : 23; color: T.muted; text: "to " + Math.round(hot.target) + "\u00b0" }
    }
}
