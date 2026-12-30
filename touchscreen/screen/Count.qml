import QtQuick 2.12

// The speed of a part fan, in percent. Orange until the fan has the speed that was set on the screen
Txt {
    property int fan: 0
    readonly property var it: ui.blower(fan)
    bold: 600; color: it.hot ? T.hot : T.text
    text: it.words
}
