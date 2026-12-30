import QtQuick 2.12

// How to insert filament: two short moving pictures, with the step that shows now lit below each
Rectangle {
    id: guide
    visible: false
    color: T.bg
    function open() { visible = true }
    readonly property bool other: ui.busy || ui.printing
    onOtherChanged: if (other) visible = false       // a job or a print that starts has its own page
    MouseArea { anchors.fill: parent }
    Txt { x: 30; y: 14; width: 794; height: 44; size: 34; bold: 600; text: "How to Insert Filament" }
    Repeater {
        model: [{ title: "Toolheads 1 to 6", kind: "feeder", steps: ["Push the filament into the AFS", "The AFS pulls it in"] },
                { title: "Toolhead 0", kind: "push", steps: ["Push through the sensor on the left", "Pinch the two levers and push", "Release the levers"] }]
        Rectangle {
            id: half
            readonly property var what: modelData
            readonly property int step: what.kind === "push" ? Math.floor(scene.t / 4) % 3 : scene.t % 6 < 2.1 ? 0 : 1
            x: 30 + index * 403; y: 66; width: 391; height: 306; radius: 14; color: T.panel; clip: true
            Txt { x: 18; y: 10; height: 30; size: 23; bold: 600; text: half.what.title }
            Scene { id: scene; x: (half.width - width) / 2; y: 2; scale: 0.64; visible: guide.visible; kind: half.what.kind; nth: half.what.kind === "push" ? half.step : -1; onVisibleChanged: t = 0 }
            Column {
                x: 18; y: 202; spacing: 3
                Repeater {
                    model: half.what.steps
                    Item {
                        readonly property bool on: half.step === index
                        width: 360; height: 28
                        Rectangle { y: 2; width: 24; height: 24; radius: 12; color: parent.on ? T.main : T.button
                            Txt { anchors.fill: parent; horizontalAlignment: Text.AlignHCenter; size: 16; bold: 600; color: on ? T.mainText : T.muted; text: index + 1 } }
                        Txt { x: 36; width: 324; height: 28; size: 20; bold: parent.on ? 600 : 400; color: parent.on ? T.text : T.muted; text: modelData }
                    }
                }
            }
        }
    }
    Txt { x: 30; y: 386; width: 490; height: 78; size: 22; color: T.muted; text: "Then select the toolhead and touch Load" }
    Btn { x: 542; y: 386; width: 282; height: 78; size: 26; kind: "main"; label: "OK"; onTapped: guide.visible = false }
}
