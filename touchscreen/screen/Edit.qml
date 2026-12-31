import QtQuick 2.12

Item {
    id: edit
    readonly property real tall: ui.hasAhead ? 70.4 : 89
    property string choosing: ""    // type, maker or colour
    // What this page changes stays here until Save. Nothing goes to the printer before that, so Discard has nothing to put back.
    // Items: type, maker, colour, size, grams ("OFF" for no amount). An item with its saved value is not in the list.
    property var draft: ({})
    property string spool: ""       // from My Filaments: goes into this toolhead with Save
    // Another type, make or colour after the choice in My Filaments: it is not that spool any more
    readonly property bool spoolFits: spool !== "" && ui.ownSpools.some(function(o) { return o.id === edit.spool && ui.spoolKey(o) === ui.spoolKey(is) })
    readonly property bool moved: draft.type !== undefined || draft.maker !== undefined || draft.colour !== undefined      // a different filament
    readonly property bool changed: spool !== "" || Object.keys(draft).length > 0
    onVisibleChanged: start()
    readonly property var head: qmlWebSocketParseProfiles.parseEditPrinterHeatProfile() || {}
    readonly property var known: ui.kinds.known
    readonly property int n: Number(String(head.name || "T0").charAt(1))
    property string lastName: ""
    onHeadChanged: if (lastName !== head.name) { lastName = head.name || ""; start() }
    // The saved values. A maker that Sovol's program does not know is told Generic, and the name is kept beside it.
    readonly property var kept: {
        if (!visible) return { type: String(head.filament_type || ""), maker: String(head.filament_supplier || ""), colour: String(head.filament_color || ""), size: String(head.size || ""), grams: "OFF" }
        var own = ui.heads[n].maker, sovol = String(head.filament_supplier || "")
        return { type: ui.heads[n].kind === String(head.filament_type || "") ? ui.heads[n].type : String(head.filament_type || ""), maker: sovol === "Generic" && own !== "" ? own : sovol, colour: String(head.filament_color || ""), size: String(head.size || ""), grams: grams(ui.gramsOf(n)) }
    }
    // The print uses this filament: then only its amount can change. The nozzle size waits for the end of the print
    readonly property bool held: visible && ui.inPrint(n)
    function grams(text) { return text === "" ? "OFF" : String(parseInt(text)) }
    // While it saves, Sovol's program already shows the new values: what is compared stays the draft
    readonly property bool none: ui.isEmpty(ui.heads[n])      // then only the nozzle can change
    readonly property var is: { var o = {}; for (var k in kept) o[k] = draft[k] !== undefined ? draft[k] : kept[k]; return o }
    function same(key, a, b) { return key === "colour" ? ui.plainColour(a) === ui.plainColour(b) : a === b }
    function put(key, value) {
        var d = {}
        for (var k in draft) if (k !== key) d[k] = draft[k]
        if (!same(key, String(value), kept[key])) d[key] = String(value)
        draft = d
    }
    function start() { choosing = ""; if (!saver.running) { draft = {}; spool = ""; mover.stop(); mover.saved = null } }
    readonly property var sovols: ui.kinds.sovols
    function setMaker(name) {
        put("maker", name)
        if (ui.moreMakers ? ui.kinds.told(name, is.type) === null : ui.kinds.list(name).indexOf(is.type) < 0) put("type", "")
        choosing = is.type === "" ? "type" : ""         // its types differ, so it has to be chosen again
    }
    // The lists of makes and types: find a name, add one, change those that were added
    readonly property bool named: choosing === "maker" || choosing === "type"
    readonly property var added: choosing === "maker" ? ui.ownMakers : choosing === "type" ? ui.kinds.own : []
    function takeMaker(t) { var name = ui.makeNamed(ui.cleanMaker(t), sovols); if (name === "") return; if (sovols.indexOf(name) < 0) ui.addMaker(name); setMaker(name) }
    function newType(old, word) { if (!ui.spoolsRead) return; ownType.open(old, word); choosing = "newType" }
    function pick(value) {
        if (choosing === "type") put("type", value)
        else if (choosing === "maker") { setMaker(value); return }
        else put("colour", value)
        choosing = ""
    }
    function add(word) {
        if (choosing === "type") newType("", word)
        else if (word !== "") takeMaker(word)
        else ui.keys.show("Name of the make", takeMaker, { hint: "Type the name", go: "Add", least: 2, most: 20, caps: true })
    }
    function search() { ui.finder.show(choosing === "maker" ? "Find a make" : "Find a type", choosing === "maker" ? "Make" : "Type", choices, now, pick, add) }
    readonly property string now: String((choosing === "type" ? is.type : choosing === "maker" ? is.maker : is.colour) || "")

    // Save: Sovol's program gets the values, and stores them when it shows that it has them
    property var then: null
    function save(leave) {
        if (saver.running) return
        if (!changed) { leave(); return }
        if (is.type === "" && draft.type !== undefined) { choosing = "type"; return }
        if (held && (moved || spool !== "")) { ui.tell("The print uses T" + n + ". Pause the print to change its filament"); return }       // the print started after the choice
        if (ui.printing && draft.size !== undefined) { ui.tell("The nozzle size can't change during a print"); return }
        var c = qmlWebSocketClient, d = draft, v = is
        then = leave
        if (!spoolFits) spool = ""
        if (spool !== "" || (moved && ui.spoolIn(n))) ui.changeSpool(n, spool)
        if (d.grams !== undefined) ui.setGrams(n, d.grams)
        if (d.type === undefined && d.maker === undefined && d.colour === undefined && d.size === undefined) { done(); return }
        var to = ui.kinds.told(v.maker, v.type) || { maker: sovols.indexOf(v.maker) >= 0 ? v.maker : "Generic", type: String(head.filament_type || "PLA") }        // a type that went out of the list: the program keeps the one it has
        var supplier = to.maker, another = supplier !== String(head.filament_supplier || "")
        if (another) c.setFilamentSupplier(supplier)
        if (another || d.type !== undefined) c.setFilamentType(to.type)
        if (d.colour !== undefined) c.setFilamentColor(v.colour)
        if (d.size !== undefined) c.setNozzleSize(v.size)
        if (ui.moreMakers && (d.maker !== undefined || d.type !== undefined || d.colour !== undefined)) {
            var own = v.maker !== supplier ? v.maker : ""
            ui.keepMaker(n, own, to.type, v.colour)
            ui.kinds.keep(n, v.type, to.type, v.colour)
            if (own !== "" && sovols.indexOf(own) < 0) ui.addMaker(own)
        }
        if (d.colour !== undefined && !(known.filament_color || []).concat(browns, ui.ownColours).some(function(x) { return edit.same("colour", x.filamentColor || x, v.colour) })) ui.addColour(v.colour)
        saver.goal = { name: String(head.name), supplier: supplier, type: to.type, colour: v.colour, size: v.size }
        saver.tries = 0
        saver.start()
    }
    function done() { var go = then; then = null; draft = {}; spool = ""; if (go && visible) go() }
    Timer {
        id: saver
        property var goal: ({})
        property int tries: 0
        interval: 100; repeat: true
        onTriggered: {
            var h = qmlWebSocketParseProfiles.parseEditPrinterHeatProfile() || {}, g = goal
            if (h.name !== g.name) { stop(); edit.done(); return }       // another head is open: never store it there
            var has = h.filament_supplier === g.supplier && h.filament_type === g.type && String(h.size) === g.size && edit.same("colour", h.filament_color, g.colour)
            if (!has && ++tries < 10) return
            stop()
            qmlWebSocketClient.updateToolheadFilamentParameter()
            mover.saved = g
            edit.done()
        }
    }
    // Another toolhead opens. After a save it waits until the printer has the values of this one, or 1.5 s
    function openHead(k) { leaving(function() { mover.to = k; if (!mover.saved) mover.go(); else { mover.tries = 0; mover.start() } }) }
    Timer {
        id: mover
        property var saved: null        // what was stored for the toolhead that is open
        property int to: 0
        property int tries: 0
        interval: 100; repeat: true
        function go() { stop(); saved = null; if (edit.visible) qmlWebSocketClient.setEditToolhead("T" + to) }
        onTriggered: {
            var g = saved, h = g ? qmlWebSocketParseProfiles.getPrinterHeatProfile(g.name) || {} : null
            if (h && ++tries < 15 && !(tries > 2 && h.filament_supplier === g.supplier && h.filament_type === g.type && String(h.size) === g.size && edit.same("colour", h.filament_color, g.colour))) return
            go()
        }
    }
    // Every way out that the person takes comes here first: the back arrow and the menu
    function leaving(go) {
        if (saver.running || mover.running) return
        if (!visible || !changed) { go(); return }
        var names = { type: "type", maker: "make", colour: "colour", grams: "filament amount", size: "nozzle size" }, list = []
        for (var k in names) if (draft[k] !== undefined) list.push(names[k])
        if (!list.length) list.push("filament")
        ask.choose("Save the changes to T" + n + "?", "You changed the " + T.names(list) + ".", "Save", function() { edit.save(go) }, "Discard", function() { edit.draft = {}; edit.spool = ""; go() }, "Stay here")
        ask.still = function() { return edit.visible }
    }
    readonly property var browns: ["#d2b48c", "#b08a5e", "#7a5230"]       // tan, light brown and brown: Sovol has none without red
    readonly property var choices: {
        if (choosing === "maker") {
            return ui.moreMakers ? ui.makeList(sovols) : sovols
        }
        if (choosing === "colour") return (known.filament_color || []).map(function(x) { return x.filamentColor || x }).concat(browns)
        if (choosing === "type") return ui.kinds.list(is.maker)
        return []
    }
    MyFilaments { visible: edit.choosing === "spool"; width: 738; height: 456; owner: edit }
    Head {
        visible: ["spool", "newType", "ownType", "ownMaker"].indexOf(edit.choosing) < 0
        title: edit.choosing === "" ? "Edit Toolhead " + edit.n : { type: "Filament Type", maker: "Make", colour: "Colour" }[edit.choosing] || ""
        note: edit.choosing !== "" ? "" : edit.none ? "Put filament in first" : edit.held ? "Pause to change filament" : ""
        back: function() { if (edit.choosing !== "") edit.choosing = ""; else edit.leaving(ui.leaveEdit) }
    }
    Btn {
        // Only an edge as long as there is nothing to save
        visible: edit.choosing === ""; anchors.right: parent.right; width: 160; kind: "main"; idle: !edit.changed && !saver.running; label: saver.running ? "Saving" : "Save"
        enabled: !saver.running; onTapped: edit.save(ui.leaveEdit)
    }
    Btn { visible: edit.choosing === "" && ui.spoolsRead; x: 370; width: 200; implicitWidth: 0; size: 20; icon: "disc-3"; label: "My Filaments"; enabled: !saver.running && !edit.none && !edit.held; onTapped: edit.choosing = "spool" }
    Btn {
        visible: edit.choosing === "colour"; anchors.right: parent.right; label: "Mix a colour"
        onTapped: { edit.choosing = ""; ui.mixer.show(edit.is.colour, function(c) { edit.put("colour", c) }) }
    }
    Row {
        visible: edit.named && ui.moreMakers; anchors.right: parent.right; spacing: 8
        Btn { visible: edit.choosing === "maker" && edit.added.length > 0; label: "Your Makes"; onTapped: edit.choosing = "ownMaker" }
        Btn { visible: edit.choosing === "type" && kindPick.group === "Your Types"; icon: "pencil"; label: "Edit"; onTapped: edit.choosing = "ownType" }
        Btn { width: 70; icon: "search"; onTapped: edit.search() }
        Btn { enabled: edit.choosing === "maker" || ui.spoolsRead; icon: "plus"; label: edit.choosing === "maker" ? "Add Make" : "Add Type"; onTapped: edit.add("") }
    }
    OwnNames { visible: edit.choosing === "ownMaker" || edit.choosing === "ownType"; width: 738; height: 456; owner: edit; which: edit.choosing === "ownMaker" ? "maker" : "type" }
    OwnType { id: ownType; visible: edit.choosing === "newType"; width: 738; height: 456; owner: edit }
    // The colours that were mixed here before, the newest first
    readonly property bool mixed: choosing === "colour" && ui.ownColours.length > 0
    Txt { visible: edit.mixed; x: 4; y: 78; height: 28; size: 19; bold: 600; color: T.muted; text: "Colours that you mixed" }
    Row {
        visible: edit.mixed; y: 108; spacing: 10
        Repeater {
            model: edit.mixed ? ui.ownColours.length : 0
            Rectangle {
                readonly property string made: String(ui.ownColours[index] || "#ffffff")
                readonly property bool on: made.toLowerCase() === edit.is.colour.toLowerCase()
                width: 113; height: 70; radius: 12; color: made; border.width: on ? 4 : 1; border.color: on ? T.text : T.line
                MouseArea { anchors.fill: parent; onClicked: { edit.put("colour", parent.made); edit.choosing = "" } }
            }
        }
    }
    Txt { visible: edit.mixed; x: 4; y: 184; height: 28; size: 19; bold: 600; color: T.muted; text: "Other colours" }
    Pick {
        visible: edit.choosing === "maker" || edit.choosing === "type" && !ui.moreMakers || edit.choosing === "colour"; y: edit.mixed ? 214 : 80; width: 738; height: 456 - y
        choices: edit.choices; colours: edit.choosing === "colour"
        now: edit.now
        onChosen: edit.pick(value)
    }
    TypePick { id: kindPick; open: edit.choosing !== ""; visible: edit.choosing === "type" && ui.moreMakers; y: 80; width: 738; height: 376; choices: edit.choosing === "type" ? edit.choices : []; now: edit.now; onChosen: edit.pick(value) }
    Item {
        visible: edit.choosing === ""; y: 80; width: 738; height: 376
        // The toolheads. One touch opens another one. What is not saved asks first
        Column {
            spacing: 5
            Repeater {
                model: 7
                Rectangle {
                    id: row
                    readonly property bool on: index === edit.n
                    readonly property var h: ui.heads[index]
                    width: 200; height: 49.4; radius: 12; color: on ? T.button : rowTap.pressed ? T.pressed : T.panel; border.width: on ? 2 : 0; border.color: T.text
                    opacity: (saver.running || mover.running) && !on ? 0.5 : 1
                    Txt { x: 18; height: parent.height; size: 22; bold: 600; text: "T" + index }
                    Spool { x: 62; y: 7; width: 38; full: row.h.state === 1 || row.h.state === 2; share: ui.shareOf(index); filament: row.on ? edit.is.colour || "#ffffff" : row.h.color }
                    Txt { x: 116; width: 78; height: parent.height; size: 19; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13; color: T.muted; text: ui.isEmpty(row.h) ? "Empty" : row.on ? edit.is.type : row.h.type }
                    MouseArea { id: rowTap; anchors.fill: parent; onClicked: if (!row.on) edit.openHead(index) }
                }
            }
        }
        Column {
            x: 210; spacing: 6
            Repeater {
                model: [["type", "Type", edit.is.type || "Select the type"], ["maker", "Make", edit.is.maker], ["colour", "Colour", ""]].concat(ui.hasAhead ? [["amount", "Remaining Filament", edit.is.grams === "OFF" ? "Not set" : edit.is.grams + " g"]] : [])
                Btn {
                    width: 528; height: edit.tall; kind: "tile"; label: modelData[1]; enabled: !edit.none && (modelData[0] === "amount" ? ui.ready : !edit.held); onTapped: if (modelData[0] === "amount") ui.askAmount(edit.n, edit.is.grams === "OFF" ? "" : edit.is.grams + " g", function(v) { edit.put("grams", v < 0 ? "OFF" : v) }); else edit.choosing = modelData[0]
                    Row {
                        anchors.right: parent.right; anchors.rightMargin: 14; height: parent.height; spacing: 10
                        Txt { height: parent.height; color: T.muted; text: edit.none ? "" : modelData[2] || "" }
                        Rectangle { visible: modelData[0] === "colour" && !edit.none; width: 56; height: 32; radius: 8; anchors.verticalCenter: parent.verticalCenter; color: edit.is.colour || "#ffffff"; border.width: 1; border.color: T.line }
                        Image { anchors.verticalCenter: parent.verticalCenter; width: 26; height: 26; source: T.icon("chevron-right-m"); smooth: true; mipmap: true }
                    }
                }
            }
            Rectangle {
                width: 528; height: edit.tall; radius: 14; color: T.panel
                Txt { x: 16; height: parent.height; bold: 500; text: "Nozzle size" }
                Row {
                    anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                    Repeater {
                        model: ["0.2", "0.4", "0.6", "0.8"]
                        Btn { width: 82; height: Math.min(70, edit.tall); label: modelData; on: edit.is.size === modelData; check: on; enabled: !ui.printing; onTapped: edit.put("size", modelData) }
                    }
                }
            }
        }
    }
    MouseArea { anchors.fill: parent; visible: mover.running }        // what is touched now would belong to the toolhead that closes
}
