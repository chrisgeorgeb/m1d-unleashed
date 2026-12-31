import QtQuick 2.12

// A button. kind: "plain" (grey), "main" (one per page), "stop" (red), "tile", or "cancel" (an edge without a fill)
Rectangle {
    id: btn
    property string kind: "plain"
    property string label: ""
    property string sub: ""
    property color subColor: T.muted
    property string icon: ""
    property int iconWidth: 26      // a narrow icon has no empty edges, so that it and the word are in the centre
    property string time: ""        // a tile for a job: how long it takes, at the right
    property bool on: false
    property int size: 21
    property bool opens: false      // a tile that opens a page: an arrow at the right
    property var flips: null        // a tile that switches: true or false, with a toggle at the right
    property var check: null        // one of a list of choices: true or false, with a green box for the chosen one
    property bool runs: flips === true  // a tile for something that is on: a green icon and edge
    property bool heats: false          // or for something that heats: orange
    property bool cools: false          // or for something too hot that cools down to its temperature: blue
    property bool typed: false      // a key: it acts when pressed, so fast typing loses nothing
    property bool idle: false       // Save with nothing to save: only an edge, and a touch does nothing
    property string why: ""         // the reason while it is grey, for Why.qml
    signal tapped()

    readonly property bool bin: icon === "trash-2"         // a delete bin is red on every page, faint red while it cannot be used
    readonly property bool red: kind === "stop" || bin
    readonly property bool main: kind === "main" && enabled && !idle      // only when it can be pressed
    implicitWidth: Math.max(70, row.width + 40)
    implicitHeight: 70
    radius: kind === "tile" ? 14 : 12
    // One that is off is faint and has no edge, so that it differs from Cancel
    color: idle ? "transparent" : !enabled && !on ? (bin ? Qt.rgba(T.stop.r, T.stop.g, T.stop.b, 0.4) : kind === "tile" ? T.panel : kind === "cancel" ? "transparent" : Qt.rgba(T.button.r, T.button.g, T.button.b, 0.4)) : kind === "cancel" ? (area.pressed ? T.pressed : "transparent") : red ? (area.pressed ? T.stopDown : T.stop) : main ? (area.pressed ? T.mainDown : T.main)
                : area.pressed || on ? T.pressed : kind === "tile" ? T.panel : T.button
    border.width: idle ? 2 : (runs || heats || cools) && kind === "tile" && !on ? 1.5 : (on && check === null) || (kind === "cancel" && enabled) ? 2 : 0
    border.color: idle ? T.off : (runs || heats || cools) && kind === "tile" && !on ? Qt.rgba(edge.r, edge.g, edge.b, 0.75) : kind === "cancel" ? T.off : enabled ? T.text : T.line
    readonly property color edge: heats ? T.hot : cools ? T.coolTint : T.ok

    Row {
        id: row
        opacity: btn.enabled ? 1 : btn.kind === "tile" ? 0.75 : 0.55
        spacing: btn.kind === "tile" ? 14 : 10
        x: btn.kind === "tile" ? 16 : (btn.width - width) / 2
        anchors.verticalCenter: parent.verticalCenter

        Rectangle {
            visible: btn.check !== null; width: 26; height: 26; radius: 6; anchors.verticalCenter: parent.verticalCenter
            color: btn.check ? T.ok : "transparent"; border.width: btn.check ? 0 : 2; border.color: T.muted; opacity: btn.enabled ? 1 : 0.5
            Image { visible: btn.check === true; anchors.centerIn: parent; width: 20; height: 20; source: visible ? (T.lit ? "icons/check.png" : "icons/check-d.png") : ""; smooth: true; mipmap: true }
        }
        Image {
            visible: btn.icon !== ""
            readonly property bool moves: btn.heats && btn.icon === "heater"
            HeatIcon { visible: parent.moves && parent.visible; anchors.fill: parent }
            source: !visible || moves ? "" : btn.heats ? "icons/" + btn.icon + (T.lit ? "-od" : "-o") + ".png" : btn.cools ? "icons/" + btn.icon + (T.lit ? "-bd" : "-b") + ".png" : btn.runs ? "icons/" + btn.icon + (T.lit ? "-gd" : "-g") + ".png" : T.icon(btn.icon, btn.main ? "main" : btn.bin || btn.kind === "stop" && btn.enabled ? "stop" : "")
            opacity: btn.enabled ? 1 : 0.6
            width: visible ? btn.iconWidth : 0; height: 26
            smooth: true; mipmap: true
            anchors.verticalCenter: parent.verticalCenter
        }
        Column {
            visible: btn.label !== ""
            anchors.verticalCenter: parent.verticalCenter
            Txt {
                text: btn.label
                size: btn.size
                bold: btn.kind === "tile" ? 500 : 600
                horizontalAlignment: btn.kind === "tile" ? Text.AlignLeft : Text.AlignHCenter; lineHeight: lineCount > 1 ? 0.88 : 1       // two lines: a "\n" in the label
                color: !btn.enabled || btn.idle ? T.muted : btn.main ? T.mainText : btn.red ? T.white : T.text
            }
            Txt { visible: btn.sub !== ""; text: btn.sub; size: 19; color: btn.subColor; width: btn.time !== "" ? btn.width - 148 : implicitWidth; wrapMode: btn.time !== "" ? Text.WordWrap : Text.NoWrap; maximumLineCount: btn.time !== "" ? 2 : 1 }
        }
    }
    Txt { visible: btn.time !== ""; anchors.right: parent.right; anchors.rightMargin: 16; height: parent.height; size: 20; bold: 600; color: T.timeTint; opacity: row.opacity; text: btn.time }
    Image { visible: btn.opens && btn.kind === "tile"; anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; width: 24; height: 24; source: visible ? T.icon("chevron-right-m") : ""; smooth: true; mipmap: true }
    Toggle { visible: btn.flips !== null; anchors.right: parent.right; anchors.rightMargin: 14; y: small ? parent.height / 2 - 28 : (parent.height - height) / 2; on: btn.flips === true; small: btn.width < 200 }
    MouseArea { id: area; anchors.fill: parent; enabled: !btn.idle; onPressed: if (btn.typed) btn.tapped(); onClicked: if (!btn.typed) btn.tapped() }
}
