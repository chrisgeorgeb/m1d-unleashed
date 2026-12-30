import QtQuick 2.12

// The toolhead of the small moving pictures: the drawing of the large ones, so that all pictures have one style.
// It stands in a place of 38 x 84, with the tip at 80
Item {
    id: hot
    property bool on: false
    property real k: 0.645
    width: 38; height: 84
    Head2 { k: hot.k; x: (38 - width) / 2; y: 80 - height; lit: hot.on ? 1 : 0 }
}
