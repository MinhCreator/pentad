import QtQuick
import qs.theme
import qs.components

// Full, localized semantic value with an optional compact presentation for the editorial poster.
// The exact duration remains the accessible name, even when the visible units are abbreviated.
PentadText {
    id: counter
    required property string value
    property string displayValue: value
    property real numberSize: Metrics.textHero * 2
    property color ink: Theme.tokens.textStrong
    text: displayValue
    solid: true
    font.pixelSize: numberSize
    minimumPixelSize: Metrics.textTitle
    fontSizeMode: Text.HorizontalFit
    font.weight: Font.Black
    font.variableAxes: ({'wght': 850})
    font.features: ({'tnum': 1})
    font.letterSpacing: -numberSize * 0.025
    color: ink
    wrapMode: Text.NoWrap
    elide: Text.ElideRight
    Accessible.role: Accessible.StaticText
    Accessible.name: value
}
