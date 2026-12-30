import QtQuick 2.12

// The bed mesh in 3D. One fixed height scale, so that a flat bed looks flat and two scans can be compared.
// It draws only when the view or the scan changes. While a finger turns it, it draws fewer and larger squares.
Canvas {
    id: hill
    property var page: null
    readonly property int times: 200            // how much larger the heights are than the width of the bed
    readonly property real wide: 313            // the scanned part of the bed, in mm
    readonly property real deep: 288
    readonly property real away: 1100           // the distance of the eye, in mm: what is near looks larger
    property real largest: 0.74
    // All of it is inside, from each side. So it is a little smaller if it stands high
    readonly property real size: {
        var up = 0.01, under = 0.01, side = 0.01, low = page && page.known ? page.ends[0][0] : -0.3, high = page && page.known ? Math.max(0, page.ends[1][0]) : 0
        for (var n = 0; n < 8; n++) {
            var x = (n & 1 ? 1 : -1) * wide / 2, y = (n & 2 ? 1 : -1) * deep / 2, v = n & 4 ? low : high, b = x * sinA + y * cosA, f = away / (away + b * cosT - v * times * sinT), h = (b * sinT + v * times * cosT) * f
            side = Math.max(side, Math.abs(x * cosA - y * sinA) * f); up = Math.max(up, h); under = Math.max(under, -h)
        }
        return Math.min(largest, (width / 2 - 5) / side, (height - 10) / (up + under))
    }
    // In the middle of its place, with its real height
    readonly property real low: {
        var up = 0, under = 0, a = page && page.known ? page.ends[0][0] : -0.3, z = page && page.known ? Math.max(0, page.ends[1][0]) : 0
        for (var n = 0; n < 8; n++) { var x = (n & 1 ? 1 : -1) * wide / 2, y = (n & 2 ? 1 : -1) * deep / 2, v = n & 4 ? a : z, b = x * sinA + y * cosA, h = (b * sinT + v * times * cosT) * away / (away + b * cosT - v * times * sinT) * size; up = Math.max(up, h); under = Math.max(under, -h) }
        return (under - up) / 2
    }
    property bool zooms: false          // only on the full screen. A double touch or two fingers on the small one open it
    signal larger()
    readonly property real startTurn: -36
    readonly property real startTilt: 30
    property real turn: startTurn               // degrees, from above
    property real tilt: startTilt               // 0 is from the side, 90 is from above
    readonly property real most: 4
    property real zoom: 1                       // two fingers, a double touch, or the buttons on the full screen
    property real aside: 0                      // where two fingers moved the picture to, in pixels
    property real below: 0
    readonly property bool turned: turn !== startTurn || tilt !== startTilt || zoom !== 1
    readonly property bool held: finger.moves       // only once it moves: a touch alone draws nothing
    readonly property real sinA: Math.sin(turn * Math.PI / 180)
    readonly property real cosA: Math.cos(turn * Math.PI / 180)
    readonly property real sinT: Math.sin(tilt * Math.PI / 180)
    readonly property real cosT: Math.cos(tilt * Math.PI / 180)
    readonly property var mesh: page ? page.rows : []
    function restart() { turn = startTurn; tilt = startTilt; zoom = 1; aside = 0; below = 0 }
    function look(other) { turn = other.turn; tilt = other.tilt }
    // Around a point that stays at its place, or around the middle
    function zoomTo(z, x, y) {
        z = z < 1.02 ? 1 : Math.min(most, z)
        var px = x === undefined ? 0 : x - width / 2, py = y === undefined ? 0 : y - height / 2, k = z / zoom
        zoom = z; put(px - (px - aside) * k, py - (py - below) * k)
    }
    function put(x, y) { var w = (zoom - 1) * width / 2, h = (zoom - 1) * height / 2; aside = Math.max(-w, Math.min(w, x)); below = Math.max(-h, Math.min(h, y)) }
    property int frontSize: 18
    function near(x, y, v) { return away / (away + (x * sinA + y * cosA) * cosT - v * times * sinT) * size * zoom }
    function across(x, y, v) { return width / 2 + aside + (x * cosA - y * sinA) * near(x, y, v) }
    function down(x, y, v) { return height / 2 + below - low * zoom - ((x * sinA + y * cosA) * sinT + v * times * cosT) * near(x, y, v) }
    onMeshChanged: requestPaint()
    onTurnChanged: requestPaint()
    onTiltChanged: requestPaint()
    onHeldChanged: requestPaint()
    onZoomChanged: requestPaint()
    onAsideChanged: requestPaint()
    onBelowChanged: requestPaint()
    onVisibleChanged: if (visible) requestPaint()
    // One square of the mesh, in part x part pieces so that the colours change softly, with a thin line around it
    function square(c, i, j, n, part) {
        function to(a, b, first) { var u = (i + a) / n, w = (j + b) / n, x = (u - .5) * wide, y = (w - .5) * deep, v = page.at(u, w); if (first) c.moveTo(across(x, y, v), down(x, y, v)); else c.lineTo(across(x, y, v), down(x, y, v)) }
        for (var q = 0; q < part * part; q++) {
            var a = (q % part) / part, b = Math.floor(q / part) / part, e = 1 / part
            c.fillStyle = page.tint(page.at((i + a + e / 2) / n, (j + b + e / 2) / n)); c.strokeStyle = c.fillStyle
            c.beginPath(); to(a, b, true); to(a + e, b); to(a + e, b + e); to(a, b + e); c.closePath(); c.fill(); if (part > 1) c.stroke()
        }
        c.strokeStyle = "rgba(0,0,0,0.55)"; c.beginPath(); to(0, 0, true); to(1, 0); to(1, 1); to(0, 1); c.closePath(); c.stroke()
    }
    // The part of a square that is higher than the plane, cut exactly where the mesh goes through it
    function above(c, i, j, n, part) {
        function corner(a, b) { var u = (i + a) / n, w = (j + b) / n; return [(u - .5) * wide, (w - .5) * deep, page.at(u, w)] }
        function cut(p, q) { var k = p[2] / (p[2] - q[2]); return [p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k, 0] }
        function go(p, first) { if (first) c.moveTo(across(p[0], p[1], p[2]), down(p[0], p[1], p[2])); else c.lineTo(across(p[0], p[1], p[2]), down(p[0], p[1], p[2])) }
        for (var q = 0; q < part * part; q++) {
            var a = (q % part) / part, b = Math.floor(q / part) / part, e = 1 / part, four = [corner(a, b), corner(a + e, b), corner(a + e, b + e), corner(a, b + e)], out = []
            for (var k = 0; k < 4; k++) { var s = four[k], t = four[(k + 1) % 4]; if (s[2] > 0) out.push(s); if (s[2] > 0 !== t[2] > 0) out.push(cut(s, t)) }
            if (out.length < 3) continue
            c.fillStyle = page.tint(Math.max(0, page.at((i + a + e / 2) / n, (j + b + e / 2) / n))); c.strokeStyle = c.fillStyle
            c.beginPath(); out.forEach(function(p, m) { go(p, m === 0) }); c.closePath(); c.fill(); if (part > 1) c.stroke()
        }
        c.strokeStyle = "rgba(0,0,0,0.55)"; c.beginPath()
        var all = [corner(0, 0), corner(1, 0), corner(1, 1), corner(0, 1)]
        for (k = 0; k < 4; k++) { s = all[k]; t = all[(k + 1) % 4]; if (s[2] <= 0 && t[2] <= 0) continue; go(s[2] > 0 ? s : cut(s, t), true); go(t[2] > 0 ? t : cut(s, t), false) }
        c.stroke()
    }
    onPaint: {
        var c = getContext("2d"), n = held ? 10 : 19, part = held ? 1 : zoom > 1.3 ? 3 : 2, W = wide / 2, D = deep / 2, a, b, k
        c.clearRect(0, 0, width, height)
        if (!page || !page.known) return
        c.lineWidth = 1
        // The most distant squares first. The eye is always above the plane, so the plane covers all that is below it
        function each(draw) { for (b = 0; b < n; b++) for (a = 0; a < n; a++) draw(c, sinA > 0 ? n - 1 - a : a, cosA > 0 ? n - 1 - b : b, n, part) }
        each(square)
        function line(x1, y1, x2, y2) { c.moveTo(across(x1, y1, 0), down(x1, y1, 0)); c.lineTo(across(x2, y2, 0), down(x2, y2, 0)) }
        c.beginPath(); c.moveTo(across(-W, -D, 0), down(-W, -D, 0)); c.lineTo(across(W, -D, 0), down(W, -D, 0)); c.lineTo(across(W, D, 0), down(W, D, 0)); c.lineTo(across(-W, D, 0), down(-W, D, 0)); c.closePath()
        c.fillStyle = T.lit ? "rgba(120,132,142,0.40)" : "rgba(255,255,255,0.50)"; c.fill()
        c.strokeStyle = "rgba(0,0,0,0.38)"; c.beginPath()
        for (k = 0; k <= n; k++) { line(-W + k * wide / n, -D, -W + k * wide / n, D); line(-W, -D + k * deep / n, W, -D + k * deep / n) }
        c.stroke()
        if (page.ends[1][0] > 0) each(above)
    }
    // One finger turns it. A double touch does the same as the larger button
    MultiPointTouchArea {
        id: finger; anchors.fill: parent; minimumTouchPoints: 1; maximumTouchPoints: 1; mouseEnabled: true
        property var live: null
        property var was: null
        property bool moves: false
        property real lastTouch: 0
        property real since: 0
        function begin(moved) { was = live ? { moved: moved, x: live.x, y: live.y, turn: hill.turn, tilt: hill.tilt } : null; if (live) { atX = live.x; atY = live.y } }
        property real atX: 0
        property real atY: 0
        onGestureStarted: (gesture) => { gesture.grab() }
        onPressed: (points) => { if (live) return; live = points[0]; since = Date.now(); begin(false); rest.restart() }     // the second press of a double touch comes two times
        onReleased: {
            var tap = was !== null && !was.moved, x = tap ? was.x : 0, y = tap ? was.y : 0, now = Date.now()
            live = null; was = null; if (!pair.both) moves = false
            if (!tap) return
            if (now - lastTouch < 400) { lastTouch = 0; if (!hill.zooms) hill.larger(); else if (hill.zoom > 1) hill.zoomTo(1); else hill.zoomTo(2, x, y) } else lastTouch = now
        }
        onCanceled: stop()
        onVisibleChanged: if (!visible) stop()
        function stop() { live = null; was = null; moves = false }
        // A finger that rests, or whose end did not come: the full picture is back
        Timer { id: rest; interval: 700; onTriggered: finger.moves = false }
        onUpdated: {
            if (!was || !live) return
            rest.restart()
            // The point can jump from one finger to the other
            var far = Math.abs(live.x - atX) + Math.abs(live.y - atY) > 120
            atX = live.x; atY = live.y
            if (far) { begin(true); return }
            var dx = live.x - was.x, dy = live.y - was.y
            if (!was.moved && Math.abs(dx) + Math.abs(dy) < 8) return
            was.moved = true; moves = true
            hill.turn = (Math.round(was.turn + dx * 0.6) + 540) % 360 - 180; hill.tilt = Math.max(12, Math.min(80, Math.round(was.tilt + dy * 0.35)))
        }
    }
    // Two fingers make it larger and move it. On the small picture they open the full screen, and go on there
    Fingers {
        id: pair; anchors.fill: parent
        on: hill.visible && hill.page !== null && (hill.zooms || !ui.meshFull.visible)
        property var start: null
        onBegan: {
            // The first finger is a moment earlier: what it turned in that moment was not meant
            if (finger.was && Date.now() - finger.since < 250) { hill.turn = finger.was.turn; hill.tilt = finger.was.tilt }
            finger.was = null; finger.lastTouch = 0
            start = { apart: Math.max(40, Math.hypot(ax - bx, ay - by)), zoom: hill.zoom, x: (ax + bx) / 2 - width / 2, y: (ay + by) / 2 - height / 2, aside: hill.aside, below: hill.below }
        }
        onMoved: {
            var far = Math.hypot(ax - bx, ay - by) / start.apart
            if (!hill.zooms) { if (far > 1.15) hill.larger(); return }
            var z = Math.max(1, Math.min(hill.most, start.zoom * far)), k = z / start.zoom
            rest.restart(); finger.moves = true; hill.zoom = z
            hill.put((ax + bx) / 2 - width / 2 - (start.x - start.aside) * k, (ay + by) / 2 - height / 2 - (start.y - start.below) * k)
        }
        onEnded: finger.moves = false
    }
    // Beside the front edge of the mesh, wherever it is now
    Txt {
        readonly property real by: -hill.deep / 2
        readonly property bool behind: hill.cosA < 0         // then it stands above the edge, not on the mesh
        readonly property real v: hill.page && hill.page.known ? behind ? Math.max(0, hill.page.at(0.5, 0)) : Math.min(0, hill.page.at(0.5, 0)) : 0
        visible: hill.zoom === 1
        x: Math.max(4, Math.min(hill.width - width - 4, hill.across(0, by, v) - width / 2 + hill.sinA * 38)); y: Math.max(0, Math.min(hill.height - height, hill.down(0, by, v) - height / 2 + (behind ? -16 : hill.cosA * (10 + 14 * hill.sinT))))
        size: hill.frontSize; color: T.text; text: "Front"
    }
}
