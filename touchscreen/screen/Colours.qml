import QtQuick 2.12

// The colour of a filament: the ones that a person made here or on the Device page, and the standard ones
Flickable {
    id: page
    property var standard: []
    property string now: ""
    property bool removes: false        // a touch on your own colour takes it out of the list
    signal chosen(string value)
    readonly property var own: ui.ownColours
    readonly property int ownRows: Math.ceil(own.length / 7)
    readonly property int each: own.length ? Math.max(54, Math.min(76, Math.floor((height - 62) / (ownRows + Math.ceil(standard.length / 7))) - 8)) : 84
    contentHeight: list.height; clip: true; boundsBehavior: Flickable.StopAtBounds
    onVisibleChanged: { removes = false; if (visible) ui.readColours() }
    onOwnChanged: if (!own.length) removes = false
    Column {
        id: list
        width: page.width; spacing: 4
        Repeater {
            model: 2
            Column {
                id: part
                readonly property bool yours: index === 0
                readonly property var colours: yours ? page.own : page.standard
                visible: colours.length > 0; spacing: 0; opacity: page.removes && !yours ? T.faint : 1
                Txt { x: 4; height: 28; size: 19; color: T.muted; text: part.yours ? (page.removes ? "Touch a colour to remove it" : "Your Colours") : "Standard Colours" }
                Grid {
                    columns: 7; spacing: 8
                    Repeater {
                        model: part.colours.length
                        Rectangle {
                            readonly property string made: String(part.colours[index] || "#ffffff")
                            readonly property bool on: made.toLowerCase() === page.now.toLowerCase()
                            width: 98.5; height: page.each; radius: 12; color: made; border.width: on ? 4 : 1; border.color: on ? T.text : T.line
                            Rectangle {
                                visible: page.removes && part.yours; anchors.centerIn: parent; width: 44; height: 44; radius: 10; color: T.stop
                                Image { anchors.centerIn: parent; width: 26; height: 26; source: parent.visible ? T.icon("trash-2", "stop") : ""; smooth: true; mipmap: true }
                            }
                            MouseArea { anchors.fill: parent; enabled: !page.removes || part.yours; onClicked: if (page.removes) ui.dropColour(parent.made); else page.chosen(parent.made) }
                        }
                    }
                }
            }
        }
    }
}
