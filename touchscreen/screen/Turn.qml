import QtQuick 2.12

// Turns while something runs that has no known length
Image {
    property bool on: visible
    source: visible ? T.icon("refresh-cw", "") : ""; smooth: true; mipmap: true; width: 32; height: 32
    RotationAnimation on rotation { running: on && !ui.dark; from: 0; to: 360; duration: 2000; loops: Animation.Infinite }
}
