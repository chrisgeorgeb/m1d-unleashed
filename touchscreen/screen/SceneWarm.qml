import QtQuick 2.12

// The bed heats: it glows, and the heat goes up from it in waves
Item {
    id: s
    Pic { pic: "glow-o"; x: 110; y: 96; width: 280; height: 150; opacity: 0.55 + 0.35 * Math.sin(art.t * 1.6) }
    Pic { pic: "bedside"; x: 60; y: 190; width: 380; height: 30 }
    Repeater {
        model: 5
        Canvas {
            readonly property real c: (art.t * 0.32 + index * 0.37) % 1
            x: 118 + index * 60; y: 118 - 46 * c; width: 24; height: 64
            opacity: Math.min(1, 4 * c, 2.2 * (1 - c))
            onPaint: {
                var g = getContext("2d"); g.clearRect(0, 0, width, height); g.strokeStyle = T.hot; g.lineWidth = 4; g.lineCap = "round"; g.beginPath()
                for (var y = 4; y <= 60; y += 2) { var x = 12 + 6 * Math.sin((y - 4) / 56 * 6.2832); if (y === 4) g.moveTo(x, y); else g.lineTo(x, y) }
                g.stroke()
            }
        }
    }
}
