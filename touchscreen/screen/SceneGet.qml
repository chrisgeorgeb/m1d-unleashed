import QtQuick 2.12

// The wire brush that the person must get
Item {
    Pic { pic: "brush"; x: 90; y: 66 + 7 * Math.sin(art.t * 1.8); width: 320; height: 103 }
}
