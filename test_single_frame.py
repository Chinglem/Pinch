"""Single-frame calibration regression test without a headset or user settings."""
import json
import os
import tempfile
import time
from collections import deque
from pathlib import Path
from types import SimpleNamespace


def test_calibration():
    with tempfile.TemporaryDirectory() as directory:
        os.environ['LOCALAPPDATA']=directory
        os.environ['QT_QPA_PLATFORM']='offscreen'
        from pinch_pico import PinchPico, QApplication, mapping
        from PySide6.QtCore import Qt, QPoint
        from PySide6.QtTest import QTest

        app=QApplication.instance() or QApplication([])
        relay=SimpleNamespace(groups=(),configure_groups=lambda g:None,frames=deque(maxlen=3))
        win=PinchPico(relay)
        win.profile=Path(directory)/'test.json'
        win.timer.stop()
        win.page(2)
        win.show()
        app.processEvents()
        pose='嘴角下沉'
        win.list.setCurrentRow(win.poses.index(pose))
        frame=dict(mapping.data['samples']['自然放松'],MouthFrown_L=.33,MouthFrown_R=.20)
        button=win.record
        relay.frames.append((time.monotonic(),frame,{}))
        QTest.mousePress(button,Qt.LeftButton)
        assert not win.profile.exists()
        relay.frames.append((time.monotonic(),dict(frame,MouthFrown_L=.03),{}))
        QTest.mouseRelease(button,Qt.LeftButton)
        assert json.loads(win.profile.read_text('utf8'))[1][pose]==frame
        saved=win.profile.read_bytes()
        QTest.mousePress(button,Qt.LeftButton)
        QTest.mouseRelease(button,Qt.LeftButton,pos=QPoint(-10,-10))
        assert win.profile.read_bytes()==saved
        relay.frames.append((time.monotonic()-1,dict(frame,MouthFrown_R=0),{}))
        button.click()
        assert win.profile.read_bytes()==saved
        relay.frames.append((time.monotonic(),{'JawOpen':1.},{}))
        button.click()
        assert win.profile.read_bytes()==saved
        win.close()
        app.processEvents()


if __name__=='__main__':
    test_calibration()
    print('Single-frame capture, cancellation, stale and incomplete input OK')
