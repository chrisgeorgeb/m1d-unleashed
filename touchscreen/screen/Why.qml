import QtQuick 2.12

// Put before a row of buttons: a touch on a grey one falls through to here, and its reason shows for some seconds
MouseArea {
    property Item row: null
    x: row ? row.x : 0; y: row ? row.y : 0; width: row ? row.width : 0; height: row ? row.height : 0
    visible: row !== null && row.visible
    onClicked: { var b = row.childAt(mouse.x, mouse.y); if (b && !b.enabled && b.why) ui.tell(b.why) }
}
