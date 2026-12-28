import QtQuick
import qs.theme
import qs.components

// A large editorial counter with smaller units. The formatted duration stays localized and
// readable as a whole; translations that don't begin with a number use one unsplit label.
Item {
    id: counter
    required property string value
    property real numberSize: Metrics.textHero * 2
    property real unitSize: Metrics.textDisplay
    property color ink: Theme.tokens.accent
    property color secondaryInk: Theme.tokens.textStrong
    property real gap: Metrics.space2
    readonly property var split: /^([0-9]+)\s+(.+)$/.exec(value)
    implicitHeight: number.implicitHeight
    height: implicitHeight
    Accessible.role: Accessible.StaticText
    Accessible.name: value
    PentadText {
        id: number
        solid: true
        font.pixelSize: counter.split ? Math.max(counter.unitSize, Math.min(counter.numberSize, counter.width * 0.6 / (Math.max(1, text.length) * 0.55))) : Math.max(counter.unitSize, Math.min(counter.numberSize, counter.width / (Math.max(1, text.length) * 0.65)))
        font.weight: Font.Black
        font.features: ({'tnum': 1})
        font.letterSpacing: -counter.gap * 0.25
        color: counter.ink
        text: counter.split ? counter.split[1] : counter.value
        wrapMode: Text.NoWrap
        Accessible.ignored: true
    }
    PentadText {
        anchors.left: number.right
        anchors.leftMargin: counter.gap
        anchors.baseline: number.baseline
        width: Math.max(0, counter.width - number.width - counter.gap)
        visible: !!counter.split
        solid: true
        font.pixelSize: counter.unitSize
        minimumPixelSize: Math.round(counter.unitSize * 0.55)
        fontSizeMode: Text.HorizontalFit
        font.weight: Font.DemiBold
        color: counter.secondaryInk
        text: counter.split ? counter.split[2] : ''
        wrapMode: Text.NoWrap
        elide: Text.ElideRight
        Accessible.ignored: true
    }
}
