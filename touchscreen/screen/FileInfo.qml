import QtQuick 2.12

// The first step after a touch on a file: what it is, before the filaments. Setup.qml holds all the values
Item {
    id: info
    property var page: null
    readonly property var job: page.job
    readonly property var used: page.used
    readonly property var more: page.needs || ({})
    readonly property int seconds: { var m = /^\s*(?:(\d+)\s*d)?\s*(?:(\d+)\s*h)?\s*(?:(\d+)\s*m(?:in)?)?\s*(?:(\d+)\s*s)?\s*$/.exec(String(job.time || "")); return m ? (m[1] || 0) * 86400 + (m[2] || 0) * 3600 + (m[3] || 0) * 60 + (m[4] || 0) * 1 : 0 }
    property real now: Date.now()
    Timer { interval: 20000; running: info.visible && ui.visible; repeat: true; triggeredOnStart: true; onTriggered: info.now = Date.now() }
    readonly property var ends: new Date(now + seconds * 1000)
    readonly property string kinds: { var l = []; used.forEach(function(i) { var t = page.typeOf(i); if (t !== "" && l.indexOf(t) < 0) l.push(t) }); return l.join(", ") }
    readonly property var facts: {
        var l = [["Print time", T.fileTime(job.time) || "Not known", T.timeTint]]
        if (seconds > 0 && !shut) l.push(["Finishes " + (T.dayAhead(ends) || "at"), T.clock(ends), T.timeTint])
        l.push(["Filament", (job.weight ? String(job.weight).replace(/\s*g$/, "") + " g" : "Not known") + (kinds !== "" ? "  " + kinds : ""), T.text])
        if (more.layers > 0) l.push(["Layers", String(more.layers), T.text])
        if (more.layer > 0) l.push(["Layer height", more.layer + " mm", T.text])
        if (more.high > 0) l.push(["Height", Math.round(more.high) + " mm", T.text])
        else if (Number(job.nozzle_diameter) > 0) l.push(["Nozzle", Number(job.nozzle_diameter) + " mm", T.text])
        return l
    }
    width: 738; height: 456
    Head { title: "File Details"; back: ui.leaveFile; note: info.shut ? ui.operating : ""; noteColor: T.hot }
    // Only the details, because the printer works
    readonly property bool looks: page.onlyShows === true
    readonly property bool shut: looks && ui.onlyLooks
    Why { row: tops }
    Row {
        id: tops
        anchors.right: parent.right; spacing: 8
        // It asks first
        Btn { visible: info.looks || !ui.printing; icon: "trash-2"; enabled: info.page.making === "" && info.page.own !== "" && info.page.runs !== true; why: "The printer prints this file now"; onTapped: ui.deleteFile(info.page.own, ui.shortName(info.page.raw.name || info.page.own)) }
        Btn { visible: !info.looks; icon: "settings"; label: "Options"; onTapped: info.page.options() }
        Btn { kind: "main"; label: "Next"; width: 130; enabled: info.used.length > 0 && !info.shut; why: ui.operating; onTapped: if (info.looks) ui.openFile(info.page.f); else info.page.step = 2 }
    }
    Rectangle {
        y: 82; width: 330; height: 374; radius: 14; color: T.panel
        Image { id: thumb; x: 10; y: 10; width: 310; height: 354; source: info.page.large; fillMode: Image.PreserveAspectFit; smooth: true; asynchronous: true; cache: false }
        Image { visible: thumb.status === Image.Null || thumb.status === Image.Error; anchors.centerIn: parent; width: 120; height: 120; source: ui.fileIcon(info.job.name); smooth: true; mipmap: true }
    }
    Txt { x: 346; y: 82; width: 390; height: 60; size: 23; bold: 600; wrapMode: Text.Wrap; maximumLineCount: 2; lineHeight: 0.95; text: ui.shortName(info.job.name).replace(/_/g, " ").replace(/^flow ?rate( \S+)?$/i, "Flow Rate") }
    Rectangle {
        x: 342; y: 150; width: 396; height: 184; radius: 14; color: T.panel
        Grid {
            x: 16; y: 8; columns: 2; rowSpacing: 0
            Repeater {
                model: info.facts
                Item {
                    width: index % 2 ? 170 : 196; height: 57
                    Txt { width: parent.width - 6; height: 24; size: 18; color: T.muted; text: modelData[0] }
                    Txt { y: 23; width: parent.width - 6; height: 28; size: 22; bold: 600; color: modelData[2]; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; text: modelData[1] }
                }
            }
        }
    }
    // The colours of the file. The toolheads for them come in the next step
    Rectangle {
        x: 342; y: 342; width: 396; height: 114; radius: 14; color: T.panel
        Txt { x: 16; y: 8; width: 364; height: 24; size: 18; color: T.muted; text: info.used.length === 1 ? "1 colour" : info.used.length > 1 ? info.used.length + " colours" : "The file does not give its colours" }
        Row {
            x: 16; y: 36; spacing: 6
            Repeater {
                model: info.used.length
                Item {
                    readonly property int i: info.used[index] === undefined ? 0 : info.used[index]
                    readonly property color wanted: info.page.colourOf(i)
                    width: Math.min(116, (364 - 6 * (info.used.length - 1)) / Math.max(1, info.used.length)); height: 72
                    Rectangle { width: parent.width; height: 42; radius: 9; color: parent.wanted; border.width: T.hides(color) ? 2 : 0; border.color: T.frame }
                    Txt { y: 44; width: parent.width; height: 24; horizontalAlignment: Text.AlignHCenter; size: 18; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13; text: info.page.needOf(parent.i) > 0 ? Math.ceil(info.page.needOf(parent.i)) + " g" : T.colourName(parent.wanted) }
                }
            }
        }
    }
}
