import QtQuick 2.12

// How a toolhead agrees with the file: 0 a green tick, 1 an orange caution, 2 a red cross
Item {
    property int level: 0
    width: 26; height: 26
    Image { anchors.fill: parent; visible: parent.level < 2; source: parent.level === 0 ? T.okIcon : "icons/triangle-alert-" + (T.lit ? "od" : "o") + ".png"; smooth: true; mipmap: true }
    Rectangle { anchors.fill: parent; visible: parent.level === 2; radius: width / 2; color: T.stop
        Image { anchors.centerIn: parent; width: parent.width * 0.7; height: width; source: "icons/x.png"; smooth: true; mipmap: true } }
}
