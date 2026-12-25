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
        assert [win.nav.button(i).text() for i in range(4)]==['实时','校准','高级设置','使用说明']
        assert win.caption.isHidden() and win.source_label.isHidden()
        assert set(mapping.SIDE_POSES)<=set(win.poses)
        win.page(win.calibration_page)
        win.show()
        app.processEvents()
        win.page(2)
        assert win.group_names[12]=='舌头控制'
        win.page(win.calibration_page)
        pose='嘴角下沉'
        win.list.setCurrentRow(win.poses.index(pose))
        assert win.record.text() in ('立即校准','重新校准')
        assert win.next_record.text()=='校准并切换到下一个'
        frame=dict(mapping.data['samples']['自然放松'],MouthFrown_L=.33,MouthFrown_R=.20)
        button=win.record
        relay.frames.append((time.monotonic(),frame,{}))
        QTest.mousePress(button,Qt.LeftButton)
        assert not win.profile.exists()
        relay.frames.append((time.monotonic(),dict(frame,MouthFrown_L=.03),{}))
        QTest.mouseRelease(button,Qt.LeftButton)
        assert json.loads(win.profile.read_text('utf8'))[1][pose]==frame
        next_pose=win.poses[win.poses.index(pose)+1]
        win.list.setCurrentRow(win.poses.index(next_pose))
        relay.frames.append((time.monotonic(),dict(frame,MouthFrown_L=.24),{}))
        QTest.mousePress(win.next_record,Qt.LeftButton)
        QTest.mouseRelease(win.next_record,Qt.LeftButton)
        assert win.list.currentRow()==win.poses.index(next_pose)+1
        assert next_pose in json.loads(win.profile.read_text('utf8'))[1]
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
        # A partial profile from an earlier version keeps its recorded
        # weights and gains the remaining built-in poses without a reset.
        win.profile.write_text(json.dumps([{}, {pose:frame}]),'utf8')
        loaded=win.load_data()[1]
        assert loaded[pose]==frame and loaded['自然放松']==mapping.data['samples']['自然放松']
        # A saved closed grin takes precedence, then a new capture replaces it.
        grin='咧嘴笑'
        assert win.poses.count(grin)==1 and '呲牙笑' not in win.poses
        assert '露齿' in win.poses and win.pose_text(grin)[0]=='露齿笑'
        legacy=dict(mapping.samples[grin],MouthSmile_L=.72,MouthSmile_R=.73)
        win.profile.write_text(json.dumps([{}, {pose:frame,grin:mapping.samples[grin],'呲牙笑':legacy}]),'utf8')
        saved=win.profile.read_bytes()
        win.data=win.load_data()
        assert win.profile.read_bytes()==saved
        assert win.data[1][grin]==legacy and '呲牙笑' not in win.data[1]
        win.refresh(0)
        win.list.setCurrentRow(win.poses.index(grin))
        sample=dict(mapping.samples['咧嘴笑'],MouthSmile_L=.68,MouthSmile_R=.70)
        relay.frames.append((time.monotonic(),sample,{}))
        button.click()
        loaded=win.load_data()[1]
        assert loaded[grin]==sample and loaded[pose]==frame
        assert '呲牙笑' not in json.loads(win.profile.read_text('utf8'))[1]
        assert mapping.mapper.predict(sample)[1]['mouth'][0]==grin
        from unittest.mock import patch
        from pinch_pico import QMessageBox
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):
            win.restore()
        assert json.loads(win.profile.read_text('utf8'))[1]==mapping.data['samples']
        win.close()
        app.processEvents()


if __name__=='__main__':
    test_calibration()
    print('Single-frame capture, cancellation, stale and incomplete input OK')
