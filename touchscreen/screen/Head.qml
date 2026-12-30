import QtQuick 2.12

// The top of a page inside another page: back button and title
Item {
    property string title: ""
    property string note: ""        // a line under the title
    property color noteColor: T.muted
    property var back: null
    property var beside: null       // the row of buttons at the right, if the title can be too long for it
    // On the pages that work the printer: why nothing can be pressed while it starts
    property bool works: false
    readonly property string words: works && ui.notReady !== "" ? ui.notReady : note
    width: 738; height: 70
    Btn { icon: "chevron-left"; width: 70; onTapped: parent.back() }
    Title { back: true; room: beside ? 738 - 86 - beside.width - 14 : 0; text: T.wide(parent.title); note: T.wide(parent.words); noteColor: parent.words === parent.note ? parent.noteColor : T.hot }
}
