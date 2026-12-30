import QtQuick 2.12

// The area of the printer seen from above, with the head on it. Docks are at the back.
Rectangle {
    id: plate
    property bool docks: true
    property bool known: ui.homed && !ui.homesNow
    readonly property var at: (ui.s.gcode_move || {}).gcode_position || [0, 0, 0]
    // Klipper's numbers go to 360 across and 360 back
    function across(v) { return width * Math.max(0, Math.min(360, v)) / 360 }
    function back(v) { return height * (1 - Math.max(0, Math.min(360, v)) / 360) }
    radius: 10; color: T.hollow; clip: true
    Rectangle { visible: plate.docks; x: plate.width * 0.11; y: 5; width: plate.width * 0.68; height: plate.back(310) - 8; radius: 5; color: T.button
        Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 18; bold: 600; text: "Docks" } }
    Rectangle {
        id: bed
        x: plate.docks ? plate.across(60) : 0; y: plate.docks ? plate.back(290) : 0; width: plate.docks ? plate.across(350) - x : plate.width; height: plate.docks ? plate.back(10) - y : plate.height
        radius: 6; color: T.lit ? T.bg : T.hollow; border.width: 2; border.color: T.frame
        Repeater { model: 3; Rectangle { x: bed.width * (index + 1) / 4; y: 2; width: 1; height: bed.height - 4; color: T.line } }
        Repeater { model: 3; Rectangle { y: bed.height * (index + 1) / 4; x: 2; width: bed.width - 4; height: 1; color: T.line } }
    }
    // Two carriages on one beam: T0 at the left, T1 to T6 at the right. The printer tells the place of the one in use.
    // Before every change it drives the other one to its own end of the beam (PARK_T0, PARK_T1), and homing leaves it there
    readonly property bool farSide: (ui.s.toolhead || {}).extruder === "flexible_extruder"
    function spotX(v, size) { return Math.max(0, Math.min(plate.width - size, (plate.docks ? plate.across(v) : plate.width * Math.max(0, Math.min(1, v / 360))) - size / 2)) }
    function spotY(v, size) { return Math.max(0, Math.min(plate.height - size, (plate.docks ? plate.back(v) : plate.height * (1 - Math.max(0, Math.min(1, v / 360)))) - size / 2)) }
    Rectangle { visible: plate.known && !plate.docks; width: plate.width - 4; x: 2; height: 2; y: plate.spotY(plate.at[1], 2); color: T.frame }
    Rectangle { objectName: "parked"; visible: plate.known; width: spot.size; height: spot.size; radius: spot.radius; color: spot.color; border.width: spot.border.width; border.color: spot.border.color; x: plate.farSide ? 0 : plate.width - width; y: spot.y }
    Rectangle {
        id: spot
        readonly property int size: plate.docks ? 28 : 24
        visible: plate.known; width: size; height: size; radius: size / 2; color: T.white; border.width: size / 4; border.color: T.lit ? T.okBack : T.ok
        x: plate.spotX(plate.at[0], size); y: plate.spotY(plate.at[1], size)
    }
}
