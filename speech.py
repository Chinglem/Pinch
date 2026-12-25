"""Use actual PICO mouth motion first, with optional audio-driven fallback."""
from collections import deque
from math import exp
from speech_shapes import SHAPES, overlay, sound_open

DEFAULT = (.035, .50)  # minimum excursion, gain
CHANNELS = (
    ('JawDrop',),
    ('LipPuckerL','LipPuckerR'),
    ('LipFunnelerLt','LipFunnelerRt'), ('LipFunnelerLb','LipFunnelerRb'),
    ('UpperLipRaiserL','UpperLipRaiserR'),
    ('LipStretcherL','LipStretcherR'),
)
MOUTH_PREFIXES=('Lip','Mouth','UpperLip','LowerLip','JawSideways','JawThrust','Dimpler','CheekPuff')


def mouth_active(weights,threshold):
    # Inspect calibrated values before enhancement. Raw PICO jaw has a resting offset.
    if weights.get('JawDrop',0.)>=max(.04,threshold):
        return True
    return any(v>=.13 and k!='LipsToward' and k.startswith(MOUTH_PREFIXES)
               for k,v in weights.items())


def profile(data):
    if isinstance(data, list) and len(data)==2 and all(type(v) in (float,int) for v in data):
        threshold, gain = data
        if .016 <= threshold <= .07 and .30 <= gain <= .85:
            return threshold, gain
    return None


def learn(samples):
    """Estimate jaw excursion from repeated opening and closing, ignoring outliers."""
    if len(samples)<80:
        return None
    ordered=sorted(samples)
    span=ordered[int(.9*len(samples))]-ordered[int(.1*len(samples))]
    if span < .035:
        return None
    threshold=max(.016,min(.07,span*.24))
    direction=0
    extreme=samples[0]
    turns=0
    for value in samples:
        if direction>=0 and value<extreme-threshold:
            direction=-1
            turns+=1
        elif direction<=0 and value>extreme+threshold:
            direction=1
            turns+=1
        if direction*(value-extreme)>0:
            extreme=value
    if turns<6:
        return None
    return threshold,max(.30,min(.85,.17/span))


class Speech:
    def __init__(self):
        self.history=deque()
        self.level=0.
        self.last=0.
        self.tracked_until=-1.
        self.mode=''

    def apply(self,stamp,row,weights,config):
        # Never add to the closed part of the jaw movement, including simulated vowels.
        jaw=weights.get('JawDrop',0.)
        closure=weights.get('LipsToward',0.)
        self._apply(stamp,row,weights,config)
        if jaw<closure:
            weights['JawDrop']=jaw

    def _apply(self,stamp,row,weights,config):
        dt=stamp-self.last
        self.last=stamp
        self.mode=''
        if dt>.15 or dt<0 or not config or row['TongueOut']>.12 or max(
                weights['CheekSuckL'],weights['CheekSuckR'])>.25:
            self.history.clear()
            self.level=0.
            self.tracked_until=-1.
            return
        threshold,gain=config[:2]
        strength=config[2] if len(config)>2 else 1.
        options=config[4] if len(config)>4 else {}
        audio=config[3] if len(config)>3 else None
        if audio is not None:
            self.history.clear()
            self.level=0.
            level,shape,received=audio
            if mouth_active(weights,threshold):
                # Keep short closures between syllables from triggering a synthetic vowel.
                self.tracked_until=stamp+options.get('hold_ms',120)/1000
            if level<=options.get("gate",8)/100 or abs(stamp-received)>=.18:
                return
            simulated=gain/.75*strength/3*options.get('sim',100)/100
            # Once the user-adjustable gate is passed, keep quiet speech visible.
            # The raw level curve alone made low-volume or uncertain phonemes look closed.
            drive=max(level**.65,.60)
            sound_open(weights,drive*simulated)
            if stamp<=self.tracked_until:
                self.mode='面捕'
                self.amplify(weights,gain*level**.65,strength,options)
            elif shape:
                self.mode='模拟'+shape
                if shape!='开合' and any('JawDrop' in keys for keys,_ in SHAPES[shape]):
                    overlay(weights,'开合',drive*simulated*.8)
                overlay(weights,shape,drive*simulated)
            else:
                # Uncertain phoneme: keep a small opening without guessing lip direction.
                self.mode='模拟开合'
                overlay(weights,'开合',drive*simulated)
            return
        self.tracked_until=-1.
        q=self.history
        q.append((stamp,row['JawOpen']))
        while q and stamp-q[0][0]>.50:
            q.popleft()
        # Both directions are needed, so a held expression cannot sustain a boost.
        low=high=q[0][1]
        opening=closing=0.
        for _,v in q:
            opening=max(opening,v-low)
            closing=max(closing,high-v)
            low=min(low,v)
            high=max(high,v)
        active=min(opening,closing)>=threshold
        self.level+=(float(active)-self.level)*(1-exp(-dt/(.045 if active else .10)))
        if self.level<.005:
            return
        self.amplify(weights,gain*self.level,strength,options)

    @staticmethod
    def amplify(weights,gain,strength,options=None):
        options=options or {}
        grin=max(0.,min(1.,weights.get('_grin',0.)))
        for keys in CHANNELS:
            # Only boost shared motion. Preserve the measured left/right difference.
            values=[weights.get(key,0.) for key in keys]
            shared=min(values)
            room=1-max(values)
            if shared<=0 or room<=0:
                continue
            scale=1-weights.get('_contact',0.) if keys==('JawDrop',) else .70
            step=gain*scale
            v=shared
            for _ in range(int(strength)):
                v+=step*v*(1-v)
            delta=min(room,v+(strength%1)*step*v*(1-v)-shared)
            # Scale the extra opening after the nonlinear gain, leaving the smile intact.
            delta*=options.get('opening' if len(keys)==1 else 'lips',100)/100
            suppression=options.get('smile',85)/100
            if keys==('JawDrop',):
                delta*=1-suppression*grin
            elif keys[0]=='UpperLipRaiserL':
                delta*=1-suppression*(.60/.85)*grin
            for key in keys:
                weights[key]+=min(delta,room)
