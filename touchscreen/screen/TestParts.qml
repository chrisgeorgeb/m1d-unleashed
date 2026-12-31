import QtQuick 2.12

// The last result of a self-test: one tile for each value. The System Test has a tile for each part first, and a touch on it shows the values of that part
Item {
    id: page
    property var groups: []         // { name, state, rows: [{ name, value, state }] }
    property string foot: ""        // the first fault, in words
    property color footColor: T.bad
    property string part: ""        // the part that is open, "" for the four tiles
    readonly property var open1: groups.filter(function(g) { return g.name === page.part || groups.length === 1 })[0] || null
    // The words in the foot tell of the first of the worst values, so they stand only at its part
    readonly property string worst: (groups.filter(function(g) { return g.state === "failed" })[0] || groups.filter(function(g) { return g.state === "check" })[0] || { name: "" }).name
    readonly property bool faulty: foot !== "" && (open1 === null || open1.name === worst)
    readonly property var icons: ({ "Boards": "cpu", "Sensors": "thermometer", "Storage and Network": "hard-drive", "Camera and Light": "camera" })
    width: 738; height: 376
    function tint(state) { return state === "failed" ? T.bad : state === "check" ? T.hot : state === "passed" ? T.ok : T.muted }
    // One line for a good part: the values that a person can use. For a fault: what is wrong
    function says(g) {
        var bad = jobs.sorted(g.rows).filter(function(x) { return x.state === "failed" || x.state === "check" })
        if (bad.length) return bad[0].name + (bad.length > 1 ? " and " + (bad.length - 1) + " more" : "")
        if (g.state === "left") return "Not done"
        if (g.state === "stopped") return "Not completed"
        function of(n) { return (g.rows.filter(function(x) { return x.name === n })[0] || { value: "" }).value }
        if (g.name === "Boards") return g.rows.filter(function(x) { return / ?board/i.test(x.name) }).length + " boards and all motor drivers answer"
        if (g.name === "Sensors") {
            var l = [["Docks", /dock/i], ["heat", /^Temperature/], ["vibration", /^Vibration/]].filter(function(p) { return g.rows.some(function(x) { return p[1].test(x.name) && x.state === "passed" }) }).map(function(p) { return p[0] })
            if (!l.length) return g.rows.length + " values"
            l[0] = l[0].charAt(0).toUpperCase() + l[0].slice(1)
            return (l.length > 1 ? l.slice(0, -1).join(", ") + " and " + l[l.length - 1] : l[0]) + (l.length === 1 && l[0] === "Heat" || l[0] === "Vibration" ? " is good" : " are good")
        }
        if (g.name === "Storage and Network") return of("Free space") + " free" + (of("Network") !== "" ? ", no network" : g.rows.some(function(x) { return x.name === "Router" && x.state === "passed" }) ? ", network is good" : of("Router") !== "" ? ", the router gives no answer" : "")
        if (g.name === "Camera and Light") return of("Light") !== "" ? "The picture and the light are good" : "The picture is good"
        return g.rows.length + " values are good"
    }
    // The tiles are narrow: "Filament motor of T1 to T6"
    function brief(n) { return n.replace(/toolheads (\d) to (\d)/i, "T$1 to T$2").replace(/toolhead (\d)/i, "T$1") }
    Grid {
        id: tiles
        visible: page.open1 === null; columns: 2; spacing: 12
        readonly property real tall: ((page.faulty ? 294 : 376) - 12) / 2
        Repeater {
            model: page.groups
            Rectangle {
                readonly property bool bad: modelData.state === "failed" || modelData.state === "check"
                readonly property bool empty: modelData.rows.length === 0
                width: 363; height: tiles.tall; radius: 14; color: area.pressed ? T.pressed : T.panel; border.width: bad ? 3 : 0; border.color: page.tint(modelData.state)
                Image { x: 20; y: page.faulty ? 16 : 22; width: 36; height: 36; source: T.icon(page.icons[modelData.name] || "activity"); smooth: true; mipmap: true }
                Image { visible: modelData.state === "passed"; anchors.right: parent.right; anchors.rightMargin: 20; y: page.faulty ? 18 : 24; width: 32; height: 32; source: T.okIcon; smooth: true; mipmap: true }
                Txt { visible: modelData.state !== "passed"; anchors.right: parent.right; anchors.rightMargin: 20; y: page.faulty ? 16 : 22; height: 36; size: 20; bold: 600; color: page.tint(modelData.state); text: ({ failed: "Failed", check: "Look at this", stopped: "Stopped" })[modelData.state] || "" }
                Txt { x: 20; y: parent.height - (page.faulty ? 78 : 100); width: 300; size: 23; bold: 600; text: modelData.name }
                Txt { x: 20; y: parent.height - (page.faulty ? 50 : 66); width: 310; height: page.faulty ? 44 : 52; size: page.faulty ? 18 : 19; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 2; verticalAlignment: Text.AlignTop; text: T.wide(page.says(modelData)) }
                Image { visible: !parent.empty; anchors.right: parent.right; anchors.rightMargin: 14; anchors.bottom: parent.bottom; anchors.bottomMargin: 18; width: 24; height: 24; source: T.icon("chevron-right-m"); smooth: true; mipmap: true }
                MouseArea { id: area; anchors.fill: parent; enabled: !parent.empty; onClicked: page.part = modelData.name }
            }
        }
    }
    Grid {
        id: values
        readonly property var rows1: page.open1 ? jobs.sorted(page.open1.rows) : []
        readonly property real tall: Math.min(96, ((page.faulty ? 294 : 376) + 8) / Math.max(1, Math.ceil(rows1.length / columns)) - 8)
        visible: page.open1 !== null; columns: rows1.length > 8 ? 3 : 2; columnSpacing: 12; rowSpacing: 8
        Repeater {
            model: values.rows1
            Rectangle {
                readonly property bool bad: modelData.state === "failed" || modelData.state === "check"
                width: (738 - 12 * (values.columns - 1)) / values.columns; height: values.tall; radius: 14; color: T.panel; border.width: bad ? 3 : 0; border.color: page.tint(modelData.state)
                Txt { x: 18; y: parent.height / 2 - 29; width: parent.width - (parent.bad ? 36 : 60); height: 26; size: 18; color: T.muted; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; text: page.brief(T.wide(modelData.name)) }
                Txt { x: 18; y: parent.height / 2 - 3; width: parent.width - 60; height: 32; size: 23; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; bold: 600; color: parent.bad ? page.tint(modelData.state) : T.text; text: modelData.value }
                Image { visible: modelData.state === "passed"; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter; width: 28; height: 28; source: T.okIcon; smooth: true; mipmap: true }
            }
        }
    }
    Rectangle {
        visible: page.faulty; y: 306; width: 738; height: 70; radius: 14; color: T.panel
        Txt { x: 18; width: 702; height: 70; size: 19; wrapMode: Text.WordWrap; maximumLineCount: 2; color: page.footColor; text: T.wide(page.foot) }
    }
}
