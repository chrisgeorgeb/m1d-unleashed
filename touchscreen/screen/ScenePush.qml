import QtQuick 2.12

// A person puts filament into toolhead 0. nth 0: into the filament sensor at the left of the printer.
// 1: pinch the lever of the extruder and push. 2: it is in the head. 3: pinch the lever and pull the old end out
Item {
    id: s
    readonly property color c: ui.heads[0].color || T.hot
    readonly property real t: art.t % 4
    readonly property bool pulls: art.nth === 3
    readonly property bool acts: art.nth === 1 || pulls
    readonly property real pinch: acts ? art.pulse(t, 0.2, 3.6, 0.5) : 0
    // The levers lean out at rest, the fingers bring them upright and no further. They turn on a pivot inside the head, 60 below the edge of the cover
    readonly property real lean: 7 * (1 - Math.max(0, Math.min(1, (28 * pinch - 15.8) / 12.2)))
    readonly property real out: 60 * Math.sin(lean * Math.PI / 180)
    readonly property real go: pulls ? 1 - art.step(t, 0.9, 2.8) : art.nth === 1 ? art.step(t, 0.9, 2.8) : 1
    Item {                          // the sensor
        visible: art.nth === 0; width: 500; height: 236
        Rectangle { x: 243; y: 0; width: 14; height: 60; color: T.hollow; border.width: 1; border.color: T.frame }
        Rectangle { x: 246; y: 236 - height; width: 8; height: 90 + 130 * art.step(s.t, 0.3, 2.6); color: s.c; border.width: 1; border.color: T.frame }
        Pic { pic: "inlet"; x: 175; y: 40; width: 150; height: 130; opacity: 0.93 }
        Pic { pic: "finger"; x: 262; y: 182 - 26 * art.step(s.t, 0.3, 2.6); width: 132; height: 44 }
        Repeater {
            model: 3
            Image { x: 196; y: 206 - index * 18; width: 30; height: 30; rotation: -90; source: T.icon("chevron-right-m"); smooth: true; mipmap: true; opacity: 0.25 + 0.75 * Math.max(0, 1 - Math.abs((index - art.t * 3 % 3 + 3) % 3 - 0.5)) }
        }
    }
    Item {                          // toolhead 0
        visible: art.nth > 0; x: 100; width: 300; height: 236
        Pic { visible: art.nth === 2; pic: "glow-g"; x: 40; y: 20; width: 220; height: 200 }
        Pic { pic: "pushblock"; x: 214; y: 58; width: 38; height: 48 }
        Pic { pic: "pushleft"; x: 86 - s.out; y: 44; width: 20; height: 58; rotation: 2.8 - s.lean; transformOrigin: Item.Bottom }
        Pic { pic: "pushlever"; x: 184 + s.out; y: 44; width: 20; height: 58; rotation: s.lean - 2.8; transformOrigin: Item.Bottom }
        Rectangle {                 // the clear tube, and the filament in it
            x: 163; y: -2; width: 14; height: 96; color: T.hollow; border.width: 1; border.color: T.frame; clip: true
            Rectangle {
                x: 3; width: 8; height: art.nth === 2 ? 98 : 40 + 58 * s.go; color: s.c; clip: true
                Repeater { model: s.acts ? 6 : 0; Rectangle { y: index * 20 - 20 + (58 * s.go) % 20; width: 8; height: 8; color: T.marks(s.c) } }
            }
        }
        Pic { pic: "push0"; width: 300; height: 236 }
        Pic { pic: "pushknob"; x: 186; y: 90; width: 66; height: 46 }
        // The filament inside the head, seen through the cover
        Rectangle { visible: art.nth === 2 || s.go > 0.55; x: 166; y: 92; width: 8; height: art.nth === 2 ? 34 : 34 * (s.go - 0.55) / 0.45; color: s.c; border.width: 1; border.color: T.frame }
        Pic { visible: s.acts; pic: "finger"; x: 224 - 28 * s.pinch; y: 40; width: 132; height: 44 }
        Pic { visible: s.acts; pic: "finger"; x: -66 + 28 * s.pinch; y: 40; width: 132; height: 44; rotation: 180 }
        Repeater {                  // push
            model: s.acts ? 3 : 0
            Image { x: 180; y: -12 + index * 13; width: 26; height: 26; rotation: s.pulls ? -90 : 90; source: T.icon("chevron-right-m"); smooth: true; mipmap: true; opacity: s.t > 0.8 && s.t < 3 ? 0.3 + 0.7 * Math.max(0, 1 - Math.abs(((s.pulls ? 2 - index : index) - art.t * 4 % 3 + 3) % 3 - 0.5)) : 0.15 }
        }
    }
    Image { visible: art.nth === 2; x: 392; y: 82; width: 72; height: 72; source: T.okIcon; smooth: true; mipmap: true }
}
