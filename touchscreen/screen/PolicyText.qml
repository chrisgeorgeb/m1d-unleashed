import QtQuick 2.12
import "qrc:/qml/resources/pages/SovolPrivacyPolicy.js" as Policy

Scroll {
    length: words.height
    Text { id: words; width: 700; wrapMode: Text.WordWrap; textFormat: Text.RichText; font.family: ui.fontName(400); font.pixelSize: 19; color: T.text; text: Policy.termsForUsage }
}
