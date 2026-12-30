import QtQuick 2.12

// How far a job is, 0 to 1. The colour goes smoothly to each new value: an Animator moves it, and it never goes back in a job
Rectangle {
    id: bar
    property real share: 0
    property color tint: T.hot
    readonly property real goal: Math.max(height, width * Math.max(0, Math.min(1, share))) - width
    property real last: 0
    height: 12; radius: height / 2; color: T.button
    onGoalChanged: move()
    Component.onCompleted: { last = goal; part.x = goal }
    function move() {
        slide.stop()
        if (!visible || goal < last || goal - last > width * 0.3) { last = goal; part.x = goal; return }       // another job, or it was not seen: at once
        slide.from = last; slide.to = goal; last = goal
        slide.start()
    }
    Item {
        anchors.fill: parent; clip: true
        Rectangle { id: part; width: bar.width; height: bar.height; radius: bar.radius; color: bar.tint }
    }
    XAnimator { id: slide; target: part; duration: 520 }
}
