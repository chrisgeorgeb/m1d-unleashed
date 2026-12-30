import QtQuick 2.12

// Part of a page that scrolls when it is too long, with a bar at the side
Item {
    id: scroll
    default property alias items: flick.flickableData
    property real length: 0
    readonly property alias at: flick.contentY
    function to(y) { glide.stop(); glide.to = Math.max(0, Math.min(length - height, y)); glide.start() }
    // Shorter than before: do not stay below the end, which cuts the first line
    onLengthChanged: if (flick.contentY > Math.max(0, length - height)) flick.contentY = Math.max(0, length - height)
    NumberAnimation { id: glide; target: flick; property: "contentY"; duration: 250; easing.type: Easing.OutCubic }
    Flickable {
        id: flick
        anchors.fill: parent; clip: true; contentHeight: scroll.length; boundsBehavior: Flickable.StopAtBounds
        interactive: contentHeight > height
    }
    Rectangle {
        visible: flick.contentHeight > flick.height + 1
        x: parent.width + 1; width: 4; radius: 2; color: T.line
        y: flick.visibleArea.yPosition * flick.height; height: flick.visibleArea.heightRatio * flick.height
    }
}
