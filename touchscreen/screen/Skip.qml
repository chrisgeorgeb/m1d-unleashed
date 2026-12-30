import QtQuick 2.12

// Leave out objects of this print. A selection can change until the person confirms it. A skipped object is locked:
// the printer cannot take it back in this print
Item {
    id: page
    readonly property var k: ui.s.skip_object || ({})
    readonly property var objs: ui.s.exclude_object || ({})
    readonly property var gone: objs.excluded_objects || []
    property var picked: []         // names, before the person confirms
    property var sent: []           // names, until the printer says that it skips them
    property string said: ""        // why a touch did nothing
    property bool late: false
    property int asked: 0           // how many the person confirmed the last time
    property bool good: false       // the line under the title is good news
    // The slicer's names look like BENCHY.STL_ID_0_COPY_1. They can be random or all the same, so nothing depends on them:
    // an object is its number (from the back left to the front right), its outline and its size. A name shows only if it helps
    function plain(n) { return String(n).replace(/_ID_\d+(_COPY_\d+)?$/i, "").replace(/\.(stl|3mf|step|stp|obj|amf)$/i, "").replace(/[_\s]+/g, " ").trim() }
    function helps(n) {
        if (/^(object|part|body|mesh|model|shape|solid|component|assembly|group|untitled|unnamed|new|copy|file|download|export|default|merged|plate)?[\s\d().#-]*$/i.test(n)) return false
        if (/[0-9a-f]{8}/i.test(n.replace(/[\s-]/g, "")) && /\d/.test(n)) return false           // 3f9a1c07-52be
        var letters = n.replace(/[^A-Za-z\u00c0-\uffff]/g, "").length
        return letters >= 3 && letters >= n.replace(/\s/g, "").length / 2 && (/[aeiouy\u00c0-\uffff]/i.test(n) || letters < 6)
    }
    readonly property var list: {
        var all = (objs.objects || []).slice(), names = {}, kinds = 0, out = [], i, j, o, t, p, box, row = [], rows = []
        for (i = 0; i < all.length; i++) {
            o = all[i]; p = o.polygon || []; box = null
            for (j = 0; j < p.length; j++) box = box ? [Math.min(box[0], p[j][0]), Math.min(box[1], p[j][1]), Math.max(box[2], p[j][0]), Math.max(box[3], p[j][1])] : [p[j][0], p[j][1], p[j][0], p[j][1]]
            t = plain(o.name); if (!names["_" + t]) { names["_" + t] = 1; kinds++ }
            out.push({ name: o.name, title: helps(t) ? t : "", center: o.center, outline: p, box: box, at: o.center || [0, 0], place: i,
                       size: box ? Math.max(1, Math.round(box[2] - box[0])) + " × " + Math.max(1, Math.round(box[3] - box[1])) + " mm" : "",
                       gone: gone.indexOf(o.name) >= 0, now: objs.current_object === o.name })
        }
        if (kinds < 2) out.forEach(function(q) { q.title = "" })          // one name for all says nothing
        // As a person reads: rows from the back to the front, each from left to right
        out.sort(function(a, b) { return b.at[1] - a.at[1] || a.at[0] - b.at[0] || a.place - b.place })
        out.forEach(function(q) { if (!row.length || row[0].at[1] - q.at[1] > 25) { row = []; rows.push(row) } row.push(q) })
        out = []
        rows.forEach(function(l) { l.sort(function(a, b) { return a.at[0] - b.at[0] || a.place - b.place }); out = out.concat(l) })
        out.forEach(function(q, n) { q.number = n + 1 })
        return out
    }
    readonly property int free: list.filter(function(o) { return !o.gone && sent.indexOf(o.name) < 0 }).length      // still in the print
    readonly property var chosen: list.filter(function(o) { return !o.gone && picked.indexOf(o.name) >= 0 })
    readonly property bool last: free - chosen.length <= 1      // one object must stay
    // 0 in the print, 1 selected, 2 the printer skips it now, 3 skipped
    function stateOf(o) { return !o || !o.name ? 0 : o.gone ? 3 : sent.indexOf(o.name) >= 0 ? 2 : picked.indexOf(o.name) >= 0 ? 1 : 0 }
    function tap(o) {
        var how = stateOf(o), l = picked.slice()
        said = ""
        if (how === 3) say("Object " + o.number + " is already skipped")
        else if (how === 0 && last) say("One object must stay. Use Stop to end the print")
        else if (how < 2) { if (how) l.splice(l.indexOf(o.name), 1); else l.push(o.name); picked = l }
    }
    function say(t, ok) { said = t; good = ok === true; quiet.restart() }
    function look() {
        var l = sent.filter(function(n) { return gone.indexOf(n) < 0 })
        if (l.length !== sent.length) { sent = l; late = false; if (!l.length) say(asked > 1 ? asked + " objects skipped" : "Object skipped", true) }
        map.requestPaint()
    }
    function clear() { picked = []; sent = []; said = ""; late = false }
    readonly property bool runs: ui.printing
    onRunsChanged: if (!runs) clear()
    onListChanged: Qt.callLater(look)
    onPickedChanged: map.requestPaint()
    onSentChanged: { map.requestPaint(); if (sent.length) tooLong.restart(); else tooLong.stop() }
    onVisibleChanged: { picked = []; said = ""; late = false }
    Timer { id: quiet; interval: 5000; onTriggered: page.said = "" }
    // The printer takes the command between two movements. Heating or a toolchange can come first
    Timer { id: tooLong; interval: 180000; onTriggered: { page.sent = []; page.late = true } }
    function skip() {
        var l = chosen
        if (!l.length) return
        ask.sure(l.length > 1 ? "Skip " + l.length + " objects?" : "Skip object " + l[0].number + "?",
                 "You cannot undo this.", "Skip", "Cancel", function() {
            var go = page.chosen.map(function(o) { return o.name })
            page.asked = go.length; page.sent = page.sent.concat(go); page.picked = []; page.late = false
            qmlWebSocketClient.sendGcode(go.map(function(n) { return 'SKIP_OBJECT NAME="' + n + '"' }).join("\n"))
        }, function() { return ui.printing })
    }

    Head {
        title: "Skip Objects"; beside: go; back: ui.back
        note: page.said !== "" ? page.said : page.late ? "The printer did not skip it. Try again" : page.chosen.length ? page.chosen.length + " selected" : page.sent.length ? page.sent.length > 1 ? "Skipping " + page.sent.length + " objects" : "Skipping the object"
              : page.list.length && page.free < 2 ? "The last object stays. Use Stop to end the print" : page.list.length ? "Touch an object to select it" : ""
        noteColor: page.said !== "" && page.good ? T.ok : page.said !== "" || page.late ? T.hot : page.chosen.length ? T.text : T.muted
    }
    Btn {
        id: go
        anchors.right: parent.right; width: 206; kind: "main"; icon: "package-x"; label: "Skip selected"
        enabled: ui.ready && ui.printing && page.chosen.length > 0
        onTapped: page.skip()
    }
    Rectangle {
        visible: !page.list.length; y: 80; width: 738; height: 376; radius: 14; color: T.panel
        Turn { visible: parent.visible && page.visible; anchors.centerIn: parent; width: 56; height: 56 }
    }
    // The bed from above, front at the bottom. It is the largest part, because a person looks for the failed object there
    Rectangle {
        visible: page.list.length > 0; y: 80; width: 452; height: 376; radius: 14; color: T.panel
        Canvas {
            id: map
            readonly property real k: 1.2       // pixels for 1 mm
            x: 10; y: 8; width: 432; height: 360
            onAvailableChanged: requestPaint()
            readonly property color tint: T.button      // another set of colours
            onTintChanged: requestPaint()
            onPaint: {
                var c = getContext("2d"), i, j, o, p, how, box
                c.reset(); c.fillStyle = T.button; c.fillRect(0, 0, width, height)
                c.beginPath(); c.lineWidth = 1; c.strokeStyle = T.line
                for (i = 60; i < width; i += 60) { c.moveTo(i + 0.5, 0); c.lineTo(i + 0.5, height) }
                for (i = 60; i < height; i += 60) { c.moveTo(0, i + 0.5); c.lineTo(width, i + 0.5) }
                c.stroke()
                function shape() {
                    c.beginPath()
                    for (j = 0; j < p.length; j++) c.lineTo(p[j][0] * k, height - p[j][1] * k)
                    c.closePath()
                }
                for (i = 0; i < page.list.length; i++) {
                    o = page.list[i]; p = o.outline; how = page.stateOf(o)
                    if (p.length < 3) continue
                    shape()
                    c.fillStyle = how === 3 ? T.panel : how === 2 ? T.hot : how === 1 ? T.main : T.off; c.fill()
                    if (how === 3) {
                        // Lines across it: nothing more comes here
                        c.save(); shape(); c.clip()
                        box = [1e9, 1e9, 0, 0]
                        for (j = 0; j < p.length; j++) box = [Math.min(box[0], p[j][0] * k), Math.min(box[1], height - p[j][1] * k), Math.max(box[2], p[j][0] * k), Math.max(box[3], height - p[j][1] * k)]
                        c.beginPath(); c.lineWidth = 2; c.strokeStyle = T.line
                        for (j = box[0] - (box[3] - box[1]); j < box[2]; j += 10) { c.moveTo(j, box[3]); c.lineTo(j + box[3] - box[1], box[1]) }
                        c.stroke(); c.restore(); shape()
                    }
                    c.lineWidth = o.now && how < 2 ? 4 : 2; c.strokeStyle = how === 3 ? T.line : o.now && how < 2 ? T.ok : T.muted; c.stroke()
                }
            }
            Txt { y: 332; width: parent.width; height: 26; horizontalAlignment: Text.AlignHCenter; size: 18; color: T.muted; text: "Front" }
            Repeater {
                model: page.list
                Rectangle {
                    readonly property int how: page.stateOf(modelData)
                    visible: !!modelData.center
                    x: modelData.center ? modelData.center[0] * map.k - 15 : 0; y: modelData.center ? map.height - modelData.center[1] * map.k - 15 : 0
                    width: 30; height: 30; radius: 15; color: modelData.outline.length > 2 && how < 3 ? "transparent" : how === 3 ? T.panel : how === 2 ? T.hot : how === 1 ? T.main : T.off
                    Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 20; bold: 600; color: parent.how === 3 ? T.muted : parent.how === 1 ? T.mainText : parent.how === 2 ? (T.lit ? T.white : T.dark) : T.white; text: index + 1 }
                }
            }
            MouseArea {
                anchors.fill: parent
                // The nearest object, within a finger's width
                onClicked: {
                    var best = 40, hit = -1
                    for (var i = 0; i < page.list.length; i++) {
                        var o = page.list[i], p = o.outline.length ? o.outline : o.center ? [o.center] : [], inside = false
                        for (var a = 0, b = p.length - 1; a < p.length; b = a++) {
                            var ax = p[a][0] * map.k, ay = map.height - p[a][1] * map.k, bx = p[b][0] * map.k, by = map.height - p[b][1] * map.k
                            if ((ay > mouse.y) !== (by > mouse.y) && mouse.x < (bx - ax) * (mouse.y - ay) / (by - ay) + ax) inside = !inside
                            var d = Math.sqrt((ax - mouse.x) * (ax - mouse.x) + (ay - mouse.y) * (ay - mouse.y))
                            if (d < best) { best = d; hit = i }
                        }
                        if (inside) { best = 0; hit = i }
                    }
                    if (hit >= 0) { page.tap(page.list[hit]); rows.positionViewAtIndex(hit, ListView.Contain) }
                }
            }
        }
    }
    ListView {
        id: rows
        visible: page.list.length > 0; x: 462; y: 80; width: 276; height: 376; clip: true; spacing: 6
        boundsBehavior: Flickable.StopAtBounds; interactive: contentHeight > height; model: page.list.length
        delegate: Rectangle {
            id: row
            readonly property var o: page.list[index] || ({ outline: [] })
            readonly property int how: page.stateOf(o)
            readonly property bool held: how === 0 && page.last       // it must stay
            width: 276; height: 70; radius: 12
            color: how === 3 ? "transparent" : tap.pressed ? T.pressed : how === 1 ? T.button : T.panel; border.width: how === 1 ? 2 : how === 3 ? 1 : 0; border.color: how === 3 ? T.line : T.text
            Txt { x: 10; height: 70; width: 28; size: 22; bold: 600; horizontalAlignment: Text.AlignHCenter; color: row.how === 3 ? T.muted : T.text; text: index + 1 }
            Canvas {                    // its outline from above, as on the bed
                id: form
                x: 44; y: 15; width: 44; height: 40; opacity: row.how === 3 ? 0.6 : 1
                readonly property var draws: [row.o.name, row.how === 3, row.how === 1, T.set]
                onDrawsChanged: requestPaint()
                onAvailableChanged: requestPaint()
                onPaint: {
                    var c = getContext("2d"), p = row.o.outline || [], b = row.o.box, k, i
                    c.reset(); if (p.length < 3 || !b) return
                    k = Math.min((width - 4) / Math.max(1, b[2] - b[0]), (height - 4) / Math.max(1, b[3] - b[1]))
                    c.beginPath()
                    for (i = 0; i < p.length; i++) c.lineTo(width / 2 + (p[i][0] - (b[0] + b[2]) / 2) * k, height / 2 - (p[i][1] - (b[1] + b[3]) / 2) * k)
                    c.closePath(); if (row.how !== 3) { c.fillStyle = T.off; c.fill() }
                    c.lineWidth = 2; c.strokeStyle = T.muted; c.stroke()
                }
            }
            Column {
                readonly property string about: row.how === 3 ? "Skipped" : row.how === 2 ? "Skipping" : row.o.now ? "Printing now" : row.o.title ? row.o.size || "" : ""
                x: 98; anchors.verticalCenter: parent.verticalCenter
                Txt { width: 130; bold: 500; size: 21; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 18; color: row.how === 3 ? T.muted : T.text; text: row.o.title || row.o.size || "Object" }
                Txt { visible: text !== ""; size: 18; color: row.how === 2 ? T.hot : row.how === 3 || !row.o.now ? T.muted : T.ok; text: parent.about }
            }
            // Selected has the colour of the main button, not green: green means good
            Rectangle {
                visible: row.how < 2; x: 234; y: 21; width: 28; height: 28; radius: 6; opacity: row.held ? T.faint : 1
                color: row.how === 1 ? T.main : "transparent"; border.width: row.how === 1 ? 0 : 2; border.color: T.muted
                Image { visible: row.how === 1; anchors.centerIn: parent; width: 22; height: 22; source: visible ? (T.lit ? "icons/check.png" : "icons/check-d.png") : ""; smooth: true; mipmap: true }
            }
            Turn { visible: row.how === 2 && page.visible; x: 234; y: 21; width: 28; height: 28 }
            Image { visible: row.how === 3; x: 235; y: 22; width: 26; height: 26; source: T.icon("lock-m", ""); smooth: true; mipmap: true }
            MouseArea { id: tap; anchors.fill: parent; onClicked: page.tap(row.o) }
        }
    }
    Rectangle {
        visible: rows.visible && rows.contentHeight > rows.height + 1; x: 741; width: 4; radius: 2; color: T.line
        y: 80 + rows.visibleArea.yPosition * 376; height: rows.visibleArea.heightRatio * 376
    }
}
