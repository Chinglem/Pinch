from capture import guides,analyze
from statistics import median
from standard_template import Contact,ramp
base='自然放松'
def region(k):
    k=k.lower()
    if k.startswith(('eyeslook','eyelook','gaze')):return 'gaze'
    if k.startswith('brow') or 'brow' in k:return 'brow'
    if k.startswith(('eye','lid','upperlid','openness')):return 'eyes'
    return 'mouth'
def summarize(p,frames):
    rows=[];aliases={}
    for t,d,_ in frames:
        row={}
        for k,v in d.items():
            alias=k.replace('EyesClosed','EyeClosed').replace('LidTightener','EyeSquint').replace('UpperLidRaiser','EyeWide').replace('InnerBrow','BrowInner').replace('OuterBrow','BrowOuter').replace('LowerLip','LipLower').replace('UpperLip','LipUpper')
            aliases[k]=alias
            if region(k)!='gaze':row[alias]=(t,v)
        rows.append((t,row))
    clean,score,n,drop=analyze(p,rows)
    return score,n,drop,{k:clean[aliases[k]] if aliases[k] in clean else median(d[k] for _,d,_ in frames) for k in frames[0][1]}
class Mapper:
    def __init__(self,ref,src):
        self.contact=Contact(src)
        self.samples=src
        self.ref=ref[base];self.src=src[base];self.parts=[]
        self.furrow_target=ref.get('皱眉',{})
        self.grin_axes={}
        teeth=src.get('露齿')
        grin=src.get('咧嘴笑')
        if teeth and grin and 'MouthSmile_L' in self.src:
            self.closed_jaw=max(teeth['JawOpen'],grin['JawOpen'])
            self.lower_span=min(self.lower_delta(teeth),self.lower_delta(grin))
            for side in 'LR':
                k='MouthSmile_'+side
                span=grin[k]-teeth[k]
                if span>.05:
                    self.grin_axes[k]=(teeth[k],max(.06,.68*span))
        self.eye_close_axes={}
        for side,wink in (('L','闭左眼'),('R','闭右眼')):
            key='Openness_'+side
            rest=self.src.get(key)
            if rest is None:continue
            # The less complete of a wink and a blink must still reach zero.
            closed=[src[p][key] for p in (wink,'闭双眼') if p in src and key in src[p]
                    and 0.<=src[p][key]<=rest-.10]
            if closed:
                # Do not amplify normal narrowing of the open eye during a wink.
                opposite='闭右眼' if side=='L' else '闭左眼'
                open_eye=src.get(opposite,{}).get(key,rest)
                if max(closed)+.10<open_eye<rest:rest=open_eye
                self.eye_close_axes[side]=(key,rest,max(closed))
        self.frown_axes=[]
        frown=src.get('嘴角下沉',{})
        opened=src.get('张嘴到底',{})
        for side in 'LR':
            key='MouthFrown_'+side
            if key not in frown or key not in self.src:continue
            rest=self.src[key]
            span=frown[key]-rest
            if span<.06:continue
            # Opening the jaw alone can raise PICO's frown readings.
            bias=min(.13,max(0.,opened.get(key,rest)-rest))
            self.frown_axes.append((side,key,rest,span,bias))
        self.furrow_axes=[]
        for group in ('eyes','brow','mouth'):
            poses=[p for p in guides if p!=base and p in ref and p in src and
                   (group=='eyes' and (p.startswith('闭') or p in ('睁大眼','轻微微笑','大笑','咧嘴笑')) or
                    group=='brow' and p in ('抬眉','皱眉') or
                    group=='mouth' and not p.startswith('闭') and p not in ('睁大眼','抬眉','皱眉'))]
            # An internal neutral target absorbs rolled lips without driving any shapes.
            if group=='mouth' and '抿嘴' in src and '抿嘴' in ref:
                poses.append('抿嘴')
            keys=[k for k in self.src if region(k)==group]
            targets=[k for k in self.ref if region(k)==group]
            anchors=[]
            for p in poses:
                x=[src[p][k]-self.src[k] for k in keys]
                norm=sum(v*v for v in x)
                if p=='皱眉' and all(k in keys for k in ('BrowDown_L','BrowDown_R')):
                    self.furrow_axes=[('BrowDown_'+s, self.src['BrowDown_'+s],
                                       src[p]['BrowDown_'+s]-self.src['BrowDown_'+s])
                                      for s in 'LR']
                if norm<.0025:continue
                anchors.append((p,x,norm,{k:ref[p][k]-self.ref[k] for k in targets}))
            self.parts.append((group,keys,anchors))
    def predict(self,row,apply_contact=True,pose_weights=None):
        out=self.ref.copy();active={}
        for group,keys,anchors in self.parts:
            x=[row[k]-self.src[k] for k in keys]
            size=sum(v*v for v in x)
            if size<.0004:continue
            votes=[]
            for p,a,n,delta in anchors:
                t=max(0,min(1,sum(i*j for i,j in zip(x,a))/n))
                if not t:continue
                err=sum((i-t*j)**2 for i,j in zip(x,a))/size
                weight=(1-err)**2/(1e-6+err)**2
                votes.append((weight,p,t,delta))
            if not votes:continue
            total=sum(v[0] for v in votes)
            if total<.01:continue
            _,p,t,_=max(votes,key=lambda v:v[0])
            if t <= .05:continue
            gain=min(1.,(t-.05)/.05)
            active[group]=(p,t)
            for w,pose,amount,d in votes:
                fraction=gain*w/total*amount
                if group=='mouth' and pose_weights is not None:
                    pose_weights[pose]=fraction
                for k,v in d.items():out[k]+=fraction*v
        if self.furrow_axes:
            self.apply_furrow(row,out,active)
        if 'EyeWide_L' in self.src and 'UpperLidRaiserL' in out:
            self.restore_detail(row,out)
        self.restore_eye_closure(row,out)
        if self.furrow_axes:
            self.restore_furrow_targets(row,out)
        if apply_contact:self.contact.apply(row,out)
        return {k:max(0,min(1,v)) for k,v in out.items()},active

    def apply_furrow(self,row,out,active):
        # Direct per-side BrowDown remap from the relaxed baseline.
        levels=[]
        for key,rest,span in self.furrow_axes:
            levels.append(ramp(row.get(key,rest)-rest,.015,max(.10,span)))
        amount=max(levels)
        active['brow']=('皱眉',amount)
        pose=self.furrow_target
        for key in ('BrowLowererL','BrowLowererR','BrowPinchL','BrowPinchR'):
            if key in out and key in pose:
                out[key]=self.ref[key]+amount*(pose[key]-self.ref[key])

    def restore_furrow_targets(self,row,out):
        # Apply after generic eye and mouth corrections as well.
        amount=0.
        for key,rest,span in self.furrow_axes:
            amount=max(amount,ramp(row.get(key,rest)-rest,.015,max(.10,span)))
        pose=self.furrow_target
        for key in ('BrowLowererL','BrowLowererR','BrowPinchL','BrowPinchR'):
            if key in out and key in pose:
                out[key]=self.ref[key]+amount*(pose[key]-self.ref[key])

    def restore_eye_closure(self,row,out):
        # Scale native openness, preserving gaze and the open end of each eye.
        # For input x, map [closed, rest] to [0, rest] linearly.
        for side in 'LR':
            amount=0.
            if side in self.eye_close_axes:
                key,rest,closed=self.eye_close_axes[side]
                x=row.get(key,rest)
                if x<=closed:amount=1.
                elif x<rest:amount=closed*(rest-x)/(x*(rest-closed))
            out['EyesClosed'+side]=max(0.,min(1.,amount))

    def lower_delta(self,row):
        return sum(row['MouthLowerDown_'+s]-self.src['MouthLowerDown_'+s] for s in 'LR')/2

    def grin_blend(self,row):
        if not self.grin_axes or self.lower_span<=.07:return 0.
        # Ease back to the original response for open jaws, side poses and tongue.
        shift=abs((row['MouthRight']-row['MouthLeft'])-(self.src['MouthRight']-self.src['MouthLeft']))
        return (ramp(self.lower_delta(row),.04,self.lower_span)
                *(1-ramp(row['JawOpen']-self.closed_jaw,.04,.25))
                *(1-ramp(self.contact.lateral(row),.135,.18))
                *(1-ramp(shift,.14,.30))
                *(1-ramp(row.get('TongueOut',0.),.04,.20)))

    def restore_detail(self,row,out):
        def sat(x):return max(0.,min(1.,x))
        def delta(k):return row[k]-self.src[k]
        # Use both eyes to compensate for different gains under the headset.
        widths=[]
        for side in 'LR':
            k='EyeWide_'+side
            span=self.samples.get('睁大眼',{}).get(k,.24)-self.src[k]
            widths.append(sat((delta(k)-.023)/max(.075,span-.023)))
        for i,side in enumerate('LR'):
            open_gate=sat((.25-row['EyeBlink_'+side])/.15)
            wide=(.65*widths[i]+.35*widths[1-i])*open_gate*(1-.65*sat((delta('BrowInnerUp')-.25)/.3))
            k='UpperLidRaiser'+side
            out[k]=max(out[k],wide)
            out['LidTightener'+side]*=1-wide
            out['EyesClosed'+side]*=1-wide
        # Keep smiling through changes in jaw position. Reject rolled lips and bare teeth.
        dimples=sum(delta('MouthDimple_'+s) for s in 'LR')/2
        support=sat((dimples-.01)/.10)
        roll=sat((row['MouthRollLower']-.45)/.25)
        # Dimple can fall as a toothy smile gets stronger. When the lips
        # part, measure each corner against the wearer's bare-teeth pose.
        lip=self.grin_blend(row)
        jaw_smile=0.
        for side in 'LR':
            k='MouthSmile_'+side
            span=max(.15,self.samples.get('大笑',{}).get(k,.45)-self.src[k])
            x=sat((delta(k)-.018)/(span-.018))
            pull=(.68*x+.34*min(1,x*5))*(1-roll)
            # Keep the existing jaw and lip response independent of the new gain.
            jaw_smile=max(jaw_smile,pull*(.04+.96*support))
            corner_support=support
            if lip and k in self.grin_axes:
                rest,span=self.grin_axes[k]
                raised=ramp(row[k]-rest,.015,span)
                corner_support+=lip*(raised-support)
            key='LipCornerPuller'+side
            # A rolled lip can still match the stronger closed-grin template.
            # Fade that template's corner lift along with the sensor gain.
            out[key]=max(out[key]*(1-lip*roll),pull*(.04+.96*corner_support))
        opening=sat((delta('JawOpen')-.02)/.59)
        free=sat((.5-row['MouthClose'])/.23)
        strength=sat(jaw_smile/.48)*free
        out['JawDrop']=max(out['JawDrop'],opening*strength)
        out['LipsToward']*=1-.88*strength
        if len(self.frown_axes)==2:
            self.restore_frown(row,out)

    def restore_frown(self,row,out):
        # Read each side independently even when a different mouth pose wins.
        jaw_span=self.samples.get('张嘴到底',self.src)['JawOpen']-self.src['JawOpen']
        opening=max(0.,min(1.,(row['JawOpen']-self.src['JawOpen'])/max(.25,jaw_span)))
        levels=[]
        for side,key,rest,span,bias in self.frown_axes:
            excess=row[key]-rest-bias*opening
            levels.append(ramp(excess,.025,span))
        # A pucker or a sideways mouth can raise just one corner sensor.
        # Limit the added gain to coordinated downward motion.
        support=ramp(min(levels),.02,.32)
        smile=sum(row['MouthSmile_'+s]-self.src['MouthSmile_'+s] for s in 'LR')/2
        support*=1-ramp(smile,.055,.17)
        support*=1-ramp(row['MouthRollLower'],.48,.76)
        if not support:return
        for (side,*_),level in zip(self.frown_axes,levels):
            down='LipCornerDepressor'+side
            up='LipCornerPuller'+side
            amount=level*support
            out[down]=max(out[down],amount)
            out[up]*=1-amount
