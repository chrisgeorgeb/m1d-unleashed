import QtQuick 2.12

// The heights of a bed scan: rows[0] is the front of the bed, in mm. Bed Mesh and the result of a scan have the same colours and words
Item {
    id: page
    property var rows: []
    readonly property int ny: rows.length
    readonly property int nx: ny ? rows[0].length : 0
    readonly property bool known: ny > 1 && nx > 1
    readonly property var ends: {
        var a = [0, 0, 0], b = [0, 0, 0]
        for (var j = 0; j < ny; j++) for (var i = 0; i < nx; i++) { var v = rows[j][i]; if ((!i && !j) || v < a[0]) a = [v, i, j]; if ((!i && !j) || v > b[0]) b = [v, i, j] }
        return [a, b]
    }
    function mm(v) { var t = Math.abs(v).toFixed(2); return (t === "0.00" ? "" : v > 0 ? "+" : "\u2212") + t + " mm" }
    function place(i, j) {
        var x = i < nx / 3 ? "left" : i >= nx * 2 / 3 ? "right" : "", y = j < ny / 3 ? "front" : j >= ny * 2 / 3 ? "back" : ""
        var w = x && y ? y + " " + x : x || y || "middle"; return w.charAt(0).toUpperCase() + w.slice(1)
    }
    function at(u, w) {             // the height between points, u and w from 0 to 1
        var x = u * (nx - 1), y = w * (ny - 1), i = Math.min(nx - 2, Math.floor(x)), j = Math.min(ny - 2, Math.floor(y)); x -= i; y -= j
        return (rows[j][i] * (1 - x) + rows[j][i + 1] * x) * (1 - y) + (rows[j + 1][i] * (1 - x) + rows[j + 1][i + 1] * x) * y
    }
    readonly property var shades: { var out = []; for (var n = 0; n < 65; n++) out.push(shade(n / 64)); return out }
    // One fixed scale, the one of Mainsail: a colour is always the same height. 0 is pale yellow, below it is blue, above it is orange and red
    readonly property real most: 0.1
    function shade(t) {
        var c = [[49, 54, 149], [69, 117, 180], [116, 173, 209], [171, 217, 233], [224, 243, 248], [255, 255, 191], [254, 224, 144], [253, 174, 97], [244, 109, 67], [215, 48, 39], [165, 0, 38]], k = Math.max(0, Math.min(9.999, t * 10)), i = Math.floor(k); k -= i
        return "#" + [0, 1, 2].map(function(n) { return ("0" + Math.round(c[i][n] * (1 - k) + c[i + 1][n] * k).toString(16)).slice(-2) }).join("")
    }
    function part(v) { return v / most / 2 + 0.5 }
    function tint(v) { return shades[Math.max(0, Math.min(64, Math.round(part(v) * 64)))] }
}
