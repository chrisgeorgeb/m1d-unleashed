import QtQuick 2.12

// A spool seen from the side, 64 x 60 before scaling
Item {
    id: spool
    property bool full: true
    property real share: 1          // of a full spool: with less filament the winding is thinner
    readonly property real thick: 14 + 28 * Math.max(0.12, Math.min(1, share))
    property color filament: "#ffffff"
    property real k: width / 64
    height: width * 60 / 64

    Rectangle {                     // wound filament
        visible: spool.full
        x: 15 * k; y: (30 - spool.thick / 2) * k; width: 34 * k; height: spool.thick * k; radius: 3 * k
        color: spool.filament; border.width: T.hides(spool.filament) ? Math.max(1.5, 3 * k) : 0; border.color: T.frame
        Repeater {
            model: 4
            Rectangle { x: (6 + index * 7) * k; width: 2 * k; height: parent.height; color: "#000000"; opacity: 0.2 }
        }
        Rectangle { y: 4 * k; width: parent.width; height: Math.min(6, spool.thick / 6) * k; color: "#ffffff"; opacity: 0.28 }
    }
    Rectangle {                     // bare core
        visible: !spool.full
        x: 15 * k; y: 23 * k; width: 34 * k; height: 14 * k; color: "#3a4149"
    }
    Repeater {                      // the two flanges
        model: 2
        Rectangle {
            x: (index ? 48 : 7) * k; y: 2 * k; width: 9 * k; height: 56 * k; radius: 4 * k
            color: spool.full ? T.frame : T.faded
        }
    }
}
