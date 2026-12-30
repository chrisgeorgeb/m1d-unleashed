import QtQuick 2.12

// How far the bed scan is. The printer does not say which points it has, but it does say where it is:
// the scan goes along each row, from the front to the back. Scan.qml draws it.
Item {
    id: scan
    readonly property bool going: ui.scanStarted
    property var size: [20, 20, 15, 0, 328, 288]       // points across and back, and the area in mm
    property int points: 0
    property real first: 1e9        // the front row, once it got there
    property int row: -1
    property real began: 0
    readonly property int across: size[0]
    readonly property int back: size[1]
    readonly property int all: across * back
    readonly property real share: points / Math.max(1, all)
    onGoingChanged: {
        points = 0; first = 1e9; row = -1; began = Date.now() / 1000
        if (going) ui.get("/printer/objects/query?bed_mesh=profiles", function(r) {
            var p = ((((r || {}).status || {}).bed_mesh || {}).profiles || {})["default"], m = (p || {}).mesh_params
            if (m && m.x_count > 1 && m.y_count > 1) scan.size = [m.x_count, m.y_count, m.min_x, m.min_y, m.max_x, m.max_y]
        })
    }
    readonly property var where: going ? ui.position : null
    onWhereChanged: {
        if (!where) return
        var y = where[1], step = (size[5] - size[3]) / (back - 1)
        if (y < first) { first = y; points = 0; row = 0 }
        var now = Math.round((y - first) / step)
        // It moves on by a few rows between two readings at most. More than that is another move.
        if (now < row || now > row + 4) return
        row = now
        var u = Math.max(0, Math.min(1, (where[0] - size[2]) / (size[4] - size[2])))
        points = Math.min(all, now * across + Math.round((now % 2 ? 1 - u : u) * (across - 1)))
    }
}
