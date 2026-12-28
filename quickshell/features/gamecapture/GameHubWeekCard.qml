pragma ComponentBehavior: Bound
import QtQuick
import qs.theme
import qs.components
import "../../logic/game-library.mjs" as Library
import "../../logic/game-recap-palette.mjs" as RecapPalette

// A finished week, drawn at a stable 16:9 canvas; the in-hub preview and saved image share
// the same composition. No game images are fetched or embedded in this personal postcard.
Item {
    id: card
    required property var recap
    property var text: function (source, args) { return source; }
    property var plural: function (count, one, other) { return (count === 1 ? one : other).replace('{count}', count); }
    property var locale: Qt.locale()
    property var tokens: Theme.tokens
    readonly property color storyInk: RecapPalette.gameRecapInks(tokens).recap
    readonly property real unit: width / 800
    readonly property real inset: Metrics.space6 * unit
    implicitWidth: 800
    implicitHeight: 450

    function t(source, args) { return card.text(source, args); }
    function duration(seconds) {
        const parts = Library.durationParts(seconds);
        return parts.hours > 0 ? t('{hours} h {minutes} min', parts) : t('{minutes} min', parts);
    }
    function dateOf(day) {
        const parts = String(day).split('-').map(Number);
        return new Date(parts[0], parts[1] - 1, parts[2]);
    }
    function span() {
        if (!recap) return '';
        return dateOf(recap.from).toLocaleDateString(locale, 'd MMM') + ' – ' + dateOf(recap.to).toLocaleDateString(locale, 'd MMM');
    }
    function change() {
        if (!recap || !(recap.previous > 0)) return t('Your first week counted');
        const percent = Math.round((recap.total - recap.previous) / recap.previous * 100);
        return percent >= 0 ? t('{percent}% more than the week before', { percent: percent }) : t('{percent}% less than the week before', { percent: -percent });
    }
    readonly property var facts: !recap ? [] : [
        { value: String(recap.sessions), label: t('Sessions') },
        { value: recap.longest ? duration(recap.longest.played) : '—', label: t('Longest') },
        { value: String(recap.captures), label: t('Clips') }
    ].concat(recap.highlights > 0 ? [{ value: String(recap.highlights), label: t('Highlights') }] : [])
     .concat(recap.latest >= 0 ? [{ value: Library.latestClock(recap.latest), label: t('Latest night') }] : [])

    Rectangle {
        anchors.fill: parent
        radius: Metrics.radiusLarge * card.unit
        color: card.tokens.surfaceRaised
        clip: true
        // The angled rhythm is an original graphical accent. The actual seven-day plot is
        // drawn separately below, so the ornament never pretends to be a measurement.
        Item {
            anchors.right: parent.right
            anchors.top: parent.top
            width: parent.width * 0.39
            height: parent.height * 0.70
            clip: true
            Repeater {
                model: 6
                delegate: Rectangle {
                    required property int index
                    x: parent.width * (index * 0.16 - 0.32)
                    y: -parent.height * 0.48
                    width: Metrics.space2 * card.unit
                    height: parent.height * 1.65
                    rotation: 28
                    color: Qt.alpha(card.storyInk, 0.14 + index * 0.015)
                    Accessible.ignored: true
                }
            }
        }
        Rectangle {
            anchors.bottom: parent.bottom
            width: parent.width
            height: 94 * card.unit
            radius: parent.radius
            color: Qt.alpha(card.tokens.textStrong, 0.055)
        }
    }

    PentadText {
        id: heading
        x: card.inset
        y: card.inset
        width: card.width - 2 * card.inset - brand.width - Metrics.space3 * card.unit
        solid: true
        font.pixelSize: Metrics.textTitle * card.unit
        font.weight: Font.DemiBold
        color: card.tokens.textStrong
        text: card.t('Week in games')
        elide: Text.ElideRight
        wrapMode: Text.NoWrap
    }
    PentadText {
        id: brand
        anchors.right: parent.right
        anchors.rightMargin: card.inset
        anchors.baseline: heading.baseline
        solid: true
        font.pixelSize: Metrics.textSection * card.unit
        font.weight: Font.DemiBold
        color: card.tokens.textMuted
        text: 'Pentad'
    }
    PentadText {
        id: dates
        x: card.inset
        anchors.top: heading.bottom
        anchors.topMargin: Metrics.space1 * card.unit
        solid: true
        font.pixelSize: Metrics.textSection * card.unit
        color: card.tokens.textMuted
        text: card.span()
    }

    Column {
        id: numbers
        x: card.inset
        y: 112 * card.unit
        width: card.width * 0.56
        spacing: Metrics.space2 * card.unit
        GameHubDuration {
            id: total
            width: parent.width
            numberSize: Metrics.textHero * 2.2 * card.unit
            unitSize: Metrics.textDisplay * card.unit
            gap: Metrics.space2 * card.unit
            ink: card.storyInk
            secondaryInk: card.tokens.textStrong
            value: card.recap ? card.duration(card.recap.total) : ''
        }
        PentadText {
            width: parent.width
            solid: true
            font.pixelSize: Metrics.textSection * card.unit
            color: card.tokens.textMuted
            text: card.change()
            maximumLineCount: 2
            elide: Text.ElideRight
        }
    }
    Column {
        id: topGame
        x: card.inset
        anchors.bottom: factsRow.top
        anchors.bottomMargin: Metrics.space6 * card.unit
        width: card.width * 0.55
        spacing: Metrics.space1 * card.unit
        PentadText {
            width: parent.width
            solid: true
            font.pixelSize: Metrics.textSection * card.unit
            color: card.tokens.textMuted
            text: card.recap && card.recap.games > 1
                ? card.plural(card.recap.games, 'Played most of {count} game', 'Played most of {count} games')
                : card.t('Played')
            wrapMode: Text.NoWrap
            elide: Text.ElideRight
        }
        PentadText {
            width: parent.width
            solid: true
            elide: Text.ElideRight
            wrapMode: Text.NoWrap
            font.pixelSize: Metrics.textDisplay * card.unit
            minimumPixelSize: Math.round(Metrics.textSection * card.unit)
            fontSizeMode: Text.HorizontalFit
            font.weight: Font.Bold
            color: card.tokens.textStrong
            text: card.recap ? card.recap.top.title : ''
        }
        PentadText {
            solid: true
            font.pixelSize: Metrics.textSection * card.unit
            color: card.storyInk
            font.weight: Font.DemiBold
            text: card.recap ? card.t('{percent}% of the time', { percent: Math.round(card.recap.top.share * 100) }) : ''
        }
    }

    Row {
        id: bars
        anchors.right: parent.right
        anchors.rightMargin: card.inset
        y: 112 * card.unit
        width: card.width * 0.31
        height: topGame.y + topGame.height - y
        spacing: Metrics.space2 * card.unit
        readonly property real peak: card.recap ? Math.max.apply(null, card.recap.days) : 0
        Repeater {
            model: card.recap ? card.recap.days : []
            delegate: Item {
                id: day
                required property var modelData
                required property int index
                width: (bars.width - 6 * bars.spacing) / 7
                height: bars.height
                readonly property bool busiest: !!card.recap && day.index === card.recap.busiest
                Rectangle {
                    objectName: 'game-hub-recap-day-bar-' + day.index
                    anchors.bottom: dayName.top
                    anchors.bottomMargin: Metrics.space2 * card.unit
                    width: parent.width
                    height: Library.dayBarHeight(day.modelData, bars.peak, parent.height - dayName.height - Metrics.space2 * card.unit, Metrics.space1 * card.unit)
                    visible: height > 0
                    radius: Metrics.radiusSmall * card.unit
                    color: day.busiest ? card.storyInk : Qt.tint(card.tokens.surfaceRaised, Qt.alpha(card.storyInk, 0.53))
                }
                Rectangle {
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: dayName.top
                    anchors.bottomMargin: Metrics.space2 * card.unit
                    visible: day.modelData <= 0
                    width: Math.min(parent.width, Metrics.space3 * card.unit)
                    height: card.unit
                    color: card.tokens.textMuted
                }
                PentadText {
                    id: dayName
                    anchors.bottom: parent.bottom
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    solid: true
                    font.pixelSize: Metrics.textCaption * card.unit
                    minimumPixelSize: 10
                    fontSizeMode: Text.HorizontalFit
                    wrapMode: Text.NoWrap
                    color: day.busiest ? card.tokens.textStrong : card.tokens.textMuted
                    text: card.recap ? card.dateOf(Library.shiftDay(card.recap.from, day.index)).toLocaleDateString(card.locale, 'ddd') : ''
                }
            }
        }
    }

    Row {
        id: factsRow
        x: card.inset
        anchors.bottom: parent.bottom
        anchors.bottomMargin: Metrics.space5 * card.unit
        width: card.width - 2 * card.inset
        spacing: Metrics.space2 * card.unit
        Repeater {
            model: card.facts
            delegate: Column {
                id: fact
                required property var modelData
                width: (factsRow.width - Math.max(0, card.facts.length - 1) * factsRow.spacing) / Math.max(1, card.facts.length)
                spacing: Metrics.space1 * card.unit
                PentadText {
                    width: parent.width
                    solid: true
                    font.pixelSize: Metrics.textTitle * 1.2 * card.unit
                    minimumPixelSize: 12
                    fontSizeMode: Text.HorizontalFit
                    font.weight: Font.DemiBold
                    font.features: ({'tnum': 1})
                    color: card.tokens.textStrong
                    text: fact.modelData.value
                    wrapMode: Text.NoWrap
                    elide: Text.ElideRight
                }
                PentadText {
                    width: parent.width
                    solid: true
                    font.pixelSize: Metrics.textSection * card.unit
                    minimumPixelSize: 10
                    fontSizeMode: Text.HorizontalFit
                    color: card.tokens.textMuted
                    text: fact.modelData.label
                    wrapMode: Text.NoWrap
                    elide: Text.ElideRight
                }
            }
        }
    }
}
