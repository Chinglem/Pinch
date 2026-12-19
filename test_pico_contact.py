from output_vrcft import contact_weight, mapper, independent
r=mapper.samples['露齿'].copy()
curve=[]
for i in range(101):
 r['JawOpen']=.31+i*.0025
 c=contact_weight(r)
 curve.append((1-c)*(.92*independent(r,.92,True)['JawDrop']+.08*r['JawOpen']))
print('max step',max(abs(a-b) for a,b in zip(curve,curve[1:])),curve[::20])
assert curve[0]==0 and curve[-1]>.2
assert all(-.001<=b-a<.025 for a,b in zip(curve,curve[1:]))

from output_vrcft import SIDE_POSES
for pose in SIDE_POSES:
    if pose not in mapper.samples:continue
    row=mapper.samples[pose]
    output=independent(row,1.,True)
    side='Left' if '左' in pose else 'Right'
    other='Right' if side=='Left' else 'Left'
    assert output['Mouth'+side]>.5 and output['Mouth'+other]<.05
    assert output['JawDrop']<.01 and output['_side_contact']>.99
    if pose.startswith('呲牙'):
        assert min(output['UpperLipRaiser'+s] for s in 'LR')>.45
    else:
        assert max(output['UpperLipRaiser'+s] for s in 'LR')<.25
    opened=independent(dict(row,JawOpen=row['JawOpen']+.25),1.,True)
    assert opened['_side_contact']==0 and opened['JawDrop']>.2
    print(pose,'OK')
