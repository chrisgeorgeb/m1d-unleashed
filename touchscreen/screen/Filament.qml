import QtQuick 2.12

Item {
    id: page
    property bool many: false
    property var picked: []
    property int blocked: -1
    readonly property bool blocks: many && blocked >= 0 && ui.heads[blocked].frees === true
    readonly property var free: [0, 1, 2, 3, 4, 5, 6].filter(function(n) { return !ui.heads[n].frees })      // one whose old end must come out first cannot be selected
    readonly property bool all: free.length > 0 && free.every(function(n) { return picked.indexOf(n) >= 0 })
    readonly property bool several: many && picked.length > 1
    readonly property int single: !many ? ui.selected : picked.length === 1 ? picked[0] : -1        // the one that the lines below tell about
    readonly property var head: ui.heads[ui.selected]
    function wordOf(h) { return h.unsure ? "May not be loaded" : ["Empty", "Not loaded", "Loaded", "Ran out", ui.settling ? "Starting" : "Not checked yet"][h.state] || "" }

    // An empty spool has no weight beside it. Edit keeps the old amount
    function gramsAt(n) { var s = ui.heads[n].state; return (s === 0 || s === 3) && !ui.heads[n].tube ? "" : ui.gramsOf(n) }
    // One toolhead: where its filament is, and how much is left
    function about(n) {
        var h = ui.heads[n], grams = page.gramsAt(n), left = grams === "" ? "" : "    " + grams + " left"
        if (ui.isEmpty(h)) return ui.where(n)
        if (h.tube) return ui.where(n) + (h.tube.state === "moving" ? "" : left)
        if (!ui.active(n) || h.inside || h.frees || (n === 0 && h.state < 2) || (left === "" && !ui.hasAhead)) return ui.where(n)
        return wordOf(h) + left
    }
    // Heads that can be loaded or unloaded together: T0 has its own feed
    function pick(n) {
        if (!many) { ui.selected = n; return }
        blocked = ui.heads[n].frees ? n : -1            // nothing to do with it until its old end is out
        if (blocked >= 0) return
        var i = picked.indexOf(n)
        picked = i < 0 ? picked.concat([n]).sort() : picked.filter(function(x) { return x !== n })
    }
    function go(type) { var l = many ? picked : [ui.selected]; many = false; if (type === "Load") ui.askLoad(l); else ui.startJob(l, type) }
    function can(load) {
        var l = many ? picked : [ui.selected]
        if (load) return l.some(function(n) { return ui.canLoad(n) }) && l.every(function(n) { return ui.canLoad(n) || ui.heads[n].state === 2 })     // the loaded ones are left out
        return l.length > 0 && l.every(function(n) { return ui.canUnload(n) })
    }
    function whyOf(load) {
        var l = many ? picked : [ui.selected], bad = l.filter(function(n) { return load ? !ui.canLoad(n) : !ui.canUnload(n) })
        return !l.length ? "Select toolheads first" : bad.length ? load ? ui.loadWhy(bad[0]) : ui.unloadWhy(bad[0]) : ""
    }
    onVisibleChanged: if (!visible) { many = false; picked = [] }

    Item {
        width: parent.width; height: 70
        Btn { visible: ui.fromSetup > 0; icon: "chevron-left"; width: 70; onTapped: ui.go(1, ui.fromSetup) }
        Title { back: ui.fromSetup > 0; text: "Filament" }
        Why { row: tops }
        Row {
            id: tops
            anchors.right: parent.right; spacing: 10
            Btn { visible: ui.hasAhead && ui.fromSetup <= 0 && !page.many; width: 188; icon: "spool-scale"; label: "Set Filament\nAmounts"; size: 20; onTapped: { ui.leftHead = page.many && page.picked.length ? page.picked[0] : ui.selected; ui.open("left") } }       // the grams on each spool. In a print set-up, Edit has it
            Btn { visible: !page.many; icon: "info"; width: 70; onTapped: ui.showGuide() }
            Btn { visible: page.many; width: 170; icon: page.all ? "copy-x" : "copy-check"; label: page.all ? "Select none" : "Select all"; size: 20; onTapped: { page.blocked = -1; page.picked = page.all ? [] : page.free } }
            Btn {
                icon: "list-checks"; label: page.many ? "Done" : "Multi Select"; size: 20; width: 182       // the same in both states, so nothing moves
                on: page.many; enabled: page.many || ui.loadable; why: ui.lockWhy || "Unavailable during a test"
                onTapped: { page.many = !page.many; page.blocked = -1; page.picked = page.many && !ui.heads[ui.selected].frees ? [ui.selected] : [] }
            }
        }
    }
    Rectangle { x: 105; y: 92; width: 2; height: 256; color: T.line }       // T0 has its own path
    Item {
        y: 80
        Repeater {
            model: 7
            Rectangle {
                id: card
                readonly property var head: ui.heads[index]
                readonly property bool on: ui.busy ? ui.jobHead === index : page.many ? page.picked.indexOf(index) >= 0 : ui.selected === index
                x: index === 0 ? 0 : 114.5 + (index - 1) * 104.5; width: 97; height: 272; radius: 14; opacity: ui.active(index) || !ui.ready ? 1 : T.faint
                color: press.pressed ? T.pressed : on ? T.button : T.panel
                border.width: on ? 2 : 0; border.color: card.step === "problem" ? T.bad : T.text
                Txt { opacity: (pill.needed ? 1 : ui.dimOf(card.head)); y: 6; width: parent.width; horizontalAlignment: Text.AlignHCenter; size: 22; bold: 600; text: "T" + index }
                readonly property string step: ui.jobPic(index)
                JobPath {
                    visible: card.step !== ""; y: 52; head: card.head; share: ui.shareOf(index); gap: ui.weighed ? 26 : 0
                    step: card.step === "" || card.step === "queue" ? "wait" : card.step; still: card.step === "queue"
                    part: ui.pulls ? ui.pullPart : card.step === "feed" && !card.on ? 0.5 : card.step === "feed" || card.step === "heatfeed" || card.step === "tube" ? ui.jobWay : ui.jobPart; along: ui.alongOf(card.head); warm: ui.jobWarm; atHead: ui.problemAtHead
                    full: card.head.state > 1 || (index === 0 && card.step === "done" && card.head.inside) || (ui.jobType === "Load" && (card.step === "purge" || card.step === "wait" || card.step === "done"))
                }
                HeadPath { visible: card.step === ""; opacity: (pill.needed ? 1 : ui.fadeOf(card.head)); x: 20; y: pill.needed ? 40 : 52; head: card.head; share: ui.shareOf(index); gap: ui.weighed ? 26 : 0; way: ui.flow.head === index ? ui.flow.way : 0 }
                Txt { visible: ui.weighed; opacity: (pill.needed || card.step !== "" ? 1 : ui.dimOf(card.head)); y: pill.visible ? 92 : 104; width: parent.width; height: 26; horizontalAlignment: Text.AlignHCenter; size: 19; bold: 600; color: (ui.ahead.low || []).indexOf(index) >= 0 ? T.hot : T.text; text: page.gramsAt(index) }
                LoadMark { head: card.head; nameY: 23 }
                Pill { id: pill; visible: needed && card.step === ""; x: 4; y: 230; width: parent.width - 8; head: card.head; doing: (card.head.tube || {}).state === "waiting" ? "Waiting" : "" }
                MouseArea { id: press; anchors.fill: parent; enabled: !ui.busy; onClicked: page.pick(index) }
            }
        }
    }
    Rectangle {
        y: 362; width: parent.width; height: 94; radius: 14; color: T.panel

        Item {                      // one head, or several. The three buttons keep their places
            anchors.fill: parent; anchors.margins: 12
            visible: !ui.busy
            readonly property var chosen: page.many ? page.picked : [ui.selected]
            id: choice
            Spool { visible: !page.many; share: ui.shareOf(ui.selected); width: 56; y: 9; full: page.head.inside || page.head.state === 1 || page.head.state === 2; filament: page.head.color }
            Column {
                x: page.many ? 6 : 72; anchors.verticalCenter: parent.verticalCenter; width: buttons.x - x - 10
                Txt { width: parent.width; size: 22; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17
                      text: page.single >= 0 ? ui.isEmpty(ui.heads[page.single]) ? "T" + page.single + " Is Empty" : ui.heads[page.single].maker + " " + ui.heads[page.single].type : page.picked.length ? T.wide(T.names(page.picked.map(function(n) { return "T" + n }))) : "Select toolheads above" }
                Txt { visible: text !== ""; width: parent.width; size: text.length > 34 ? 17 : 19; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 2; lineHeight: 0.9
                      text: page.blocks ? "T" + page.blocked + ": pull the filament out first" : page.single >= 0 ? page.about(page.single)
                          : page.picked.length < 2 ? "" : page.can(true) && page.picked.some(function(n) { return ui.heads[n].state === 2 }) ? "Load skips the loaded ones" : "They run one after another" }
            }
            Why { row: buttons }
            Row {
                id: buttons
                anchors.right: parent.right; spacing: 8
                Btn { width: page.several ? 170 : 112; icon: "toolhead-load"; iconWidth: 16; size: page.several ? 19 : 21; kind: "main"; label: page.several ? "Load selected" : "Load"; enabled: page.can(true); why: page.whyOf(true); onTapped: page.go("Load") }
                Btn { width: page.several ? 190 : 134; icon: "toolhead-unload"; iconWidth: 16; size: page.several ? 19 : 21; kind: "main"; label: page.several ? "Unload selected" : "Unload"; enabled: page.can(false); why: page.whyOf(false); onTapped: page.go("Unload") }
                Btn { visible: !page.several; width: 104; icon: "pencil"; label: "Edit"; enabled: choice.chosen.length === 1; onTapped: ui.editHead(choice.chosen[0]) }
            }
        }
        Item {                      // loading or unloading now
            anchors.fill: parent; anchors.margins: 12
            visible: ui.busy
            Column {
                anchors.verticalCenter: parent.verticalCenter; width: parent.width - 290; spacing: 6
                Txt { width: parent.width; size: 22; bold: 600; text: T.wide(ui.jobTitle) + (ui.jobPlace !== "" ? "    " + ui.jobPlace : "") }
                Row {
                    spacing: 6; height: 10
                    Repeater {
                        model: 4
                        Rectangle { width: 26; height: 8; radius: 4; color: index < ui.jobStep ? T.ok : index === ui.jobStep ? T.hot : T.line }
                    }
                    // For all the heads of this job together
                    Txt { y: -9; leftPadding: 8; height: 24; topPadding: 0; size: 19; bold: 600; color: T.timeTint; text: ui.countText + (ui.jobPlace !== "" && ui.countText.indexOf("left") > 0 ? " in total" : "") }
                }
                // A line of its own, so that each step and each problem shows in full
                Txt { width: parent.width; size: 19; color: ui.jobProblem !== "" ? T.bad : T.muted; text: T.wide(ui.jobProblem !== "" ? ui.jobProblem : ui.jobText) }
            }
            Row {
                anchors.right: parent.right; spacing: 10
                Btn { icon: "list-checks"; label: "Steps"; onTapped: ui.open("working") }
                Btn { kind: "stop"; icon: "x"; label: ui.stopping ? "Stopping" : "Cancel"; enabled: !ui.stopping; onTapped: ui.askStopJob() }
            }
        }
    }
}
