import QtQuick 2.12

// One short line over the page. It goes away by itself and never stops a touch
Rectangle {
    id: tip
    function show(words) { line.text = T.wide(words); visible = true; gone.restart() }
    visible: false; anchors.horizontalCenter: parent.horizontalCenter; y: 16; width: line.width + 44; height: 58; radius: 14; color: T.main
    Txt { id: line; x: 22; width: Math.min(740, implicitWidth); height: parent.height; size: 21; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16; color: T.mainText }
    Timer { id: gone; interval: 3500; onTriggered: tip.visible = false }
}
