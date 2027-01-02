import QtQuick 2.12

// The large moving picture of a job, 500 x 236. One timer moves it, and only while it can be seen.
// kind: as in Art.qml. Each picture has its own file, so only the one that shows takes memory
Item {
    id: art
    property string kind: "any"
    property bool going: true
    readonly property bool general: false       // ScenePull.qml: the real way of the filament
    property int nth: -1            // "tips": the head that is measured now, 0 to 6
    property int failed: -1         // "pull": the toolhead whose load failed. The filament stops on its way, with a cross
    property bool early: false      // it stopped in the AFS, not before the toolhead
    property int head: -1           // "in": the toolhead whose filament shows, if no job says it
    property real t: 0              // seconds
    readonly property var files: ({ x0: "Noise", x1: "Noise", y: "Noise", home: "Home", sensor: "Sensor", shake: "Shake", ruler: "Ruler", tips: "Tips", scan: "Scan",
        heads: "Heads", fan: "Fan", camera: "Camera", selector: "Selector", brush: "Brush", wipe: "Wipe", get: "Get", bed: "Bed", warm: "Warm", "in": "Feed", out: "Feed", clean: "Clean", push: "Push", cold: "Cold", pull: "Pull", feeder: "Feeder", lines: "Lines", system: "Boards", scale: "Scale" })
    // The head that the printer really changes to, -1: not known. "job": a load or an unload, all in one picture
    readonly property int target: {
        if (ui.busy) return ui.jobHead
        if (ui.trial) return ui.trial.next >= 0 ? ui.trial.next : -1
        var m = /^(?:Fetching|Picking up|Changing to|Selecting|Getting) T(\d)/.exec(ui.doing || (ui.work || {}).title || "")
        return m ? Number(m[1]) : -1
    }
    readonly property string file: kind === "job" || (kind === "heads" && target >= 0) ? "Job" : /^check-/.test(kind) ? "Check" : files[kind] || ""
    readonly property bool has: file !== ""      // no picture for the other kinds: Art.qml has them
    width: 500; height: 236; clip: true
    onKindChanged: t = 0
    Clock { on: art.visible && art.going; onMoved: art.t += seconds }
    function clamp(x) { return x < 0 ? 0 : x > 1 ? 1 : x }
    function mix(a, b, f) { return a + (b - a) * f }
    // 0 before a, 1 after b, and a soft start and end between them
    function step(c, a, b) { var x = clamp((c - a) / (b - a)); return x * x * (3 - 2 * x) }
    // up at a, down at b
    function pulse(c, a, b, soft) { return step(c, a, a + soft) * (1 - step(c, b - soft, b)) }
    function blend(a, b, f) { return Qt.rgba(a.r + (b.r - a.r) * f, a.g + (b.g - a.g) * f, a.b + (b.b - a.b) * f, 1) }
    // The bed in perspective. u: 0 at the back, 1 at the front. a: 0 left, 1 right
    function wide(u) { return 1 / ((1 - u) / 200 + u / 330) }
    function deep(u) { return 98 + 98 * (wide(u) - 200) / 130 }
    function across(a, u) { return 250 + (a - 0.5) * wide(u) }
    Pic { pic: "stage"; width: 500; height: 236 }
    Loader { width: 500; height: 236; active: art.visible && art.has; source: art.has ? "Scene" + art.file + ".qml" : "" }
}
