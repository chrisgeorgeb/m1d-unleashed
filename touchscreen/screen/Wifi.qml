import QtQuick 2.12

Item {
    id: page
    readonly property var w: qmlWebSocketParseProfiles.parseWlanInfoProfile() || {}
    readonly property bool on: !!w.is_enable
    readonly property string name: w.wired_ssid || w.wireless_ssid || ""
    readonly property string address: w.wired_ip || w.wireless_ip || ""
    property bool looking: false
    function known(o) {
        var m = w.network_list_memory || []
        for (var i = 0; i < m.length; i++) if (m[i].ssid === o.ssid && (m[i].bssid === o.bssid || m[i].bssid === "any")) return true
        return false
    }
    // One line for each name: the connected one, then the strongest
    readonly property var list: {
        var all = w.network_list || [], best = {}, out = []
        for (var i = 0; i < all.length; i++) {
            var o = all[i], b = best["n" + o.ssid]
            if (!o.ssid) continue
            if (!b || (!b.is_connected && (o.is_connected || o.signal_level > b.signal_level))) best["n" + o.ssid] = o
        }
        for (var k in best) out.push(best[k])
        return out.sort(function(a, b) { return (b.is_connected ? 1 : 0) - (a.is_connected ? 1 : 0) || b.signal_level - a.signal_level })
    }
    function look() { looking = true; limit.restart(); qmlWebSocketClient.fetchWiFiList() }
    function join(o) {
        if (o.is_connected) return
        if (known(o) || !o.requires_psk) {
            // One wrong touch must not take the printer out of the network
            if (name !== "" && name !== o.ssid) ask.sure("Change to " + o.ssid + "?", "The printer leaves " + name + ". Its address on the network can change.", "Change", "Cancel", function() { page.connect(o) })
            else connect(o)
        } else ui.keys.show("Password for " + o.ssid, function(p) {
            qmlWebSocketClient.requestConnectWiFi(o.ssid, p, o.bssid)
            ui.host.getDialogOpen({ layout: 8, data: { tipText: "Connecting to " + o.ssid } })
        })
    }
    function connect(o) {
            qmlWebSocketClient.requestConnectWiFi(o.ssid, "", o.bssid)
            ui.host.getDialogOpen({ layout: 8, data: { tipText: "Connecting to " + o.ssid } })
    }
    onVisibleChanged: if (visible && on && !list.length) { looking = true; limit.restart() }
    onListChanged: looking = false
    Timer { id: limit; interval: 15000; onTriggered: page.looking = false }

    Head { title: "Wi-Fi"; back: function() { ui.leaveWifi() } }
    Row {
        anchors.right: parent.right; spacing: 8
        Btn { visible: page.on; icon: "refresh-cw"; label: page.looking ? "Checking" : "Check again"; enabled: !page.looking; onTapped: page.look() }
        Btn {
            width: 100; label: ""
            Toggle { anchors.centerIn: parent; on: page.on }
            onTapped: {
                if (!page.on) qmlWebSocketClient.setNetworksData(true)
                else ask.sure("Switch Wi-Fi off?", "The printer's web page and the app cannot reach the printer until you switch it on again here.", "Switch off", "Cancel", function() { qmlWebSocketClient.setNetworksData(false) })
            }
        }
    }
    Rectangle {
        y: 80; width: 738; height: 72; radius: 14; color: T.panel
        Txt { x: 18; height: 72; width: 420; bold: 500; text: !page.on ? "Wi-Fi is off" : page.name || "Not connected" }
        Txt { anchors.right: parent.right; anchors.rightMargin: 18; height: 72; color: T.muted; text: page.address }
    }
    ListView {
        visible: page.on; y: 162; width: 738; height: 294; spacing: 6; clip: true; boundsBehavior: Flickable.StopAtBounds
        model: page.list
        delegate: Rectangle {
            width: 738; height: 70; radius: 14; color: tap.pressed ? T.pressed : T.panel
            readonly property int bars: { var l = modelData.signal_level; return l >= -50 ? 4 : l >= -65 ? 3 : l >= -80 ? 2 : 1 }
            Repeater {
                model: 4
                Rectangle { x: 18 + index * 9; y: 48 - height; width: 5; height: 8 + index * 6; radius: 2; color: index < bars ? T.text : T.line }
            }
            Txt { x: 70; width: 420; height: 70; bold: 500; text: modelData.ssid }
            Txt { anchors.right: parent.right; anchors.rightMargin: modelData.requires_psk ? 58 : 18; height: 70; size: 19; color: modelData.is_connected ? T.ok : T.muted; text: modelData.is_connected ? "Connected" : page.known(modelData) ? "Saved" : "" }
            Image { visible: !!modelData.requires_psk; anchors.right: parent.right; anchors.rightMargin: 18; y: 22; width: 26; height: 26; source: T.icon("lock-m"); smooth: true; mipmap: true }
            MouseArea { id: tap; anchors.fill: parent; onClicked: page.join(modelData) }
        }
        Txt { visible: !page.list.length; width: 738; height: 150; horizontalAlignment: Text.AlignHCenter; color: T.muted; text: page.looking ? "Looking for networks" : "No networks found" }
    }
}
