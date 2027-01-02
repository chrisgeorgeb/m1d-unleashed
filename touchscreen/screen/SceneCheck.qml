import QtQuick 2.12

// What a person must look at before a test goes on. kind: "check-" and dock, carriage, out, pull, free or gantry. nth: the toolhead
// Seen from the side: the front is on the left, the docks on the right. The toolhead hangs behind the carriage
// The part starts in the wrong position with a caution sign, and goes to the correct one with a tick
Item {
    id: s
    readonly property string what: art.kind.replace("check-", "")
    readonly property string named: art.nth >= 0 ? "T" + art.nth : ""
    readonly property real c: art.t % 5
    readonly property real good: art.step(c, 1.3, 2.5)
    readonly property bool done: c > 2.5
    readonly property bool held: what === "carriage" || what === "pull"     // the toolhead belongs to the carriage
    readonly property real carriageX: what === "pull" || what === "free" ? 212 - 130 * good : held ? 110 : 32
    readonly property real gap: what === "carriage" || what === "dock" ? 1 - good : 0       // 1: not fully in its place
    readonly property real toolX: what === "carriage" ? 250 + 13 * gap : what === "dock" ? 352 - 15 * gap : what === "free" ? 352 : what === "out" ? 180 + 172 * good : carriageX + 140
    Pic { pic: s.done ? "glow-g" : "glow-o"; x: s.what === "gantry" ? 130 : s.toolX - 80; y: 10; width: 240; height: 220; opacity: 0.55 }
    Item {
        visible: s.what !== "gantry"; width: 500; height: 236
        Pic { pic: "side-dock"; x: 370; width: 96; height: 236; opacity: s.what === "carriage" ? 0.45 : 1 }
        Pic { pic: "side-carriage"; x: s.carriageX; width: 172; height: 236; opacity: s.what === "dock" ? 0.45 : 1 }
        Pic { pic: "side-tool"; x: s.toolX; width: 76; height: 236; rotation: s.gap * (s.what === "dock" ? -3 : 3); transformOrigin: Item.Top }
    }
    Item {                          // from above, the front is at the bottom: the two sides of the gantry
        visible: s.what === "gantry"; width: 500; height: 236
        Pic { pic: "top-frame"; x: 74; y: 6; width: 320; height: 226 }
        Pic { pic: "top-beam"; x: 68; y: 62 + 106 * s.good; width: 332; height: 50; rotation: 4 * (1 - s.good) }
    }
    Repeater {                      // the way that a hand moves it
        model: s.what === "out" || s.what === "pull" || s.what === "free" || s.what === "gantry" ? 3 : 0
        Image { x: s.what === "gantry" ? 414 : s.what === "out" ? 306 + index * 16 : 138 - index * 18; y: s.what === "gantry" ? 88 + index * 18 : 192; width: 34; height: 34; rotation: s.what === "gantry" ? 90 : s.what === "out" ? 0 : 180; source: T.icon("chevron-right-m"); smooth: true; mipmap: true; opacity: s.done ? 0 : 0.25 + 0.75 * Math.max(0, 1 - Math.abs((index - art.t * 3 % 3 + 3) % 3 - 0.5)) }
    }
    Txt { visible: s.what !== "gantry"; x: 46; y: 200; height: 24; size: 18; color: T.muted; text: "Front" }
    Txt { visible: s.what !== "gantry"; x: 196; y: 190; height: 40; size: 32; bold: 600; text: s.named }
    Image { x: s.what === "gantry" ? 210 : 250; y: s.what === "gantry" ? 110 : 182; width: 48; height: 48; source: s.done ? T.okIcon : "icons/triangle-alert" + (T.lit ? "-od" : "-o") + ".png"; smooth: true; mipmap: true }
}
