import QtQuick 2.12

Text {
    property int size: 21
    property int bold: 400          // 400, 500 or 600
    font.family: ui.fontName(bold)
    font.pixelSize: size
    color: T.text
    elide: Text.ElideRight
    verticalAlignment: Text.AlignVCenter
    textFormat: Text.PlainText
}
