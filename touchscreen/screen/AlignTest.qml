import QtQuick 2.12

// Toolhead alignment: the printer prints two scales for each toolhead. A phone takes a photo of them (m1d/align.html, served by the
// printer), and the printer reads how far each toolhead prints beside toolhead 0. Without a phone a person sets the lines on one page.
// The offsets change only after a clear yes.
// Needs align_print.py. What the page shows comes from printer.align_print.
Item {
    id: page
    readonly property var t: ui.s.align_print || ({})
    readonly property var now: t.now || ({})
    readonly property var rows: t.rows || []
    readonly property var last: t.last || ({})
    readonly property var usual: t.defaults || ({ temp: 220, bed: 60, flow: 0.96, k: 0.03 })
    readonly property int most: t.lines || 6
    property bool explain: false
    property bool came: false
    property bool results: false
    property bool patches: false            // how to look at the colour patches
    property bool later: false              // the settings, although there is a print to read
    readonly property bool on: now.state === "making" || now.state === "printing"
    readonly property bool ready: now.state === "read" && !later && !results
    readonly property bool done: now.state === "corrected" && !later && !results
    readonly property bool sets: !on && !ready && !done
    onVisibleChanged: { later = false; results = false; patches = false; waits = false; byHand = false; again = false; explain = visible && ui.detail && !ready && !done && !on; came = explain; ui.detail = false; if (visible) { choose(); findAddress() } }

    // ---- The settings: every toolhead that is on and loaded. T0 is always in the print
    property var skip: []
    property int bed: 60
    readonly property var beds: ({ PLA: 60, PETG: 80, PCTG: 80, TPU: 45, ABS: 100, ASA: 100, HIPS: 100, PC: 110, PA: 90, PVA: 55 })
    function usable(n) { return ui.active(n) && (ui.heads[n].state === 2 || ui.heads[n].state === 3) }
    readonly property var chosen: [0, 1, 2, 3, 4, 5, 6].filter(function(n) { return page.usable(n) && page.skip.indexOf(n) < 0 })
    readonly property bool enough: chosen.length > 1 && chosen[0] === 0
    readonly property int minutes: Math.max(1, Math.round((56 + 139 * (chosen.length - 1)) / 60))
    function choose() { var m = /^(PLA|PETG|PCTG|TPU|ABS|ASA|HIPS|PC|PA|PVA)/i.exec(String(ui.heads[0].kind || "")); bed = m ? beds[m[1].toUpperCase()] : usual.bed; skip = [] }
    function hot(n) {
        var had = ui.flowOf(n), r = had.flowResult || had.kResult || {}, type = String(ui.heads[n].kind || "")
        return Math.min(ui.topHead(n), Math.max(170, Math.min(300, r.temp || T.hotOf(type))))
    }
    function flow(n) { var r = ui.flowOf(n).flowResult; return r ? r.v : usual.flow }
    function k(n) { var r = ui.flowOf(n).kResult; return r ? r.v : usual.k }
    function list(f, digits) { return chosen.map(function(n) { return Number(f(n)).toFixed(digits) }).join(",") }
    function begin() {
        var line = "ALIGN_PRINT HEADS=" + chosen.join(",") + " TEMPS=" + list(hot, 0) + " FLOWS=" + list(flow, 3) + " KS=" + list(k, 3) + " BED=" + bed
        ask.show("Is the bed empty?", T.names(chosen.map(function(n) { return "T" + n })) + " print the scales. This takes about " + minutes + " minutes, plus the usual print start. No setting changes.", "Print", "Cancel", function() { page.later = false; qmlWebSocketClient.sendGcode(line) })
        ask.prints = true
    }

    // ---- The reading: from a photo, or set by hand on one page
    readonly property var photo: t.photo || ({})
    property bool byHand: false             // without a phone
    property bool again: false              // one more photo, although there is a result
    readonly property bool judged: ready && !byHand && !again && rows.length > 0 && rows.every(function(r) { return r.read })
    readonly property bool snaps: ready && !byHand && !judged
    readonly property bool looks: snaps && photo.state === "reading"
    readonly property bool byPhoto: now.how === "photo"
    readonly property int missed: { var n = 0; rows.forEach(function(r) { if (r.read) ["x", "y"].forEach(function(a) { if (r[a].line === null) n++ }) }); return n }
    readonly property string photoState: String(photo.state || "")
    onPhotoStateChanged: if (photoState === "done") { again = false; byHand = false }
    property string address: ""             // of the printer on the home network
    readonly property string link: address === "" ? "" : address + "/m1d/align.html"
    function findAddress() { ui.get("/machine/system_info", function(r) {
        var nets = ((r || {}).system_info || {}).network || {}, out = ""
        for (var n in nets) (nets[n].ip_addresses || []).forEach(function(a) { if (a.family === "ipv4" && !a.is_link_local && out === "") out = a.address })
        if (r === null) return          // no answer: the timer asks again
        page.address = out; page.netKnown = true
    }) }
    property bool netKnown: false           // the printer has answered, also if it has no address
    onSnapsChanged: if (snaps) findAddress()        // it can have a new one since the page opened
    Timer { interval: 4000; repeat: true; running: page.visible && page.snaps && page.address === ""; onTriggered: page.findAddress() }
    readonly property var trouble: ({
        print: ["The whole print is not in the photo", "Show all patches and all lines, from directly above."],
        far: ["The print is too small in the photo", "Go nearer. Keep the whole print in the photo."],
        blur: ["The photo is not sharp", "Hold the phone still, and use more light."],
        lines: ["The lines are not clear", "Use more light. Dark filament can be too dark to read."] })
    readonly property var wrongPhoto: photo.state !== "problem" ? null : trouble[photo.why] || ["The printer can't read this photo", "Take another photo."]

    readonly property bool badPhoto: wrongPhoto !== null

    // By hand: all lines start at the middle, which is no difference. A person changes only what does not meet
    property var hand: ({})
    property int head: 1
    property string axis: "x"
    property bool waits: false              // the printer has not answered yet
    // Through a text: a list would make its boxes again at each answer of the printer, and a touch would be lost
    readonly property string othersNow: (now.heads || []).filter(function(n) { return n > 0 }).join()
    readonly property var others: othersNow === "" ? [] : othersNow.split(",").map(Number)
    function lineOf(h, a) { return (hand[h] || {})[a] || 0 }
    function startHand() {
        var l = {}
        rows.forEach(function(r) { l[r.head] = now.how === "lines" && r.read ? { x: r.x.line, y: r.y.line } : { x: 0, y: 0 } })
        hand = l; head = others.length ? others[0] : 1; axis = "x"; waits = false; byHand = true
    }
    function setLine(v) { var l = {}; for (var h in hand) l[h] = hand[h]; var o = { x: lineOf(head, "x"), y: lineOf(head, "y") }; o[axis] = Math.max(-most, Math.min(most, v)); l[head] = o; hand = l }
    function take() { waits = true; qmlWebSocketClient.sendGcode("ALIGN_LINES " + others.map(function(h) { return "T" + h + "=" + lineOf(h, "x").toFixed(1) + "," + lineOf(h, "y").toFixed(1) }).join(" ")) }
    readonly property bool taken: waits && now.how === "lines" && rows.every(function(r) { return r.read && r.x.line === page.lineOf(r.head, "x") && r.y.line === page.lineOf(r.head, "y") })
    onTakenChanged: if (taken) Qt.callLater(shows)
    function shows() { if (taken) { waits = false; byHand = false; again = false } }
    Timer { interval: 8000; running: page.waits; onTriggered: page.waits = false }       // the printer refused it: Next can be touched again
    function signed(v) { return Math.abs(v) < 0.01 ? "0" : (v > 0 ? "+" : "\u2212") + (Math.abs(v) * (t.step || 0.05)).toFixed(v === Math.round(v) ? 2 : 3) }
    function words(axis, mm) { return Math.abs(mm) < 0.001 ? "No difference" : (Math.round(Math.abs(mm) * 1000) % 10 ? Math.abs(mm).toFixed(3) : Math.abs(mm).toFixed(2)) + " mm " + (axis === "x" ? (mm > 0 ? "right" : "left") : mm > 0 ? "back" : "front") }
    function said(r, a) { var o = r[a]; return o.line === null || o.line === undefined ? "Not read" : words(a, o.moved) }
    function moves(o) { return o.moved !== null && Math.abs(o.new - o.old) > 0.0005 }
    readonly property var wrong: rows.filter(function(r) { return r.change })
    readonly property bool far: rows.some(function(r) { return r.x.end || r.y.end })
    // A new photo can change the result while a question is open. Then the question goes: it names the toolheads of the old one
    readonly property string result: judged ? rows.map(function(r) { return [r.head, r.change, r.x.new, r.y.new].join() }).join(" ") : ""
    function apply() {
        var was = result
        ask.show("Correct the offsets?", "The offsets of " + T.names(wrong.map(function(r) { return "T" + r.head })) + " change now. The next print uses them. You can undo this.", "Correct", "Cancel", function() { if (page.judged && page.result === was) qmlWebSocketClient.sendGcode("ALIGN_APPLY") })
        ask.still = function() { return page.result === was }
    }
    function undo() { ask.show("Undo the correction?", "The offsets from before the correction come back.", "Undo", "Cancel", function() { page.results = false; qmlWebSocketClient.sendGcode("ALIGN_UNDO") }) }
    function finish() { qmlWebSocketClient.sendGcode("ALIGN_CLEAR"); ui.back() }

    Head {
        title: page.patches ? "Colour Patches" : page.byHand && page.ready ? "Find the Lines That Meet" : page.snaps ? "Take a Photo of the Print" : page.judged ? "Your Result" : page.done ? "Offsets Corrected" : "Toolhead Alignment Test"
        works: true
        back: page.patches ? function() { page.patches = false } : page.byHand && page.ready ? function() { page.byHand = false } : page.snaps && page.again ? function() { page.again = false } : page.sets && page.came && !page.explain ? function() { page.explain = true } : ui.back
        note: page.patches ? "The row in front, from T" + (page.now.heads || [0])[0] + " at the left" : page.byHand && page.ready ? "Change only the scales whose middle lines do not meet" : page.snaps ? "The photo goes to this printer only"
            : page.judged ? "Position compared with toolhead 0" : page.done ? "The next print uses the new offsets" : page.on ? "The test prints now" : !page.usable(0) ? "Load filament in toolhead 0 first" : !page.enough ? "Load filament in one more toolhead" : ""
        noteColor: page.sets && !page.enough ? T.push : T.muted
    }

    // The settings
    Txt { visible: page.sets; anchors.right: starter.left; anchors.rightMargin: 12; height: 70; size: 21; bold: 600; color: T.timeTint; text: page.enough ? page.minutes + " min" : "" }
    Btn { id: starter; visible: page.sets; anchors.right: parent.right; kind: "main"; icon: "play"; label: "Print"; enabled: page.enough && ui.ready && !ui.printing && !ui.busy && ui.free; onTapped: page.begin() }
    Row {
        visible: page.sets; y: 80; spacing: 8
        Repeater {
            model: 7
            Rectangle {
                id: tile
                readonly property bool can: page.usable(index)
                readonly property bool mine: page.chosen.indexOf(index) >= 0
                width: 98.5; height: 178; radius: 14; color: mine ? T.pressed : T.panel; border.width: mine ? 2 : 0; border.color: T.text
                Spool { opacity: tile.can ? 1 : 0.22; x: 27; y: 14; width: 44; full: tile.can; share: ui.shareOf(index); filament: ui.heads[index].color }
                Txt { y: 66; width: parent.width; height: 28; horizontalAlignment: Text.AlignHCenter; bold: 600; text: "T" + index }
                Txt { y: 94; x: 4; width: parent.width - 8; height: 24; horizontalAlignment: Text.AlignHCenter; size: 18; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13; color: T.muted; text: tile.can ? ui.heads[index].kind : !ui.active(index) ? "Off" : "Empty" }
                Txt { y: 118; width: parent.width; height: 24; horizontalAlignment: Text.AlignHCenter; size: 18; color: T.muted; text: tile.can ? page.hot(index) + "\u00b0" : "" }
                Txt { y: 146; width: parent.width; height: 24; horizontalAlignment: Text.AlignHCenter; size: 18; bold: 600; color: tile.mine ? T.ok : T.muted; text: !tile.can ? "" : index === 0 ? "Reference" : tile.mine ? "Selected" : "" }
                MouseArea { anchors.fill: parent; enabled: tile.can && index > 0; onClicked: page.skip = tile.mine ? page.skip.concat([index]) : page.skip.filter(function(n) { return n !== index }) }
            }
        }
    }
    Rectangle {
        visible: page.sets; y: 268; width: 365; height: 92; radius: 14; color: T.panel
        Txt { x: 18; y: 10; height: 26; size: 19; color: T.muted; text: "Bed" }
        Txt { x: 18; y: 38; height: 42; size: 32; bold: 600; text: page.bed > 0 ? page.bed + "\u00b0" : "Off" }
        Row { anchors.right: parent.right; anchors.rightMargin: 11; y: 11; spacing: 8
            Repeater { model: 2; Btn { width: 90; icon: index ? "plus" : "minus"; onTapped: page.bed = index ? Math.min(120, page.bed === 0 ? 30 : page.bed + 5) : page.bed <= 30 ? 0 : page.bed - 5 } } }
    }
    Rectangle {
        visible: page.sets; x: 373; y: 268; width: 365; height: 92; radius: 14; color: T.panel
        Txt { x: 18; y: 10; height: 26; size: 19; color: T.muted; text: "Toolhead changes" }
        Txt { x: 18; y: 38; height: 42; size: 32; bold: 600; text: Math.max(0, page.chosen.length - 1) + "" }
    }
    Rectangle {
        visible: page.sets; y: 370; width: 738; height: 86; radius: 14; color: T.panel
        Txt { x: 18; width: 702; height: 86; size: 20; wrapMode: Text.WordWrap; elide: Text.ElideNone; color: T.muted; text: "Each toolhead uses its own temperature, and the flow of its last flow test." }
    }

    // It prints
    Rectangle {
        visible: page.on; y: 80; width: 738; height: 170; radius: 14; color: T.panel
        Txt { x: 18; y: 14; bold: 600; size: 24; text: T.wide(T.names((page.now.heads || []).map(function(n) { return "T" + n }))) }
        Txt { x: 18; y: 56; width: 700; size: 20; color: T.muted; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: "When the print is done, this page shows a code for your phone. Leave the print on the bed. You can pause or stop it on the Home page." }
    }

    // A photo with the phone
    Btn { visible: page.snaps && !page.looks; anchors.right: parent.right; label: "End Test"
          onTapped: ask.sure(page.again ? "End this test?" : "End this test without a result?", "The offsets do not change.", "End Test", "Cancel", function() { page.finish() }, function() { return page.snaps }) }
    Item {
        visible: page.snaps && !page.looks; y: 80; width: 738; height: 376
        Rectangle {
            width: 300; height: 376; radius: 14; color: T.panel
            Rectangle { x: 25; y: 22; width: 250; height: 250; radius: 10; color: "white"; opacity: code.status === Image.Ready ? 1 : 0
                Image { id: code; anchors.fill: parent; anchors.margins: 14; source: page.snaps && page.link !== "" ? "image://qr/" + encodeURIComponent("http://" + page.link) : ""; fillMode: Image.PreserveAspectFit; smooth: false } }
            Txt { visible: code.status !== Image.Ready; x: 25; y: 90; width: 250; height: 110; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; elide: Text.ElideNone; size: 20; color: T.muted
                  text: page.link === "" && !page.netKnown ? "Looking for the address of the printer" : page.link === "" ? "The printer has no network. Connect it, or touch \"No Phone\"." : "Open this address on your phone" }
            Txt { x: 12; y: 284; width: 276; height: 28; horizontalAlignment: Text.AlignHCenter; size: 18; color: T.muted; text: page.link === "" ? "" : "Or open this address:" }
            Txt { x: 12; y: 314; width: 276; height: 34; horizontalAlignment: Text.AlignHCenter; size: 20; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 14; text: page.link }
        }
        Rectangle {
            x: 310; width: 428; height: 284; radius: 14; color: T.panel
            Column {
                x: 20; y: 18; spacing: 12
                Repeater {
                    model: page.badPhoto ? [["Leave the print on the bed", ""], ["Scan the code with your phone", ""]] : [["Leave the print on the bed", "Do not clean it or bend it."], ["Scan the code with your phone", "It must use the same network as the printer."], ["Photograph the whole print", "From directly above, in good light."]]
                    Item {
                        width: 392; height: modelData[1] === "" ? 42 : 74
                        Rectangle { width: 40; height: 40; radius: 20; color: T.button; Txt { width: 40; height: 40; horizontalAlignment: Text.AlignHCenter; size: 21; bold: 600; text: index + 1 } }
                        Txt { x: 56; width: 336; height: 40; size: 23; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 18; text: modelData[0] }
                        Txt { x: 56; y: 38; width: 336; height: 30; size: 18; color: T.muted; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16; text: modelData[1] }
                    }
                }
            }
            Rectangle {
                visible: page.wrongPhoto !== null; x: 14; y: 136; width: 400; height: 134; radius: 12; color: T.bg; border.width: 2; border.color: T.push
                Txt { x: 18; y: 10; width: 364; height: 36; size: 21; bold: 600; color: T.push; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17; text: "Take another photo" }
                Txt { x: 18; y: 46; width: 364; height: 30; size: 19; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16; text: page.wrongPhoto ? page.wrongPhoto[0] : "" }
                Txt { x: 18; y: 76; width: 364; height: 50; size: 18; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: 2; lineHeight: 0.95; verticalAlignment: Text.AlignTop; text: page.wrongPhoto ? page.wrongPhoto[1] : "" }
            }
        }
        Btn { x: 310; y: 294; width: 428; height: 82; label: "No Phone"; sub: "Find the lines on this screen"; onTapped: page.startHand() }
    }
    Rectangle {
        visible: page.looks; y: 80; width: 738; height: 376; radius: 14; color: T.panel
        Scene { x: 119; y: 20; visible: page.looks; width: 500; kind: "scale" }
        Txt { y: 272; width: 738; height: 40; horizontalAlignment: Text.AlignHCenter; size: 26; bold: 600; text: "The printer reads the lines" }
        Txt { y: 314; width: 738; height: 30; horizontalAlignment: Text.AlignHCenter; size: 20; color: T.muted; text: "This takes less than a minute" }
    }

    // Without a phone: all scales on one page
    Btn { visible: page.byHand && page.ready; anchors.right: parent.right; kind: "main"; label: "Next"; enabled: !page.waits; onTapped: page.take() }
    Item {
        visible: page.byHand && page.ready; enabled: !page.waits; y: 80; width: 738; height: 376
        Grid {
            columns: 2; spacing: 8
            Repeater {
                model: page.byHand ? page.others : []
                Rectangle {
                    id: one
                    readonly property int h: modelData
                    width: 180; height: 120; radius: 14; color: T.panel
                    Rectangle { x: 10; y: 9; width: 20; height: 20; radius: 10; color: ui.heads[one.h].color; border.width: 2; border.color: T.line }
                    Txt { x: 38; y: 4; width: 136; height: 30; size: 19; bold: 600; text: "Toolhead " + one.h }
                    Repeater {
                        model: ["x", "y"]
                        Rectangle {
                            id: part
                            readonly property bool mine: page.head === one.h && page.axis === modelData
                            readonly property real v: page.lineOf(one.h, modelData)
                            x: 6 + index * 86; y: 38; width: 82; height: 76; radius: 10; color: mine ? T.pressed : T.button; border.width: mine ? 2 : 0; border.color: T.text
                            Txt { y: 6; width: 82; height: 26; horizontalAlignment: Text.AlignHCenter; size: 18; color: T.muted; text: modelData.toUpperCase() }
                            Txt { y: 32; x: 2; width: 78; height: 34; horizontalAlignment: Text.AlignHCenter; size: 21; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16; color: part.v === 0 ? T.ok : T.text; text: page.signed(part.v) }
                            MouseArea { anchors.fill: parent; onClicked: { page.head = one.h; page.axis = modelData } }
                        }
                    }
                }
            }
        }
        Rectangle {
            x: 376; width: 362; height: 376; radius: 14; color: T.panel
            Txt { x: 16; y: 6; width: 330; height: 30; size: 19; bold: 600; text: "Toolhead " + page.head + ", " + (page.axis === "x" ? "left to right" : "front to back") }
            AlignScale {
                y: 34; width: 362; height: 260; upright: page.axis === "y"; lines: page.most; line: page.lineOf(page.head, page.axis); name: "T" + page.head
                one: ui.heads[0].color; two: ui.heads[page.head].color; onChosen: page.setLine(v)
            }
            Btn { x: 10; y: 296; width: 72; height: 72; icon: "minus"; enabled: page.lineOf(page.head, page.axis) > -page.most; onTapped: page.setLine(page.lineOf(page.head, page.axis) - 0.5) }
            Txt { x: 88; y: 296; width: 186; height: 72; horizontalAlignment: Text.AlignHCenter; size: 21; bold: 600; wrapMode: Text.WordWrap; maximumLineCount: 2; text: page.words(page.axis, page.lineOf(page.head, page.axis) * (page.t.step || 0.05)) }
            Btn { x: 280; y: 296; width: 72; height: 72; icon: "plus"; enabled: page.lineOf(page.head, page.axis) < page.most; onTapped: page.setLine(page.lineOf(page.head, page.axis) + 0.5) }
        }
    }

    // The result, and the correction
    Btn { id: yes; visible: page.judged && !page.patches; anchors.right: parent.right; kind: "main"; label: page.wrong.length ? "Correct" : "OK"; onTapped: page.wrong.length ? page.apply() : page.finish() }
    Btn { visible: page.judged && !page.patches && page.wrong.length > 0; anchors.right: yes.left; anchors.rightMargin: 8; label: "Change Nothing"; onTapped: page.finish() }
    Btn { visible: page.done && !page.patches; anchors.right: parent.right; kind: "main"; label: "OK"; onTapped: page.finish() }
    Grid {
        visible: (page.judged || page.done) && !page.patches; y: 80; columns: 3; spacing: 8
        Repeater {
            model: page.judged || page.done ? page.rows : []
            Rectangle {
                id: box
                readonly property var r: modelData
                readonly property bool good: !r.change && r.x.line !== null && r.y.line !== null
                width: 240.6; height: page.rows.length > 3 ? 140 : 188; radius: 14; color: T.panel
                Rectangle { x: 16; y: 14; width: 24; height: 24; radius: 12; color: ui.heads[box.r.head].color; border.width: 2; border.color: T.line }
                Txt { x: 50; y: 10; height: 32; bold: 600; size: 21; text: "Toolhead " + box.r.head }
                Image { visible: box.good || page.done && box.r.change; x: 200; y: 13; width: 26; height: 26; source: T.okIcon; smooth: true; mipmap: true }
                Repeater {
                    model: ["x", "y"]
                    Item {
                        readonly property var o: box.r[modelData]
                        x: 16; y: (page.rows.length > 3 ? 50 : 62) + index * (page.rows.length > 3 ? 40 : 56); width: 210; height: 36
                        Txt { width: 26; height: 36; size: 20; color: T.muted; text: modelData.toUpperCase() }
                        Txt { x: 26; width: 184; height: 36; size: 21; bold: page.moves(parent.o) ? 600 : 400; color: page.moves(parent.o) ? T.text : T.muted; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15
                              text: page.done && page.moves(parent.o) ? (parent.o.old.toFixed(2) + " \u2192 " + parent.o.new.toFixed(2) + " mm").replace(/-/g, "\u2212") : page.done ? "No change" : page.said(box.r, modelData) }
                    }
                }
            }
        }
    }
    Rectangle {
        visible: (page.judged || page.done) && !page.patches; y: 376; width: page.done ? 448 : 380; height: 80; radius: 14; color: T.panel
        Txt { x: 18; width: parent.width - 36; height: 80; size: 19; wrapMode: Text.WordWrap; elide: Text.ElideNone; maximumLineCount: 3
              text: page.done ? "Print the test again to check the new offsets." : page.far ? "A difference can be larger than the scale. Correct it, then print the test again." : page.wrong.length ? T.wide(T.names(page.wrong.map(function(r) { return "T" + r.head }))) + (page.wrong.length > 1  ? " need" : " needs") + " a correction." + (page.missed && page.byPhoto ? " Another photo can show the rest." : "") : page.missed ? "The scales that were read show no difference." : "All toolheads line up." }
    }
    Btn { visible: page.judged && !page.patches; x: 388; y: 376; width: 171; height: 80; label: page.byPhoto ? "Another Photo" : "Change Lines"; onTapped: { if (page.byPhoto) page.again = true; else page.startHand() } }
    Btn { visible: page.judged && !page.patches; x: 567; y: 376; width: 171; height: 80; label: "Colour Patches"; sub: "Height and flow"; onTapped: page.patches = true }
    Btn { visible: page.done; x: 456; y: 376; width: 137; height: 80; label: "Undo"; enabled: page.t.can_undo === true; onTapped: page.undo() }
    Btn { visible: page.done; x: 601; y: 376; width: 137; height: 80; label: "Print Again"; onTapped: page.later = true }

    // How to look at the patches
    Rectangle {
        visible: page.patches; y: 80; width: 738; height: 376; radius: 14; color: T.panel
        Row {
            x: 18; y: 18; spacing: 8
            Repeater { model: page.patches ? page.now.heads || [] : []
                Rectangle { width: 93; height: 62; radius: 4; color: ui.heads[modelData].color; border.width: 1; border.color: T.line
                    Txt { width: parent.width; height: parent.height; horizontalAlignment: Text.AlignHCenter; bold: 600; color: T.light(parent.color) > 0.55 ? T.dark : T.white; text: "T" + modelData } } }
        }
        Txt { x: 18; y: 90; width: 702; height: 32; size: 19; color: T.muted; text: "Move a fingernail over each patch. All of them must feel the same." }
        Repeater {
            model: [["Smooth", "The height and the flow are correct.", "ok"], ["Rough, with ridges", "The nozzle is too low, or the flow is too high.", "ridge"], ["Gaps between the lines", "The nozzle is too high, or the flow is too low.", "gap"]]
            Item {
                x: 18; y: 132 + index * 80; width: 702; height: 72
                readonly property string how: modelData[2]
                Rectangle { width: 120; height: 72; radius: 8; color: T.bg; clip: true
                    Repeater { model: 8
                        Rectangle { readonly property real wide: how === "gap" ? 9 : 14; x: 4 + index * 14 + (14 - wide) / 2; y: how === "ridge" ? 22 - (index % 2 ? 9 : 0) : 26; width: wide; height: 64; radius: how === "ok" ? 2 : 7; color: how === "ok" ? T.ok : T.muted; border.width: 1; border.color: T.bg } } }
                Txt { x: 140; y: 8; width: 560; height: 28; size: 21; bold: 600; color: how === "ok" ? T.ok : T.text; text: modelData[0] }
                Txt { x: 140; y: 38; width: 560; height: 26; size: 19; color: T.muted; text: modelData[1] }
            }
        }
    }

    // What it is for, and the last result
    Rectangle {
        visible: page.sets && (page.explain || page.results); width: 738; height: 456; color: T.bg
        MouseArea { anchors.fill: parent }
        Head { title: "Toolhead Alignment Test"; works: true; back: page.results ? function() { page.results = false } : ui.back; note: page.results ? T.when(page.last.time) + (page.last.undone ? ", undone" : "") : "" }
        Btn { visible: !page.results; anchors.right: parent.right; width: 150; kind: "main"; label: "Set Up"; onTapped: page.explain = false }
        Btn { visible: page.results && page.t.can_undo === true; anchors.right: parent.right; label: "Undo"; onTapped: page.undo() }
        TestInfo {
            visible: page.explain && !page.results; y: 80; art: "scale"
            what: "Prints two small scales with each toolhead. The lines show how well the colours line up."; when: "Do it after \"Toolhead Offsets\", or if colours do not meet in a print."
            facts: [["clock", "3 to 15 min"], ["heater", "Empty the bed"], ["user", "Your phone takes a photo"], ["info", "Offsets change only after your yes"]]
            last: page.last.time > 0 ? T.when(page.last.time) : ""
            onResults: page.results = true
        }
        Results {
            visible: page.results; y: 80; head: "Position compared with toolhead 0"; side: "Bars: \u00b10.3 mm"
            rows: (page.last.rows || []).map(function(r) { return { name: "Toolhead " + r.head, cells: ["x", "y"].map(function(a) { var m = r[a].moved; return { share: (m || 0) / 0.3, wide: true, value: m === null || m === undefined ? "Not read" : a.toUpperCase() + " " + (Math.abs(m) < 0.001 ? "0" : (m > 0 ? "+" : "\u2212") + Math.abs(m).toFixed(m * 1000 % 10 ? 3 : 2)) } }) } })
            foot: page.last.undone ? "The correction was undone. The older offsets are in use." : (page.last.rows || []).some(function(r) { return r.change }) && page.last.new && Object.keys(page.last.new).length ? "The offsets were corrected with this result." : "The offsets were not changed."
        }
    }
}
