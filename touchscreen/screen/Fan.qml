import QtQuick 2.12

// A fan. It turns as fast as its percentage says: 100% is one and a half turns in a second. Four blades, so faster would look slower
Image {
    id: fan
    property real speed: 0          // 0 to 1
    property bool hot: false        // orange while it changes
    property real now: 0            // a fan needs a moment to start and to stop
    source: hot || speed > 0 ? "icons/fan-big-" + (hot ? "o" : "g") + (T.lit ? "d" : "") + ".png" : T.icon("fan-big", ""); smooth: true; mipmap: true
    onVisibleChanged: now = speed
    Component.onCompleted: now = speed
    Clock {
        on: fan.visible && (fan.speed > 0 || fan.now > 0)
        onMoved: { fan.now = Math.abs(fan.speed - fan.now) < 0.01 ? fan.speed : fan.now + (fan.speed - fan.now) * (1 - Math.exp(-1.67 * seconds)); fan.rotation = (fan.rotation + 540 * fan.now * seconds) % 360 }
    }
}
