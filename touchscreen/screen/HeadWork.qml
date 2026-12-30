import QtQuick 2.12

// The filament of the large toolhead, over a Head2 with k 1.2 at x 204.4, y 28 in a picture of 500 x 236. It shows through the cover,
// comes out exactly at the tip (x 250), and lies down in loops. Animators move it, no timer does.
// step: as ui.jobNow. deep: 0 the end is at the top of the head, 1 at the tip. gone: 1 when the end is above the picture
Item {
    id: work
    property string step: ""
    property color tone: T.hot
    property real deep: 1
    property real gone: 0
    property bool going: true
    readonly property bool runs: visible && going
    readonly property bool both: step === "shape"
    readonly property bool ups: step === "pull" || step === "rewind"
    readonly property bool moves: ["heatfeed", "feed", "purge", "pull", "rewind"].indexOf(step) >= 0
    readonly property bool purges: step === "purge"
    property int loops: 0           // that lie below the tip now
    width: 500; height: 236
    onPurgesChanged: loops = 0
    Timer { interval: 2200; repeat: true; triggeredOnStart: true; running: work.runs && work.purges && work.loops < 5; onTriggered: work.loops += 1 }

    Rectangle {                     // the filament
        x: 244; y: -4; width: 12; height: Math.max(0, (46 + 113 * work.deep) * (1 - work.gone)); visible: height > 2
        color: work.tone; border.width: 1; border.color: T.frame; clip: true
        Item {
            id: strip
            width: 12; height: 200; y: -12
            Repeater { model: 9; Rectangle { x: 1; y: index * 24; width: 10; height: 9; color: T.marks(work.tone) } }
        }
        YAnimator { target: strip; from: work.ups ? 0 : -24; to: work.ups ? -24 : 0; duration: 700; loops: Animation.Infinite; running: !ui.dark && work.runs && work.moves }
        SequentialAnimation {
            running: !ui.dark && work.runs && work.both; loops: Animation.Infinite
            YAnimator { target: strip; from: -24; to: 0; duration: 800 }
            YAnimator { target: strip; from: 0; to: -24; duration: 800 }
        }
    }
    Repeater {                      // which way
        model: 2
        Image {
            id: way
            readonly property real low: work.ups ? 44 : 4
            visible: work.moves; x: index ? 312 : 156; y: low; width: 32; height: 32; rotation: work.ups ? -90 : 90; source: T.icon("chevron-right-m"); smooth: true; mipmap: true
            YAnimator { target: way; from: way.low; to: 48 - way.low; duration: 1100; loops: Animation.Infinite; running: !ui.dark && work.runs && work.moves }
            SequentialAnimation {
                running: !ui.dark && work.runs && work.moves; loops: Animation.Infinite
                OpacityAnimator { target: way; from: 0; to: 1; duration: 450 }
                OpacityAnimator { target: way; from: 1; to: 0; duration: 650 }
            }
        }
    }
    Rectangle {                     // it comes out of the tip
        id: thread
        visible: work.purges || work.both; x: 247; y: 175; width: 6; height: work.purges ? 53 : 30; radius: 2; color: work.tone; border.width: T.hides(work.tone) ? 1 : 0; border.color: T.frame
        SequentialAnimation {
            running: !ui.dark && work.runs && work.both; loops: Animation.Infinite
            OpacityAnimator { target: thread; from: 0.2; to: 1; duration: 800 }
            OpacityAnimator { target: thread; from: 1; to: 0.2; duration: 800 }
        }
    }
    Repeater {                      // and lies down in loops
        model: work.purges ? work.loops : 0
        Rectangle {
            id: loop
            readonly property int wide: [76, 66, 58, 44, 30][index]
            readonly property bool last: index === work.loops - 1
            x: 250 - wide / 2; y: 222 - index * 8; width: wide; height: 9; radius: 4.5; color: work.tone; border.width: 1; border.color: T.hides(work.tone) ? T.frame : T.panel
            SequentialAnimation {
                running: !ui.dark && work.runs && loop.last; loops: Animation.Infinite
                XAnimator { target: loop; from: 246 - loop.wide / 2; to: 254 - loop.wide / 2; duration: 550 }
                XAnimator { target: loop; from: 254 - loop.wide / 2; to: 246 - loop.wide / 2; duration: 550 }
            }
        }
    }
}
