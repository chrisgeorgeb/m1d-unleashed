import QtQuick 2.12

// The nozzle fan test. Each fan sends back its real speed, so this shows that beside the speed the printer asks for.
Item {
    id: page
    readonly property bool on: ui.fanTest !== ""
    readonly property var lowest: (ui.s.nozzle_fans || {}).lowest || ({})
    readonly property var last: ui.fanResult
    readonly property int bad: last ? last.heads.filter(function(h) { return h && !h.ok }).length : 0
    readonly property bool tight: !on && !!last && last.fault !== ""        // a long text over the table
    property var fans: []
    property bool explain: false        // what it is for, before the table
    property bool came: false           // from there to the table: Back goes there
    onVisibleChanged: { explain = visible && ui.detail; came = false; ui.detail = false }
    onOnChanged: { explain = false; came = false }
    function thousands(n) { return String(Math.round(n)).replace(/(\d)(?=(\d{3})+$)/g, "$1,") }
    Timer { interval: 1000; repeat: true; running: page.visible; triggeredOnStart: true; onTriggered: page.read() }
    function read() {
        var names = [0, 1, 2, 3, 4, 5, 6].map(function(n) { return n ? "heater_fan Nozzle_fan_" + n : "heater_fan extruder_fan" })
        ui.get("/printer/objects/query?" + names.map(encodeURIComponent).join("&"), function(r) {
            var st = (r || {}).status
            if (st) page.fans = names.map(function(n) { return st[n] || ({}) })
        })
    }
    Head { title: "Nozzle Fan Speed"; back: page.came ? function() { page.came = false; page.explain = true } : ui.back; noteColor: T.hot; note: page.on ? "" : ui.noStart }
    Btn { visible: !page.on && !page.explain && !page.came; anchors.right: start.left; anchors.rightMargin: 10; width: 70; icon: "info"; onTapped: page.explain = true }
    Btn {
        id: start; anchors.right: parent.right; kind: "main"; icon: page.on ? "" : "play"; label: page.on ? "Testing" : "Start"
        enabled: ui.ready && !ui.printing && !ui.busy && ui.free && !page.on
        onTapped: ask.show("Test the nozzle fans?", "The fans go fast and slow for about 1 to 2 minutes. This is loud. The toolheads do not move and do not heat.", "Start", "Cancel", function() { qmlWebSocketClient.sendGcode("NOZZLE_FAN_TEST") })
    }
    TestInfo {
        visible: page.explain; y: 80; art: "fan"
        what: "Keeps the fan noise low. It finds the lowest speed at which each nozzle fan turns well."; when: "Do it after you change a fan."
        facts: [["clock", "2 min"], ["snowflake", "The nozzles must be cold"], ["activity", "The fans go fast and slow"], ["info", "The toolheads do not move"]]
        offers: true; button: page.last ? "Last Results" : "Speeds"; last: page.last ? T.when(page.last.time) : "Of each fan now"; lastColor: page.last && (page.last.fault !== "" || page.bad) ? T.bad : T.muted
        onResults: { page.explain = false; page.came = true }
    }
    Rectangle {
        visible: !page.explain; y: 80; width: 738; height: 376; radius: 14; color: T.panel
        Txt { x: 18; y: 8; width: 702; height: page.tight ? 74 : 50; size: 19; color: page.on ? T.hot : !page.last ? T.muted : page.last.fault !== "" || page.bad ? T.bad : T.ok; wrapMode: Text.WordWrap; maximumLineCount: 3; verticalAlignment: Text.AlignVCenter
            text: page.on ? ui.fanTest + ". Look at the measured speed: it must change with the set speed." : page.tight ? page.last.fault : page.last ? "Last test " + T.when(page.last.time).replace(/^(Today|Yesterday)/, function(x) { return x.toLowerCase() }) + ": " + (page.last.fault !== "" ? page.last.fault : page.bad ? "failed on " + (page.bad === 1 ? "1 toolhead. This fan keeps its normal speed." : page.bad + " toolheads. These fans keep their normal speed.") : "passed. Each fan can turn as slowly as shown here.") : "This finds the lowest speed at which each nozzle fan still turns. A slower fan is quieter. Each fan measures its own speed." }
        Repeater {
            model: [[130, "Set speed"], [330, "Measured speed"], [560, page.last && !page.tight ? "Test result" : "Lowest speed"]]
            Txt { x: modelData[0]; y: page.tight ? 82 : 62; width: 160; height: 26; size: 18; color: T.muted; horizontalAlignment: Text.AlignRight; text: modelData[1] }
        }
        Column {
            x: 18; y: page.tight ? 108 : 90
            Repeater {
                model: 7
                Item {
                    id: line
                    readonly property var f: page.fans[index] || ({})
                    readonly property real low: page.lowest["T" + index] || 0
                    readonly property var res: page.last && page.last.heads[index] ? page.last.heads[index] : null
                    width: 702; height: page.tight ? 38 : 40
                    Rectangle { width: 702; height: 1; color: T.button }
                    Txt { height: 40; bold: 600; text: "Toolhead " + index }
                    Txt { x: 112; width: 160; height: 40; horizontalAlignment: Text.AlignRight; text: line.f.speed == null ? "\u2013" : line.f.speed > 0 ? Math.round(line.f.speed * 100) + "%" : "Off" }
                    Txt { x: 312; width: 160; height: 40; horizontalAlignment: Text.AlignRight; bold: 600; color: line.f.speed > 0 && !(line.f.rpm > 0) ? T.hot : T.text; text: line.f.rpm == null ? "No signal" : line.f.rpm > 0 ? page.thousands(line.f.rpm) + " RPM" : line.f.speed > 0 ? "0 RPM" : "Still" }
                    Txt { x: 542; width: 160; height: 40; horizontalAlignment: Text.AlignRight; color: line.res && !line.res.ok ? T.bad : T.muted; text: line.res ? (line.res.ok ? line.res.low + "% is enough" : line.res.why) : line.low > 0 ? Math.round(line.low * 100) + "%" : "\u2013" }
                }
            }
        }
    }
}
