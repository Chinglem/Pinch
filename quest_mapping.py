"""Map VRCFT mouth shapes to the Quest Pro poses used by the original bridge."""
from capture import guides
from motion import smooth
from standard_template import standard, combos, ramp

BASE = '自然放松'
SIDES = ('Left', 'Right')
COMPOSITES = {}
for root in ('LipPucker', 'LipFunnel', 'LipSuck'):
    for part in ('Upper', 'Lower'):
        COMPOSITES[root + part] = tuple(root + part + side for side in SIDES)
    for side in SIDES:
        COMPOSITES[root + side] = (root + 'Upper' + side, root + 'Lower' + side)
    COMPOSITES[root] = COMPOSITES[root + 'Upper'] + COMPOSITES[root + 'Lower']
for root in ('MouthUpperUp', 'MouthLowerDown', 'MouthStretch', 'MouthTightener',
             'MouthPress', 'MouthDimple', 'NoseSneer', 'CheekSquint', 'CheekSuck',
             'CheekPuff', 'SmileFrown', 'CheekPuffSuck', 'MouthSmile', 'MouthFrown'):
    COMPOSITES[root] = tuple(root + side for side in SIDES)


def compact(values):
    """Retain the detailed shapes and derive the same signed/averaged axes as VRCFT v2."""
    out = values.copy()
    for side in SIDES:
        if 'MouthCornerPull' + side in out and 'MouthCornerSlant' + side in out:
            out.setdefault('MouthSmile' + side, .8*out['MouthCornerPull'+side] + .2*out['MouthCornerSlant'+side])
        for name, positive, negative in (('SmileFrown', 'MouthSmile', 'MouthFrown'),
                                          ('CheekPuffSuck', 'CheekPuff', 'CheekSuck')):
            if positive+side in out and negative+side in out:
                out.setdefault(name+side, out[positive+side] - out[negative+side])
    for name, parts in COMPOSITES.items():
        if name not in out and all(k in out for k in parts):
            out[name] = sum(out[k] for k in parts) / len(parts)
    for root in ('Jaw', 'MouthUpper', 'MouthLower'):
        if root+'Right' in out and root+'Left' in out:
            out.setdefault(root+'X', out[root+'Right'] - out[root+'Left'])
    if 'MouthUpperX' in out and 'MouthLowerX' in out:
        out.setdefault('MouthX', .5*(out['MouthUpperX'] + out['MouthLowerX']))
    if 'MouthUpperUp' in out and 'MouthLowerDown' in out:
        out.setdefault('MouthOpen', .5*(out['MouthUpperUp'] + out['MouthLowerDown']))
    return out


def quest_shapes(q):
    """Project Meta's 70-channel template by name, following SpaceBridge.Set."""
    v = dict(JawOpen=q['JawDrop'], JawForward=q['JawThrust'], MouthClosed=q['LipsToward'],
             MouthRaiserUpper=q['ChinRaiserT'], MouthRaiserLower=q['ChinRaiserB'])
    for side in SIDES:
        s = side[0]
        v['Jaw'+side] = q['JawSideways'+side]
        v['MouthUpper'+side] = v['MouthLower'+side] = q['Mouth'+side]
        v['MouthUpperUp'+side] = v['MouthUpperDeepen'+side] = max(0., q['UpperLipRaiser'+s]-q['NoseWrinkler'+s])
        for name, meta in (
            ('MouthCornerPull','LipCornerPuller'), ('MouthCornerSlant','LipCornerPuller'),
            ('MouthLowerDown','LowerLipDepressor'), ('MouthFrown','LipCornerDepressor'),
            ('MouthDimple','Dimpler'), ('MouthTightener','LipTightener'),
            ('MouthStretch','LipStretcher'), ('MouthPress','LipPressor'),
            ('CheekPuff','CheekPuff'), ('CheekSuck','CheekSuck'),
            ('CheekSquint','CheekRaiser'), ('NoseSneer','NoseWrinkler')):
            v[name+side] = q[meta+s]
        for half, suffix in (('Upper','t'), ('Lower','b')):
            v['LipPucker'+half+side] = q['LipPucker'+s]
            v['LipFunnel'+half+side] = q['LipFunneler'+s+suffix]
            v['LipSuck'+half+side] = q['LipSuck'+s+suffix]
    return compact(v)


# Keep the non-smiling 露齿 target from standard even though it was also recorded in combos.
QUEST = {p: quest_shapes(q) for p, q in (combos['poses'] | standard['poses']).items()}
EXTRA = combos['poses'].keys() - standard['poses'].keys()


def channels(row):
    return compact({key.rsplit('/', 1)[-1]: value for key, value in row.items()})


# Do not count an average and all four of its components as independent measurements.
FEATURES = ('JawOpen', 'MouthClosed', 'JawForward', 'JawX', 'MouthX', 'LipPucker',
            'LipFunnel', 'LipSuckUpper', 'LipSuckLower', 'MouthRaiserUpper',
            'MouthRaiserLower', 'MouthUpperUp', 'MouthLowerDown', 'MouthDimple',
            'MouthStretch', 'SmileFrown', 'CheekPuffSuck', 'NoseSneer', 'TongueOut')


class OSCMapper:
    """Match changes from the wearer's neutral pose to recorded Quest mouth poses."""
    def __init__(self, reference, current):
        rows = {p: channels(row) for p, row in current.items()}
        self.neutral = rows.get(BASE, {})
        self.anchors = {}
        if not self.neutral:
            return
        targets = QUEST.copy()
        # Some poses (e.g. 嘴角下沉) only have a recorded OSC reference.
        for p, row in reference.items():
            if p not in targets:
                targets[p] = QUEST[BASE] | {k:v for k,v in channels(row).items() if k in QUEST[BASE]}
        poses = [p for p in guides if p in rows and p in targets and p != BASE
                 and not p.startswith('闭') and p not in ('睁大眼','抬眉','皱眉')]
        # OSC only sends changes. An omitted neutral channel such as LipFunnel
        # must not prevent that axis from participating in a later pose.
        self.keys = [k for k in FEATURES if any(k in rows[p] for p in poses)]
        self.zero = [self.neutral.get(k, 0.) for k in self.keys]
        for p in poses:
            vector = self._vector(rows[p])
            norm = sum(x*x for x in vector)
            if norm < .0025:
                continue
            delta = {k:v-QUEST[BASE][k] for k,v in targets[p].items()}
            self.anchors[p] = vector, norm, delta

    def _vector(self, row):
        return [row.get(k, n) - n for k,n in zip(self.keys, self.zero)]

    def predict(self, values, stabilizer=None, now=None):
        if not self.anchors:
            return {}
        row = channels(values)
        x = self._vector(row)
        size = sum(t*t for t in x)
        out = QUEST[BASE].copy()
        votes = []
        if size > .0004:
            for pose, (axis, norm, delta) in self.anchors.items():
                dot = sum(a*b for a,b in zip(x,axis))
                if dot <= 0:
                    continue
                amount = min(1., dot/norm)
                error = max(0., (size - 2*amount*dot + amount*amount*norm)/size)
                weight = (max(0.,1-error)/(.002+error))**2
                votes.append((weight, pose, amount, delta))
        total = sum(v[0] for v in votes)
        strongest = max((w for w, *_ in votes), default=0.)
        # Confidence attenuates the displacement, never the reference baseline.
        # Switching back to absolute PICO values at zero caused jumps at rest.
        confidence = ramp(strongest, .12, 2.)
        contact = 0.
        if total and confidence:
            for weight, pose, amount, delta in votes:
                mix = confidence * weight/total * amount * ramp(amount, .045, .14)
                if pose in combos['closed']:
                    contact += mix
                for key, value in delta.items():
                    out[key] += mix*value
        # Keep independent movement for off-template speech and sideways motion.
        # Small offsets are common even when the lips are completely still.
        for name, pose, dead in (('JawOpen','张嘴到底',.045), ('JawX','嘴向右',.045),
                                 ('MouthX','嘴向右',.07)):
            if name not in row or pose not in self.anchors:
                continue
            dx = row[name]-self.neutral.get(name,0.)
            if dx<0 and name!='JawOpen':
                pose = '嘴向左'
            if pose not in self.anchors or name not in self.keys:
                continue
            span = abs(self.anchors[pose][0][self.keys.index(name)])
            amount = max(0.,min(1.,(abs(dx)-dead)/max(.15,span-dead)))
            if name=='JawOpen' and dx<0:
                amount = 0.
            extra = (1-confidence)*amount
            if name=='JawOpen':
                out[name] += extra*(1-out[name])
            else:
                self._shift(out,name,extra if dx>=0 else -extra)
        if stabilizer is not None:
            out = stabilizer.update(out, contact, row.get('TongueOut',0.), now)
        return {k:out[k] for k in row if k in out}

    @staticmethod
    def _shift(out, name, change):
        if not change:
            return
        roots = ('Jaw',) if name=='JawX' else ('MouthUpper','MouthLower')
        for root in roots:
            axis = max(-1., min(1., out[root+'X']+change))
            out[root+'X'] = axis
            out[root+'Left'], out[root+'Right'] = max(0.,-axis), max(0.,axis)
        if name=='MouthX':
            out[name] = .5*(out['MouthUpperX']+out['MouthLowerX'])


class MouthStabilizer:
    """Hold a recognized teeth pose through brief dropouts; filter only the mapped mouth."""
    def __init__(self):
        self.last = self.previous = self.release = None
        self.holding = False

    def update(self, target, contact, tongue, now):
        dt = now-self.last if self.last is not None else 1.
        self.last = now
        if dt > .15 or tongue > .16 or target['JawOpen'] > .14:
            self.holding = False
            self.release = None
        if contact > .72 and tongue <= .16:
            self.holding = True
            self.release = None
        elif self.holding and contact < .52:
            if self.release is None:
                self.release = now
            if now-self.release >= .055:
                self.holding = False
        if self.holding:
            target['JawOpen'] = target['MouthClosed'] = 0.
        out = smooth(self.previous, target, dt)
        if self.holding and out['JawOpen'] < .015:
            out['JawOpen'] = out['MouthClosed'] = 0.
        self.previous = out
        return out
