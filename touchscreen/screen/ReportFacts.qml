import QtQuick 2.12

// What the reports hold and when they go. It must be on the screen before a yes
Column {
    id: facts
    property int count: 5       // Settings leaves out the last one, because the choice stands below it
    property int tall: 51
    readonly property var all: [["activity", "What", "Errors with the last log messages as numbers, installs, and once a week that it is in use"], ["clock", "When", "At most once a day, never in a print"], ["shield", "Never Included", "File names, pictures, names or log text"],
        ["wifi", "Network Address", "The receiver sees it. Reports are stored without it"], ["check", "Optional", "You can change it in Settings, System"]]
    Repeater {
        model: facts.count
        Item {
            readonly property var fact: facts.all[index]
            width: facts.width; height: index === 0 ? facts.tall + 21 : facts.tall
            Image { y: index === 0 ? 20 : 9; width: 32; height: 32; source: T.icon(parent.fact[0]); smooth: true; mipmap: true }
            Txt { x: 52; y: 0; width: parent.width - 52; height: 26; bold: 600; text: parent.fact[1] }
            Txt { x: 52; y: 24; width: parent.width - 52; height: index === 0 ? 46 : 24; size: 18; color: T.muted; wrapMode: Text.WordWrap; maximumLineCount: index === 0 ? 2 : 1; verticalAlignment: Text.AlignTop; text: parent.fact[2] }
        }
    }
}
