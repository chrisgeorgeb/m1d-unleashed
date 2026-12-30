import QtQuick 2.12

// A small line of the last 20 minutes
Canvas {
    property var values: []
    property real most: 260
    property bool hot: false
    onValuesChanged: requestPaint()
    onHotChanged: requestPaint()
    onPaint: {
        var c = getContext("2d"), v = values, n = v.length
        c.reset()
        if (n < 2) return
        c.strokeStyle = String(hot ? T.hot : T.frame); c.lineWidth = 2.5; c.lineJoin = "round"
        c.beginPath()
        var by = Math.max(1, Math.floor(n / 60))
        for (var i = 0; i < n; i += by) {
            var px = width * i / (n - 1), py = height - 3 - (height - 6) * Math.max(0, Math.min(1, v[i] / most))
            if (i === 0) c.moveTo(px, py); else c.lineTo(px, py)
        }
        c.stroke()
    }
}
