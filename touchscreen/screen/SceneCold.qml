import QtQuick 2.12

// Cold pull. The head heats, cools and warms with its real temperature. Then the filament goes up, with the dirt at its end
Item {
    id: s
    readonly property var p: ui.s.cold_pull || ({})
    readonly property int n: art.nth
    readonly property color c: n >= 0 ? ui.heads[n].color || T.hot : T.hot
    readonly property bool goes: p.stage === "pull" || p.stage === "back" || p.stage === "take_out"
    readonly property bool you: p.needs === "take_out"
    readonly property bool gets: p.stage === "fetch"
    readonly property bool cools: p.stage === "cool"
    readonly property real way: goes ? (art.t * 0.35) % 1.25 : 0        // 0: the end is in the nozzle, 1: it is out at the top
    HeatHead { visible: !s.goes && !s.gets; x: 74; y: 22; scale: 1.35; transformOrigin: Item.TopLeft; head: s.n; now: s.p.temperature || 0; target: s.p.target || 0; cools: s.cools; going: art.going }
    Head2 { visible: s.gets; x: 187; y: 30; k: 1.5 }
    Item {
        visible: s.goes; width: 500; height: 236
        Head2 { x: 202; y: 96; k: 1.1; heats: true; lit: 0.25 }
        Rectangle {                     // the filament in front of the head, so that its end can be seen
            id: line
            x: 236; width: 16; y: -10; height: Math.max(0, 218 - 200 * Math.min(1, s.way)); color: s.c; border.width: 1; border.color: T.frame; clip: true
            Repeater { model: 11; Rectangle { x: 1; y: index * 24 - (art.t * 70) % 24; width: 14; height: 10; color: T.marks(s.c) } }
        }
        Rectangle { x: 236; y: line.y + line.height - 1; width: 16; height: 7; color: s.c; border.width: 1; border.color: T.frame }
        Rectangle { x: 240; y: line.y + line.height + 5; width: 8; height: 9; radius: 3; color: s.c; border.width: 1; border.color: T.frame }
        Repeater { model: 5; Rectangle { x: [237, 246, 241, 248, 239][index]; y: line.y + line.height + [-3, 0, 5, -7, 9][index]; width: [5, 5, 6, 4, 5][index]; height: width; radius: width / 2; color: T.lit ? "#3a2a1c" : "#6b4a2e"; border.width: 1; border.color: T.frame } }
        Repeater {                      // which way
            model: 6
            Image {
                readonly property int at: index % 3
                readonly property real on: ((2 - at) - art.t * 3) % 3
                x: index < 3 ? 150 : 306; y: 16 + at * 24; width: 34; height: 34; rotation: s.you ? 0 : -90; source: s.you ? "icons/pull-p" + (T.lit ? "d" : "") + ".png" : T.icon("chevron-right-m"); visible: !s.you || at === 1; smooth: true; mipmap: true
                opacity: s.you ? 0.6 + 0.4 * Math.sin(art.t * 4) : 0.25 + 0.75 * Math.max(0, 1 - Math.abs((on + 3) % 3 - 0.5))
            }
        }
    }
}
