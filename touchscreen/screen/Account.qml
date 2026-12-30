import QtQuick 2.12

Item {
    id: page
    readonly property var u: qmlWebSocketParseProfiles.parseUserInfoProfile() || {}
    readonly property bool on: String(u.user_id || "") !== ""
    Head { title: "Account and Privacy"; back: ui.back }
    Column {
        y: 80; spacing: 8
        Rectangle {
            width: 738; height: 116; radius: 14; color: T.panel
            Image { x: 22; y: 34; width: 48; height: 48; source: T.icon("user-m"); smooth: true; mipmap: true }
            Txt { x: 92; y: 24; width: 620; size: 24; bold: 600; text: page.on ? page.u.name || "Signed in" : "No Sovol account" }
            Txt { x: 92; y: 60; width: 620; color: T.muted; text: page.on ? "User number " + page.u.user_id : "Add the printer in Sovol's app to connect one" }
        }
        Line { width: 738; title: "Privacy Policy"; help: "What Sovol may collect"; value: page.u.accept_policy === 1 ? "Accepted" : "Not accepted"; onTapped: ui.open("policy") }
    }
}
