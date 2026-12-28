pragma ComponentBehavior: Bound
import QtQuick
import QtQml
import "../services" as Services
import "../logic/config.mjs" as Config

// Isolated Qt fixture: no shell, user files, IPC or system service. A fake revisioned
// Config emits the same completion signals asynchronously, including failures.
QtObject {
    id: harness
    property string catalogJson: '{}'
    property string scenario: ''
    property string failure: ''
    property bool finished: false
    property var initial: null
    property int step: 0
    property var fake: QtObject {
        id: fake
        property var documents: ({ theme: Config.defaults.theme, layout: Config.defaults.layout })
        property var documentStates: ({ theme: {kind: 'ready'}, layout: {kind: 'ready'} })
        property var revisions: ({ theme: 'theme-0', layout: 'layout-0' })
        property var writing: ({})
        property int serial: 0
        property bool failTheme: false
        property bool concurrent: false
        signal commandFinished(string requestId, var result)
        function save(name, value, expectedRevision, meta) {
            const id = 'mock-' + (++serial);
            writing = Object.assign({}, writing, { [name]: true });
            Qt.callLater(function() {
                writing = Object.assign({}, writing, { [name]: false });
                if (expectedRevision !== revisions[name] || (name === 'theme' && failTheme)) {
                    if (concurrent) {
                        documents = Object.assign({}, documents, { layout: Object.assign({}, documents.layout, { barHeight: 34 }) });
                        revisions = Object.assign({}, revisions, { layout: 'concurrent-layout' });
                    }
                    commandFinished(id, {ok: false, reason: 'conflict'});
                    return;
                }
                documents = Object.assign({}, documents, { [name]: JSON.parse(JSON.stringify(value)) });
                revisions = Object.assign({}, revisions, { [name]: id });
                commandFinished(id, {ok: true, revision: id});
            });
            return id;
        }
    }
    property var fakePlugins: QtObject {
        property var catalog: JSON.parse(harness.catalogJson)
    }
    property var fakeServices: QtObject {
        property bool preview: false
        property bool safeMode: false
        property var config: harness.fake
        property var plugins: harness.fakePlugins
        property var settings: ({ layoutEditSession: null })
    }
    property var service: Services.DesktopSetup {
        services: harness.fakeServices
    }
    function check(condition, message) {
        if (condition || failure) return;
        failure = message;
        finished = true;
    }
    function run() {
        initial = JSON.parse(JSON.stringify(fake.documents));
        const result = service.exportFile('Fixture desktop');
        check(result.ok, 'export unavailable: ' + result.reason);
        if (finished) return;
        const file = result.file;
        file.layout.barEdge = 'bottom';
        file.theme.accent = '#AC498B';
        check(service.previewFile(file).ok, 'preview invalid');
        check(fake.serial === 0, 'preview wrote');
        check(service.applyFile(file, false).reason === 'confirmation-required', 'unconfirmed write');
        if (scenario === 'denied') {
            fakeServices.safeMode = true;
            check(service.applyFile(file, true).reason === 'denied', 'safe mode accepted');
            check(fake.serial === 0, 'safe mode wrote');
            finished = true;
            return;
        }
        fake.failTheme = ['compensate', 'partial'].includes(scenario);
        fake.concurrent = scenario === 'partial';
        const receipt = service.applyFile(file, true);
        check(receipt.pending === true, 'not queued: ' + receipt.reason);
        if (!finished) clock.start();
    }
    property Timer clock: Timer {
        interval: 20
        repeat: true
        onTriggered: {
            if (harness.finished) { stop(); return; }
            if (service.busy) return;
            const result = service.receipt;
            if (harness.step === 1) {
                harness.check(result.ok === true && result.reason === 'undone', 'undo failed');
                harness.check(JSON.stringify(fake.documents) === JSON.stringify(harness.initial), 'undo did not restore initial');
                harness.finished = true;
            } else if (harness.scenario === 'success') {
                harness.check(result.ok === true && result.reason === 'applied', 'apply failed: ' + result.reason);
                harness.check(fake.documents.layout.barEdge === 'bottom' && fake.documents.theme.accent === '#AC498B', 'not applied');
                harness.step = 1;
                harness.check(service.undo(true).pending === true, 'undo not queued');
            } else if (harness.scenario === 'stale-undo') {
                harness.check(result.ok === true, 'apply failed');
                fake.revisions = Object.assign({}, fake.revisions, { layout: 'newer' });
                harness.check(service.undo(true).reason === 'conflict', 'stale undo accepted');
                harness.check(fake.documents.layout.barEdge === 'bottom', 'stale undo wrote');
                harness.finished = true;
            } else if (harness.scenario === 'compensate') {
                harness.check(!result.ok && result.reason === 'conflict' && result.partial.length === 0, 'failed write not compensated');
                harness.check(JSON.stringify(fake.documents) === JSON.stringify(harness.initial), 'compensation not exact');
                harness.finished = true;
            } else if (harness.scenario === 'partial') {
                harness.check(!result.ok && result.reason === 'partial', 'partial not surfaced');
                harness.check(fake.documents.layout.barHeight === 34, 'concurrent edit overwritten');
                harness.finished = true;
            }
        }
    }
}
