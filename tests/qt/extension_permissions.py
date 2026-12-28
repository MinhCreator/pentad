"""Isolated native Qt Settings panel with a fake extension host; no service, out-of-process
program, real display, or user profile is accessed. Optional argument: screenshot directory."""
from pathlib import Path
import copy
import json
import os
import sys
import tempfile

from PySide6.QtCore import Qt, QUrl, QObject, Slot, QMetaObject, Q_ARG, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication, QDesktopServices
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest


def main():
    proof = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if proof:
        proof.mkdir(parents=True, exist_ok=True)
    repo = Path(__file__).resolve().parents[2]
    action = 'inspect'
    owner = 'org.example.viewer'
    sample = dict(ownerId=owner, title='File inspector', version='1.0',
                  kind='widget', revision='initial', available=True, reason='',
                  actions=[dict(id=action, title='Inspect selected file', fields=['path'],
                                kinds=['file'], enabled=False)],
                  background=dict(title='Update local index', intervalSeconds=600, enabled=False))
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        for key in ('HOME', 'XDG_RUNTIME_DIR', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME'):
            new = directory / key
            new.mkdir(mode=0o700)
            os.environ[key] = str(new)
        for key in ('DISPLAY', 'WAYLAND_DISPLAY', 'HYPRLAND_INSTANCE_SIGNATURE', 'SWAYSOCK', 'I3SOCK'):
            os.environ.pop(key, None)
        os.environ.update(QT_QPA_PLATFORM='offscreen', QSG_RHI_BACKEND='software',
                          QT_QUICK_BACKEND='software',
                          DBUS_SESSION_BUS_ADDRESS='unix:path=' + str(directory / 'no-session-bus'),
                          DBUS_SYSTEM_BUS_ADDRESS='unix:path=' + str(directory / 'no-system-bus'))
        imports = directory / 'imports'
        imports.mkdir()
        (imports / 'qs').symlink_to(repo / 'quickshell')
        messages = []
        app = QGuiApplication([])

        class LinkSink(QObject):
            def __init__(self):
                super().__init__()
                self.urls = []

            @Slot(QUrl)
            def capture(self, url):
                self.urls.append(url.toString())

        links = LinkSink()
        QDesktopServices.setUrlHandler('https', links, 'capture')
        qInstallMessageHandler(lambda level, context, message: messages.append(message))
        view = QQuickView()
        view.engine().addImportPath(str(imports))
        view.setResizeMode(QQuickView.SizeRootObjectToView)
        view.setSource(QUrl.fromLocalFile(str(Path(__file__).with_name('ExtensionPermissionsFixture.qml'))))
        assert view.status() == QQuickView.Ready, [err.toString() for err in view.errors()]
        view.show()
        root = view.rootObject()

        def descendants(it):
            yield it
            for child in it.childItems():
                yield from descendants(child)

        def find(name):
            it = next((it for it in descendants(root) if it.objectName() == name), None)
            assert it is not None, (name, [x.objectName() for x in descendants(root) if x.objectName()], messages[-25:])
            return it

        def click(name):
            it = find(name)
            assert it.isVisible(), name
            pos = it.mapToScene(it.boundingRect().center()).toPoint()
            assert view.geometry().size().width() > pos.x() >= 0 and view.height() > pos.y() >= 0, (name, pos)
            QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, pos)
            QTest.qWait(45)

        def set_value(key, value):
            assert root.setProperty(key, value), key
            QTest.qWait(45)

        def snapshot(*items):
            set_value('snapshotJson', json.dumps(items))

        def receipt(id, ok, reason=''):
            assert QMetaObject.invokeMethod(root, 'receipt', Qt.DirectConnection, Q_ARG(str, owner),
                                             Q_ARG(str, id), Q_ARG(bool, ok), Q_ARG(str, reason))
            QTest.qWait(45)

        def sent():
            return root.property('sent').toVariant()

        def shot(name):
            if proof:
                QTest.qWait(60)
                assert view.grabWindow().save(str(proof / (name + '.png')))

        try:
            button = f'extension-grant-{owner}-{action}'
            job = f'extension-grant-{owner}-@background'
            click('settings-result-catalog-installedExtensions')
            assert root.property('page') == 'catalog' and root.property('tab') == 'extensions'
            assert not links.urls
            for width in (680, 360):
                view.resize(width, 900)
                snapshot()
                assert find('extensions-empty').isVisible()
                assert root.property('writes') == 0
                shot(f'empty-{width}')
                click('extension-create-guide')
                assert links.urls[-1] == 'https://github.com/maxxxbond/pentad/blob/main/docs/development/create-an-extension.md'
                assert root.property('writes') == 0
                snapshot(copy.deepcopy(sample))
                assert not find(button).property('checked') and not find(job).property('checked')
                assert find(button).isEnabled() and find(job).isEnabled()
                shot(f'permissions-{width}')
                # Pointer intent neither flips a grant optimistically nor starts the other grant.
                click(button)
                assert sent() == [owner, action, True, 'initial']
                assert find(button).property('pending') and not find(button).property('checked')
                assert not find(job).isEnabled()
                receipt('@background', True)
                assert find(button).property('pending'), 'unrelated receipt cannot complete this request'
                updated = copy.deepcopy(sample)
                updated['actions'][0]['enabled'] = True
                snapshot(updated)
                receipt(action, True)
                assert find(button).property('checked') and not find(job).property('checked')
                # Keyboard action on the independent background switch.
                find(job).forceActiveFocus(Qt.TabFocusReason)
                QTest.keyClick(view, Qt.Key_Space)
                assert sent() == [owner, '@background', True, 'initial']
                updated['background']['enabled'] = True
                snapshot(updated)
                receipt('@background', True)
                assert find(job).property('checked') and find(button).property('checked')
                # Failure does not revoke a known good grant until the host commits a change.
                click(button)
                assert sent() == [owner, action, False, 'initial']
                receipt(action, False, 'io')
                assert find(button).property('checked') and not find(button).property('error')
                assert 'Could not save' in find('extensions-status').property('text')
                click(button)
                updated['actions'][0]['enabled'] = False
                snapshot(updated)
                receipt(action, True)
                assert not find(button).property('checked') and find(job).property('checked')
                click(job)
                updated['background']['enabled'] = False
                snapshot(updated)
                receipt('@background', True)
                assert not find(job).property('checked') and not find(button).property('checked')
                # Blocked modes show a reason; the UI dispatches neither grants nor a refresh.
                count, reads = root.property('writes'), root.property('reads')
                for key in ('safe', 'preview'):
                    set_value(key, True)
                    click(button)
                    click('extensions-refresh')
                    assert root.property('writes') == count and root.property('reads') == reads
                    assert not find(button).isEnabled() and find('extensions-status').isVisible()
                    set_value(key, False)
                set_value('hostAvailable', False)
                assert find('extensions-status').property('text') == 'Extension service unavailable'
                assert not find(button).isEnabled()
                set_value('hostAvailable', True)
                click('extensions-refresh')
                assert root.property('reads') == reads + 1
                set_value('stale', True)
                click(button)
                assert not find(button).property('pending') and not find(button).property('checked')
                assert 'not changed' in find('extensions-status').property('text')
                set_value('stale', False)
                updated.update(revision='new-revision', reason='changed')
                snapshot(updated)
                assert 'Review' in find('extension-status-' + owner).property('text')
                assert find(button).isEnabled() and not find(job).property('checked')
                click(button)
                assert sent() == [owner, action, True, 'new-revision']
                receipt(action, False, 'changed')
                for key, val in [('busy', True), ('scanError', 'io')]:
                    set_value(key, val)
                    assert not find(button).isEnabled()
                    set_value(key, False if key == 'busy' else '')
                updated.update(reason='invalid', available=False)
                snapshot(updated)
                assert not find(button).isEnabled()
                assert 'Invalid extension' in find('extension-status-' + owner).property('text')
                set_value('writes', 0)
                print(f'PASS {width}px: explicit action/background on/off, receipt matching, failure, stale, safe/preview, empty, refresh')
            snapshot(sample, dict(sample, ownerId='org.example.other', title='Another extension', kind='extension'))
            shot('two-owners')
            click('extension-owner-' + owner)
            assert find(button).isVisible()
            click('extension-owner-org.example.other')
            assert find('extension-grant-org.example.other-' + action).isVisible()
            assert not any(it.objectName() == button and it.isVisible() for it in descendants(root))
            assert root.property('writes') == 0, 'disclosure alone cannot change a grant'
            problems = [m for m in messages if any(w in m for w in ('ReferenceError', 'TypeError', 'Binding loop', 'Cannot assign', 'Unable to assign'))]
            assert not problems, problems
        finally:
            view.close()
            QDesktopServices.unsetUrlHandler('https')
        del view
        del app


if __name__ == '__main__':
    main()
