import QtQuick 2.12

// The result of the Toolhead Change Test: each toolhead, the times and what they mean, and the next step
Item {
    id: res
    property var r: ({})                // head_torture_test.last
    signal close()
    signal next()
    readonly property var heads: Object.keys(r.per_head || {}).sort()
    readonly property bool longer: r.state === "passed" && r.count >= 50 && r.count < 500 && !(ui.test.max_count < 500)     // the short test passed: now the long one
    function up(x) { return x.charAt(0).toUpperCase() + x.slice(1) }
    width: 794; height: 348
    Rectangle {
        width: 794; height: 236; radius: 14; color: T.panel
        Txt { x: 20; y: 8; height: 28; size: 19; color: T.muted; text: "How many times each toolhead was used" }
        Row {
            x: 20; y: 42; spacing: 8
            Repeater {
                model: res.heads.length
                Rectangle {
                    readonly property string name: res.heads[index] || ""
                    readonly property int times: (res.r.per_head || {})[name] || 0
                    readonly property int tries: (res.r.retries_by_head || {})[name] || 0
                    readonly property color tint: tries > 0 ? T.hot : T.ok
                    width: (754 - 8 * (res.heads.length - 1)) / res.heads.length; height: 58; radius: 7
                    color: Qt.rgba(tint.r, tint.g, tint.b, 0.16); border.width: 2; border.color: tint
                    Row {
                        anchors.horizontalCenter: parent.horizontalCenter; y: 5; spacing: 4
                        Image { y: 5; width: 17; height: 17; source: parent.parent.tries > 0 ? "icons/triangle-alert" + (T.lit ? "-od" : "-o") + ".png" : T.okIcon; smooth: true; mipmap: true }
                        Txt { height: 26; size: 20; bold: 600; text: parent.parent.name }
                    }
                    Txt { y: 30; width: parent.width; height: 24; horizontalAlignment: Text.AlignHCenter; size: 17; text: parent.tries > 0 ? parent.tries + (parent.tries === 1 ? " extra try" : " extra tries") : parent.times + (parent.times === 1 ? " time" : " times") }
                }
            }
        }
        Rectangle { x: 20; y: 114; width: 754; height: 1; color: T.line; opacity: 0.6 }
        Row {
            x: 20; y: 124; spacing: 12
            Repeater {
                model: [[res.r.average != null ? res.r.average.toFixed(1) + " s" : "-", "Average for one toolhead change"],
                        [res.r.slowest != null ? res.r.slowest.toFixed(1) + " s" : "-", res.r.slowest_from != null ? "Slowest change, T" + res.r.slowest_from + " to T" + res.r.slowest_to : "Slowest change"],
                        [String(res.r.retries || 0), res.r.retries > 0 ? "Extra tries to lock a toolhead" : "Extra tries. Each one worked the first time"],
                        [res.r.position_error != null ? Math.abs(res.r.position_error).toFixed(2) + " mm" : "-", "Off at the end. A skip is 0.8 mm or more"]]
                Column {
                    Txt { height: 42; width: 179; size: 32; bold: 600; color: index === 2 ? (res.r.retries > 0 ? T.hot : T.ok) : T.text; text: modelData[0] }
                    Txt { width: 179; height: 50; size: 18; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 2; verticalAlignment: Text.AlignTop; text: T.wide(modelData[1]) }
                }
            }
        }
    }
    Rectangle {
        y: 252; width: 302; height: 96; radius: 14; color: T.panel
        Txt { x: 18; y: 8; width: 270; height: 80; size: 19; wrapMode: Text.WordWrap; maximumLineCount: 3; text: res.r.state === "passed" ? "The changes were in random order. The times do not include changes with T0." : res.r.retries > 0 ? "Clean the dock and remove filament from it. Then do the test again." : res.up(T.wide(T.tools(res.r.problem || "A board got a command too late"))) + ". Do the test again." }
    }
    Btn { x: 312; y: 252; width: 242; height: 96; size: 24; label: res.longer ? "Test 500 changes" : "Test again"; onTapped: res.next() }
    Btn { x: 564; y: 252; width: 230; height: 96; size: 26; kind: "main"; icon: "check"; label: "Done"; onTapped: res.close() }
}
