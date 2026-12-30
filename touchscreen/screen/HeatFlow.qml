import QtQuick 2.12

// The heat or the air around the tip of a head, for a Head2 of the same size k at the same place.
// Heating: an orange glow, and waves that go up. Cooling: blue air that blows on the tip from both sides.
// Only fixed pictures that Animators move, so the drawing thread does all the work
Item {
    id: flow
    property bool cools: false
    property bool going: true
    property real k: 1
    property real power: 1         // 0 cold, 1 at the target: the heat grows with it
    readonly property bool runs: visible && going
    width: 76 * k; height: 124 * k
    Item {
        opacity: 0.25 + 0.75 * flow.power
        Pic {
        id: glow
        visible: !flow.cools; pic: "glow-o"; x: -37 * flow.k; y: 34 * flow.k; width: 150 * flow.k; height: 140 * flow.k; opacity: 0.9
        SequentialAnimation {
            running: !ui.dark && flow.runs && !flow.cools; loops: Animation.Infinite
            OpacityAnimator { target: glow; from: 0.9; to: 0.35; duration: 900 }
            OpacityAnimator { target: glow; from: 0.35; to: 0.9; duration: 900 }
        }
        }
    }
    Item {
    width: parent.width; height: parent.height; opacity: 0.35 + 0.65 * flow.power; scale: 0.7 + 0.4 * flow.power; transformOrigin: Item.Bottom
    Repeater {                      // heat goes up
        model: 4
        Pic {
            id: wave
            readonly property int time: [1700, 2100, 1900, 1500][index]
            readonly property real from: [84, 62, 62, 84][index] * flow.k
            visible: !flow.cools; pic: "rise"; x: [-8, -30, 90, 68][index] * flow.k; y: from; width: 16 * flow.k; height: 44 * flow.k; opacity: 0.8
            YAnimator { target: wave; from: wave.from; to: wave.from - 34 * flow.k; duration: wave.time; loops: Animation.Infinite; running: !ui.dark && flow.runs && !flow.cools }
            SequentialAnimation {
                running: !ui.dark && flow.runs && !flow.cools; loops: Animation.Infinite
                OpacityAnimator { target: wave; from: 0; to: 1; duration: wave.time * 0.4 }
                OpacityAnimator { target: wave; from: 1; to: 0; duration: wave.time * 0.6 }
            }
        }
    }
    }
    Repeater {                      // air goes to the tip
        model: 4
        Pic {
            id: air
            readonly property bool other: index > 1
            readonly property int time: [1300, 1600, 1500, 1400][index]
            readonly property real from: (other ? 80 : -48) * flow.k
            visible: flow.cools; pic: "blow"; rotation: other ? 180 : 0; x: from; y: [92, 110, 92, 110][index] * flow.k; width: 44 * flow.k; height: 12 * flow.k; opacity: 0.8
            XAnimator { target: air; from: air.from; to: air.from + (air.other ? -20 : 20) * flow.k; duration: air.time; loops: Animation.Infinite; running: !ui.dark && flow.runs && flow.cools }
            SequentialAnimation {
                running: !ui.dark && flow.runs && flow.cools; loops: Animation.Infinite
                OpacityAnimator { target: air; from: 0; to: 1; duration: air.time * 0.4 }
                OpacityAnimator { target: air; from: 1; to: 0; duration: air.time * 0.6 }
            }
        }
    }
}
