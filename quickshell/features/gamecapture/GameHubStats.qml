pragma ComponentBehavior: Bound
import QtQuick
import qs.theme
import qs.components
import "../../logic/game-library.mjs" as Library
import "../../logic/instant-replay.mjs" as Rules
import "../../logic/phone.mjs" as PhoneLogic
import "../../logic/game-recap-palette.mjs" as RecapPalette

// The game hub's "Stats" tab: the week's play time per day and per game, compared with the week
// before, the sessions and their frame rate (services/GameHub.qml keeps both in play-time.json).
HubTab {
    id: root
    readonly property var gameHub: services.gameHub || null
    readonly property var playTime: gameHub && gameHub.playTime ? gameHub.playTime : ({
            games: {}
        })
    property string today: Library.dayOf(new Date())
    readonly property var week: Library.weekStats(playTime, today)
    readonly property var sessions: Library.sessionStats(playTime.recent || [], today)
    readonly property var locale: services.i18n ? services.i18n.locale : Qt.locale()
    readonly property bool counting: !!services.gameMode && !!services.gameMode.settings && services.gameMode.settings.playTime === true

    function duration(seconds) {
        const parts = Library.durationParts(seconds);
        return parts.hours > 0 ? t('{hours} h {minutes} min', parts) : t('{minutes} min', parts);
    }
    function short(seconds) {
        const parts = Library.durationParts(seconds);
        return parts.hours > 0 ? t('{hours} h', parts) : t('{minutes} min', parts);
    }
    function change() {
        if (!(week.lastWeek > 0))
            return '';
        const percent = Math.round((week.total - week.lastWeek) / week.lastWeek * 100);
        return percent >= 0 ? t('{percent}% more than last week', {
            percent: percent
        }) : t('{percent}% less than last week', {
            percent: -percent
        });
    }

    onPresentedChanged: {
        if (presented)
            today = Library.dayOf(new Date());
        holdPhone();
        if (presented && gameHub && gameHub.weekOpen) {
            focusOn(saveWeek);
            gameHub.weekOpen = false;
            Qt.callLater(viewport.revealFocus);
        } else if (presented) {
            Qt.callLater(function () {
                viewport.contentY = 0;
            });
        }
    }

    // ---- last week, as a card to keep or send (GameHubWeekCard.qml) ----
    readonly property var recap: gameHub && gameHub.settings && gameHub.settings.weekCard !== false ? Library.weekRecap(playTime, today) : null
    readonly property var replay: services.instantReplay || null
    readonly property var phoneService: services.phone || null
    readonly property var phone: phoneService ? phoneService.primary : null
    rows: recap ? [[saveWeek].concat(phoneWeek.visible ? [phoneWeek] : [])] : []
    // The originating action owns the feedback even when sending first needs to render the card.
    property string weekPicture: ''
    property string weekState: ''
    property string weekAction: ''
    readonly property bool weekBusy: weekState === 'saving' || weekState === 'sending'
    function holdPhone() {
        if (!phoneService)
            return;
        if (presented)
            phoneService.acquire('game-week');
        else
            phoneService.release('game-week');
    }
    Component.onDestruction: if (phoneService)
        phoneService.release('game-week')
    Connections {
        target: root.gameHub
        ignoreUnknownSignals: true
        function onWeekOpenChanged() {
            if (root.presented && root.gameHub.weekOpen) {
                root.focusOn(saveWeek);
                Qt.callLater(viewport.revealFocus);
                root.gameHub.weekOpen = false;
            }
        }
    }
    // Draws the card at twice its size into the clips folder; `then(path)` runs once it is written.
    function saveCard(then) {
        const folder = replay && replay.directory ? String(replay.directory) : '';
        if (weekBusy)
            return false;
        weekAction = typeof then === 'function' ? 'phone' : 'save';
        weekPicture = '';
        if (!recap || !folder) {
            weekState = 'failed';
            return false;
        }
        const path = folder + '/week-' + recap.from + '.png';
        weekState = 'saving';
        const started = weekCard.grabToImage(function (result) {
            const ok = !!result && result.saveToFile(path);
            root.weekPicture = ok ? path : '';
            root.weekState = ok ? 'saved' : 'failed';
            if (ok && root.replay && typeof root.replay.refreshCaptures === 'function')
                root.replay.refreshCaptures();
            if (ok && typeof then === 'function')
                then(path);
        }, Qt.size(weekCard.width * 2, weekCard.height * 2));
        if (!started)
            weekState = 'failed';
        return started;
    }
    function sendCard() {
        if (weekBusy || !PhoneLogic.can(phone, 'share') || !phoneService)
            return false;
        const service = phoneService;
        const deviceId = phone.id;
        return saveCard(function (path) {
            const target = service.state?.devices?.find(item => item.id === deviceId) || (root.phone?.id === deviceId ? root.phone : null);
            if (!PhoneLogic.can(target, 'share')) {
                root.weekState = 'not-sent';
                return;
            }
            root.weekState = 'sending';
            service.share(deviceId, [Rules.fileUri(path)], function (result) {
                // The KDE Connect acknowledgement says it accepted the request, not that it arrived.
                root.weekState = result && result.ok ? 'requested' : 'not-sent';
            });
        });
    }

    // One weekly story, with the supporting detail underneath it. Long rankings and smaller
    // displays scroll; the controller's existing focus travels to the share actions as before.
    property var library: []
    readonly property bool wide: width >= 820
    readonly property color storyInk: RecapPalette.gameRecapInks(tokens).week
    function dateOf(day) {
        const parts = String(day).split('-').map(Number);
        return new Date(parts[0], parts[1] - 1, parts[2]);
    }
    function coverFor(entry) {
        const game = library.find(item => item.key === entry.key || item.title === entry.title);
        return game ? game.cover || game.image || game.hero || '' : '';
    }
    function share(seconds) {
        return week.total > 0 ? Math.round(seconds / week.total * 100) : 0;
    }
    onFocusColChanged: if (presented)
        Qt.callLater(viewport.revealFocus)
    // The Stats page is scrollable, including for the keyboard and controller. A first press
    // of Accept reveals an off-screen share action instead of saving it out of view.
    function scrollCommand(name) {
        if (viewport.contentHeight <= viewport.height)
            return false;
        if (name === 'up' || name === 'down') {
            const step = Math.max(Metrics.controlLarge, viewport.height * 0.75);
            viewport.contentY = Math.max(0, Math.min(viewport.contentHeight - viewport.height, viewport.contentY + (name === 'down' ? step : -step)));
            return true;
        }
        if (name === 'accept' && focusedItem) {
            const top = focusedItem.mapToItem(viewport.contentItem, 0, 0).y;
            if (top < viewport.contentY || top + focusedItem.height > viewport.contentY + viewport.height) {
                viewport.revealFocus();
                return true;
            }
        }
        return false;
    }
    Flickable {
        id: viewport
        objectName: 'game-hub-stats-viewport'
        anchors.fill: parent
        contentWidth: width
        contentHeight: Math.max(height, pageBody.height)
        boundsBehavior: Flickable.StopAtBounds
        flickableDirection: Flickable.VerticalFlick
        interactive: contentHeight > height
        clip: true
        function revealFocus() {
            const item = root.focusedItem;
            if (!item || !item.visible || !height || !root.presented)
                return;
            const top = item.mapToItem(contentItem, 0, 0).y;
            if (top < contentY + Metrics.space2)
                contentY = Math.max(0, top - Metrics.space2);
            else if (top + item.height > contentY + height - Metrics.space2)
                contentY = Math.min(contentHeight - height, top + item.height + Metrics.space2 - height);
        }
        onContentHeightChanged: if (contentY > contentHeight - height)
            contentY = Math.max(0, contentHeight - height)

        Item {
            id: pageBody
            width: viewport.width
            readonly property real storyWidth: root.wide ? Math.round((width - Metrics.space4) * 0.56) : width
            readonly property real detailX: root.wide ? storyWidth + Metrics.space4 : 0
            readonly property real detailWidth: width - detailX
            height: root.wide ? Math.max(receipts.y + receipts.height, weekBlock.visible ? weekBlock.y + weekBlock.height : ranked.y + ranked.height) : weekBlock.visible ? weekBlock.y + weekBlock.height : receipts.y + receipts.height
            Item {
                id: weekHero
                objectName: 'game-hub-week-hero'
                width: pageBody.storyWidth
                height: heroContent.height + 2 * heroContent.x
                ContinuousSurface {
                    anchors.fill: parent
                    extent: Metrics.radiusLarge
                    fill: root.tokens.surfaceRaised
                }
                Item {
                    id: contourArt
                    anchors.right: parent.right
                    anchors.rightMargin: Metrics.space3
                    y: Metrics.space6 + Metrics.space3
                    width: parent.width * 0.38
                    height: Math.min(Metrics.textHero * 3, parent.height * 0.44)
                    clip: true
                    visible: parent.width >= 500
                    Accessible.ignored: true
                    // Play-field contours, not a metric: an original vector motif confined to the
                    // right edge where there is negative space. No external art or animated work.
                    Repeater {
                        model: 6
                        delegate: Rectangle {
                            required property int index
                            width: contourArt.width * (0.50 + index * 0.22)
                            height: width * 0.68
                            x: contourArt.width * 0.68 - width * 0.45
                            y: contourArt.height * 0.48 - height * 0.45
                            rotation: -32
                            radius: width * 0.23
                            color: 'transparent'
                            border.width: Metrics.space1
                            border.color: Qt.alpha(root.storyInk, 0.12 + index * 0.036)
                            Accessible.ignored: true
                        }
                    }
                }
                Column {
                    id: heroContent
                    x: weekHero.width < 380 ? Metrics.space4 : Metrics.space5
                    y: x
                    width: parent.width - 2 * x
                    spacing: Metrics.space4
                    Item {
                        width: parent.width
                        height: Math.max(headline.height, range.height)
                        PentadText {
                            id: headline
                            width: parent.width - range.width - Metrics.space2
                            role: 'title'
                            solid: true
                            font.weight: Font.DemiBold
                            color: root.tokens.textStrong
                            text: root.t('Your week in games')
                            elide: Text.ElideRight
                            wrapMode: Text.NoWrap
                        }
                        PentadText {
                            id: range
                            anchors.right: parent.right
                            anchors.baseline: headline.baseline
                            role: 'caption'
                            solid: true
                            color: root.tokens.textMuted
                            text: root.dateOf(root.week.days[0].day).toLocaleDateString(root.locale, 'd MMM') + ' – ' + root.dateOf(root.today).toLocaleDateString(root.locale, 'd MMM')
                        }
                    }
                    Item {
                        width: parent.width
                        height: metric.height + Metrics.space2 + metricCaption.height
                        // The hero number is the counter, not a row of equally loud tiles.
                        GameHubDuration {
                            id: metric
                            objectName: 'game-hub-playtime-value'
                            width: parent.width
                            numberSize: Math.min(Metrics.textHero * 2.4, Math.max(Metrics.textHero, parent.width * 0.27))
                            unitSize: Math.max(Metrics.textTitle, Math.min(Metrics.textHero, parent.width * 0.11))
                            ink: root.storyInk
                            secondaryInk: root.tokens.textStrong
                            value: root.week.total > 0 || root.counting ? root.duration(root.week.total) : '—'
                        }
                        PentadText {
                            id: metricCaption
                            anchors.top: metric.bottom
                            anchors.topMargin: Metrics.space2
                            width: parent.width
                            role: 'body'
                            solid: true
                            color: root.tokens.textMuted
                            text: root.change() || (root.week.total ? root.t('Played this week') : root.counting ? root.t('Play something and it shows up here.') : root.t('Play time is off in Settings → Games.'))
                        }
                    }
                    Item {
                        id: chartHeading
                        width: parent.width
                        height: dayHeading.height
                        PentadText {
                            id: dayHeading
                            role: 'section'
                            solid: true
                            color: root.tokens.textStrong
                            text: root.t('Day by day')
                        }
                        PentadText {
                            anchors.right: parent.right
                            anchors.baseline: dayHeading.baseline
                            role: 'caption'
                            solid: true
                            color: root.tokens.textMuted
                            text: root.week.peak > 0 ? root.t('Peak: {time}', {
                                time: root.short(root.week.peak)
                            }) : ''
                        }
                    }
                    Row {
                        id: bars
                        width: parent.width
                        height: Math.round(Math.max(100, Math.min(200, root.height * 0.23)))
                        spacing: width < 360 ? Metrics.space1 : Metrics.space3
                        readonly property real barWidth: (width - 6 * spacing) / 7
                        Repeater {
                            model: root.week.days
                            delegate: Item {
                                id: day
                                required property var modelData
                                required property int index
                                width: bars.barWidth
                                height: bars.height
                                readonly property bool peak: root.week.peak > 0 && day.modelData.seconds === root.week.peak
                                Accessible.role: Accessible.StaticText
                                Accessible.name: dayName.text + ': ' + (amount.text || (root.counting ? root.short(0) : '—'))
                                Rectangle {
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    anchors.bottom: dayName.top
                                    anchors.bottomMargin: Metrics.space2
                                    width: parent.width
                                    height: Math.max(0, parent.height - dayName.height - amount.height - 3 * Metrics.space2)
                                    radius: Metrics.radiusSmall
                                    color: Qt.alpha(root.tokens.textStrong, 0.035)
                                    Accessible.ignored: true
                                }
                                PentadText {
                                    id: amount
                                    width: parent.width
                                    anchors.bottom: bar.top
                                    anchors.bottomMargin: Metrics.space1
                                    horizontalAlignment: Text.AlignHCenter
                                    role: 'caption'
                                    solid: true
                                    minimumPixelSize: 10
                                    fontSizeMode: Text.HorizontalFit
                                    color: day.peak ? root.tokens.textStrong : root.tokens.textMuted
                                    text: day.modelData.seconds >= 60 ? root.short(day.modelData.seconds) : day.modelData.seconds > 0 ? root.t('{seconds} s', {
                                        seconds: day.modelData.seconds
                                    }) : ''
                                    wrapMode: Text.NoWrap
                                    Accessible.ignored: true
                                }
                                Rectangle {
                                    id: bar
                                    objectName: 'game-hub-day-bar-' + day.index
                                    anchors.bottom: dayName.top
                                    anchors.bottomMargin: Metrics.space2
                                    width: parent.width
                                    height: Library.dayBarHeight(day.modelData.seconds, root.week.peak, parent.height - dayName.height - amount.height - 3 * Metrics.space2, Metrics.space1)
                                    visible: height > 0
                                    radius: Metrics.radiusSmall
                                    color: day.peak ? root.storyInk : Qt.alpha(root.storyInk, day.index === 6 ? 0.76 : 0.40)
                                    Accessible.ignored: true
                                }
                                Rectangle {
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    anchors.bottom: bar.bottom
                                    width: Math.min(parent.width, Metrics.space3)
                                    height: 1
                                    visible: !bar.visible
                                    color: root.tokens.layerHandle
                                    Accessible.ignored: true
                                }
                                PentadText {
                                    id: dayName
                                    anchors.bottom: parent.bottom
                                    width: parent.width
                                    horizontalAlignment: Text.AlignHCenter
                                    role: 'caption'
                                    solid: true
                                    minimumPixelSize: 10
                                    fontSizeMode: Text.HorizontalFit
                                    font.weight: day.index === 6 ? Font.DemiBold : Font.Normal
                                    color: day.index === 6 ? root.storyInk : root.tokens.textMuted
                                    wrapMode: Text.NoWrap
                                    Accessible.ignored: true
                                    text: day.index === 6 ? root.t('Today') : root.dateOf(day.modelData.day).toLocaleDateString(root.locale, 'ddd')
                                }
                            }
                        }
                    }
                }
            }
            Item {
                id: receipts
                objectName: 'game-hub-session-receipts'
                y: (root.wide ? weekHero.y + weekHero.height : ranked.y + ranked.height) + Metrics.space4
                width: pageBody.storyWidth
                height: receiptsBody.height + 2 * receiptsBody.x
                ContinuousSurface {
                    anchors.fill: parent
                    extent: Metrics.radiusLarge
                    fill: root.tokens.surfaceRaised
                }
                Column {
                    id: receiptsBody
                    x: receipts.width < 380 ? Metrics.space4 : Metrics.space5
                    y: x
                    width: parent.width - 2 * x
                    spacing: Metrics.space4
                    PentadText {
                        width: parent.width
                        role: 'section'
                        solid: true
                        font.weight: Font.DemiBold
                        color: root.tokens.textStrong
                        text: root.t('Sessions & performance')
                    }
                    Grid {
                        id: facts
                        width: parent.width
                        columns: width < 420 ? 1 : 3
                        columnSpacing: Metrics.space3
                        rowSpacing: Metrics.space4
                        Repeater {
                            model: [
                                {
                                    value: root.sessions.count > 0 || root.counting ? String(root.sessions.count) : '—',
                                    label: root.t('Sessions'),
                                    detail: ''
                                },
                                {
                                    value: root.sessions.longest ? root.duration(root.sessions.longest.played) : '—',
                                    label: root.t('Longest session'),
                                    detail: root.sessions.longest ? root.sessions.longest.title : ''
                                },
                                {
                                    value: root.sessions.fps > 0 ? root.t('{fps} FPS', {
                                        fps: root.sessions.fps
                                    }) : '—',
                                    label: root.t('Average frame rate'),
                                    detail: root.sessions.fps > 0 ? '' : root.t('Needs MangoHud')
                                }
                            ]
                            delegate: Column {
                                id: fact
                                required property var modelData
                                width: (facts.width - (facts.columns - 1) * facts.columnSpacing) / facts.columns
                                spacing: Metrics.space1
                                PentadText {
                                    width: parent.width
                                    role: 'caption'
                                    solid: true
                                    text: fact.modelData.label
                                    color: root.tokens.textMuted
                                }
                                PentadText {
                                    width: parent.width
                                    role: 'display'
                                    solid: true
                                    font.weight: Font.Bold
                                    color: root.tokens.textStrong
                                    text: fact.modelData.value
                                    minimumPixelSize: Metrics.textTitle
                                    fontSizeMode: Text.HorizontalFit
                                    elide: Text.ElideRight
                                    wrapMode: Text.NoWrap
                                }
                                PentadText {
                                    width: parent.width
                                    visible: text !== ''
                                    role: 'caption'
                                    color: root.tokens.textMuted
                                    text: fact.modelData.detail
                                    wrapMode: Text.Wrap
                                    maximumLineCount: 2
                                    elide: Text.ElideRight
                                }
                            }
                        }
                    }
                }
            }
            Item {
                id: ranked
                objectName: 'game-hub-ranked-games'
                x: pageBody.detailX
                y: root.wide ? 0 : weekHero.y + weekHero.height + Metrics.space4
                width: pageBody.detailWidth
                height: rankContent.height + 2 * rankContent.x
                ContinuousSurface {
                    anchors.fill: parent
                    extent: Metrics.radiusLarge
                    fill: root.tokens.surfaceRaised
                }
                Column {
                    id: rankContent
                    x: ranked.width < 380 ? Metrics.space4 : Metrics.space5
                    y: x
                    width: parent.width - 2 * x
                    spacing: Metrics.space3
                    PentadText {
                        width: parent.width
                        role: 'section'
                        solid: true
                        font.weight: Font.DemiBold
                        color: root.tokens.textStrong
                        text: root.t('Top games')
                    }
                    PentadText {
                        width: parent.width
                        visible: root.week.top.length === 0
                        role: 'body'
                        color: root.tokens.textMuted
                        text: root.counting ? root.t('Play something and it shows up here.') : root.t('Play time is off in Settings → Games.')
                    }
                    Repeater {
                        model: root.week.top
                        delegate: Item {
                            id: ranking
                            required property var modelData
                            required property int index
                            width: rankContent.width
                            height: index === 0 ? Metrics.space6 * 2 + Metrics.space2 : (rankContent.width < 400 ? Metrics.space6 + Metrics.space5 : Metrics.space6 + Metrics.space3)
                            readonly property bool compact: rankContent.width < 400
                            Accessible.role: Accessible.StaticText
                            Accessible.name: (index + 1) + '. ' + modelData.title + ', ' + root.duration(modelData.seconds) + ', ' + root.t('{percent}% of the time', {
                                percent: root.share(modelData.seconds)
                            })
                            Rectangle {
                                anchors.fill: parent
                                visible: ranking.index === 0
                                radius: Metrics.radiusMedium
                                color: Qt.alpha(root.tokens.accent, 0.11)
                                Accessible.ignored: true
                            }
                            PentadText {
                                id: rankNumber
                                anchors.left: parent.left
                                anchors.leftMargin: Metrics.space2
                                anchors.verticalCenter: parent.verticalCenter
                                width: ranking.index === 0 && !ranking.compact ? Metrics.space6 + Metrics.space3 : Metrics.space5 + Metrics.space1
                                wrapMode: Text.NoWrap
                                horizontalAlignment: Text.AlignHCenter
                                font.pixelSize: ranking.index === 0 && !ranking.compact ? Metrics.textDisplay : Metrics.textSection
                                font.weight: Font.Bold
                                font.features: ({
                                        'tnum': 1
                                    })
                                color: ranking.index === 0 ? root.tokens.accent : root.tokens.textMuted
                                text: String(ranking.index + 1).padStart(2, '0')
                                Accessible.ignored: true
                            }
                            Rectangle {
                                id: art
                                anchors.left: rankNumber.right
                                anchors.leftMargin: Metrics.space2
                                anchors.verticalCenter: parent.verticalCenter
                                width: ranking.index === 0 && !ranking.compact ? Metrics.space6 + Metrics.space5 : Metrics.space6 + Metrics.space2
                                height: width
                                radius: Metrics.radiusSmall
                                color: Qt.alpha(root.tokens.accent, 0.18)
                                clip: true
                                Accessible.ignored: true
                                PentadText {
                                    anchors.centerIn: parent
                                    role: 'title'
                                    font.weight: Font.Bold
                                    color: root.tokens.accent
                                    text: ranking.modelData.title.charAt(0).toLocaleUpperCase()
                                    visible: gameArt.status !== Image.Ready
                                    Accessible.ignored: true
                                }
                                Image {
                                    id: gameArt
                                    anchors.fill: parent
                                    source: root.presented ? root.coverFor(ranking.modelData) : ''
                                    sourceSize: Qt.size(art.width * root.zoom, art.height * root.zoom)
                                    fillMode: Image.PreserveAspectCrop
                                    asynchronous: true
                                    Accessible.ignored: true
                                }
                            }
                            Column {
                                anchors.left: art.right
                                anchors.leftMargin: Metrics.space3
                                anchors.right: parent.right
                                anchors.rightMargin: Metrics.space2
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: Metrics.space1
                                Item {
                                    width: parent.width
                                    height: gameName.height + (ranking.compact ? gameTime.height + Metrics.space1 : 0)
                                    PentadText {
                                        id: gameName
                                        anchors.left: parent.left
                                        anchors.right: parent.right
                                        anchors.rightMargin: ranking.compact ? 0 : gameTime.width + Metrics.space2
                                        role: ranking.index === 0 ? 'title' : 'body'
                                        solid: true
                                        font.weight: Font.DemiBold
                                        color: root.tokens.textStrong
                                        text: ranking.modelData.title
                                        elide: Text.ElideRight
                                        wrapMode: Text.NoWrap
                                        Accessible.ignored: true
                                    }
                                    PentadText {
                                        id: gameTime
                                        x: ranking.compact ? 0 : parent.width - width
                                        y: ranking.compact ? gameName.height + Metrics.space1 : gameName.y + gameName.baselineOffset - baselineOffset
                                        role: 'caption'
                                        solid: true
                                        color: root.tokens.textMuted
                                        text: root.duration(ranking.modelData.seconds)
                                        Accessible.ignored: true
                                    }
                                }
                                Item {
                                    width: parent.width
                                    height: Metrics.space3
                                    Rectangle {
                                        width: Math.max(0, parent.width - shareLabel.width - Metrics.space3)
                                        height: Metrics.space1
                                        anchors.verticalCenter: parent.verticalCenter
                                        radius: height / 2
                                        color: root.tokens.layerWell
                                        Rectangle {
                                            width: parent.width * Math.min(1, root.week.total > 0 ? ranking.modelData.seconds / root.week.total : 0)
                                            height: parent.height
                                            radius: height / 2
                                            color: root.tokens.accent
                                        }
                                    }
                                    PentadText {
                                        id: shareLabel
                                        anchors.right: parent.right
                                        anchors.verticalCenter: parent.verticalCenter
                                        role: 'caption'
                                        solid: true
                                        color: root.tokens.textMuted
                                        text: root.share(ranking.modelData.seconds) + '%'
                                        Accessible.ignored: true
                                    }
                                }
                            }
                        }
                    }
                }
            }
            // ---- the completed week, as a shareable story ----
            Column {
                id: weekBlock
                x: pageBody.detailX
                y: (root.wide ? ranked.y + ranked.height : receipts.y + receipts.height) + Metrics.space4
                width: pageBody.detailWidth
                visible: !!root.recap
                spacing: Metrics.space3
                Item {
                    width: parent.width
                    height: Math.round(width * 9 / 16)
                    GameHubWeekCard {
                        id: weekCard
                        objectName: 'game-hub-week-card'
                        width: 800
                        height: 450
                        scale: parent.width / width
                        transformOrigin: Item.TopLeft
                        recap: root.recap
                        tokens: root.tokens
                        text: root.t
                        plural: typeof root.services.plural === 'function' ? root.services.plural : function (count, one, other) {
                            return (count === 1 ? one : other).replace('{count}', count);
                        }
                        locale: root.locale
                    }
                }
                Flow {
                    width: parent.width
                    spacing: Metrics.space3
                    PentadButton {
                        id: saveWeek
                        objectName: 'game-hub-save-week'
                        iconRasterScale: root.zoom
                        variant: 'primary'
                        leadingIcon: Qt.resolvedUrl('../../assets/icons/material/screenshot/save-symbolic.svg')
                        text: root.weekAction === 'save' && root.weekState === 'saved' ? root.t('Saved to clips') : error ? root.t('Not saved') : root.t('Save picture')
                        pending: root.weekAction === 'save' && root.weekBusy
                        error: root.weekAction === 'save' && root.weekState === 'failed'
                        requestedEnabled: !root.weekBusy
                        Accessible.description: pending ? root.t('Saving…') : error ? root.t('Not saved') : ''
                        onClicked: root.saveCard(null)
                        HubFocusRing {
                            shown: root.focusedItem === saveWeek
                        }
                    }
                    PentadButton {
                        id: phoneWeek
                        objectName: 'game-hub-phone-week'
                        iconRasterScale: root.zoom
                        variant: 'quiet'
                        visible: PhoneLogic.can(root.phone, 'share') || (root.weekAction === 'phone' && root.weekState !== '')
                        leadingIcon: Qt.resolvedUrl('../../assets/icons/material/devices/smartphone-symbolic.svg')
                        text: root.weekState === 'requested' ? root.t('Share requested') : error ? root.t('Not sent') : root.t('To phone')
                        accessibleName: root.phone ? root.t('Send this file to {name}', {
                            name: root.phone.name
                        }) : root.t('To phone')
                        pending: root.weekAction === 'phone' && root.weekBusy
                        error: root.weekAction === 'phone' && (root.weekState === 'failed' || root.weekState === 'not-sent')
                        requestedEnabled: !root.weekBusy && PhoneLogic.can(root.phone, 'share')
                        Accessible.description: pending ? root.t('Sending…') : error ? root.t('Not sent') : root.weekState === 'requested' ? root.t('Share requested') : ''
                        onClicked: root.sendCard()
                        HubFocusRing {
                            shown: root.focusedItem === phoneWeek
                        }
                    }
                }
                Timer {
                    running: root.presented && (root.weekState === 'saved' || root.weekState === 'failed' || root.weekState === 'requested' || root.weekState === 'not-sent')
                    interval: 3000
                    onTriggered: root.weekState = ''
                }
            }
        }
    }
}
