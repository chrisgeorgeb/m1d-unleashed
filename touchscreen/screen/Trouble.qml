import QtQuick 2.12
import "Fault.js" as F

// An error that paused the print, or ended it. It opens by itself, once for each error.
Fault {
    id: page
    readonly property bool can: ui.paused
    // The head that the message names first
    readonly property int about: { var m = /\bT(\d)\b|(?:[Ff]eeder|[Hh]ead|Toolhead) (\d)\b/.exec(ui.trouble); return m ? Number(m[1] || m[2]) : -1 }
    readonly property var over: ui.ended || ({})
    // No filament in one toolhead: this page loads it. When it is loaded, Resume is the main button
    // "No filament comes": a toolhead that still counts as loaded needs a new load first, so then the usual buttons stay
    readonly property int there: about >= 0 ? ui.heads[about].state : 0
    property string wasOut: ""
    onThereChanged: note()
    onAboutChanged: note()
    function note() { if (there !== 2) wasOut = ui.trouble }
    readonly property bool fills: (there !== 2 || wasOut === ui.trouble || !/^No filament comes/.test(o.title)) && can && about >= 0 && !o.act && o.steps.some(function(s) { return s.indexOf("Touch Filament and load T" + page.about + ".") === 0 })
    readonly property int how: fills ? ui.heads[about].state : 0
    readonly property bool loaded: fills && how === 2 && !ui.busy
    // Resume stays grey only while the printer is sure that there is no filament at the nozzle
    readonly property bool goes: loaded || how === 4
    readonly property bool inside: fills && (loaded || how !== 0 && ui.canLoad(about))
    head: fills ? about : -1
    done: !fills ? 0 : loaded ? o.steps.length - 1 : inside ? putIn : 0
    readonly property int putIn: { for (var i = 0; i < o.steps.length; i++) if (o.steps[i].indexOf("Touch Filament and load") === 0) return i; return 0 }
    title: can ? "Print paused" : "Print stopped"
    sub: can ? ui.fileName + (ui.layerShort === "" ? "" : "    " + ui.layerWord + " " + ui.layerShort) : (over.name || "") + (over.layer ? "    " + over.layer.toLowerCase() : "")
    o: {
        if (can) return F.explain(ui.trouble, F.pauses)
        var e = F.explain(over.cause || "The printer gave no reason", F.stops)
        if (ui.ready) e.steps = e.steps.map(function(s) { return s.replace("Touch Restart. Then open Control", "Open Control") })      // it did restart
        return e
    }
    Why { row: fill }
    Row {
        id: fill; visible: page.fills; y: 384; spacing: 10
        Btn { width: 288; height: 72; kind: page.loaded ? "plain" : "main"; icon: "toolhead-load"; iconWidth: 16; label: "Load toolhead " + page.about; enabled: page.inside && !page.loaded && ui.waiting === ""; why: page.loaded || page.how === 1 || ui.lockWhy !== "" ? ui.loadWhy(page.about) : page.about ? "Push new filament for toolhead " + page.about + " into the AFS first" : "Push new filament into the T0 hole first"; onTapped: ui.askLoad([page.about]) }
        Btn { width: 215; height: 72; kind: page.loaded ? "main" : "plain"; icon: "play"; label: ui.waiting !== "" ? ui.waiting : "Resume"; enabled: ui.waiting === "" && page.goes; why: "Load toolhead " + page.about + " first"; onTapped: ui.pauseOrResume() }
        Btn { width: 215; height: 72; kind: "stop"; icon: "square"; label: "Stop"; enabled: ui.waiting === ""; onTapped: ui.askStop() }
    }
    Row {
        visible: !page.fills; y: 384; spacing: 10
        Btn { visible: page.can && !page.o.act; width: 239; height: 72; icon: "disc-3"; label: "Filament"; onTapped: page.about < 0 ? ui.go(3, 3) : ui.openHead(page.about) }
        Btn { visible: page.can && !!page.o.act; width: 239; height: 72; size: 20; label: page.o.act ? page.o.act[0] : ""; enabled: ui.waiting === ""; onTapped: qmlWebSocketClient.sendGcode(page.o.act[1]) }
        Btn { visible: page.can; width: 239; height: 72; kind: "main"; icon: "play"; label: ui.waiting !== "" ? ui.waiting : "Resume"; enabled: ui.waiting === ""; onTapped: ui.pauseOrResume() }
        Btn { visible: page.can; width: 240; height: 72; kind: "stop"; icon: "square"; label: "Stop"; enabled: ui.waiting === ""; onTapped: ui.askStop() }
        Btn { visible: !page.can; width: 364; height: 72; icon: "terminal"; label: "Console"; onTapped: ui.open("messages") }
        Btn { visible: !page.can; width: 364; height: 72; kind: "main"; icon: "hard-drive"; label: "Files"; enabled: ui.ready; onTapped: ui.sovol(1, 17) }
    }
}
