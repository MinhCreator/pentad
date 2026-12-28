"""Load the production DesktopSetup QML in Qt with a fake CAS Config, no shell."""
from pathlib import Path
import json
import sys
import time

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine

root = Path(__file__).resolve().parents[2]
catalog = {}
for path in (root / "quickshell/widgets").glob("*/manifest.json"):
    manifest = json.loads(path.read_text())
    catalog[manifest["id"]] = {"manifest": manifest, "builtin": True}
app = QGuiApplication([])
engine = QQmlEngine()
component = QQmlComponent(engine, QUrl.fromLocalFile(str(root / "quickshell/tests/desktop-setup.qml")))
if component.isError():
    raise RuntimeError([error.toString() for error in component.errors()])
for scenario in ["success", "denied", "stale-undo", "compensate", "partial"]:
    obj = component.create()
    if obj is None:
        raise RuntimeError([error.toString() for error in component.errors()])
    obj.setProperty("catalogJson", json.dumps(catalog))
    obj.setProperty("scenario", scenario)
    obj.run()
    deadline = time.monotonic() + 4
    while not obj.property("finished") and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.005)
    assert obj.property("finished"), f"{scenario} timed out"
    assert not obj.property("failure"), f"{scenario}: {obj.property('failure')}"
    print(scenario + ": passed")
    obj.deleteLater()
    app.processEvents()
