import QtQuick 2.12

// The title of a page: the same size and place on all pages. It is in line with the text of the tiles below it,
// or, after a back button, 16 from the button. A note is a line under it
Item {
    id: t
    property string text: ""
    property string note: ""
    property color noteColor: T.muted
    property bool back: false
    property int room: 0            // the free width, if buttons are beside it
    x: back ? 86 : 14; width: main.implicitWidth; height: 70
    Txt { id: main; width: t.room > 0 ? Math.min(implicitWidth, t.room) : implicitWidth; height: t.note !== "" ? 44 : 70; size: 34; bold: 600; fontSizeMode: t.room > 0 ? Text.HorizontalFit : Text.FixedSize; minimumPixelSize: 22; text: t.text }
    Txt { y: 43; width: t.room > 0 ? Math.min(implicitWidth, t.room) : implicitWidth; height: 24; size: 18; fontSizeMode: t.room > 0 ? Text.HorizontalFit : Text.FixedSize; minimumPixelSize: 15; color: t.noteColor; text: t.note }
}
