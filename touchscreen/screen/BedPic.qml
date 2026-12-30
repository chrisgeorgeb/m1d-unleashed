import QtQuick 2.12

// The bed: the photo of the camera, or a drawing if there is no photo. The spots have a purple ring.
Rectangle {
    id: pic
    property string photo: ""           // its address
    property var spots: []              // [centre x, centre y, half width, half height], each a fraction of the photo
    property var things: []             // for the drawing: [kind, across, deep]
    property var rings: []              // for the drawing: [across, deep, size]
    property bool cone: false           // the drawing also has the camera
    property bool dim: false            // and the light is off
    readonly property bool shows: photo !== "" && shot.status === Image.Ready && shot.implicitWidth > 0
    readonly property real fit: shows ? Math.min(width / shot.implicitWidth, height / shot.implicitHeight) : 1
    readonly property var spread: [shot.x, shot.y, shot.width, shot.height]
    width: 480; height: 382; radius: 14; color: T.hollow; clip: true
    onShowsChanged: draw.requestPaint()
    onSpreadChanged: draw.requestPaint()
    onSpotsChanged: draw.requestPaint()
    onThingsChanged: draw.requestPaint()
    onRingsChanged: draw.requestPaint()
    onDimChanged: draw.requestPaint()
    onConeChanged: draw.requestPaint()
    onVisibleChanged: if (visible) draw.requestPaint()

    Image {
        id: shot
        opacity: pic.shows ? 1 : 0; asynchronous: true; cache: false; smooth: true; mipmap: true; source: pic.photo
        width: pic.shows ? implicitWidth * pic.fit : 1; height: pic.shows ? implicitHeight * pic.fit : 1; x: (pic.width - width) / 2; y: (pic.height - height) / 2
    }
    Canvas {
        id: draw
        readonly property color ink: T.lit ? "#3d4852" : "#dfe5ea"
        readonly property color push: T.push
        anchors.fill: parent
        onInkChanged: requestPaint()
        // The plate as the camera pictures of the other pages show it: across 0 to 1, deep 0 (back) to 1 (front)
        function at(a, u) { var w = 1 / ((1 - u) / 232 + u / 400); return [240 + (a - 0.5) * w, 80 + (w - 232) / 168 * 212] }
        function path(c, l) { c.beginPath(); for (var i = 0; i < l.length; i++) { if (i) c.lineTo(l[i][0], l[i][1]); else c.moveTo(l[i][0], l[i][1]) } c.closePath() }
        function line(c, a, b) { c.beginPath(); c.moveTo(a[0], a[1]); c.lineTo(b[0], b[1]); c.stroke() }
        function ring(c, x, y, w, h) {
            var l = []
            for (var i = 0; i < 48; i++) l.push([x + w * Math.cos(i * Math.PI / 24), y + h * Math.sin(i * Math.PI / 24)])
            path(c, l); c.globalAlpha = 0.1; c.fillStyle = push; c.fill(); c.globalAlpha = 1; c.strokeStyle = push; c.stroke()
        }
        function thing(c, kind, a, u) {
            var m = ({ cube: [0.055, 0.06, 22, T.ok], part: [0.11, 0.09, 46, T.hot], clip: [0.075, 0.028, 9, T.text], key: [0.04, 0.075, 14, T.frame] })[kind]
            if (!m) return
            var q = [at(a - m[0], u - m[1]), at(a + m[0], u - m[1]), at(a + m[0], u + m[1]), at(a - m[0], u + m[1])]
            var t = q.map(function(p) { return [p[0], p[1] - m[2]] })
            c.strokeStyle = m[3]; c.lineWidth = 2; c.fillStyle = T.panel
            path(c, [t[3], t[2], q[2], q[3]]); c.fill(); c.stroke()
            path(c, [t[1], t[2], q[2], q[1]]); c.fill(); c.stroke()
            path(c, t); c.fill(); c.globalAlpha = 0.35; c.fillStyle = m[3]; c.fill(); c.globalAlpha = 1; c.stroke()
        }
        onPaint: {
            var c = getContext("2d"), i
            c.clearRect(0, 0, width, height)
            if (pic.shows) {
                c.lineWidth = 4; c.lineJoin = "round"
                var s = pic.spread
                for (i = 0; i < pic.spots.length; i++) { var p = pic.spots[i]; ring(c, s[0] + p[0] * s[2], s[1] + p[1] * s[3], Math.max(18, p[2] * s[2] + 8), Math.max(18, p[3] * s[3] + 8)) }
                return
            }
            c.save(); c.scale(width / 480, width / 480); c.lineJoin = "round"
            if (pic.cone) {
                c.globalAlpha = 0.1; c.fillStyle = T.timeTint; path(c, [[222, 62], [60, 308], [420, 308], [258, 62]]); c.fill(); c.globalAlpha = 1
            }
            c.strokeStyle = ink; c.lineWidth = 2
            var b = [at(-0.02, -0.03), at(1.02, -0.03), at(1.02, 1.03), at(-0.02, 1.03)]
            c.fillStyle = T.panel; path(c, b); c.fill(); c.stroke()
            path(c, [b[3], b[2], [b[2][0], b[2][1] + 12], [b[3][0], b[3][1] + 12]]); c.fill(); c.stroke()
            c.globalAlpha = 0.3; c.lineWidth = 1
            for (i = 0; i < 10; i++) { line(c, at(i / 9, 0), at(i / 9, 1)); line(c, at(0, i / 9), at(1, i / 9)) }
            c.globalAlpha = 1
            for (i = 0; i < pic.things.length; i++) thing(c, pic.things[i][0], pic.things[i][1], pic.things[i][2])
            c.lineWidth = 4
            for (i = 0; i < pic.rings.length; i++) { var r = pic.rings[i], o = at(r[0], r[1]); ring(c, o[0], o[1] - 16, r[2], r[2] * 0.62) }
            if (pic.cone) { c.strokeStyle = T.timeTint; c.lineWidth = 2.5; line(c, [222, 62], [60, 308]); line(c, [258, 62], [420, 308]) }
            c.restore()
        }
    }
    Pic { visible: pic.cone && !pic.shows; pic: "camera"; readonly property real k: pic.width / 480; x: 184 * k; y: 6 * k; width: 112 * k; height: 73 * k }
    Rectangle { visible: pic.dim && !pic.shows; anchors.fill: parent; radius: parent.radius; color: "#000000"; opacity: 0.5 }
}
