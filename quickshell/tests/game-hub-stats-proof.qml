import QtQuick
import qs.theme
import qs.features.gamecapture
import "../logic/i18n.mjs" as I18n

// No real services: a fixed, synthetic play history, local temporary export folder and fake phone.
Rectangle {
    id: wrapper
    width: 1280
    height: 720
    color: Theme.tokens.surface
    property string outputDir: ''
    property string scenario: 'populated'
    property string request: ''
    property bool result: false
    property bool counting: true
    property bool weekCardEnabled: true
    property bool phoneReachable: true
    property bool phoneSuccess: true
    property bool light: false
    property string language: 'en'
    property string catalogJson: ''
    readonly property var catalog: language.startsWith('uk') ? I18n.parseCatalog('uk', catalogJson) : I18n.emptyCatalog
    property string artPath: ''
    property int shareCalls: 0
    property int refreshCalls: 0
    property int holds: 0
    property alias weekOpen: fakeGameHub.weekOpen
    property alias presented: stats.presented
    onRequestChanged: result = stats.scrollCommand(request)
    onLightChanged: Theme.config = ({ appearance: light ? 'light' : 'dark', accent: '#648aa6', fontFamily: 'Geist', reducedMotion: true })
    function t(source, args) {
        return I18n.translate(catalog, source, args);
    }
    function at(date,hour,minute) { return new Date(date+'T'+String(hour).padStart(2,'0')+':'+String(minute||0).padStart(2,'0')+':00').getTime(); }
    readonly property var history: ({
       games: {
          'steam-730': { title: 'Counter-Strike 2', days: { '2026-12-07': 5400, '2026-12-08': 3600, '2026-12-10': 5400, '2026-12-13': 7200, '2026-12-14': 3600, '2026-12-15': 4200, '2026-12-17': 10800, '2026-12-01': 21600 } },
          'steam-570': { title: 'Dota 2', days: { '2026-12-09': 3600, '2026-12-12': 7200, '2026-12-13': 1800, '2026-12-14': 2400, '2026-12-16': 5400 } },
          'local-minecraft': { title: 'Minecraft', days: { '2026-12-11': 1800, '2026-12-15': 2400, '2026-12-16': 4800 } }
       },
       recent: [
          { title: 'Counter-Strike 2', played: 5400, ended: wrapper.at('2026-12-07', 23, 10), captures: 2, highlights: 3, fps: 120 },
          { title: 'Dota 2', played: 7200, ended: wrapper.at('2026-12-12', 20), captures: 1, fps: 94 },
          { title: 'Counter-Strike 2', played: 7200, ended: wrapper.at('2026-12-14', 1, 30), captures: 3, fps: 110 },
          { title: 'Counter-Strike 2', played: 3600, ended: wrapper.at('2026-12-16', 21), captures: 1, fps: 128 },
          { title: 'Minecraft', played: 4800, ended: wrapper.at('2026-12-16', 22), captures: 1, fps: 136 }
       ]
    })
    readonly property var crowdedHistory: ({ games: Object.assign({}, history.games, {
        extra: { title: 'A deliberately long title to exercise the ranked game layout with more than one line worth of text', days: { '2026-12-16': 4200 } },
        another: { title: 'Another game', days: { '2026-12-16': 1200 } }
    }), recent: [] })
    QtObject {
        id: fakeGameHub
        property var playTime: wrapper.scenario === 'empty' ? ({games: {}, recent: []}) : wrapper.scenario === 'many' ? wrapper.crowdedHistory : wrapper.history
        property var settings: ({weekCard: wrapper.weekCardEnabled})
        property bool weekOpen: false
    }
    QtObject {
        id: fakeReplay
        property string directory: wrapper.outputDir
        function refreshCaptures() { ++wrapper.refreshCalls; }
    }
    QtObject { id: fakeGameMode; property var settings: ({playTime: wrapper.counting}) }
    QtObject {
        id: fakePhone
        property var primary: ({ id: 'fixture-phone', name: 'Fixture phone', reachable: wrapper.phoneReachable, actions: ['share'] })
        property var state: ({ devices: [primary] })
        function acquire(owner) { wrapper.holds = 1; }
        function release(owner) { wrapper.holds = 0; }
        function share(id, files, done) {
            if (id === primary.id && files.length === 1 && files[0].startsWith('file://')) ++wrapper.shareCalls;
            Qt.callLater(function() { done({ok: wrapper.phoneSuccess}); });
        }
    }
    GameHubStats {
        id: stats
        objectName: 'stats'
        anchors.fill: parent
        anchors.margins: Math.min(24, wrapper.width * 0.045)
        presented: true
        today: '2026-12-17'
        library: wrapper.artPath ? [{ key: 'steam-730', title: 'Counter-Strike 2', cover: wrapper.artPath }] : []
        services: ({ gameHub: fakeGameHub, instantReplay: fakeReplay, gameMode: fakeGameMode, phone: fakePhone, text: wrapper.t,
                    i18n: { locale: Qt.locale(wrapper.language) },
                    plural: function(count,one,other){return I18n.plural(wrapper.catalog, count, one, other);} })
    }
}
