import QtQuick 2.12

// Reports about faults, installations and use: what they hold, an example, and yes or no. Nothing is sent without a yes.
// It opens after OK on the page of an update that is complete, until there is an answer. In Settings, System, the same words stand in the line (ReportLine)
Rectangle {
    id: page
    readonly property var r: ui.reports || ({})
    property bool example: false
    property bool sent: false           // the answer is on its way
    property bool lost: false
    property bool failed: false         // the printer did not take an answer: then there is a way out, because this page covers all others
    onLostChanged: if (lost) failed = true
    readonly property bool leaves: example || failed
    readonly property string about: /^https:\/\//.test(String(r.about || "")) ? String(r.about) : ""
    // It opens where another button was: a second tap on that one is no answer
    property bool early: true
    Timer { interval: 1000; running: page.early; onTriggered: page.early = false }
    function answer(on) {
        if (sent || early) return
        sent = true; lost = false; limit.restart()
        ui.post("/server/m1d_report/choose", { on: on }, function(o) {
            if (o === null) { page.sent = false; page.lost = true; return }
            ui.reportDone = true; ui.lookReports(); ui.reportPage = ""
            ui.tell(on ? "Reports are on. Thank you" : "Reports are off")
        })
    }
    Timer { id: limit; interval: 12000; onTriggered: if (page.sent) { page.sent = false; page.lost = true } }
    anchors.fill: parent; color: T.bg
    MouseArea { anchors.fill: parent }
    Btn { visible: page.leaves; x: 14; y: 8; width: 70; icon: "chevron-left"; onTapped: if (page.example) page.example = false; else { ui.reportDone = true; ui.reportPage = "" } }
    Txt { x: page.leaves ? 98 : 18; y: 8; width: 840 - x; height: 42; size: 32; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 24; text: page.example ? "What a Report Contains" : "Help Improve by Allowing Anonymous Error Reporting" }
    Txt { x: page.leaves ? 98 : 18; y: 48; width: 840 - x; height: 26; size: 19; color: page.lost ? T.bad : T.muted; text: page.lost ? "The printer did not take the answer. Try again" : page.example ? lines.shown.note : "Reports help to find and correct faults in M1D Unleashed" }
    // The question
    Item {
        visible: !page.example; anchors.fill: parent
        Rectangle {
            x: 14; y: 88; width: 540; height: 285; radius: 14; color: T.panel
            ReportFacts { x: 18; y: 8; width: 504 }
        }
        Rectangle {
            x: 564; y: 88; width: 276; height: 203; radius: 14; color: T.panel
            readonly property bool has: code.status === Image.Ready
            Rectangle { opacity: parent.has ? 1 : 0; x: 73; y: 12; width: 130; height: 130; radius: 10; color: "white"
                Image { id: code; anchors.fill: parent; anchors.margins: 8; source: page.about !== "" ? "image://qr/" + encodeURIComponent(page.about) : ""; fillMode: Image.PreserveAspectFit; smooth: false } }
            Txt { visible: parent.has; x: 12; y: 148; width: 252; height: 48; size: 18; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 2; horizontalAlignment: Text.AlignHCenter; text: "Scan to read the full list and the source code" }
            Txt { visible: !parent.has; x: 18; width: 240; height: 203; size: 19; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 5; horizontalAlignment: Text.AlignHCenter; text: "The full list and the source code are on the project page of M1D Unleashed" }
        }
        Btn { x: 564; y: 301; width: 276; height: 72; icon: "eye"; label: "See an Example"; onTapped: { lines.kind = 0; page.example = true } }
        // The two answers look the same
        Btn { x: 14; y: 383; width: 408; height: 83; enabled: !page.sent; label: "No Thanks"; onTapped: page.answer(false) }
        Btn { x: 432; y: 383; width: 408; height: 83; enabled: !page.sent; label: "Allow"; onTapped: page.answer(true) }
    }
    Item {
        visible: page.example; anchors.fill: parent
        Row {
            x: 14; y: 88; spacing: 10
            Repeater { model: lines.kinds; Btn { width: 268.6; label: modelData[1]; on: lines.kind === index; onTapped: { lines.kind = index; list.to(0) } } }
        }
        Rectangle {
            x: 14; y: 168; width: 826; height: 298; radius: 14; color: T.panel; clip: true
            Scroll {
                id: list
                x: 18; y: 6; width: 800; height: 286; length: lines.height
                ReportRows { id: lines; width: 784 }
            }
        }
    }
}
