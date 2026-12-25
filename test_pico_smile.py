"""PICO smile regression cases with synthetic inputs and no headset."""
from output_vrcft import reference, samples
from template_map import Mapper


def pose(smile, dimple, lower, upper=0., jaw=0.):
    row=dict(samples['自然放松'], JawOpen=jaw, MouthRollLower=0., TongueOut=0.)
    for side in 'LR':
        row['MouthSmile_'+side]=smile
        row['MouthDimple_'+side]=dimple
        row['MouthLowerDown_'+side]=lower
        row['MouthUpperUp_'+side]=upper
    return row


def profile():
    return {'自然放松':pose(0.,0.,0.), '露齿':pose(.20,.14,.72,.39),
            '咧嘴笑':pose(.61,.037,.45,.05,.024), '大笑':pose(.65,.006,.36,.21,.42),
            '轻微微笑':pose(.41,.15,0.), '张嘴一半':pose(0.,0.,0.,jaw=.30)}


def test_toothy_smile():
    rows=profile()
    model=Mapper(reference,rows)
    frames=[pose(.59,.14,.53,.15),pose(.62,.094,.56,.13),
            pose(.64,.064,.57,.15),pose(.65,.041,.56,.12),pose(.65,0.,.56,.12)]
    outputs=[model.predict(row)[0] for row in frames]
    for side in 'LR':
        values=[out['LipCornerPuller'+side] for out in outputs]
        assert min(values)>.85 and values==sorted(values),values
        assert min(out['LowerLipDepressor'+side] for out in outputs)>.2
    for name in ('露齿','自然放松','张嘴一半'):
        out,_=model.predict(rows[name])
        assert max(out['LipCornerPuller'+s] for s in 'LR')<.05,name
    out,_=model.predict(rows['轻微微笑'])
    assert min(out['LipCornerPuller'+s] for s in 'LR')>.65
    # The teeth template may still dominate while one corner lifts.
    out,_=model.predict(dict(rows['露齿'],MouthSmile_L=.61,MouthDimple_L=0.,MouthDimple_R=0.))
    assert out['LipCornerPullerL']>.85 and out['LipCornerPullerR']<.15


def test_single_grin():
    rows=profile()
    from pinch_osc import POSES
    assert '呲牙笑' not in reference and '呲牙笑' not in POSES
    assert POSES.count('咧嘴笑')==1
    assert reference['咧嘴笑']['JawDrop']==reference['咧嘴笑']['LipsToward']==0.
    model=Mapper(reference,rows)
    out,active=model.predict(rows['咧嘴笑'])
    assert active['mouth'][0]=='咧嘴笑'
    assert min(out['LipCornerPuller'+s] for s in 'LR')>.85
    assert out['JawDrop']<.01 and out['LipsToward']<.01
    rows['咧嘴笑']=pose(.20,0.,.66,.32)
    fallback=Mapper(reference,rows)
    assert not fallback.grin_axes
    out,active=fallback.predict(rows['露齿'])
    assert active['mouth'][0]=='露齿'
    assert all(0.<=value<=1. for value in out.values())


def test_other_poses():
    model=Mapper(reference,profile())
    row=pose(.61,0.,.50)
    assert model.grin_blend(row)==1.
    for changes in (dict(JawOpen=.42),dict(TongueOut=.30),
                    dict(MouthLeft=.8),dict(JawRight=.6)):
        assert model.grin_blend(row | changes)==0.
    rolled,_=model.predict(dict(row,MouthRollLower=.8))
    assert max(rolled['LipCornerPuller'+s] for s in 'LR')<.5


if __name__=='__main__':
    test_toothy_smile()
    test_single_grin()
    test_other_poses()
    print('PICO toothy smile OK')
