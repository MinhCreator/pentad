"""Exercise the real VoiceTyping service with a fake SystemSettings transport.
No Quickshell process, package manager or microphone is launched. The only stub
is the unused recorder Process type so plain Qt can load the service offscreen.
"""
from pathlib import Path
import tempfile
from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

REPO = Path(__file__).resolve().parents[2]
FIXTURE = '''import QtQuick
import qs.services
QtObject {
    id: harness
    property string failure: ""
    property bool passed: false
    property QtObject config: QtObject {
        property var documents: ({interface: {voiceTypingProvider: "auto"}})
        property var writing: ({})
        property string helperPath: "/no-real-helper/pentad-files.py"
        signal commandFinished(string requestId, var reply)
    }
    property QtObject system: QtObject {
        property var config: harness.config
        property bool preview: false
        property bool safeMode: false
        property var reading: ({})
        property int calls: 0
        property int refreshes: 0
        property var requestData: null
        property var callback: null
        property int requestTimeout: 0
        function request(payload, done, timeout) { ++calls; requestData = payload; callback = done; requestTimeout = timeout; }
        function read(operation, apply, fresh) { if (fresh) ++refreshes; }
    }
    property VoiceTyping service: VoiceTyping { system: harness.system }
    function check(ok, message) { if (!ok) throw new Error(message); }
    Component.onCompleted: {
        try {
            service.status = {ok: true, installed: [], install: {voxtype: {method: "repo", package: "voxtype"}, handy: {method: "", reason: "no-aur-helper"}}};
            service.setup("handy", "install");
            check(system.calls === 0, "unsupported provider launched request");
            service.setup("voxtype", "install");
            check(service.actionPending && service.installingApp === "voxtype", "missing pending state");
            check(system.calls === 1 && system.requestTimeout === 950000, "wrong install request/timeout");
            check(system.requestData.operation === "voice-action" && system.requestData.provider === "voxtype" && system.requestData.action === "install", "unexpected payload");
            service.setup("voxtype", "install"); check(system.calls === 1, "duplicate transaction");
            system.callback({ok: true, launched: true});
            check(service.failure === "install-failed" && !service.actionPending && service.notice !== "installed", "launch alone reported installation");
            check(system.refreshes === 1, "no fresh read after failed verification");
            service.setup("voxtype", "install"); system.callback({ok: false, reason: "denied"});
            check(service.failure === "denied" && !service.actionPending, "authorization failure lost");
            service.setup("voxtype", "install"); system.callback({ok: true, installed: true});
            check(service.notice === "installed" && service.failure === "" && service.installingApp === "" && system.refreshes === 3, "verified installation not refreshed");
            service.status = {ok:true, installed:["voxtype"], providers:{voxtype:{state:"daemon-stopped"}}, install:{voxtype:{method:"",reason:"installed"}}};
            service.setup("voxtype", "install"); check(system.calls === 3, "already installed app reinstalled");
            system.safeMode = true;
            service.setup("voxtype", "configure"); check(system.calls === 3, "safe mode started setup");
            passed = true;
        } catch (error) { failure = String(error); }
    }
}'''

with tempfile.TemporaryDirectory(prefix='pentad-voice-service-proof-') as name:
    tmp = Path(name)
    imports = tmp / 'imports'
    imports.mkdir()
    (imports / 'qs').symlink_to(REPO / 'quickshell', target_is_directory=True)
    stub = imports / 'Quickshell/Io'
    stub.mkdir(parents=True)
    (stub / 'qmldir').write_text('module Quickshell.Io\nProcess 1.0 Process.qml\nSplitParser 1.0 SplitParser.qml\n')
    (stub / 'Process.qml').write_text('import QtQuick\nQtObject { property var command; property bool stdinEnabled; property bool running; property var stdout; signal started(); signal exited(int exitCode, int exitStatus); function write(s) { throw new Error("unexpected recorder") } }')
    (stub / 'SplitParser.qml').write_text('import QtQuick\nQtObject { signal read(string line) }')
    app = QGuiApplication([])
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(imports))
    engine.loadData(FIXTURE.encode(), QUrl.fromLocalFile(str(tmp / 'fixture.qml')))
    assert engine.rootObjects(), 'VoiceTyping failed to load'
    harness = engine.rootObjects()[0]
    assert harness.property('passed'), harness.property('failure')
    print('Actual VoiceTyping service: unsupported, busy, duplicate, launcher-only, denied, verified, refresh, installed and safe mode passed')
