import QtQuick 2.12

// Type a number: a temperature, where 0 is off, or the grams on a spool
Rectangle {
    id: pad
    property string title: ""
    property string heater: ""      // the heater that it is for, if any: bed, box, T0 to T6
    readonly property string now: heater !== "" && warmNow !== null ? "The temperature is " + Math.round(warmNow) + "\u00b0" : ""
    readonly property var warmNow: heater !== "" ? ui.warmthOf(heater) : null      // null as long as it is not known
    // Does the number heat it (1), cool it (-1) or keep it (0)? Near the number, a small swing changes nothing
    property int way: 1
    function follow(fresh) {
        if (warmNow === null || number <= 0) { way = 1; return }
        var d = number - warmNow
        way = Math.abs(d) <= (way === 0 && !fresh ? 3 : 1.5) ? 0 : d > 0 ? 1 : -1
    }
    onNumberChanged: follow(true)
    onWarmNowChanged: follow(false)
    property int most: 0
    property int least: 0           // the lowest number that can be saved
    property string text: ""
    property var action: null
    property var presets: []
    property string unit: "\u00b0"
    readonly property string tail: unit === "g" ? " g" : unit
    property bool clears: false     // grams: an empty number takes the amount away
    property string verb: "Save"    // "Set" on a page that saves later
    property bool only: false       // a temperature that is only stored: nothing heats now
    property string note: ""        // one more line of help
    property var tells: null        // says something about the number, such as how long it takes
    readonly property bool warm: unit === "\u00b0"
    readonly property int number: Number(text) || 0
    readonly property bool high: most > 0 && number > most
    readonly property bool low: text !== "" && number < least        // not red yet if one more digit can make it right
    readonly property bool wrong: high || (low && number * 10 > most)
    function show(t, reading, limit, quick, f, o, h) { heater = h || ""; unit = o ? o.unit : "\u00b0"; clears = o ? o.clears : false; note = o ? o.note : ""; tells = o && o.tells || null; only = !!(o && o.only); verb = o && o.verb ? o.verb : "Save"; title = t; most = limit || 0; least = o && o.least || 0; presets = (quick || []).filter(function(v) { return !pad.most || v <= pad.most }); first = o ? String(parseInt(o.first, 10) || "") : heater !== "" ? String(ui.goalOf(heater) || "") : ""; text = first; picked = true; action = f; follow(true); visible = true }
    property string first: ""       // what is set now: it shows large, and the first digit replaces it
    readonly property bool same: text === first
    property bool picked: false     // the number was not typed: the next digit starts a new one
    function key(k) { if (picked) text = ""; picked = false; if (text.length < (warm ? 3 : 4)) text = text === "0" ? k : text + k }
    function set(v) { visible = false; if (action) action(v) }
    visible: false; color: T.shade
    MouseArea { anchors.fill: parent }
    Rectangle {
        anchors.centerIn: parent; width: 700; height: 440; radius: 18; color: T.panel; border.width: 2; border.color: T.line
        Txt { x: 20; y: 16; width: 320; size: 26; bold: 600; text: pad.title }
        Txt { x: 20; y: 52; width: 320; color: T.muted; text: pad.now }
        Txt { x: 20; y: 100; width: 320; height: 80; size: 64; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 30; color: pad.wrong ? T.bad : pad.text === "" ? T.muted : T.text; text: pad.text === "" ? (pad.warm && !pad.only ? "Off" : "Not set") : pad.text + pad.tail }
        Txt { x: 20; y: 184; width: 320; size: 19; color: pad.wrong ? T.bad : T.muted; wrapMode: Text.WordWrap; text: pad.tells && pad.number > 0 && !pad.high ? pad.tells(pad.number) : pad.note !== "" && !pad.high ? pad.note : pad.most > 0 ? "Highest " + pad.most + pad.tail : "" }
        Row {
            x: 20; y: 224; spacing: 8
            Repeater { model: pad.presets; Btn { width: (320 - (pad.presets.length - 1) * 8) / pad.presets.length; size: pad.warm ? 21 : 19; label: modelData + (pad.unit === "g" ? "" : pad.tail); onTapped: { pad.text = String(modelData); pad.picked = true } } }
        }
        Row {
            x: 20; y: 340; spacing: 8
            Btn { kind: "cancel"; width: pad.warm && !pad.only ? 156 : 320; height: 80; label: "Cancel"; onTapped: pad.visible = false }
            Btn { visible: pad.warm && !pad.only; width: 156; height: 80; label: "Switch off"; onTapped: pad.set(0) }
        }
        Grid {
            x: 360; y: 20; columns: 3; spacing: 8
            Repeater {
                model: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "", "0", "del"]
                Btn { typed: true; width: 101; height: 72; size: 26; opacity: modelData === "" ? 0 : 1; enabled: modelData !== ""; label: modelData === "del" ? "" : modelData; icon: modelData === "del" ? "delete" : ""; onTapped: if (modelData === "del") { pad.text = pad.text.slice(0, -1); pad.picked = false } else pad.key(modelData) }
            }
        }
        Btn { x: 360; y: 340; width: 320; height: 80; kind: clearing ? "plain" : "main"; readonly property bool clearing: pad.clears && pad.text === ""; idle: pad.same; icon: pad.warm && !pad.only && enabled ? (pad.way < 0 ? "snowflake" : "thermometer") : ""; label: pad.same ? "No change" : !pad.warm || pad.only ? (clearing ? "Clear the amount" : pad.text === "" ? pad.verb : pad.verb + " " + pad.number + pad.tail) : pad.number > 0 ? (pad.warmNow === null ? "Set to " : ["Cool to ", "Keep at ", "Heat to "][pad.way + 1]) + pad.number + "\u00b0" : "Type a number"; enabled: (pad.warm ? pad.number > 0 : pad.text !== "" || clearing) && !pad.high && !pad.low; onTapped: pad.set(clearing ? -1 : pad.number) }
    }
}
