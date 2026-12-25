"""Test the lateral tongue control with isolated single-frame captures."""
import json
import os
import tempfile
import time
from collections import deque
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


def test_tongue():
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,LOCALAPPDATA=tmp,QT_QPA_PLATFORM='offscreen'):
        from pinch_pico import PinchPico,QApplication,mapping
        from PySide6.QtCore import Qt,QPoint
        from PySide6.QtTest import QTest

        class Preview(PinchPico):
            settings_dir=Path(tmp)
            profile=settings_dir/'profile.json'

        app=QApplication.instance() or QApplication([])
        relay=SimpleNamespace(groups=(),configure_groups=lambda g:None,frames=deque(maxlen=3))
        win=Preview(relay)
        win.timer.stop()
        win.page(1)
        win.show()
        app.processEvents()
        def feed(row):
            relay.frames.append((time.monotonic(),row,{}))
        straight=dict(win.rows['伸舌'],MouthLeft=.11,MouthRight=.03,TongueOut=.65)
        win.list.setCurrentRow(win.poses.index('伸舌'))
        feed(straight)
        win.record.click()
        fx=mapping.tongue_x
        assert fx(straight,win.rows)==0
        assert fx(dict(straight,MouthRight=.4),win.rows)==1
        assert fx(dict(straight,MouthLeft=.4),win.rows)==-1
        assert fx(dict(straight,TongueOut=.01,MouthRight=.5),win.rows)==0
        for pose,sign in mapping.TONGUE_SIDES.items():
            k=win.poses.index(pose)
            win.list.setCurrentRow(k)
            side=dict(straight,MouthRight=.03+.025*sign,TongueOut=.16)
            other=dict(straight,MouthRight=.03-.025*sign,TongueOut=.16)
            feed(other)
            feed(side)
            win.update_direction_hint()
            assert '可以校准' in win.direction_hint.text()
            QTest.mousePress(win.record,Qt.LeftButton)
            feed(other)
            QTest.mouseRelease(win.record,Qt.LeftButton)
            assert win.load_data()[1][pose]==side
            assert fx(side,win.rows)==sign
            assert 0<sign*fx(dict(side,MouthRight=.03+.012*sign),win.rows)<1
            saved=win.profile.read_bytes()
            for bad in (other,straight,dict(side,TongueOut=0),dict(TongueOut=.5)):
                feed(bad)
                win.record.click()
                assert win.profile.read_bytes()==saved
            feed(dict(side,TongueOut=.99))
            QTest.mousePress(win.record,Qt.LeftButton)
            QTest.mouseRelease(win.record,Qt.LeftButton,pos=QPoint(-5,-5))
            assert win.profile.read_bytes()==saved
        win.language.setCurrentIndex(1)
        assert win.heading.text()=='Tongue right'
        assert win.direction_hint.isVisible()
        assert set(mapping.TONGUE_SIDES)<=json.loads(win.profile.read_text('utf8'))[1].keys()
        win.close()


if __name__=='__main__':
    test_tongue()
    print('Lateral tongue, independent ranges, single frame, cancellation and reload OK')
