"""Real Qt engine and Plugins.registerManifest -> ExtensionHost -> installed native worker.

Only Quickshell IO is stubbed. All worker subprocesses use the private test HOME; no display,
host files, installed extensions, Wayland session, sockets or external services are used.
Run with a Python environment containing PySide6 (QtQml + QtQuick).
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        os.environ.update(HOME=tmp,XDG_CONFIG_HOME=str(base/"cfg"),XDG_STATE_HOME=str(base/"state"),
                          XDG_RUNTIME_DIR=str(base/"runtime"),QT_QPA_PLATFORM="offscreen",
                          DBUS_SESSION_BUS_ADDRESS="unix:path="+str(base/"absent"),QML_DISABLE_DISK_CACHE="1")
        for key in ("DISPLAY","WAYLAND_DISPLAY","HYPRLAND_INSTANCE_SIGNATURE","SWAYSOCK","NIRI_SOCKET"):
            os.environ.pop(key,None)
        (base/"runtime").mkdir(mode=0o700)
        from PySide6.QtCore import QCoreApplication,QObject,QUrl,Slot,qInstallMessageHandler
        from PySide6.QtQml import QQmlComponent,QQmlEngine
        from PySide6.QtTest import QTest
        app=QCoreApplication([])
        warnings=[]
        qInstallMessageHandler(lambda level,ctx,msg:warnings.append(msg))
        owner="example.hello"
        package=base/"cfg/pentad/plugins"/owner
        shutil.copytree(ROOT/"packages/widget-api/v1/examples/extension",package)
        (base/"services").mkdir()
        for f in ("Plugins.qml","ExtensionHost.qml"):
            shutil.copyfile(ROOT/"quickshell/services"/f,base/"services"/f)
        (base/"logic").symlink_to(ROOT/"quickshell/logic",target_is_directory=True)
        for mod in ("Quickshell","Quickshell/Io"):
            (base/"imports"/mod).mkdir(parents=True,exist_ok=True)
        q=base/"imports/Quickshell"
        (q/"qmldir").write_text("module Quickshell\nsingleton Quickshell 1.0 Quickshell.qml\nVariants 1.0 Variants.qml\n")
        (q/"Quickshell.qml").write_text('pragma Singleton\nimport QtQml\nQtObject { function env(key) { return ""; } }')
        (q/"Variants.qml").write_text("import QtQml\nQtObject { property var model; property Component delegate }")
        (q/"Io/qmldir").write_text("module Quickshell.Io\nFileView 1.0 FileView.qml\n")
        (q/"Io/FileView.qml").write_text("""import QtQml
QtObject { property var path; property bool printErrors; property bool watchChanges
signal loaded(); signal fileChanged(); signal loadFailed(); function reload() {} function text(){return ''} }""")
        (base/"services/SystemRequest.qml").write_text("""import QtQml
QtObject {
    id: self; property string helperPath; property var payload; property int timeout; property bool running: false
    signal finished(string reply)
    function signal(n) { if(running) { running=false; finished('{"ok":false,"reason":"cancelled"}'); destroy(); } }
    onRunningChanged: if (running) Qt.callLater(function() {
        if (!self.running) return;
        const reply = backend.call(JSON.stringify(self.payload));
        self.running=false; self.finished(reply); self.destroy();
    })
}""")
        (base/"fixture.qml").write_text("""import QtQml
import 'services' as Services
QtObject {
    id: root
    property bool safe: false; property bool preview: false
    property var transportServices: ({preview:preview, config:{helperPath:'/fixture/pentad-files.py'}})
    property Services.Plugins registry: Services.Plugins { services:root.transportServices; safeMode:root.safe; pluginsRoot:rootPath }
    readonly property var host: registry.extensions
    property string digest: host.items.length ? host.items[0].revision : ''
    property int delivered: 0
    property Connections listener: Connections { target:root.host
        function onActionFinished(owner,id,ok,reason) { if (ok) root.delivered++; } }
    function registerPackage() { return registry.registerManifest(JSON.parse(manifest), pkgUrl, false).ok; }
    function hiddenFromPlacement() { return registry.entryFor('example.hello','center') === null && Object.keys(registry.catalog).length === 0; }
    function count() { return host.actionsFor('spotlight.result','app').length; }
    function revision() { return host.revision; }
    function refresh() { host.refresh(); }
    function allowAction() { return host.setGrant('example.hello','hello',true,digest); }
    function allowJob() { return host.setGrant('example.hello','@background',true,digest); }
    function denyJob() { return host.setGrant('example.hello','@background',false,digest); }
    function invoke() { return host.invokeAction('example.hello','hello',{kind:'app',desktopId:'unused.desktop',query:'never'},digest); }
    function stale() { return host.invokeAction('example.hello','hello',{kind:'app'},'old'); }
    function scheduled() { return host.wake.running && Object.keys(host.due).length === 1; }
    function tickDue() { let n={}; n['example.hello:'+digest] = Date.now()-1; host.due=n; host.tick(); }
    function registerWidget() { return registry.registerManifest(JSON.parse(widget), 'file:///unused/example.greeting/', false).ok && registry.entryFor('example.greeting','sidebar-right') !== null; }
}""")
        class Bridge(QObject):
            def __init__(self):
                super().__init__();self.requests=[]
            @Slot(str,result=str)
            def call(self,request):
                self.requests.append(json.loads(request))
                proc=subprocess.run([sys.executable,"-B",str(ROOT/"tools/pentad_extensions.py")],input=request,
                                    text=True,capture_output=True,timeout=10)
                assert proc.returncode==0 and not proc.stderr,proc.stderr
                return proc.stdout
        engine=QQmlEngine()
        engine.addImportPath(str(base/"imports"))
        bridge=Bridge()
        ctx=engine.rootContext();ctx.setContextProperty("backend",bridge)
        ctx.setContextProperty("rootPath",str(package.parent))
        ctx.setContextProperty("manifest",(package/"manifest.json").read_text())
        ctx.setContextProperty("widget",(ROOT/"packages/widget-api/v1/examples/greeting/manifest.json").read_text())
        ctx.setContextProperty("pkgUrl",package.as_uri()+"/")
        component=QQmlComponent(engine,QUrl.fromLocalFile(str(base/"fixture.qml")))
        r=component.create()
        assert r,[e.toString() for e in component.errors()]
        def wait(predicate):
            for _ in range(150):
                app.processEvents()
                if predicate(): return
                QTest.qWait(8)
            raise AssertionError((bridge.requests,warnings))
        assert r.registerPackage() and r.hiddenFromPlacement() and r.registerWidget()
        wait(lambda:bool(r.property("digest")))
        generation = r.revision()
        seen = len(bridge.requests)
        r.refresh()
        wait(lambda:len(bridge.requests)>seen)
        assert r.revision() == generation
        assert r.count()==0 and not r.scheduled() and not r.invoke()
        assert all(c["operation"]=="list" for c in bridge.requests)
        assert r.allowAction()
        wait(lambda:r.count()==1)
        assert not r.stale() and r.invoke() and not r.invoke()
        wait(lambda:r.property("delivered")==1)
        runs=lambda:[x for x in bridge.requests if x["operation"]=="run"]
        assert runs()[0]["context"]=={"kind":"app"}
        assert not r.scheduled() and r.allowJob()
        wait(r.scheduled)
        assert len(runs())==1  # approval or relisting did not eagerly execute the heartbeat
        r.tickDue();wait(lambda:len(runs())==2)
        assert runs()[1]["id"]=="@background" and runs()[1]["context"]=={}
        assert r.denyJob();wait(lambda:not r.scheduled())
        r.setProperty("preview",True);app.processEvents()
        assert not r.scheduled() and not r.invoke() and not r.allowAction() and r.count()==0
        r.setProperty("safe",True);r.setProperty("preview",False);app.processEvents()
        assert not r.invoke() and not r.allowJob() and r.count()==0
        assert not [m for m in warnings if ("TypeError" in m or "ReferenceError" in m or "is not a function" in m)],warnings
        print("PASS: native Qt Plugins registration, no placement, normal widget, discovery only, separate grants, projected action, busy/stale denial, delayed tick, revocation, safe mode and preview; native helper under temporary HOME")
        r.deleteLater();app.processEvents()


if __name__=="__main__":
    main()
