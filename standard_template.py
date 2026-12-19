"""Read-only source calibrations, separate target template and semantic rules."""
from pathlib import Path
import json

root=Path(__file__).resolve().parent
standard=json.loads((root/'templates/standard.json').read_text('utf8'))
combos=json.loads((root/'templates/combos.json').read_text('utf8'))
def load_samples(device):
    if not device.isidentifier():raise ValueError('设备名无效')
    rows={}
    for f in (root/'headset_data'/device).glob('*.json'):
        r=json.loads(f.read_text('utf8'))
        if r['device']!=device or r['pose']!=f.stem:raise ValueError(f.name)
        rows[r['pose']]=r['weights']
    return rows

def ramp(x,a,b):
    u=min(1,max(0,(x-a)/(b-a)))
    return u*u*(3-2*u)

class Contact:
    def __init__(self,samples):
        self.suck_enabled=False
        self.samples=samples
        self.valid=False
        if not all(p in samples for p in ('自然放松','露齿','张嘴一半')):return
        neutral,teeth,opened=[samples[p] for p in ('自然放松','露齿','张嘴一半')]
        self.axes={}
        for name,options in {
            'upper':[('MouthUpperUp_L','MouthUpperUp_R'),('UpperLipRaiserL','UpperLipRaiserR'),('MouthUpperUpLeft','MouthUpperUpRight')],
            'lower':[('MouthLowerDown_L','MouthLowerDown_R'),('LowerLipDepressorL','LowerLipDepressorR'),('MouthLowerDownLeft','MouthLowerDownRight')],
            'jaw':[('JawOpen',),('JawDrop',)],'tongue':[('TongueOut',)]
        }.items():
            keys=next((ks for ks in options if all(k in neutral for k in ks)),None)
            if not keys:continue
            def avg(d):return sum(d[k] for k in keys)/len(keys)
            a=avg(neutral); b=avg(teeth)
            if name=='jaw':a,b=b,avg(opened)
            if name=='tongue':b=avg(samples.get('伸舌',neutral))
            if b-a>.025:self.axes[name]=(keys,a,b-a)
        self.valid='jaw' in self.axes and ('upper' in self.axes or 'lower' in self.axes)
    def __call__(self,row,lip_only=False):
        if not self.valid:return 0.
        def relative(key):
            if key not in self.axes:return 0.
            keys,a,span=self.axes[key]
            return (sum(row[k] for k in keys)/len(keys)-a)/span
        cfg=standard['contact']
        lo=ramp(relative('lower'),*cfg['lower'])
        hi=ramp(relative('upper'),*cfg['upper'])
        lip=max(lo,hi*ramp(relative('lower'),.59,.8)) if 'lower' in self.axes else hi
        near=1-ramp(relative('jaw'),*cfg['near'])
        lat=self.lateral(row)
        if 'lower' in self.axes and lat:
            keys,a,span=self.axes['lower']
            # One lip corner can be raised while the other side stays relaxed.
            peak=(max(row[k] for k in keys)-a)/span
            skew=ramp(peak,.56,.90)*ramp(lat,.10,.26)
            lip=max(lip,skew)
            near=max(near,skew*(1-ramp(relative('jaw'),1.0,2.0)))
        return lip*(1 if lip_only else near)*(1-ramp(relative('tongue'),*cfg['tongue']))

    def lateral(self,row):
        n=self.samples.get('自然放松',{})
        for l,r in [('JawLeft','JawRight'),('JawSidewaysLeft','JawSidewaysRight')]:
            if l in row and r in row:
                return abs((row[r]-row[l])-(n.get(r,0)-n.get(l,0)))
        return 0.

    def suck(self,row):
        if not self.suck_enabled:return 0.
        if 'CheekSuckL' in row:return max(row['CheekSuckL'],row['CheekSuckR'])
        if not all(k in row for k in ('MouthRollLower','MouthRollUpper','MouthPucker','MouthClose','CheekPuff','JawOpen','TongueOut')):return 0.
        def span(k,pose):
            a=self.samples['自然放松'][k]
            return (row[k]-a)/max(.05,self.samples.get(pose,{}).get(k,a)-a)
        lower=span('MouthRollLower','抿嘴')
        upper=span('MouthRollUpper','抿嘴')
        close=span('MouthClose','整张嘴下移')
        pucker=span('MouthPucker','嘟嘴')
        # Both lips tuck inward. Pucker provides supporting evidence only.
        roll=ramp(lower,.16,.42)*ramp(upper,.09,.23)
        seal=ramp(close,.12,.34)*(.72+.28*ramp(pucker,.03,.24))
        press=ramp(upper,.58,.84)*(1-ramp(pucker,.05,.35))
        lateral=abs(row.get('MouthRight',0)-row.get('MouthLeft',0))
        reject=max(press,ramp(lateral,.53,.72),ramp(self.lateral(row),.45,.60),
                   ramp(span('CheekPuff','鼓腮'),.05,.22),
                   ramp(span('JawOpen','张嘴到底'),.52,.72),ramp(row['TongueOut'],.03,.2),
                   ramp(row.get('MouthFunnel',0),.13,.26))
        return min(1.,roll*seal*1.13)*(1-reject)
    def apply(self,row,out):
        t=self(row)
        for key in ('JawDrop','LipsToward'):
            if key in out:out[key]+=(standard['poses']['露齿'][key]-out[key])*t
        if 'MouthLeft' in out and 'JawLeft' in row:
            # Maintain lip movement when showing teeth masks part of the lateral signal.
            dx=(row['JawRight']-row['JawLeft'])-(self.samples['自然放松']['JawRight']-self.samples['自然放松']['JawLeft'])
            for sign,key in ((1,'MouthRight'),(-1,'MouthLeft')):
                if dx*sign>0:
                    floor=min(1,abs(dx)*1.6)
                    out[key]+=t*max(0,floor-out[key])
        if 'CheekSuckL' in out:
            amount=self.suck(row)
            if amount>0:
                pose=combos['poses']['缩脸颊']
                for key in ('CheekSuckL','CheekSuckR','CheekPuffL','CheekPuffR'):
                    if key in out:out[key]+=(pose[key]-out[key])*amount
        return out

class TeethHold:
    """Keep the jaw closed through brief tracking noise. Times are in seconds."""
    def __init__(self,contact):
        self.contact=contact
        self.reset()
    def reset(self):
        self.engaged=False
        self.since=None
        self.last=None
    def update(self,row,out,now):
        c=self.contact
        if not c.valid:return out
        if self.last is not None and now-self.last>.15:self.reset()
        self.last=now
        keys,rest,span=c.axes['jaw']
        opening=(row[keys[0]]-rest)/span
        lip=c(row,lip_only=True)
        if row.get('TongueOut',0)>.16 or opening>=1.7 or c.suck(row)>.5:
            self.reset()
            return out
        if not self.engaged:
            self.engaged=c(row)>.72 or (lip>.88 and opening<.74)
        if not self.engaged:return out
        if opening>1.05 or lip<.52:
            if self.since is None:self.since=now
            if now-self.since>=.055 or (opening>.85 and lip<.2):
                self.reset()
                return out
        else:self.since=None
        out['JawDrop']=0.
        out['LipsToward']=0.
        return out
