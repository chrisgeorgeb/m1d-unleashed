import QtQuick 2.12

// The colours of the screen: light, or one of the dark sets. Each choice is a small screen in its own colours.
Rectangle {
    id: looks
    readonly property var sets: [["light", "Light"]].concat(T.sets)
    width: 726; height: 196; radius: 14; color: T.panel
    Txt { x: 18; y: 10; height: 30; bold: 500; text: "Screen Colours" }
    Row {
        x: 12; y: 48; spacing: 10
        Repeater {
            model: looks.sets.length
            Rectangle {
                id: tile
                readonly property string name: looks.sets[index][0]
                readonly property var c: T.all[name]
                readonly property bool on: T.set === name
                width: 168; height: 136; radius: 12; color: on || area.pressed ? T.pressed : T.button; border.width: on ? 2 : 0; border.color: T.text
                Rectangle {         // the small screen
                    x: 10; y: 10; width: 148; height: 82; radius: 6; clip: true; color: tile.c.bg; border.width: 1; border.color: T.frame
                    Rectangle { x: 1; y: 1; width: 26; height: 80; radius: 5; color: tile.c.menu }
                    Rectangle { x: 5; y: 6; width: 18; height: 18; radius: 4; color: tile.c.menuOn }
                    Repeater { model: 3; Rectangle { x: 10; y: 34 + index * 16; width: 8; height: 8; radius: 4; color: tile.c.menuText } }
                    Rectangle { x: 34; y: 8; width: 44; height: 6; radius: 3; color: tile.c.text }
                    Rectangle { x: 34; y: 22; width: 62; height: 52; radius: 5; color: tile.c.panel
                        Rectangle { x: 7; y: 8; width: 36; height: 5; radius: 2; color: tile.c.text }
                        Rectangle { x: 7; y: 18; width: 46; height: 4; radius: 2; color: tile.c.muted }
                        Rectangle { x: 7; y: 32; width: 48; height: 13; radius: 4; color: tile.c.main } }
                    Rectangle { x: 102; y: 22; width: 39; height: 23; radius: 5; color: tile.c.button }
                    Rectangle { x: 102; y: 51; width: 39; height: 23; radius: 5; color: tile.c.panel; Rectangle { x: 13; y: 8; width: 14; height: 7; radius: 3; color: tile.c.ok || T.common.ok } }
                }
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter; y: 96; spacing: 8
                    Rectangle { visible: tile.on; width: 24; height: 24; radius: 6; y: 5; color: T.ok
                        Image { anchors.centerIn: parent; width: 18; height: 18; source: T.lit ? "icons/check.png" : "icons/check-d.png"; smooth: true; mipmap: true } }
                    Txt { height: 34; size: 20; bold: 600; text: looks.sets[index][1] }
                }
                MouseArea { id: area; anchors.fill: parent; onClicked: ui.setColours(tile.name) }
            }
        }
    }
}
