import QtQuick 2.12

// The bed mesh on the full screen. Back shows the page again, with the same view
Rectangle {
    id: full
    property var page: null
    property var from: null         // the small picture that opened it
    function show(shape, small) { page = shape; from = small; big.restart(); big.look(small); visible = true }
    function leave() { visible = false; if (from) from.look(big) }
    readonly property bool gone: !(page && page.visible && page.known && !page.working && !page.choosing)
    onGoneChanged: if (gone) visible = false
    visible: false; color: T.bg
    MouseArea { anchors.fill: parent }
    Mesh3D { id: big; anchors.fill: parent; page: full.visible ? full.page : null; zooms: true; largest: 1.5; frontSize: 20 }
    Btn { x: 8; y: 12; width: 70; icon: "chevron-left"; onTapped: full.leave() }
    Txt { visible: big.zoom === 1; x: 94; y: 12; height: 40; size: 32; bold: 600; text: "Bed Mesh" }
    Txt { visible: big.zoom === 1 && full.page !== null && full.page.byTemp === true; x: 94; y: 50; height: 26; size: 19; color: T.muted; text: full.page ? full.page.temp + "\u00b0" : "" }
    Column {
        anchors.right: parent.right; anchors.rightMargin: 8; y: 12; spacing: 10
        Btn { width: 70; icon: "plus"; enabled: big.zoom < big.most; onTapped: big.zoomTo(big.zoom * 1.4) }
        Btn { width: 70; icon: "minus"; enabled: big.zoom > 1; onTapped: big.zoomTo(big.zoom / 1.4) }
        Btn { width: 70; icon: "rotate-ccw"; enabled: big.turned; onTapped: big.restart() }
    }
}
