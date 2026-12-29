import json,math,struct,time
from pathlib import Path
from template_map import Mapper,region
from headset import names
from standard_template import ramp,standard,combos,load_samples,TeethHold
from speech import Speech
reference=standard['poses'].copy()
# The fitted template carries a lowered-brow offset even in its neutral pose.
# Remove that shared offset so relaxed tracking starts with relaxed brows while
# preserving each expression's brow movement relative to neutral.
for side in 'LR':
    key='BrowLowerer'+side
    neutral=reference['自然放松'].get(key,0.)
    for pose in reference.values():
        if key in pose:pose[key]=max(0.,pose[key]-neutral)
# Retain the negative example to prevent lip rolls from triggering a frown.
reference['抿嘴']=reference['自然放松'].copy()
# Use one closed grin for the mouth and retain the original smile's eye targets.
reference['咧嘴笑']={k:combos['poses']['呲牙笑'][k] if region(k)=='mouth' else v
                 for k,v in reference['咧嘴笑'].items()}
unhappy=reference['自然放松'].copy()
for side in 'LR':
    unhappy['LipCornerDepressor'+side]=.58
    unhappy['LowerLipDepressor'+side]=.08
reference['嘴角下沉']=unhappy
for pose,side in (('左侧鼓腮','L'),('右侧鼓腮','R')):
    target=reference['自然放松'].copy()
    target['CheekPuff'+side]=standard['poses']['鼓腮']['CheekPuff'+side]
    reference[pose]=target
SIDE_POSES=('嘴向左','嘴向右','呲牙向左歪嘴','呲牙向右歪嘴')
for pose in SIDE_POSES:
    target=(combos['poses'] if pose.startswith('呲牙') else standard['poses'])[pose]
    reference[pose]=dict(target,JawDrop=0.,LipsToward=0.)

# Only the packaged preset is shared. User overrides stay in LOCALAPPDATA.
preset_file=Path(__file__).resolve().parent/'templates/shen-preset.json'
preset=json.loads(preset_file.read_text('utf8')) if preset_file.is_file() else {}
samples=load_samples('PICOSpacePro')
for pose,weights in preset.get('poses',{}).items():
    if pose in reference:
        samples[pose]={**samples.get(pose,samples['自然放松']),**weights}
data=dict(reference=reference,samples=samples)
mapper=Mapper(data['reference'],data['samples'])
teeth_contact=mapper.contact
TONGUE_SIDES={'舌头向左':-1,'舌头向右':1}

def tongue_offset(row, rows):
    base=rows.get('伸舌') or rows['自然放松']
    if base['TongueOut']<=.06:base=rows['自然放松']
    return (row['MouthRight']-row['MouthLeft'])-(base['MouthRight']-base['MouthLeft'])

def tongue_hint(pose, row, rows):
    if row.get('TongueOut',0)<.10:return '请稍微伸出舌头'
    amount=TONGUE_SIDES[pose]*tongue_offset(row,rows)
    if amount<-.018:return '方向相反，请换到另一侧'
    if amount<.018:return '请让嘴角跟着舌尖稍微移动'
    return ''

def tongue_x(row, rows):
    if row.get('TongueOut',0)<=.06:return 0.
    x=tongue_offset(row,rows)
    pose='舌头向左' if x<0 else '舌头向右'
    anchor=rows.get(pose)
    # Recheck saved side samples if the user recalibrates straight extension.
    if anchor and not tongue_hint(pose,anchor,rows):
        span=abs(tongue_offset(anchor,rows))
        dead=min(.045,max(.006,span*.18))
        extension=min(.38,anchor['TongueOut'])
    else:
        dead,span,extension=.035,.21,.38
    return TONGUE_SIDES[pose]*ramp(row['TongueOut'],.06,extension)*ramp(abs(x),dead,span)
def smile_weight(row):
    # Measure both corners relative to the user's relaxed face and grin.
    def corners(r):return (r['MouthSmile_L']+r['MouthSmile_R'])/2
    base=corners(mapper.src)
    span=max(.16,corners(mapper.samples['咧嘴笑'])-base)
    return ramp((corners(row)-base)/span,.16,.62)*(1-ramp(row['TongueOut'],.04,.2))

def independent(row,mix,continuous=False):
    model=mapper
    pose_weights={}
    w,_=model.predict(row,apply_contact=False,pose_weights=pose_weights)
    src=model.src
    def unit(x):return min(1,max(0,x))
    jaw=unit((row['JawOpen']-src['JawOpen'])/max(.2,mapper.samples['张嘴到底']['JawOpen']-src['JawOpen']))
    tongue=unit((row['TongueOut']-src['TongueOut'])/.98)
    # Keep continuous jaw motion even when a tongue pose dominates the template.
    # Horizontal motion is independent of the pose classifier, even at 100% mix.
    def lateral(prefix,dead,leftspan,rightspan):
        def diff(d):return d[prefix+'Right']-d[prefix+'Left']
        x=diff(row)-diff(src)
        return math.copysign(unit((abs(x)-dead)/((rightspan if x>0 else leftspan)-dead)),x)
    j=lateral('Jaw',.045,.55,.42)
    m=lateral('Mouth',.07,.69,.78)
    side=unit((max(abs(j),abs(m))-.11)/.32)
    w['JawSidewaysLeft'],w['JawSidewaysRight']=max(-j,0),max(j,0)
    w['MouthLeft'],w['MouthRight']=max(-m,0),max(m,0)
    influence=mix*(1-tongue)*(1-side)
    for suffix in 'LR':
        smile=unit((row['MouthSmile_'+suffix]-src['MouthSmile_'+suffix]-.018)/.36)
        for key in ('LipCornerPuller','Dimpler','CheekRaiser','UpperLipRaiser'):
            name=key+suffix
            if name in w:
                w[name]=w[name]*(1-side)+side*min(w[name],smile)

    w['TongueOut']=row['TongueOut'] # for diagnostics only; the bridge ignores this slot
    w['JawDrop']=w['JawDrop']+(jaw-w['JawDrop'])*influence
    if continuous:
        # Keep the jaw independent of changes in the nearest smile pose.
        grin=smile_weight(row)
        start=src['JawOpen']+min(.085,max(0,mapper.samples['咧嘴笑']['JawOpen']-src['JawOpen']))
        span=max(.25,mapper.samples['张嘴到底']['JawOpen']-start)
        opening=unit((row['JawOpen']-start)/span)
        w['JawDrop']+=grin*(opening**1.55-w['JawDrop'])
        w['_grin']=grin
    thrust=unit(row['JawForward']-src['JawForward'])
    w['JawThrust']=thrust+(w['JawThrust']-thrust)*influence
    closed=unit((row['MouthClose']-src['MouthClose']-.06)/.42)
    w['LipsToward']=(closed+(w['LipsToward']-closed)*mix*(1-side))*(1-tongue)*(1-side*jaw)
    jaw_before_contact=w['JawDrop']
    teeth_contact.apply(row,w)
    if continuous:w['JawDrop']=jaw_before_contact
    # The independent lateral and jaw axes above otherwise overwrite the
    # calibrated poses. Blend only near these four anchors, without snapping.
    sideways=sum(pose_weights.get(p,0.) for p in SIDE_POSES)
    confidence=ramp(sideways,.22,.9)*(1-ramp(tongue,.04,.25))
    if confidence:
        nearby=[(p,pose_weights[p]/sideways) for p in SIDE_POSES if p in pose_weights]
        # A wide sideways shift can dominate the distance even after the
        # jaw opens. Release contact relative to the user's closed pose.
        closed_at=sum(weight*model.samples[p]['JawOpen'] for p,weight in nearby)
        extra_open=row['JawOpen']-closed_at
        jaw_span=max(.25,model.samples['张嘴到底']['JawOpen']-closed_at)
        w['JawDrop']=max(w['JawDrop'],confidence*unit((extra_open-.025)/jaw_span))
        confidence*=1-ramp(extra_open,.025,.20)
        for key in ('MouthLeft','MouthRight','JawDrop','LipsToward','UpperLipRaiserL','UpperLipRaiserR'):
            target=sum(weight*reference[p][key] for p,weight in nearby)
            w[key]+=confidence*(target-w[key])
    if continuous:w['_side_contact']=confidence
    return w

def center_cheeks(weights,boost):
    if boost<=0:return weights
    strength=(weights['CheekSuckL']+weights['CheekSuckR'])/(2*min(1.,boost))
    t=max(0.,min(1.,(strength-.08)/.34))
    if not t:return weights
    out=weights.copy()
    keep=1-t*t*(3-2*t)
    for key in ('MouthLeft','MouthRight','JawSidewaysLeft','JawSidewaysRight'):
        out[key]*=keep
    return out

def smooth(prev,target,dt):
    if not prev or dt>.15:return target
    result={}
    for k,v in target.items():
        diff=v-prev[k]
        fast=k.startswith(('_contact','JawSideways','MouthLeft','MouthRight','JawDrop','LipsToward','Tongue'))
        tau=(.012 if fast else .025)+(.034 if fast else .05)*max(0,1-abs(diff)/.13)
        result[k]=prev[k]+diff*(1-math.exp(-max(.001,dt)/tau))
    return result

def between(a,b,t):
    t=max(0.,min(1.,t))
    return {k:v+(b[k]-v)*t for k,v in a.items()}

def contact_weight(row):
    from standard_template import ramp
    c=teeth_contact
    if not c.valid:return 0.
    keys,rest,span=c.axes['jaw']
    opening=(row[keys[0]]-rest)/span
    # A sideways grin lifts the measured jaw baseline.
    lateral=ramp(c.lateral(row),.08,.28)
    lip=ramp(c(row,lip_only=True),.18,.77)
    return lip*(1-ramp(opening,.33+.48*lateral,1.85+.38*lateral))

def mapping_loop(src,mem,stop,get_settings,report,contact_state=None):
    last_stamp=last_ack=acktime=last_source=0
    start=deadline=time.perf_counter()
    count=sent=read=0
    prev=goal=None
    old=last_settings=None
    last_voice=None
    last_jaw=None
    period=1/30
    hold=TeethHold(teeth_contact)
    voice=Speech()
    while not stop.is_set():
        now=time.perf_counter()
        if now<deadline:
            time.sleep(deadline-now)
            continue
        deadline+=.01
        if deadline<=now:deadline=now+.01
        settings=get_settings()
        enabled,mix,insert,boost=settings
        teeth_contact.suck_enabled=boost>0
        try:
            ack=struct.unpack_from('<q',mem,304)[0]
            if ack and ack!=last_ack:
                last_ack=ack;acktime=now;read+=1
            if not enabled or not src.frames or time.monotonic()-src.frames[-1][0]>.15:
                struct.pack_into('<q',mem,0,0)
                prev=goal=old=None
                last_jaw=None
                hold.reset()
                last_source=last_stamp=0
                report[0]='使用原始输出' if not enabled else '等待 PICO 面捕数据'
            else:
                stamp,row,_=src.frames[-1]
                config=getattr(src,'speech_config',None)
                if row!=old or settings!=last_settings or config!=last_voice or (config and stamp!=last_stamp):
                    last_voice=config
                    if row!=old:count+=1
                    dt=stamp-last_stamp
                    if .015<dt<.065:period=.85*period+.15*dt
                    if contact_state is None:
                        target=hold.update(row,independent(row,mix),now)
                    else:
                        target=independent(row,mix,continuous=True)
                        target['_contact']=max(contact_weight(row),target['_side_contact'])
                    for suffix in 'LR':
                        key='CheekSuck'+suffix
                        target[key]=min(1.,target[key]*boost)
                    if config or voice.history or voice.mode:
                        voice.apply(stamp,row,target,config)
                        src.speech_mode=voice.mode
                    if goal is None:
                        prev=goal=target
                    else:
                        # Start at the current point, even if the previous transition was cut short.
                        prev=between(prev,goal,(now-last_source)/period) if insert else goal
                        goal=smooth(goal,target,max(.01,dt))
                    last_source=now;last_stamp=stamp;old=row;last_settings=settings
                weights=between(prev,goal,(now-last_source)/period) if insert else goal
                if contact_state is not None:
                    # Limit opening speed after interpolation, without changing the next target.
                    weights=weights.copy()
                    if last_jaw is not None and weights['_grin']>0:
                        dt=min(.02,now-last_jaw[0])
                        limit=last_jaw[1]+dt*3.8
                        weights['JawDrop']-=weights['_grin']*max(0.,weights['JawDrop']-limit)
                    last_jaw=now,weights['JawDrop']
                weights=center_cheeks(weights,boost)
                if not boost:weights["CheekSuckL"]=weights["CheekSuckR"]=0.
                if hold.engaged and weights["JawDrop"]<.015:weights["JawDrop"]=0.
                # A short wink must reach its endpoint even with interpolation.
                if contact_state is None:weights=weights.copy()
                mapper.restore_eye_closure(row,weights)
                struct.pack_into('<f',mem,320,mix)
                struct.pack_into('<f',mem,428,tongue_x(row,mapper.samples))
                mem[:296]=struct.pack('<qq70f',time.time_ns(),int(time.time()*1000),*[weights[k] for k in names])
                if contact_state is not None:contact_state(weights['_contact'],now)
                sent+=1
                report[0]='VRCFT 已接收映射' if now-acktime<.35 else '等待 VRCFT 模块响应'
            if now-start>=1:
                dt=now-start
                report[1]=f'变化样本 {count/dt:.0f} Hz    输出 {sent/dt:.0f} Hz    已观察回执 {read/dt:.0f} Hz'
                start=now;count=read=sent=0
        except Exception as e:
            report[0]=str(e)[:75]
