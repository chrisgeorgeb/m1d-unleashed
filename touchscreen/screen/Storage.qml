import QtQuick 2.12

// Room on the printer, and what can be cleared or sent to Sovol
Item {
    id: page
    property var disk: null
    property string logs: ""        // the result of each, shown on its own line
    property string photos: ""
    property string sending: ""
    readonly property real sent: (qmlWebSocketParseProfiles.parseSysConfigProfile() || {}).logs_upload_progress || 0
    readonly property bool agreed: (qmlWebSocketParseProfiles.parseUserInfoProfile() || {}).accept_policy === 1
    function look() { ui.get("/server/files/directory?path=gcodes", function(r) { if (r && r.disk_usage) page.disk = r.disk_usage }) }
    function gb(bytes) { return (bytes / 1e9).toFixed(1) + " GB" }
    function start() { logs = photos = ""; if (sending !== "now") sending = ""; look() }
    function send() {
        if (!agreed) { ask.show("Read the privacy policy first?", "Sovol only takes logs after you accept its policy.", "Read it", "Cancel", function() { ui.open("policy") }); return }
        ask.show("Send the logs to Sovol?", "They go over the internet. Logs can hold file names, and printer and network details.", "Send", "Cancel", function() {
            page.sending = "now"; qmlWebSocketClient.setLogsUploadProgress(0); qmlWebSocketClient.memoryLogUpload()
        })
    }
    Connections {
        target: qmlWebSocketClient
        ignoreUnknownSignals: true
        onMemoryLogsClearMsg: (result) => { if (page.logs === "Clearing") page.logs = result === "ok" ? "Cleared" : "Did not work"; page.look(); ui.hush(/clear/i) }
        onMemoryPictureClearMsg: (result) => { if (page.photos === "Clearing") page.photos = result === "ok" ? "Cleared" : "Did not work"; page.look(); ui.hush(/clear/i) }
        onMemoryLogUploadMsg: (result) => { if (page.sending === "now") page.sending = result === "ok" ? "Sent" : "Did not work"; ui.hush(/log/i) }
    }
    Head { title: "Storage and Logs"; back: ui.back }
    Rectangle {
        y: 80; width: 738; height: 104; radius: 14; color: T.panel
        Txt { x: 18; y: 12; size: 22; bold: 600; text: page.disk ? page.gb(page.disk.free) + " free" : "Room on the printer" }
        Txt { anchors.right: parent.right; anchors.rightMargin: 18; y: 14; color: T.muted; text: page.disk ? "of " + page.gb(page.disk.total) : "Not known" }
        Rectangle { x: 18; y: 62; width: 702; height: 16; radius: 8; color: T.line
            Rectangle { height: 16; radius: 8; color: used > 0.9 ? T.hot : T.ok; width: Math.max(16, 702 * used); visible: page.disk !== null
                readonly property real used: page.disk ? 1 - page.disk.free / Math.max(1, page.disk.total) : 0 }
        }
    }
    readonly property var weekly: { var l = ui.startOptions.concat(ui.dailyOptions, ui.loadOptions, ui.fanOptions, ui.wipeOptions); for (var i = 0; i < l.length; i++) if (l[i].id === "tidy") return l[i]; return null }
    Scroll {
        y: 188; width: 732; height: 268; length: lines.height
        Column {
            id: lines; spacing: 8
            Option { o: page.weekly; enabled: ui.ready; wait: false }
            Line {
                readonly property var t: ui.tidy
                visible: ui.hasTidy; title: "Clean Up Now"; act: t.state === "working" ? "Working" : "Clean up"; full: true; toggle: true; enabled: ui.ready && !ui.printing && t.state !== "working"
                help: "Removes old logs and copies of settings immediately" + (t.state === "done" && t.freed_mb != null ? ". The last one freed " + Math.round(t.freed_mb) + " MB" : "")
                onTapped: ask.sure("Remove old copies and logs?", "The newest ones stay. You cannot undo this.", "Remove", "Cancel", function() { qmlWebSocketClient.sendGcode("TIDY NOW=1") })
            }
            Line { width: 726; title: "Time-Lapse Photos"; act: page.photos || "Clear"; help: "Removes the photos taken at each layer"; toggle: true; enabled: page.photos !== "Clearing" && !ui.printing
                onTapped: ask.sure("Clear the time-lapse photos?", "You cannot undo this.", "Clear photos", "Cancel", function() { page.photos = "Clearing"; qmlWebSocketClient.memoryPictureClear() }) }
            Line { width: 726; title: "Logs"; act: page.logs || "Clear"; help: "Removes all records of what the printer did"; toggle: true; enabled: page.logs !== "Clearing"
                onTapped: ask.sure("Clear the logs?", "They help to find the cause of a recent fault. You cannot undo this.", "Clear logs", "Cancel", function() { page.logs = "Clearing"; qmlWebSocketClient.memoryLogClear() }) }
            Line { width: 726; title: "Send Logs"; act: page.sending === "now" ? Math.round(page.sent) + "% sent" : page.sending || "Send"; help: "Only when support asks for them"; toggle: true; enabled: page.sending !== "now"; onTapped: page.send() }
        }
    }
}
