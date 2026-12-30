import QtQuick 2.12

Item {
    id: page
    readonly property var m: qmlWebSocketParseProfiles.parseMachineInfoProfile() || {}
    readonly property string serial: String(m.sn_code || "")
    property string address: ""
    property string upgrade: ""
    function part(v) { return typeof v === "number" ? Math.round(v * 100) + "%" : "Not known" }
    function start() { ui.get("/machine/system_info", function(r) {
        var nets = ((r || {}).system_info || {}).network || {}, out = ""
        for (var n in nets) (nets[n].ip_addresses || []).forEach(function(a) { if (a.family === "ipv4" && !a.is_link_local && out === "") out = a.address })
        page.address = out
    }) }
    Head { title: "About This Printer"; back: ui.back }
    Rectangle {
        y: 80; width: 480; height: 376; radius: 14; color: T.panel
        Column {
            x: 18; y: 10
            Repeater {
                model: [["Model", page.m.model || "Not known"], ["Printer software", page.m.firmwre_version || "Not known"], ["New screen", "Version " + T.version],
                    ["Serial number", page.serial === "" ? "Not known" : "Ends in " + page.serial.slice(-4)], ["Web page", page.address === "" ? "Not connected" : page.address], ["Processor in use", page.part(page.m.cpu_use_ratio)], ["Memory in use", page.part(page.m.memory_use_ratio)]]
                Item {
                    width: 444; height: 51
                    Txt { height: parent.height; color: T.muted; text: modelData[0] }
                    Txt { anchors.right: parent.right; width: 260; height: parent.height; horizontalAlignment: Text.AlignRight; bold: 600; text: String(modelData[1]) }
                }
            }
        }
    }
    Rectangle {
        x: 490; y: 80; width: 248; height: 376; radius: 14; color: T.panel
        Rectangle { x: 24; y: 24; width: 200; height: 200; radius: 10; color: "white"; visible: code.status === Image.Ready
            Image { id: code; anchors.fill: parent; anchors.margins: 10; source: page.visible && page.serial !== "" ? "image://qr/" + encodeURIComponent(page.serial) : ""; fillMode: Image.PreserveAspectFit; smooth: false } }
        Txt { x: 18; y: 240; width: 212; height: 110; size: 19; color: T.muted; wrapMode: Text.WordWrap; elide: Text.ElideNone; verticalAlignment: Text.AlignTop; horizontalAlignment: Text.AlignHCenter
            text: code.status === Image.Ready ? "Scan this in Sovol's app to add the printer. It holds the full serial number." : "The code for Sovol's app is not available" }
    }
}
