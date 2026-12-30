import QtQuick 2.12

Item {
    id: page
    readonly property bool yes: (qmlWebSocketParseProfiles.parseUserInfoProfile() || {}).accept_policy === 1
    Head { title: "Privacy Policy"; back: ui.back }
    Txt { anchors.right: parent.right; height: 70; color: T.muted; text: page.yes ? "Accepted" : "Not accepted" }
    Rectangle { y: 80; width: 738; height: 286; radius: 14; color: T.panel
        // On its own, so that a missing text in Sovol's program can't stop our pages
        Loader { id: words; anchors.fill: parent; anchors.margins: 14; active: page.visible; source: "PolicyText.qml" }
        Txt { visible: words.status === Loader.Error; anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; color: T.muted; text: "The text cannot be shown here. It is on Sovol's website." }
    }
    Row {
        y: 380; spacing: 10
        Btn { width: 364; height: 76; label: page.yes ? "Withdraw" : "Not accepted"; enabled: page.yes; onTapped: ask.sure("Withdraw your acceptance?", "Sovol's app and sending logs may stop working.", "Withdraw", "Cancel", function() { qmlWebSocketClient.setPrivacyPolicy(0) }) }
        Btn { width: 364; height: 76; kind: page.yes ? "plain" : "main"; icon: "check"; label: page.yes ? "Accepted" : "Accept"; enabled: !page.yes && words.status === Loader.Ready; onTapped: qmlWebSocketClient.setPrivacyPolicy(1) }
    }
}
