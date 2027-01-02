import QtQuick 2.12

// Sends the cleaned logs to the makers of M1D Unleashed (m1d_report, version 9). Nothing goes without a touch on Send.
// The answer is a short code. The owner puts it in a message, so that the logs are found
Item {
    id: page
    property var state0: null           // the printer's answer: the last code, and if a print is on
    property string view: ""            // "", "show" or "code"
    property string busy: ""            // "show", "send", "save" or "delete": one at a time
    property string wrong: ""           // why it did not go
    property var made: null             // what it would send
    property string code: ""
    property string day: ""
    readonly property bool prints: ui.printing
    readonly property var facts: [["activity", "What It Sends", "Test results and the printer's own messages"],
        ["shield", "Never Included", "Names, Wi-Fi details, passwords, file names or pictures"],
        ["clock", "How Long", "Deleted after 30 days. You can delete them before that"],
        ["wifi", "Network Address", "The receiver sees it. The logs are stored without it"]]
    readonly property var whys: ({ no_network: "No internet connection. Try again, or save a copy", full: "No more logs can be sent today. Try again tomorrow, or save a copy",
        refused: "The logs were not accepted. Save a copy", printer: "The printer did not answer. Try again", kept: "The logs are not deleted. Try again" })
    function start() { view = wrong = ""; made = null; ui.get("/server/m1d_report/logs", function(r) { if (r) { page.state0 = r; page.code = r.code || ""; page.day = r.day || "" } }) }
    function back() { if (view !== "") { view = ""; wrong = "" } else ui.back() }
    function work(what, way, path, done) {
        if (busy !== "") return
        busy = what; wrong = ""
        ui.request(way, "/server/m1d_report/" + path, way === "GET" ? null : {}, function(r) { page.busy = ""; if (r === null) page.wrong = "printer"; else done(r) })
    }
    function see() { work("show", "GET", "logs_show", function(r) { page.made = r; page.view = "show" }) }
    function send() { work("send", "POST", "logs_send", function(r) { if (r.code) { page.code = r.code; page.day = r.day; page.view = "code" } else page.wrong = r.why }) }
    function keep() { work("save", "POST", "logs_save", function(r) { ask.show("The copy is saved", "Open the printer in a browser. Go to Machine, then Logs, and download " + r.file, "OK", "", function() {}) }) }
    function drop() { work("delete", "POST", "logs_delete", function(r) { if (r.deleted) { page.code = ""; page.view = ""; ui.tell("The logs are deleted") } else page.wrong = "kept" }) }
    Head { title: page.view === "show" ? "What Is Sent" : page.view === "code" ? "Your Code" : "Send Logs to M1D Unleashed"; back: page.back
        note: page.wrong !== "" ? page.whys[page.wrong] || page.whys.refused : page.view === "show" && page.made ? "The results and the last messages. A saved copy has all " + String(page.made.lines).replace(/(\d)(?=(\d{3})+$)/g, "$1,") + " lines" : page.view === "code" ? "Put this code in your message to us" : "They help us to find the cause of a fault on your printer"
        noteColor: page.wrong !== "" ? T.bad : T.muted }
    // What goes, and the three ways on
    Item {
        visible: page.view === ""; anchors.fill: parent
        Rectangle {
            y: 80; width: 738; height: 276; radius: 14; color: T.panel
            Column {
                x: 18; y: 10
                Repeater {
                    model: page.facts.length
                    Item {
                        width: 702; height: 64
                        Image { y: 14; width: 32; height: 32; source: T.icon(page.facts[index][0]); smooth: true; mipmap: true }
                        Txt { x: 52; y: 4; width: 440; height: 28; bold: 600; text: page.facts[index][1] }
                        Txt { x: 52; y: 31; width: 640; height: 26; size: 19; color: T.muted; text: page.facts[index][2] }
                    }
                }
            }
            Btn { visible: page.code !== ""; x: 498; y: 14; width: 226; height: 60; size: 19; label: "Last Code"; sub: page.code; onTapped: page.view = "code" }
        }
        Row {
            y: 370; spacing: 10
            Btn { width: 239; height: 86; icon: "eye"; label: page.busy === "show" ? "Working" : "See What Is Sent"; size: 20; enabled: !page.prints && page.busy === ""; onTapped: page.see() }
            Btn { width: 239; height: 86; icon: "download"; label: page.busy === "save" ? "Working" : "Save a Copy"; size: 20; enabled: !page.prints && page.busy === ""; onTapped: page.keep() }
            Btn { width: 240; height: 86; kind: "main"; label: page.busy === "send" ? "Sending" : "Send"; size: 26; enabled: !page.prints && page.busy === ""; onTapped: page.send() }
        }
    }
    // The text itself, with the newest messages at the end
    Rectangle {
        visible: page.view === "show"; y: 80; width: 738; height: 376; radius: 14; color: T.panel; clip: true
        Scroll {
            x: 18; y: 8; width: 712; height: 360; length: words.height
            Text { id: words; width: 690; color: T.text; font.family: "monospace"; font.pixelSize: 17; wrapMode: Text.WrapAnywhere; textFormat: Text.PlainText; text: page.view === "show" && page.made ? page.made.text : "" }
        }
    }
    Item {
        visible: page.view === "code"; anchors.fill: parent
        Rectangle {
            y: 80; width: 738; height: 276; radius: 14; color: T.panel
            Txt { x: 24; y: 30; width: 440; height: 92; size: 76; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 40; text: page.code }
            Txt { x: 24; y: 134; width: 440; height: 60; size: 21; wrapMode: Text.WordWrap; maximumLineCount: 2; verticalAlignment: Text.AlignTop; text: "With this code we find your logs. Other people cannot open them with it" }
            Txt { x: 24; y: 214; width: 440; height: 30; size: 19; color: T.muted; text: page.day ? "Deleted on " + T.day(Date.parse(page.day + "T12:00:00") / 1000 + 30 * 86400) : "" }
            Rectangle { x: 510; y: 24; width: 196; height: 196; radius: 12; color: "white"
                Image { anchors.fill: parent; anchors.margins: 12; source: page.view === "code" && page.code !== "" ? "image://qr/" + encodeURIComponent(page.code) : ""; fillMode: Image.PreserveAspectFit; smooth: false } }
            Txt { x: 498; y: 226; width: 220; height: 30; size: 18; color: T.muted; horizontalAlignment: Text.AlignHCenter; text: "Scan to copy the code" }
        }
        Row {
            y: 370; spacing: 10
            Btn { width: 364; height: 86; icon: "trash-2"; label: page.busy === "delete" ? "Deleting" : "Delete These Logs"; enabled: page.busy === ""; onTapped: ask.sure("Delete the logs that you sent?", "The code does not work after this. The logs on your printer stay.", "Delete", "Cancel", function() { page.drop() }) }
            Btn { width: 364; height: 86; kind: "main"; label: "OK"; size: 26; onTapped: ui.back() }
        }
    }
}
