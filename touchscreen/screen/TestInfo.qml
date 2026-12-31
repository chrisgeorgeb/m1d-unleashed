import QtQuick 2.12

// The first view of a calibration or a test: a moving picture of what happens, what it is for, when to do it, how long it takes, and the way to the last results
Rectangle {
    id: about
    property string art: "any"
    property string what: ""        // what it is for
    property string when: ""        // when a person needs it
    property var facts: []          // [icon, words]. The first one is the time, in blue
    property string last: ""        // the date of the last result, "" for none
    property color lastColor: T.muted
    property string button: "Last Results"
    property bool offers: last !== ""       // a page with the last results is there
    default property alias low: under.data  // in place of "when", under the picture
    signal results()
    width: 738; height: 376; radius: 14; color: T.panel; clip: true
    MouseArea { anchors.fill: parent }      // nothing behind it can be pressed
    Scene { visible: about.visible; width: 500; kind: about.art }
    Rectangle { x: 500; width: 2; height: parent.height; color: T.bg }
    Txt { id: aim; x: 18; y: 240; width: 468; size: 21; bold: 500; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: T.wide(about.what) }
    Txt { x: 18; y: aim.y + aim.height + 8; width: 468; size: 19; color: T.muted; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: T.wide(about.when) }
    Item { id: under; x: 18; y: 300; width: 468; height: 66 }
    Column {
        x: 520; y: 22; spacing: 20
        Repeater {
            model: about.facts
            Item {
                width: 206; height: Math.max(28, words.height)
                Image { width: 26; height: 26; source: T.icon(modelData[0]); smooth: true; mipmap: true }
                Txt { id: words; x: 40; width: 166; size: 20; bold: 500; wrapMode: Text.WordWrap; elide: Text.ElideNone; color: index ? T.text : T.timeTint; text: T.wide(modelData[1]) }
            }
        }
    }
    Btn { visible: about.offers; x: 516; y: about.height - 84; width: 208; height: 70; label: about.button; sub: about.last; subColor: about.lastColor; onTapped: about.results() }
    Txt { visible: !about.offers; x: 516; y: about.height - 84; width: 208; height: 70; horizontalAlignment: Text.AlignHCenter; size: 19; color: T.muted; text: "No results yet" }
}
