"""Production Spotlight button → registered SDK example → granted native worker.
Only Quickshell's transport is replaced, under a private HOME with inert sockets.
Run with PySide6: timeout 35 python tests/qt/spotlight_extension_roundtrip.py
"""
from pathlib import Path
import tempfile, os, shutil, subprocess, sys, json
ROOT = Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory() as d:
 p=Path(d); cfg=p/'cfg';run=p/'run';run.mkdir(mode=0o700)
 for k in ('DISPLAY','WAYLAND_DISPLAY','NIRI_SOCKET','SWAYSOCK','HYPRLAND_INSTANCE_SIGNATURE'):os.environ.pop(k,None)
 os.environ.update(HOME=d,XDG_CONFIG_HOME=str(cfg),XDG_DATA_HOME=str(p/'data'),XDG_STATE_HOME=str(p/'state'),XDG_RUNTIME_DIR=str(run),
   QT_QPA_PLATFORM='offscreen',QSG_RHI_BACKEND='software',QT_QUICK_BACKEND='software',DBUS_SESSION_BUS_ADDRESS='unix:path='+str(p/'absent'))
 from PySide6.QtCore import Qt,QUrl,QObject,QPoint,Slot
 from PySide6.QtGui import QGuiApplication
 from PySide6.QtQuick import QQuickView
 from PySide6.QtTest import QTest
 app=QGuiApplication([])
 package=cfg/'pentad/plugins/example.hello';shutil.copytree(ROOT/'packages/widget-api/v1/examples/extension',package)
 services=p/'services';services.mkdir(); imports=p/'imports';imports.mkdir()
 (imports/'qs').symlink_to(ROOT/'quickshell');(p/'logic').symlink_to(ROOT/'quickshell/logic')
 for f in ('Plugins.qml','ExtensionHost.qml'):shutil.copyfile(ROOT/'quickshell/services'/f,services/f)
 q=imports/'Quickshell'
 (q/'Io').mkdir(parents=True)
 (q/'Hyprland').mkdir()
 (q/'Hyprland/qmldir').write_text('module Quickshell.Hyprland\nsingleton Hyprland 1.0 Hyprland.qml\n')
 (q/'Hyprland/Hyprland.qml').write_text('pragma Singleton\nimport QtQml\nQtObject { property string requestSocketPath: "" }')
 (q/'Io/qmldir').write_text('module Quickshell.Io\nSocket 1.0 Socket.qml\nSplitParser 1.0 SplitParser.qml\n')
 (q/'Io/Socket.qml').write_text('import QtQml\nQtObject { property string path; property bool connected; property var parser; signal connectionStateChanged(); signal error(); function write(x) {} function flush() {} }')
 (q/'Io/SplitParser.qml').write_text('import QtQml\nQtObject { property string splitMarker; signal read(string data) }')
 (q/'qmldir').write_text('module Quickshell\nsingleton Quickshell 1.0 Quickshell.qml\nVariants 1.0 Variants.qml\n')
 (q/'Quickshell.qml').write_text('pragma Singleton\nimport QtQml\nQtObject { function env(key) { return ""; } }')
 (q/'Variants.qml').write_text('import QtQml\nQtObject { property var model; property Component delegate }')
 with (q/'Io/qmldir').open('a') as f:f.write('\nFileView 1.0 FileView.qml\n')
 (q/'Io/FileView.qml').write_text("import QtQml\nQtObject { property var path; property bool printErrors; property bool watchChanges; signal loaded(); signal fileChanged(); signal loadFailed(); function reload() {} function text(){return ''} }")
 (services/'SystemRequest.qml').write_text('''import QtQml
QtObject { id: req; property string helperPath; property var payload; property int timeout; property bool running: false
signal finished(string reply)
function signal(n){ if(running) { running=false; finished('{"ok":false,"reason":"cancelled"}'); destroy(); } }
onRunningChanged: if(running) Qt.callLater(()=>{if(req.running){const reply=backend.call(JSON.stringify(req.payload));req.running=false;req.finished(reply);req.destroy()}})
}''')
 (p/'Fixture.qml').write_text('''pragma ComponentBehavior: Bound
import QtQuick
import qs.shell as Shell
import qs.services as Service
import "services" as Native
Rectangle { id: root; color: '#262626'; width: 374; height: 128
  property alias status: local.status;property alias error: local.error
  readonly property string rev: reg.extensions.items[0]?.revision || ''
  Native.Plugins { id: reg; services: ({preview: false,config: {helperPath: '/fixture/pentad-files.py'}}); safeMode:false; pluginsRoot:rootPath }
  QtObject {id:svc;readonly property var plugins:reg;property bool safeMode:false;property bool preview:false
    function text(s,args) { return s.replace('{extension}',args?.extension || ''); } }
  QtObject {id:local;property bool visible:true;property bool pending:false;property bool choosingWindowsFor:false
    property int selectedIndex:0;property string page:'results';property string status:'';property string error:''
    property bool launchProfilesEnabled:false;property var launchLinks:null
    property var session: ({token:()=>({session:1,revision:1}),current:()=>true})
    property var results: [{category:'app',id:'app-notes.desktop',title:'Private notes',preview:{content:'test-private'},actions:[{id:'launch-app',data:{desktopId:'notes.desktop'}}]}]
    property var selectedResult: results[selectedIndex] }
  Service.SpotlightContributions {id:actions; host:local;services:svc}
  Shell.SpotlightContributionStrip {id:strip; x:40;y:40;controller:actions; result:local.selectedResult; resultIndex:0; revealed:true;capacity:2}
  function registerPkg(){return reg.registerManifest(JSON.parse(manifest),pkgUrl,false).ok}
  function grant(){return reg.extensions.setGrant('example.hello','hello',true,rev)}
  function awaitIdle(){return !reg.extensions.busy}
  function buttons(){return strip.offers.length}
}''')
 class Bridge(QObject):
  def __init__(self):super().__init__();self.requests=[];self.replies=[]
  @Slot(str,result=str)
  def call(self,request):
   self.requests.append(json.loads(request));res=subprocess.run([sys.executable,'-B',str(ROOT/'tools/pentad_extensions.py')],input=request,text=True,capture_output=True,timeout=10)
   assert res.returncode==0 and not res.stderr,res.stderr
   self.replies.append(json.loads(res.stdout));return res.stdout
 view=QQuickView();view.engine().addImportPath(str(imports));ctx=view.rootContext();bridge=Bridge();ctx.setContextProperty('backend',bridge)
 ctx.setContextProperty('rootPath',str(package.parent));ctx.setContextProperty('manifest',(package/'manifest.json').read_text())
 ctx.setContextProperty('pkgUrl',package.as_uri()+'/')
 view.setSource(QUrl.fromLocalFile(str(p/'Fixture.qml')));assert view.status()==QQuickView.Ready,view.errors()
 view.show();r=view.rootObject()
 def wait(fn):
  for i in range(175):
   app.processEvents()
   if fn():return
   QTest.qWait(8)
  assert False,(bridge.requests,bridge.replies,r.property('status'),r.property('error'))
 assert r.registerPkg()
 wait(lambda:r.property('rev'))
 assert r.buttons()==0 and all(x['operation']=='list' for x in bridge.requests)
 assert r.grant()
 wait(lambda:r.buttons()==1);QTest.qWait(180);wait(lambda:r.awaitIdle())
 assert all(x['operation']!='run' for x in bridge.requests)
 def found(item):
  if item.objectName()=='spotlight-contribution-extension:example.hello/hello-0':return item
  for c in item.childItems():
   obj=found(c)
   if obj:return obj
 button=found(r);assert button
 def click():
  pos=button.mapToScene(button.boundingRect().center())
  QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,QPoint(round(pos.x()),round(pos.y())))
 click();wait(lambda:r.property('status')=='Completed: Hello extension')
 runs=[x for x in bridge.requests if x['operation']=='run'];assert len(runs)==1 and runs[0]['context']=={'kind':'app'}
 with (package/'worker.py').open('a') as f:f.write('\n# replaced after it was granted\n')
 click();wait(lambda:r.property('error')=='Action failed: Hello extension')
 assert any(z.get('reason') in ('stale','changed','denied') for z in bridge.replies),bridge.replies
 print('PASS: SDK example staged in private HOME -> real Plugins/ExtensionHost discovery -> disabled until exact grant -> real pointer click on production Spotlight strip -> native Python helper and local worker exit 0 -> Completed. Only {kind:app} sent; replacing installed bytes after display was rejected; no normal launcher.')
 view.close()
