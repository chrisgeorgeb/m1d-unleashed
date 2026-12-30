import QtQuick 2.12

// The bed, filling in row by row while it is scanned: the real place of the head, see ScanState.qml
Canvas {
    id: scan
    readonly property var o: ui.scan
    readonly property int points: o.points
    readonly property var size: o.size
    readonly property bool going: o.going
    width: 220; height: 220
    onPointsChanged: requestPaint()
    onSizeChanged: requestPaint()
    onGoingChanged: requestPaint()
    onVisibleChanged: if (visible) requestPaint()
    onPaint: {
        var c = getContext("2d"), a = width / o.across, b = height / o.back, r = Math.min(a, b) * 0.36
        c.clearRect(0, 0, width, height)
        for (var j = 0; j < o.back; j++) for (var i = 0; i < o.across; i++) {
            var n = j * o.across + (j % 2 ? o.across - 1 - i : i)
            c.fillStyle = n < points ? T.ok : n === points && o.row >= 0 ? T.hot : T.line
            c.beginPath(); c.arc((i + .5) * a, height - (j + .5) * b, r, 0, 6.2832); c.fill()
        }
    }
}
