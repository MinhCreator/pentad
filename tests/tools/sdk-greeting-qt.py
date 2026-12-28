"""Render only the trusted bundled SDK scaffold in the actual PluginHost; no user plugin IO."""
from pathlib import Path
import sys,json,subprocess
from PySide6.QtCore import Qt,QUrl,QPoint
from PySide6.QtGui import QGuiApplication,QFontDatabase
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
repo=Path(__file__).resolve().parents[2];out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
imports=out/'imports';imports.mkdir(exist_ok=True)
if not (imports/'qs').exists():(imports/'qs').symlink_to(repo/'quickshell',target_is_directory=True)
# Scaffold in fresh scratch. This is the only code the fixture executes, never an arbitrary path.
widget=out/'native-greeting'
subprocess.run([str(repo/'scripts/pentad'),'sdk','init','widget',str(widget),'--id','example.sdk-native','--name','SDK greeting'],check=True,capture_output=True,text=True)
subprocess.run([str(repo/'scripts/pentad'),'sdk','validate',str(widget)],check=True,capture_output=True,text=True)
app=QGuiApplication([]);assert QFontDatabase.addApplicationFont(str(repo/'quickshell/assets/fonts/Geist-Variable.ttf'))>=0
v=QQuickView();v.engine().addImportPath(str(imports));v.setResizeMode(QQuickView.SizeRootObjectToView)
v.setSource(QUrl.fromLocalFile(str(repo/'quickshell/tests/sdk-greeting.qml')))
if v.status()!=QQuickView.Ready:raise RuntimeError([e.toString() for e in v.errors()])
r=v.rootObject();r.setProperty('widgetBase',QUrl.fromLocalFile(str(widget)+'/').toString());r.setProperty('manifestJson',(widget/'manifest.json').read_text());v.resize(374,300);v.show();QTest.qWait(250)
def descend(item,predicate):
 if predicate(item):return item
 for child in item.childItems():
  found=descend(child,predicate)
  if found is not None:return found
 return None
host=descend(v.contentItem(),lambda i:i.objectName()=='sdk-widget-host');assert host and host.property('diagnostic')==''
view=host.property('view');assert view and view.property('waves')==0
button=descend(view,lambda i:i.property('text')=='Wave' and i.property('requestedEnabled') is not None);assert button and button.property('enabled')
point=button.mapToScene(button.boundingRect().center()).toPoint();QTest.mouseClick(v,Qt.LeftButton,Qt.NoModifier,point);QTest.qWait(100);assert view.property('waves')==1
QTest.mouseClick(v,Qt.LeftButton,Qt.NoModifier,point);QTest.qWait(100);assert view.property('waves')==2
QTest.mouseMove(v,QPoint(0,0));QTest.qWait(100);assert v.grabWindow().save(str(out/'sdk-greeting-native.png'))
r.setProperty('previewMode',True);QTest.qWait(100);assert not button.property('enabled');QTest.mouseClick(v,Qt.LeftButton,Qt.NoModifier,point);QTest.qWait(100);assert view.property('waves')==2
print('Trusted SDK scaffold -> actual external PluginHost: two Wave pointer clicks, preview prevents action, no host plugin writes')
v.hide();app.processEvents()
