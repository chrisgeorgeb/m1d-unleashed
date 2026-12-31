import QtQuick 2.12

// The last result of a calibration or a test, in rows: a name, a bar or a value, and what it means
Item {
    id: page
    property string head: ""        // over the rows, at the left
    property string side: ""        // and at the right
    property var rows: []           // { name, sub, share (0 to 1), value, note, tint }. No share: no bar. wide: share goes from -1 to 1, with 0 in the middle. mark: the value before
                                    // cells: [{ share, value, mark, wide }], up to three small bars in place of one. good: a tick
    property var curve: []          // { x, y } from 0 to 1, over the rows: a drawing of what was measured
    property var ends: []           // the words below the curve, at the left and at the right
    property string foot: ""
    property color footColor: T.text
    width: 738; height: 376
    readonly property bool tight: rows.length > 5
    Rectangle {
        width: 738; height: page.foot !== "" ? 296 : 376; radius: 14; color: T.panel; clip: true
        MouseArea { anchors.fill: parent }
        Txt { x: 18; y: 8; size: 19; color: T.muted; text: page.head }
        Txt { anchors.right: parent.right; anchors.rightMargin: 18; y: 8; size: 19; color: T.muted; text: page.side }
        // The curve, in small bars
        Item {
            visible: page.curve.length > 0; x: 18; y: 40; width: 702; height: 148
            Rectangle { y: 116; width: 702; height: 2; color: T.line }
            Row {
                spacing: 4
                Repeater {
                    model: page.curve
                    Item { width: 702 / page.curve.length - 4; height: 116; Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: Math.max(3, modelData.y * 112); radius: 3; color: T.ok } }
                }
            }
            Txt { y: 120; size: 18; color: T.muted; text: page.ends[0] || "" }
            Txt { y: 120; anchors.right: parent.right; size: 18; color: T.muted; text: page.ends[1] || "" }
        }
        Scroll {
            x: 18; y: page.curve.length ? 196 : 40; width: 712; height: parent.height - y - 6; length: list.height
            Column {
                id: list
                Repeater {
                    model: page.rows
                    Item {
                        id: row
                        readonly property bool bar: modelData.share != null
                        readonly property var cells: modelData.cells || []
                        width: 702; height: page.curve.length ? 46 : page.tight ? 54 : 63
                        Txt { y: modelData.sub ? 2 : 0; width: row.bar ? 220 : row.cells.length > 2 ? 120 : row.cells.length ? 224 : 380; height: modelData.sub ? 30 : page.curve.length ? 46 : page.tight ? 54 : 60; bold: 600; size: 19; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13; text: T.wide(modelData.name) }
                        Txt { visible: !!modelData.before; y: 28; x: 226; width: 476; height: 28; horizontalAlignment: Text.AlignRight; size: 18; color: T.muted; text: modelData.before || "" }
                        Txt { visible: !!modelData.sub; y: page.tight ? 28 : 31; width: row.bar ? 220 : 380; size: 18; color: T.muted; text: modelData.sub || "" }
                        Share { visible: row.bar; x: 226; y: 22; width: 250; share: modelData.share || 0; wide: modelData.wide === true; mark: modelData.mark != null ? modelData.mark : null; tint: modelData.tint || T.ok }
                        Image { visible: modelData.good === true; x: 540; y: 16; width: 28; height: 28; source: "icons/check" + (T.lit ? "-gd" : "-g") + ".png"; smooth: true; mipmap: true }
                        Row {
                            visible: row.cells.length > 0; anchors.right: parent.right; height: parent.height; spacing: 18
                            Repeater {
                                model: row.cells
                                Item {
                                    width: row.cells.length > 2 ? 176 : 226; height: parent.height
                                    Share { y: page.tight ? 22 : 24; width: parent.width - (row.cells.length > 2 ? 76 : 112); height: 12; share: modelData.share; wide: modelData.wide === true; mark: modelData.mark != null ? modelData.mark : null }
                                    Txt { visible: modelData.value !== ""; anchors.right: parent.right; width: row.cells.length > 2 ? 68 : 104; height: parent.height; size: 19; bold: 600; horizontalAlignment: Text.AlignRight; text: modelData.value }
                                }
                            }
                        }
                        Txt { x: row.bar ? 490 : 390; width: row.bar ? 80 : 312 - (modelData.note ? 130 : 0); height: modelData.before ? 32 : page.curve.length ? 46 : page.tight ? 54 : 60; horizontalAlignment: row.bar ? Text.AlignLeft : Text.AlignRight; bold: 600; color: !row.bar && modelData.tint && !modelData.note ? modelData.tint : T.text; text: modelData.value || "" }
                        Txt { visible: !!modelData.note; anchors.right: parent.right; width: 130; height: 60; horizontalAlignment: Text.AlignRight; size: 19; bold: 600; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15; color: modelData.tint || T.muted; text: modelData.note || "" }
                    }
                }
            }
        }
    }
    Rectangle {
        visible: page.foot !== ""; y: 306; width: 738; height: 70; radius: 14; color: T.panel
        Txt { x: 18; width: 702; height: 70; size: 19; wrapMode: Text.WordWrap; maximumLineCount: 2; color: page.footColor; text: T.wide(page.foot) }
    }
}
