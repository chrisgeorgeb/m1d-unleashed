import QtQuick 2.12

// Two fingers on the item that holds this. fingers.py reads them, because the screen program gives only one.
// If it does not run, nothing comes and the rest works
Item {
    id: two
    property bool on: false
    property string from: "http://127.0.0.1:47913/"
    property bool both: false
    signal began(real ax, real ay, real bx, real by)
    signal moved(real ax, real ay, real bx, real by)
    signal ended()
    property int turnOf: 0          // an answer to an older question does not count
    property string last: "0"
    onOnChanged: { turnOf++; again.stop(); end(); if (on) ask() }
    Component.onCompleted: if (on && !turnOf) { turnOf++; ask() }
    Component.onDestruction: turnOf++
    function end() { if (both) { both = false; ended() } }
    function ask() {
        var x = new XMLHttpRequest(), mine = turnOf
        x.onreadystatechange = function() {
            if (x.readyState !== 4 || mine !== two.turnOf) return
            if (x.status !== 200) { two.end(); again.restart(); return }
            two.take(x.responseText.split(" "))
            if (mine === two.turnOf) two.ask()
        }
        x.open("GET", from + last); x.send()
    }
    Timer { id: again; interval: 5000; onTriggered: if (two.on) two.ask() }
    function take(w) {
        last = w[0]
        if (w.length < 5) { end(); return }
        // The panel and the window have the same points. The page lies turned in the window
        var a = mapFromItem(null, +w[1], +w[2]), b = mapFromItem(null, +w[3], +w[4])
        if (both) { moved(a.x, a.y, b.x, b.y); return }
        if (!contains(Qt.point(a.x, a.y)) || !contains(Qt.point(b.x, b.y))) return
        both = true; began(a.x, a.y, b.x, b.y)
    }
}
