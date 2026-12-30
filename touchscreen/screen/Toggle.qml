import QtQuick 2.12

// On or off. It moves at once; a little faint while the printer still has to do it.
Rectangle {
    property bool on: false
    property bool small: false
    property bool waits: false
    readonly property int high: small ? 28 : 36
    width: small ? 48 : 64; height: high; radius: high / 2; color: on ? T.ok : T.line; opacity: waits ? 0.6 : 1
    Rectangle { x: parent.on ? parent.width - width - 3 : 3; y: 3; width: parent.high - 6; height: width; radius: width / 2; color: T.lit ? T.white : parent.on ? T.dark : T.text
        Behavior on x { NumberAnimation { duration: 120 } } }
}
