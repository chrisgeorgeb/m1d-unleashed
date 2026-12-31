import QtQuick 2.12

// One bar of a result: from the left, or from the middle to both sides. The white line is the value before
Rectangle {
    id: bar
    property real share: 0          // 0 to 1, or -1 to 1 with wide
    property bool wide: false
    property var mark: null
    property color tint: T.ok
    readonly property real most: width / (wide ? 2 : 1)
    readonly property real part: Math.min(1, Math.abs(share)) * most
    height: 18; radius: height / 2; color: T.button
    Rectangle {
        visible: bar.share !== 0; height: parent.height; radius: height / 2; color: bar.tint
        width: Math.max(bar.wide ? 6 : height, bar.part); x: !bar.wide ? 0 : bar.share < 0 ? bar.most - width : bar.most
    }
    Rectangle { visible: bar.wide; x: bar.most - 1; y: -3; width: 2; height: parent.height + 6; color: T.muted }
    Rectangle { visible: bar.mark !== null; x: Math.max(0, Math.min(bar.width - 3, (bar.wide ? bar.most : 0) + Math.max(-1, Math.min(1, bar.mark || 0)) * bar.most - 1)); y: -5; width: 3; height: parent.height + 10; radius: 1; color: T.text }
}
