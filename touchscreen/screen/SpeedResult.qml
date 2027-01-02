import QtQuick 2.12

// The result of the Toolchange Swap Speed Test: the value to use for each part, every step that was tested, and the next step
Item {
    id: res
    property var r: ({})                // head_limit_test.last
    property bool used: false           // these values are in use already
    property string advised: "Fast"
    signal close()
    signal next()
    readonly property var kinds: ["swap_accel", "travel_speed", "dock_speed"]
    readonly property bool checked: r.state === "passed"       // the final check ran to its end
    function boxes(k) {
        return (r.steps || []).filter(function(x) { return x.setting === k }).map(function(x) { return { name: ui.settingValue(k, x.value).split(" ")[0], state: x.passed ? "good" : "limit", off: x.error } })
    }
    function up(x) { return x.charAt(0).toUpperCase() + x.slice(1) }
    width: 794; height: 348
    Rectangle {
        width: 794; height: 236; radius: 14; color: T.panel
        Repeater {
            model: 3
            Item {
                readonly property string kind: res.kinds[index]
                y: 7 + index * 74; width: 794; height: 74
                Txt { x: 20; y: 8; width: 200; height: 26; size: 19; color: T.muted; text: ui.settingName(parent.kind) }
                Txt { x: 20; y: 32; width: 200; height: 34; size: 26; bold: 600; color: T.ok; text: res.r.result ? ui.settingValue(parent.kind, res.r.result[parent.kind]) : "" }
                StepBoxes { x: 224; y: 13; width: 556; columns: 6; tall: 48; values: true; list: res.boxes(parent.kind) }
                Rectangle { visible: index > 0; x: 20; width: 754; height: 1; color: T.line; opacity: 0.6 }
            }
        }
    }
    Rectangle {
        y: 252; width: 372; height: 96; radius: 14; color: T.panel
        Txt { visible: res.checked; x: 18; y: 8; height: 46; size: 36; bold: 600; text: res.r.average ? res.r.average.toFixed(1) + " s" : "" }
        Txt { visible: res.checked; x: 112; y: 10; width: 250; height: 46; size: 20; text: "for each toolhead change" }
        Txt { visible: res.checked; x: 18; y: 56; width: 340; height: 28; size: 19; color: T.ok; text: (res.r.count || "") + " random changes passed" }
        Txt { visible: !res.checked; x: 18; y: 8; width: 340; height: 80; size: 19; wrapMode: Text.WordWrap; maximumLineCount: 3; text: res.up(T.wide(T.tools(res.r.problem || ""))) + ". Look at the docks before you home." }
    }
    Btn { x: 382; y: 252; width: 140; height: 96; size: 24; label: "Close"; onTapped: res.close() }
    Btn { x: 532; y: 252; width: 262; height: 96; size: 26; kind: "main"; icon: res.used ? "arrow-down-up" : "check"; label: res.used ? "Test 50 changes" : "Use " + res.advised; sub: ""; onTapped: res.next() }
}
