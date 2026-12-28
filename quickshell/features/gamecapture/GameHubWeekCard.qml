pragma ComponentBehavior: Bound
import QtQuick
import qs.theme
import qs.components
import "../../logic/game-library.mjs" as Library
import "../../logic/game-recap-palette.mjs" as RecapPalette

// A finished week, drawn on a stable 800×450 canvas. The preview and exported picture
// use the same local-only editorial artwork and measurements, without game cover images.
Item {
    id: card
    required property var recap
    property var text: function (source, args) { return source; }
    property var plural: function (count, one, other) { return (count === 1 ? one : other).replace('{count}', count); }
    property var locale: Qt.locale()
    property var tokens: Theme.tokens
    readonly property var story: RecapPalette.gameStoryPalette(tokens)
    readonly property real unit: width / 800
    readonly property real inset: Metrics.space5 * unit
    implicitWidth: 800
    implicitHeight: 450
    function t(source, args) { return card.text(source, args); }
    function duration(seconds) {
        const parts = Library.durationParts(seconds);
        return parts.hours > 0 ? t('{hours} h {minutes} min', parts) : t('{minutes} min', parts);
    }
    function compactDuration(seconds) {
        const parts = Library.durationParts(seconds);
        return parts.hours > 0 ? parts.minutes > 0 ? t('{hours}h {minutes}m', parts) : t('{hours}h', parts) : t('{minutes}m', parts);
    }
    function dateOf(day) {
        const parts = String(day).split('-').map(Number);
        return new Date(parts[0], parts[1] - 1, parts[2]);
    }
    function span() {
        if (!recap) return '';
        const from = dateOf(recap.from), to = dateOf(recap.to);
        return from.toLocaleDateString(locale, from.getMonth() === to.getMonth() && from.getFullYear() === to.getFullYear() ? 'd' : 'd MMM') + '–' + to.toLocaleDateString(locale, 'd MMM');
    }
    readonly property bool hasTrend: !!recap && recap.previous > 0
    readonly property int trendPercent: hasTrend ? Math.round((recap.total - recap.previous) / recap.previous * 100) : 0
    readonly property var facts: !recap ? [] : [
        { value: String(recap.sessions), label: t('Sessions') },
        { value: recap.longest ? compactDuration(recap.longest.played) : '—', label: t('Longest') },
        { value: String(recap.captures), label: t('Clips') }
    ].concat(recap.highlights > 0 ? [{ value: String(recap.highlights), label: t('Highlights') }] : [])
     .concat(recap.latest >= 0 ? [{ value: Library.latestClock(recap.latest), label: t('Latest night') }] : [])
    Rectangle {
        anchors.fill: parent
        color: card.story.canvas
    }
    Item {
        id: poster
        x: card.inset
        y: card.inset
        width: card.width * 0.47
        height: card.height - 2 * card.inset
        Column {
            id: posterHead
            width: parent.width
            spacing: Metrics.space1 * card.unit
            Item {
                width: parent.width
                height: header.height
                PentadText {
                    id: header
                    width: parent.width - dateLabel.implicitWidth - Metrics.space2 * card.unit
                    solid: true
                    font.pixelSize: Metrics.textTitle * card.unit
                    font.variableAxes: ({'wght': 700})
                    font.weight: Font.Bold
                    color: card.story.foreground
                    text: card.t('Week in games')
                    wrapMode: Text.NoWrap
                    elide: Text.ElideRight
                }
                PentadText {
                    id: dateLabel
                    anchors.right: parent.right
                    anchors.baseline: header.baseline
                    role: 'caption'
                    font.pixelSize: Metrics.textSection * card.unit
                    solid: true
                    color: card.story.muted
                    text: card.span().toLocaleUpperCase()
                }
            }
            GameHubDuration {
                width: parent.width
                height: Math.round(numberSize * 0.98)
                numberSize: 100 * card.unit
                ink: card.story.foreground
                value: card.recap ? card.duration(card.recap.total) : ''
                displayValue: card.recap ? card.compactDuration(card.recap.total) : ''
            }
            Item {
                width: parent.width
                height: card.hasTrend ? Math.max(delta.height, comparison.height) : firstWeek.height
                PentadText {
                    id: delta
                    visible: card.hasTrend
                    solid: true
                    font.pixelSize: Metrics.textDisplay * card.unit
                    font.weight: Font.Black
                    font.variableAxes: ({'wght': 800})
                    color: card.story.trend
                    text: (card.trendPercent > 0 ? '+' : '') + card.trendPercent + '%'
                }
                PentadText {
                    id: comparison
                    visible: card.hasTrend
                    anchors.left: delta.right
                    anchors.leftMargin: Metrics.space2 * card.unit
                    anchors.right: parent.right
                    anchors.baseline: delta.baseline
                    solid: true
                    font.pixelSize: Metrics.textTitle * card.unit
                    color: card.story.foreground
                    text: card.t('vs last week')
                    wrapMode: Text.NoWrap
                    elide: Text.ElideRight
                }
                PentadText {
                    id: firstWeek
                    visible: !card.hasTrend
                    width: parent.width
                    solid: true
                    font.pixelSize: Metrics.textSection * card.unit
                    color: card.story.muted
                    text: card.t('Your first week counted')
                }
            }
        }
        GameHubStoryArt {
            anchors.top: posterHead.bottom
            anchors.topMargin: Metrics.space3 * card.unit
            anchors.bottom: poster.bottom
            width: poster.width
            violet: card.story.violet
            peach: card.story.peach
        }
    }
    Column {
        id: ledger
        x: poster.x + poster.width + Metrics.space5 * card.unit
        y: card.inset
        width: card.width - x - card.inset
        spacing: Metrics.space2 * card.unit
        PentadText {
            width: parent.width
            solid: true
            font.pixelSize: Metrics.textSection * card.unit
            color: card.story.muted
            text: card.recap && card.recap.games > 1 ? card.plural(card.recap.games, 'Played most of {count} game', 'Played most of {count} games') : card.t('Played')
            wrapMode: Text.NoWrap
            elide: Text.ElideRight
        }
        PentadText {
            width: parent.width
            solid: true
            font.pixelSize: Metrics.textDisplay * card.unit
            minimumPixelSize: Math.round(Metrics.textSection * card.unit)
            fontSizeMode: Text.HorizontalFit
            font.weight: Font.Bold
            font.variableAxes: ({'wght': 700})
            color: card.story.foreground
            text: card.recap ? card.recap.top.title : ''
            wrapMode: Text.NoWrap
            elide: Text.ElideRight
        }
        PentadText {
            width: parent.width
            solid: true
            font.pixelSize: Metrics.textSection * card.unit
            font.weight: Font.DemiBold
            color: card.story.trend
            text: card.recap ? card.t('{percent}% of the time', {percent: Math.round(card.recap.top.share * 100)}) : ''
        }
        Rectangle { width: parent.width; height: card.unit; color: card.story.divider }
        Item {
            width: parent.width
            height: 128 * card.unit
            Row {
                id: bars
                anchors.fill: parent
                spacing: Metrics.space1 * card.unit
                readonly property real peak: card.recap ? Math.max.apply(null, card.recap.days) : 0
                Repeater {
                    model: card.recap ? card.recap.days : []
                    delegate: Item {
                        id: day
                        required property var modelData
                        required property int index
                        width: (bars.width - 6 * bars.spacing) / 7
                        height: bars.height
                        Rectangle {
                            objectName: 'game-hub-recap-day-bar-' + day.index
                            anchors.bottom: dayName.top
                            anchors.bottomMargin: Metrics.space1 * card.unit
                            width: parent.width
                            height: Library.dayBarHeight(day.modelData, bars.peak, parent.height - dayName.height - Metrics.space3 * card.unit, Metrics.space1 * card.unit)
                            visible: height > 0
                            radius: Metrics.radiusSmall * card.unit
                            bottomLeftRadius: 0
                            bottomRightRadius: 0
                            color: card.recap && day.index === card.recap.busiest ? card.story.today : card.story.chart
                        }
                        PentadText {
                            id: dayName
                            anchors.bottom: parent.bottom
                            width: parent.width
                            horizontalAlignment: Text.AlignHCenter
                            solid: true
                            font.pixelSize: Metrics.textCaption * card.unit
                            minimumPixelSize: 10
                            fontSizeMode: Text.HorizontalFit
                            wrapMode: Text.NoWrap
                            color: card.story.foreground
                            text: card.recap ? card.dateOf(Library.shiftDay(card.recap.from, day.index)).toLocaleDateString(card.locale, 'ddd') : ''
                        }
                    }
                }
            }
            Rectangle {
                anchors.bottom: parent.bottom
                anchors.bottomMargin: (Metrics.textCaption + Metrics.space1) * card.unit
                width: parent.width
                height: card.unit
                color: card.story.divider
            }
        }
        Rectangle { width: parent.width; height: card.unit; color: card.story.divider }
        Grid {
            id: factsRow
            width: parent.width
            columns: 3
            spacing: Metrics.space3 * card.unit
            Repeater {
                model: card.facts
                delegate: Column {
                    id: fact
                    required property var modelData
                    width: (factsRow.width - 2 * factsRow.spacing) / factsRow.columns
                    spacing: Metrics.space1 * card.unit
                    PentadText {
                        width: parent.width
                        solid: true
                        font.pixelSize: Metrics.textCaption * card.unit
                        minimumPixelSize: 9
                        fontSizeMode: Text.HorizontalFit
                        color: card.story.muted
                        text: fact.modelData.label
                        wrapMode: Text.NoWrap
                        elide: Text.ElideRight
                    }
                    PentadText {
                        width: parent.width
                        solid: true
                        font.pixelSize: Metrics.textTitle * 1.3 * card.unit
                        minimumPixelSize: 12
                        fontSizeMode: Text.HorizontalFit
                        font.weight: Font.Bold
                        font.variableAxes: ({'wght': 700})
                        font.features: ({'tnum': 1})
                        color: card.story.foreground
                        text: fact.modelData.value
                        wrapMode: Text.NoWrap
                        elide: Text.ElideRight
                    }
                }
            }
        }
    }
    PentadText {
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: card.inset
        solid: true
        font.pixelSize: Metrics.textSection * card.unit
        font.weight: Font.DemiBold
        color: card.story.muted
        text: 'Pentad'
    }
}
