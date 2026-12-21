"""Exercise the settings page without a headset or a real user profile."""
import json
import os
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
from unittest.mock import patch


def test_language():
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp, QT_QPA_PLATFORM='offscreen'):
        from pinch_pico import PinchPico, QApplication, STYLE
        from PySide6.QtWidgets import QLabel, QPushButton
        from localization import POSES_EN
        from capture import guides

        class TestWindow(PinchPico):
            settings_dir = Path(tmp)
            profile = Path(tmp)/'profile.json'

        assert set(POSES_EN) == set(guides)
        app = QApplication.instance() or QApplication([])
        app.setStyle('Fusion')
        app.setStyleSheet(STYLE)
        relay = SimpleNamespace(groups=(), configure_groups=lambda g:None, frames=[],
                                row={}, endpoint=(None,None,{},False,'正在检测 VRChat'), send=True)
        win = TestWindow(relay)
        win.timer.stop()
        win.show()
        win.page(4)
        win.list.setCurrentRow(3)
        win.pause.click()
        win.master.setValue(74)
        win.osc_fields['input'][1].setValue(17121)
        win.osc_fields['output'][1].setValue(17121)
        win.language.setCurrentIndex(1)
        win.tick()
        assert any(label.text() == '74%' for label in win.findChildren(QLabel))
        assert win.pause.text() == 'Resume output' and win.master.value() == 74
        assert win.list.currentRow() == 3 and win.heading.text() == POSES_EN[win.poses[3]][0]
        for i in range(win.stack.count()):
            win.page(i)
            app.processEvents()
            for w in win.findChildren(QLabel) + win.findChildren(QPushButton):
                if w.isVisible():
                    assert not re.search('[一-龥]', w.text()), w.text()
        save = next(b for b in win.findChildren(QPushButton) if b.text() == 'Save')
        save.click()
        assert 'conflicting' in win.note.text() and not (Path(tmp)/'osc.json').exists()
        win.osc_fields['output'][1].setValue(17122)
        save.click()
        assert json.loads((Path(tmp)/'osc.json').read_text())['input_port'] == 17121
        win.close()
        win = TestWindow(relay)
        win.timer.stop()
        assert win.nav.button(4).text() == 'Settings'
        assert win.osc_fields['output'][1].value() == 17122
        win.language.setCurrentIndex(0)
        assert win.nav.button(4).text() == '设置' and win.master.value() == 74
        assert win.osc_fields['input'][1].specialValueText() == '自动'
        win.close()


if __name__ == '__main__':
    test_language()
    print('Language switching and saved ports OK')
