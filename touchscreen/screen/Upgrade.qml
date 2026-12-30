import QtQuick 2.12
import QtQuick.Controls 2.12

// The update by Sovol, while it runs. Sovol's page lies above all other pages and keeps doing its work: ours lies on it.
Item {
    id: seek
    property var under: null        // Sovol's page
    readonly property var o: qmlWebSocketParseProfiles.parseOtaInfoProfile() || {}
    readonly property int code: Number(o.ota_status) || 0
    onCodeChanged: look()
    Component.onCompleted: look()
    function look() {
        if (under || code === 0) return
        var l = Overlay.overlay ? Overlay.overlay.children : []
        for (var i = 0; i < l.length; i++) if (l[i] && l[i].last_ota_status !== undefined && l[i].children.length) { under = l[i]; cover.createObject(under.children[0]); return }
    }
    Component {
        id: cover
        UpgradeCover {
            visible: ui.visible; code: seek.code; share: Math.max(0, Math.min(100, Number(seek.o.download_progress) || 0))
            onClosed: qmlWebSocketClient.requestOTA(1)      // as Sovol's own Back does
        }
    }
}
