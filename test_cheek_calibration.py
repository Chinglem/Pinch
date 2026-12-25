"""Exercise the PICO calibration UI and mapping without touching user data."""
import json
import os
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


def test_cheeks():
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp, QT_QPA_PLATFORM="offscreen"):
        from pinch_pico import PinchPico, QApplication, mapping
        from capture import guides
        from pinch import GROUPS

        class Window(PinchPico):
            settings_dir=Path(tmp)
            profile=settings_dir/'profile.json'

        app=QApplication.instance() or QApplication([])
        relay=SimpleNamespace(groups=(),frames=[])
        relay.configure_groups=lambda g:setattr(relay,'groups',g)
        old=dict(mapping.samples['咧嘴笑'],MouthSmile_L=.57)
        Window.profile.write_text(json.dumps([{}, {'咧嘴笑':old}]),'utf8')
        win=Window(relay)
        win.timer.stop()
        win.page(1)
        win.show()
        app.processEvents()
        assert win.poses.index('露齿')+1==win.poses.index('咧嘴笑')
        assert win.pose_text('咧嘴笑')[0]=='露齿笑'
        assert '抿嘴' not in win.poses and '抿嘴' not in guides
        assert '抿嘴与卷唇' not in GROUPS and len(win.groups)==14
        assert relay.groups[13:]==(0.,1.)
        assert mapping.reference['抿嘴']==mapping.reference['自然放松']
        rolled=mapping.independent(win.rows['抿嘴'],1.,True)
        assert max(rolled['LipCornerDepressor'+s] for s in 'LR')<.06
        cases=(('左侧鼓腮','L','R'),('右侧鼓腮','R','L'))
        for pose,side,other in cases:
            assert pose not in win.rows
            win.list.setCurrentRow(win.poses.index(pose))
            app.processEvents()
            assert win.sketch.pose==pose and win.heading.text()==pose
            row=dict(win.rows['自然放松'],CheekPuff=.65)
            row['MouthDimple_'+side]=.26
            relay.frames.append((time.monotonic(),row,{}))
            win.record.click()
            assert win.load_data()[1][pose]==row
        win.close()
        win=Window(relay)
        win.timer.stop()
        assert win.rows['咧嘴笑']==old
        for pose,side,other in cases:
            row=win.rows[pose]
            for amount in (.5,1.):
                sample=mapping.between(win.rows['自然放松'],row,amount)
                out=mapping.independent(sample,1.,True)
                assert out['CheekPuff'+side]>.8*amount,(pose,out)
                assert out['CheekPuff'+other]<.05
        both=mapping.independent(win.rows['鼓腮'],1.,True)
        assert min(both['CheekPuff'+s] for s in 'LR')>.8
        win.groups[8][1].setValue(35)
        win.configure()
        assert relay.groups[8]==.35 and relay.groups[13:]==(0.,1.)
        win.close()


if __name__=='__main__':
    test_cheeks()
    print('Single and bilateral cheek calibration OK')
