"""Exercise PICO blink/wink endpoints, live group settings and native passthrough."""
import json, os, struct, tempfile
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch


def test_eyes():
    from output_vrcft import samples, reference, Mapper
    def eyes(left,right):
        return dict(samples['自然放松'],Openness_L=left,Openness_R=right)
    rows={'自然放松':eyes(.9,.8),'闭双眼':eyes(.08,.12),
          '闭左眼':eyes(.22,.71),'闭右眼':eyes(.59,.16)}
    model=Mapper(reference,rows)
    for pose,expected in [('闭双眼',(1,1)),('闭左眼',(1,0)),('闭右眼',(0,1)),('自然放松',(0,0))]:
        out,_=model.predict(rows[pose])
        assert (out['EyesClosedL'],out['EyesClosedR'])==expected,(pose,out)
    last=0.
    for i in range(101):
        x=i/100
        out,_=model.predict(eyes(x,.8))
        y=x*(1-out['EyesClosedL'])
        assert last<=y<=x and out['EyesClosedR']==0.
        last=y
    for side in 'LR':
        assert model.predict(eyes(0,0))[0]['EyesClosed'+side]==1
    del rows['闭双眼']
    rows['闭左眼']=eyes(.87,.8)
    assert Mapper(reference,rows).predict(eyes(.6,.8))[0]['EyesClosedL']==0


def test_group():
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,LOCALAPPDATA=tmp,QT_QPA_PLATFORM='offscreen'):
        from pinch_pico import PinchPico,QApplication
        from pico_solo import Session
        from pinch import GROUPS
        app=QApplication.instance() or QApplication([])
        relay=SimpleNamespace(mem=bytearray(512),groups=(1.,)*14,frames=[])
        relay.configure_groups=lambda g:Session.configure_groups(relay,g)
        class TestWindow(PinchPico):
            settings_dir=Path(tmp)
            profile=Path(tmp)/'profile.json'
        win=TestWindow(relay)
        win.timer.stop()
        win.page(2)
        assert len(win.groups)==14 and GROUPS[-1]=='闭眼校准'
        toggle,slider=win.groups[-1]
        def gain():
            win.configure()
            return struct.unpack_from('<f',relay.mem,412)[0]
        assert gain()==1. and relay.groups[13]==0.
        slider.setValue(50)
        assert gain()==.5
        toggle.click()
        assert gain()==0. and len(relay.groups)==15
        win.finish_tick()
        assert json.loads((Path(tmp)/'settings.json').read_text('utf8'))['groups']['闭眼校准']==[False,50]
        win.close()
        win=TestWindow(relay)
        win.timer.stop()
        toggle,slider=win.groups[-1]
        assert not toggle.isChecked() and slider.value()==50 and gain()==0.
        win.defaults()
        assert gain()==1.
        win.close()


if __name__=='__main__':
    test_group()
    test_eyes()
    print('Eyelid endpoints, settings, persistence and reset OK')
