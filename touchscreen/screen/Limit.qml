import QtQuick 2.12

// The speed limit test: it drives harder each round and checks that no motor lost its place.
// It has no place in the menus: this page shows a test that was started with SPEED_LIMIT_TEST in the console.
Item {
    id: page
    readonly property var t: ui.limit
    readonly property bool on: ui.limitRunning
    readonly property var r: on ? t : t.last || ({})
    readonly property var rounds: r.rounds || []
    readonly property bool any: on || r.state != null
    function big(n) { return String(n).replace(/(\d)(?=(\d{3})+$)/g, "$1,") }
    function sentence(x) { x = String(x || ""); return x.charAt(0).toUpperCase() + x.slice(1) }
    Head { title: "Speed Limit Test"; back: ui.back; }
    EStop { visible: page.on; anchors.right: parent.right; height: 70 }
    Btn {
        visible: page.on; anchors.right: parent.right; anchors.rightMargin: 224; kind: "stop"; width: 160; label: page.t.stopping ? "Stopping" : "Stop"; enabled: !page.t.stopping
        onTapped: ask.sure("Stop the test?", "It cannot continue from here later.", "Stop test", "Continue",
                           function() { qmlWebSocketClient.sendGcode("SPEED_LIMIT_STOP") }, function() { return page.on && !page.t.stopping })
    }
    Rectangle {
        visible: page.on; y: 80; width: 738; height: 92; radius: 14; color: T.panel
        Column {
            x: 18; anchors.verticalCenter: parent.verticalCenter
            Txt { bold: 600; text: ui.homingOn ? ui.homingSays : page.t.state === "homing" ? "Homing" : page.t.state === "checking" ? "Checking the position" : page.t.accel ? "Driving at " + page.big(page.t.accel) : "Getting ready" }
            Txt { size: 19; color: T.muted; text: "Round " + Math.min(page.rounds.length + 1, (page.t.levels || []).length) + " of " + (page.t.levels || []).length + (page.t.seconds_left > 0 ? "    " + ui.about(page.t.seconds_left) : "") }
        }
    }
    Rectangle {
        y: page.on ? 182 : 80; width: 738; height: 456 - y; radius: 14; color: T.panel
        Column {
            visible: page.any; x: 18; y: 14; spacing: 4
            Txt { visible: !page.on; size: 19; color: T.muted; text: "Last test" }
            Txt {
                width: 702; size: 26; bold: 600; color: page.on ? T.text : page.r.state === "passed" ? T.ok : page.r.state === "failed" ? T.bad : T.hot
                text: page.on ? (page.r.best ? "Fine up to " + page.big(page.r.best) : "First round") : { passed: "Every round was fine", limit: "Found the limit", stopped: "Stopped", failed: "The test failed" }[page.r.state] || ""
            }
            Txt { width: 702; visible: text !== ""; maximumLineCount: 2; wrapMode: Text.WordWrap; color: T.muted; text: page.on ? "Listen for a knock or a grinding sound. If you hear one, touch Emergency stop." : page.sentence(page.r.problem) }
            Txt { width: 702; visible: !page.on && page.r.advice > 0; bold: 500; text: "Travel acceleration for the slicer: " + page.big(page.r.advice || 0) }
        }
        // One bar for each round: how hard, and the result
        Row {
            id: steps
            readonly property var levels: page.on && page.t.levels && page.t.levels.length ? page.t.levels : page.rounds.map(function(x) { return x.accel })
            visible: page.any && levels.length > 0; x: 18; anchors.bottom: parent.bottom; anchors.bottomMargin: 10; spacing: 10
            Repeater {
                model: steps.levels.length
                Item {
                    readonly property real level: steps.levels[index] || 0
                    readonly property var round: page.rounds[index] || null
                    readonly property bool now: page.on && round === null && index === page.rounds.length
                    width: (702 - (steps.levels.length - 1) * 10) / Math.max(1, steps.levels.length); height: 126
                    Rectangle {
                        readonly property real high: 34 + 62 * parent.level / Math.max(1, steps.levels[steps.levels.length - 1])
                        y: 98 - high; width: parent.width; height: high; radius: 8; color: parent.now ? T.main : !parent.round ? T.button : parent.round.passed ? T.okBack : T.stop
                        Txt { y: 4; width: parent.width; height: 26; horizontalAlignment: Text.AlignHCenter; size: 19; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13; color: parent.parent.now ? T.mainText : !parent.parent.round ? T.text : T.white; text: page.big(parent.parent.level) }
                    }
                    Txt { y: 100; width: parent.width; height: 26; horizontalAlignment: Text.AlignHCenter; size: 18; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13; color: parent.now ? T.text : !parent.round ? T.muted : parent.round.passed ? T.ok : T.bad; text: parent.now ? "Now" : !parent.round ? "Not yet" : parent.round.passed ? "Passed" : "Failed" }
                }
            }
        }
    }
}
