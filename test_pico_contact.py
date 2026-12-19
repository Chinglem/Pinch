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
