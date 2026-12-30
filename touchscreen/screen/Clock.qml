import QtQuick 2.12

// Moves a picture. It gives the real time since the last picture and goes with the pictures of the display, so each step is equal.
// A timer of 50 ms was not: a late step made the movement jump
Item {
    id: clock
    property bool on: false
    property real at: 0             // milliseconds since it started
    property real was: 0
    signal moved(real seconds)
    visible: false
    NumberAnimation on at { running: clock.on && !ui.dark; from: 0; to: 1000000000; duration: 1000000000 }
    onAtChanged: { var gone = at - was; was = at; if (gone > 0) moved(Math.min(0.1, gone / 1000)) }      // after a stop it goes on from where it was
}
