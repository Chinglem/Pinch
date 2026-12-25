"""Estimate broad speech shapes at 16 kHz. Only standard tracking weights leave this module."""
import numpy as np

# Approximate first/second resonance pairs, not language-specific phoneme IDs.
VOWELS=('啊','衣','乌','哦','诶')
CENTERS=np.array([(780,1250),(310,2350),(310,850),(520,990),(510,1900)])
FREQ=np.fft.rfftfreq(512,1/16000)
WINDOW=np.hanning(320)
BANDS=np.exp(-.5*((FREQ-CENTERS[:,:,None])/np.array([120,240])[None,:,None])**2)
BANDS[:,:,FREQ<175]=0
BANDS[:,:,FREQ>3200]=0
BANDS/=np.linalg.norm(BANDS,axis=2,keepdims=True)

def estimate(pcm):
    if len(pcm)!=320:
        return ''
    x=np.asarray(pcm,dtype=float)
    power=np.abs(np.fft.rfft((x-x.mean())*WINDOW,512))**2
    total=power.sum()
    if total<1 or power[FREQ<150].sum()>.86*total:
        return ''
    if power[FREQ>3800].sum()>.58*total:
        return '丝'
    # Require two regions of energy; avoid classifying a steady single tone.
    energy=BANDS@power
    scores=np.sqrt(energy[:,0]*energy[:,1])
    best=int(scores.argmax())
    if min(energy[best])<.012*total:
        return ''
    return VOWELS[best]

# Symmetric increments, deliberately excluding tongue, jaw lateral and mouth corners.
ROUND=('LipFunnelerLb','LipFunnelerLt','LipFunnelerRb','LipFunnelerRt')
PUCKER=('LipPuckerL','LipPuckerR')
WIDE=('LipStretcherL','LipStretcherR')
JAW=('JawDrop',)
SHAPES={
    '开合':((JAW,.22),),
    '啊':((JAW,.54),),
    '衣':((JAW,.09),(WIDE,.46)),
    '乌':((JAW,.09),(ROUND,.38),(PUCKER,.50)),
    '哦':((JAW,.32),(ROUND,.48),(PUCKER,.22)),
    '诶':((JAW,.25),(WIDE,.28)),
    '丝':((WIDE,.16),(('LipTightenerL','LipTightenerR'),.22)),
}

def overlay(weights,shape,amount):
    for keys,increment in SHAPES.get(shape,()):
        scale=increment*min(1.,max(0.,amount))
        if keys==JAW:
            scale*=1-weights.get('_contact',0.)
        # Equal increments preserve the original left/right difference.
        present=[key for key in keys if key in weights]
        if present:
            delta=scale*(1-max(weights[key] for key in present))
            for key in present:
                weights[key]+=delta

def sound_open(weights,amount):
    """Give any detected sound a small, symmetric jaw opening."""
    if 'JawDrop' in weights:
        room=1.-weights['JawDrop']
        weights['JawDrop']+=min(room,.10*min(1.,max(0.,amount)))
