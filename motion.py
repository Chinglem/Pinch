import math
def independent(row,mapper):
    mix=1.
    teeth_contact=mapper.contact
    w,_=mapper.predict(row,apply_contact=False)
    src=mapper.src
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
    w['JawDrop']=jaw+(w['JawDrop']-jaw)*influence
    thrust=unit(row['JawForward']-src['JawForward'])
    w['JawThrust']=thrust+(w['JawThrust']-thrust)*influence
    closed=unit((row['MouthClose']-src['MouthClose']-.06)/.42)
    w['LipsToward']=(closed+(w['LipsToward']-closed)*mix*(1-side))*(1-tongue)*(1-side*jaw)
    return teeth_contact.apply(row,w)

def smooth(prev,target,dt):
    if not prev or dt>.15:return target
    result={}
    for k,v in target.items():
        diff=v-prev[k]
        fast=k.startswith(('JawSideways','MouthLeft','MouthRight','JawDrop','LipsToward','Tongue',
                           'JawOpen','JawX','JawLeft','JawRight','MouthX','MouthClosed',
                           'MouthUpperX','MouthLowerX','MouthUpperLeft','MouthUpperRight',
                           'MouthLowerLeft','MouthLowerRight'))
        tau=(.012 if fast else .025)+(.034 if fast else .05)*max(0,1-abs(diff)/.13)
        result[k]=prev[k]+diff*(1-math.exp(-max(.001,dt)/tau))
    return result

def between(a,b,t):
    t=max(0.,min(1.,t))
    return {k:v+(b[k]-v)*t for k,v in a.items()}
