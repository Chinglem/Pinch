import bisect
import http.client
import math
import socket
import statistics
import struct
import threading
import time
from collections import deque

from capture import guides, relevant
from avatar_bits import avatar_layout, encode_bits
from quest_mapping import COMPOSITES, OSCMapper, MouthStabilizer, compact

# Keep the older grin key available for reading recorded OSC anchors only.
POSES = [pose for pose in guides if pose!='呲牙笑']
BASE = POSES[0]
PREFIX = '/avatar/parameters/'
FACE_ADDRESS = b'/tracking/face/v1'
FACE_SHAPES = tuple('''EyeSquintRight EyeSquintLeft EyeWideRight EyeWideLeft BrowPinchRight BrowPinchLeft BrowLowererRight BrowLowererLeft BrowInnerUpRight BrowInnerUpLeft BrowOuterUpRight BrowOuterUpLeft NasalDilationRight NasalDilationLeft NasalConstrictRight NasalConstrictLeft CheekSquintRight CheekSquintLeft CheekPuffRight CheekPuffLeft CheekSuckRight CheekSuckLeft JawOpen JawRight JawLeft JawForward JawBackward JawClench JawMandibleRaise MouthClosed LipSuckUpperRight LipSuckUpperLeft LipSuckLowerRight LipSuckLowerLeft LipSuckCornerRight LipSuckCornerLeft LipFunnelUpperRight LipFunnelUpperLeft LipFunnelLowerRight LipFunnelLowerLeft LipPuckerUpperRight LipPuckerUpperLeft LipPuckerLowerRight LipPuckerLowerLeft MouthUpperUpRight MouthUpperUpLeft MouthUpperDeepenRight MouthUpperDeepenLeft NoseSneerRight NoseSneerLeft MouthLowerDownRight MouthLowerDownLeft MouthUpperRight MouthUpperLeft MouthLowerRight MouthLowerLeft MouthCornerPullRight MouthCornerPullLeft MouthCornerSlantRight MouthCornerSlantLeft MouthFrownRight MouthFrownLeft MouthStretchRight MouthStretchLeft MouthDimpleRight MouthDimpleLeft MouthRaiserUpper MouthRaiserLower MouthPressRight MouthPressLeft MouthTightenerRight MouthTightenerLeft TongueOut TongueUp TongueDown TongueRight TongueLeft TongueRoll TongueBendDown TongueCurlUp TongueSquish TongueFlat TongueTwistRight TongueTwistLeft SoftPalateClose ThroatSwallow NeckFlexRight NeckFlexLeft'''.split())
FT = PREFIX + 'FT/v2/'
BUNDLE = b'#bundle\0'
IMMEDIATE = BUNDLE + struct.pack('>Q', 1)
BLOB_KEYS = {FT+name: i+14 for i,name in enumerate(FACE_SHAPES)}
BLOB_KEYS.update({FT+'EyeClosedRight':8, FT+'EyeClosedLeft':9})


def _bundle(messages, header=IMMEDIATE):
    return header + b''.join(struct.pack('>I',len(msg))+msg for msg in messages)


def _message(key, value):
    address = key.encode() + b'\0'
    return address + bytes(-len(address)%4) + b',f\0\0' + struct.pack('>f', value)


def _boolean(key, value):
    address = key.encode()
    return address + bytes(4-len(address)%4) + (b',T\0\0' if value else b',F\0\0')


def _blob_message(key, value):
    address=key.encode()+b'\0'
    address+=bytes(-len(address)%4)
    payload=bytes(value)
    message=address+b',b\0\0'+struct.pack('>I',len(payload))+payload
    return message+bytes(-len(payload)%4)


def face_blob_packet(channels):
    """Build VRCFT's native 102-byte Full Face Tracking OSC packet."""
    payload=bytearray(102)
    for index in range(len(payload)):
        key=f'blob/{index:03d}'
        if key not in channels:
            raise ValueError(f'Missing native face channel {index}')
        value=float(channels[key])
        if not math.isfinite(value):
            raise ValueError(f'Invalid native face channel {index}')
        payload[index]=round(max(0.,min(1.,value))*255)
    return _blob_message('/tracking/face/v1',payload)


def _sync_bits(packet, flags, depth=0):
    if packet.startswith(BUNDLE):
        return _bundle((_sync_bits(m,flags,depth+1) for m in _children(packet,depth)), packet[:16])
    if packet.endswith((b',T\0\0',b',F\0\0')) and packet.startswith(FT.encode()):
        key = packet[:packet.index(0)].decode()
        if key in flags:
            return _boolean(key,flags[key])
    return packet


def _children(packet, depth):
    if depth >= 16 or len(packet) < 16:
        raise ValueError('Invalid OSC bundle or nesting depth')
    pos = 16
    while pos < len(packet):
        if pos+4 > len(packet):
            raise ValueError('Invalid OSC bundle')
        size = struct.unpack_from('>I', packet, pos)[0]
        pos += 4
        if not size or pos+size > len(packet):
            raise ValueError('Invalid OSC bundle')
        yield packet[pos:pos+size]
        pos += size


def _blob_start(packet):
    if not packet.startswith(FACE_ADDRESS+b'\0'):
        return None
    pos = (len(FACE_ADDRESS)+4) & ~3
    if (packet[pos:pos+4] != b',b\0\0' or len(packet) != pos+8+104
            or struct.unpack_from('>I',packet,pos+4)[0] != 102):
        raise ValueError('Invalid /tracking/face/v1 blob')
    return pos+8


def _blob_values(packet, pos):
    row = {k[len(FT):]:packet[pos+i]/255 for k,i in BLOB_KEYS.items()}
    for side in ('Left','Right'):
        row['EyeOpen'+side] = 1-row['EyeClosed'+side]
        row['EyeLid'+side] = .75*row['EyeOpen'+side] + .25*row['EyeWide'+side]
    return {FT+k:v for k,v in compact(row).items()}


def face_blob_to_osc(packet, start=0, end=None, depth=0):
    packet = packet[start:end]
    if packet.startswith(BUNDLE):
        return [msg for child in _children(packet, depth)
                for msg in face_blob_to_osc(child, depth=depth+1)]
    pos = _blob_start(packet)
    return [] if pos is None else [_message(k,v) for k,v in _blob_values(packet,pos).items()]


def normalize_input_packet(packet, depth=0):
    # Diagnostic float representation. Wire output keeps the original blob.
    if packet.startswith(BUNDLE):
        return _bundle((normalize_input_packet(child, depth+1) for child in _children(packet, depth)), packet[:16])
    return _bundle(face_blob_to_osc(packet)) if _blob_start(packet) is not None else packet


def _mix(key, raw, target, strength, groups):
    index = group_for_key(key)
    local = groups[index] if groups and index < len(groups) else 1.
    return raw + (target-raw)*max(0., min(1., strength*local))


def patch_face_packet(packet, curves, strength=1., groups=None, overrides=None, depth=0):
    # Write physical channels once without reapplying averages.
    if packet.startswith(BUNDLE):
        return _bundle((patch_face_packet(m, curves, strength, groups, overrides, depth+1)
                        for m in _children(packet, depth)), packet[:16])
    pos = _blob_start(packet)
    outgoing = bytearray(packet)
    if pos is None:
        patch_packet(outgoing, curves, strength, groups=groups, overrides=overrides)
        return outgoing
    overrides = overrides or {}
    raw = _blob_values(packet, pos)
    updates = {k:overrides[k] for k in BLOB_KEYS if k in overrides}
    for side in ('Left','Right'):
        opened, closed = FT+'EyeOpen'+side, FT+'EyeClosed'+side
        if opened in overrides and closed not in updates:
            updates[closed] = 1-overrides[opened]
        if opened in curves and closed not in curves:
            value = 1-updates.get(closed,raw[closed])
            updates[closed] = 1-_mix(opened,value,convert(curves[opened],value),strength,groups)
    for key, knots in curves.items():
        if key in BLOB_KEYS:
            value = updates.get(key, raw[key])
            updates[key] = _mix(key,value,convert(knots,value),strength,groups)
    for name, parts in COMPOSITES.items():
        key = FT+name
        if key not in curves and key not in overrides:
            continue
        if not all(FT+p in BLOB_KEYS for p in parts):
            continue
        if key not in curves and any(FT+p in updates for p in parts):
            continue
        avg = sum(updates.get(FT+p,raw[FT+p]) for p in parts)/len(parts)
        value = overrides.get(key,avg)
        if key in curves:
            value = _mix(key,value,convert(curves[key],value),strength,groups)
        for part in parts:
            k = FT+part
            if k not in curves:
                updates[k] = updates.get(k,raw[k]) + value-avg
    for k,v in updates.items():
        outgoing[pos+BLOB_KEYS[k]] = round(max(0.,min(1.,v))*255)
    return outgoing


def facial(key):
    name = key.removeprefix(PREFIX).removeprefix('FT/').removeprefix('v2/').lower()
    return key.startswith(PREFIX) and name.startswith(
        ('mouth', 'jaw', 'tongue', 'lip', 'cheek', 'nose', 'brow', 'eye',
         'pupil', 'smile', 'frown', 'sneer', 'suck', 'chin')
    ) and not name.endswith(('active', 'enabled', 'tracking', 'vector', 'lookx', 'looky'))


def group_for_key(key):
    name = key.removeprefix(PREFIX).removeprefix('FT/').removeprefix('v2/').lower()
    if name == 'jawopen':
        return 0
    if name in ('jawleft', 'jawright') or 'jawx' in name:
        return 1
    if name in ('jawforward', 'jawz'):
        return 2
    if name.startswith(('mouthupperleft', 'mouthupperright', 'mouthlowerleft', 'mouthlowerright', 'mouthx','mouthupperx','mouthlowerx')):
        return 3
    if any(part in name for part in ('smile', 'cornerpull', 'cornerslant', 'dimple')):
        return 4
    if 'frown' in name:
        return 5
    if any(part in name for part in ('mouthopen','upperup', 'lowerdown', 'stretch', 'upperdeepen')):
        return 6
    if any(part in name for part in ('pucker', 'funnel')):
        return 7
    if name.startswith(('cheekpuff','cheeksuck')):
        return 8
    if any(part in name for part in ('mouthclosed', 'mouthispressed', 'mouthraiser')):
        return 9
    if 'brow' in name:
        return 11 if any(part in name for part in ('lowerer', 'pinch')) else 10
    if any(part in name for part in ('cheeksquint', 'nosesneer')):
        return 12
    return 13


def fit(reference, current):
    result = {}
    for key in reference.get(BASE, {}).keys() & current.get(BASE, {}).keys():
        x, y = current[BASE][key], reference[BASE][key]
        points = [(current[p][key] - x, reference[p][key] - y)
                  for p in reference.keys() & current.keys()
                  if relevant(p, key) and key in reference[p] and key in current[p]]
        knots = [(x, y)]
        for sign in (-1, 1):
            pairs = sorted((u * sign, v * sign) for u, v in points
                           if u * sign > .06 and v * sign > .03)
            groups = []
            for u, v in pairs:
                if not groups or u - groups[-1][0][0] > .05:
                    groups.append([])
                groups[-1].append((u, v))
            last = previous = 0
            for group in groups:
                u, v = map(statistics.median, zip(*group))
                last = min(last + 3 * (u - previous), max(last, v))
                knots.append((x + sign * u, y + sign * last))
                previous = u
        if len(knots) > 1:
            result[key] = sorted(knots)
    return result


def convert(knots, value):
    i = bisect.bisect_right(knots, (value, math.inf))
    if i == 0 or i == len(knots):
        x, y = knots[0 if i == 0 else -1]
        output = y + value - x
    else:
        x, y = knots[i - 1]
        next_x, next_y = knots[i]
        output = y + (value - x) * (next_y - y) / (next_x - x)
    floor = -1 if value < 0 or knots[0][1] < 0 or knots[0][0] < 0 else 0
    return min(1, max(floor, output))


def patch_packet(buffer, curves, strength=1.0, values=None, groups=None,
                 overrides=None, start=0, end=None, depth=0):
    if end is None:
        end = len(buffer)
    if depth > 16:
        raise ValueError('OSC bundle nesting is too deep')
    if buffer[start:start + 8] == b'#bundle\0':
        position = start + 16
        while position < end:
            size = struct.unpack_from('>I', buffer, position)[0]
            position += 4
            if not size or position + size > end:
                raise ValueError('Invalid OSC bundle')
            patch_packet(buffer, curves, strength, values, groups, overrides,
                         position, position + size, depth + 1)
            position += size
        return
    if not buffer.startswith(PREFIX.encode(), start):
        return
    stop = buffer.index(0, start, end)
    value_pos = (stop + 4) & ~3
    if value_pos + 8 != end or buffer[value_pos:value_pos + 4] != b',f\0\0':
        return
    key = buffer[start:stop].decode('utf-8')
    raw_value = struct.unpack_from('>f', buffer, value_pos + 4)[0]
    if not facial(key) or not math.isfinite(raw_value) or abs(raw_value) > 1:
        return
    if values is not None:
        values[key] = raw_value
    value = overrides.get(key, raw_value) if overrides else raw_value
    knots = curves.get(key)
    local = groups[group_for_key(key)] if groups and len(groups) > group_for_key(key) else 1.0
    amount = max(0.0, min(1.0, strength * local))
    if knots and amount > 0:
        mapped = convert(knots, value)
        value = value + (mapped - value) * amount
    if (overrides and key in overrides) or (knots and amount > 0):
        struct.pack_into('>f', buffer, value_pos + 4, value)


class Calibration:
    def __init__(self, reference, current):
        self.mapper = OSCMapper(reference, current)
        self.curves = fit(reference, current)

    def __bool__(self):
        return bool(self.mapper.anchors or self.curves)


def transform(values, profile, strength, groups, stabilizer=None, now=None):
    """One blend per channel, whether the frame came from floats or a blob."""
    if not profile or not strength:
        return values
    if isinstance(profile, Calibration):
        joint = profile.mapper.predict(values, stabilizer, now)
        curves = profile.curves
    else:
        joint, curves = {}, profile
    result = values.copy()
    for key, raw in values.items():
        name = key.rsplit('/',1)[-1]
        if name in joint:
            target = joint[name]
        elif key in curves:
            target = convert(curves[key],raw)
        else:
            continue
        result[key] = _mix(key,raw,target,strength,groups)
    return result


def _read_frame(packet, values, blobs, depth=0):
    """Separate one-shot messages from expression samples before resampling."""
    if packet.startswith(BUNDLE):
        rest = [_read_frame(m,values,blobs,depth+1) for m in _children(packet,depth)]
        if all(rest):
            return packet
        return _bundle(filter(None,rest),packet[:16]) if any(rest) else None
    pos = _blob_start(packet)
    if pos is not None:
        blobs.append(packet)
        values.update(_blob_values(packet,pos))
        return None
    if packet.startswith(b'/avatar/parameters/'):
        sample = {}
        patch_packet(packet,{},values=sample)
        if sample:
            values.update(sample)
            return None
    return packet


class Relay:
    def __init__(self, input_port=9010, output_port=9000, hz=100,
                 input_ip='127.0.0.1', output_ip='127.0.0.1'):
        self.output_ip=output_ip
        self.input_port=input_port;self.output_port=output_port;self.hz=hz
        self.curves={};self.strength=1.;self.groups=(1.,)*14
        self.enabled=False;self.interpolate=False
        self.latest={};self.count=0;self.sent=0;self.error='';self.last_packet=0.
        self.mode='';self.output_values={}
        self.bit_layout={};self._flags={}
        self._stabilizer=MouthStabilizer()
        self.samples=deque(maxlen=512);self._history=deque(maxlen=24);self._values={}
        self._last_input_at=0.;self._source_period=1/60
        self._stop=threading.Event();self._lock=threading.Lock()
        self._socket=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self._socket.bind((input_ip,input_port));self._socket.settimeout(.2)
        self._output=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self._thread=threading.Thread(target=self._run,name='Pinch OSC relay',daemon=True);self._thread.start()
        self._output_thread=threading.Thread(target=self._run_interpolator,name='Pinch OSC interpolation',daemon=True);self._output_thread.start()
        if output_port==9000:
            threading.Thread(target=self._watch_avatar,name='Pinch OSCQuery',daemon=True).start()

    def _watch_avatar(self):
        previous = None
        while not self._stop.is_set():
            try:
                avatar, layout = avatar_layout(self.output_port)
            except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, http.client.HTTPException):
                avatar, layout = None, {}
            with self._lock:
                if previous and avatar and previous!=avatar:
                    self._stabilizer=MouthStabilizer()
                    self._history.clear()
                    self._values.clear()
                    self.latest={}
                    self.output_values={}
                    self._flags={}
                self.bit_layout=layout
                if avatar:
                    previous=avatar
            self._stop.wait(2)

    def _send(self, packet):
        if self._flags and (b',T\0\0' in packet or b',F\0\0' in packet):
            packet = _sync_bits(packet,self._flags)
        self._output.sendto(packet,(self.output_ip,self.output_port))

    def _emit(self, values, blob, original=None, present=None):
        mapped = transform(values, self.curves if self.enabled else {}, self.strength, self.groups,
                           self._stabilizer, time.perf_counter())
        if original is not None:
            if mapped is values:
                outgoing = original
            elif blob:
                outgoing = patch_face_packet(original, {}, overrides=mapped)
            else:
                outgoing = bytearray(original)
                patch_packet(outgoing, {}, overrides=mapped)
                # VRCFT omits unchanged floats. Their mapped targets can still
                # change when a different feature changes (e.g. MouthX vs pout).
                extra = [_message(k,v) for k,v in mapped.items()
                         if k not in present and v != self.output_values.get(k, values[k])]
                if extra:
                    outgoing = _bundle([outgoing, *extra])
        elif blob:
            outgoing = patch_face_packet(blob, {}, overrides=mapped)
        else:
            outgoing = _bundle(_message(k,v) for k,v in mapped.items())
        if self.bit_layout and not blob and (mapped is not values or self._flags):
            flags = encode_bits(self.bit_layout,mapped)
            changed = [_boolean(k,v) for k,v in flags.items() if self._flags.get(k)!=v]
            self._flags = flags if mapped is not values else {}
            if changed:
                self._send(_bundle(changed))
        else:
            self._flags={}
        self._send(outgoing)
        self.output_values=mapped
        self.sent+=1
        self.error=''

    def _run_interpolator(self):
        # Windows' monotonic clock on Python 3.12 ticks at 64 Hz. perf_counter
        # and sleep use high resolution timers and preserve a 10 ms cadence.
        interval = 1/max(1,self.hz)
        deadline = time.perf_counter()
        while not self._stop.is_set():
            now = time.perf_counter()
            if now < deadline:
                time.sleep(min(.02,deadline-now))
                continue
            deadline += interval
            if deadline <= now:
                deadline = now+interval
            with self._lock:
                if not self.interpolate or not self._history or now-self._last_input_at > .4:
                    continue
                target = now-self._source_period
                while len(self._history)>1 and self._history[1][0]<=target:
                    self._history.popleft()
                t0, blob, older = self._history[0]
                values = older
                if len(self._history)>1:
                    t1, blob, newer = self._history[1]
                    alpha = max(0.,min(1.,(target-t0)/max(1e-6,t1-t0)))
                    values = {k:v+(older.get(k,v)-v)*(1-alpha) for k,v in newer.items()}
                try:
                    self._emit(values,blob)
                except (ValueError,struct.error,OSError) as exc:
                    self.error=str(exc)[:120]

    def _run(self):
        while not self._stop.is_set():
            try:
                packet,_=self._socket.recvfrom(65535)
                now=time.perf_counter()
                values,blobs={},[]
                other=_read_frame(packet,values,blobs)
                if not values:
                    self._send(packet)
                    continue
                blob=blobs[-1] if blobs else None
                mode='完整面捕' if blob else '参数 OSC'
                with self._lock:
                    elapsed=now-self._last_input_at
                    if mode!=self.mode or elapsed>.4:
                        self._stabilizer=MouthStabilizer()
                        self._history.clear()
                        self._values.clear()
                        self._flags={}
                        self.latest={}
                        self.output_values={}
                        self._source_period=1/60
                    elif .003<=elapsed<=.1:
                        self._source_period=.85*self._source_period+.15*elapsed
                    self.mode=mode
                    self._last_input_at=now
                    self.last_packet=time.monotonic()
                    self.count+=1
                    self.latest.update({k:(self.last_packet,v) for k,v in values.items()})
                    self.samples.append((self.last_packet,values))
                    if blob:
                        self._values = values
                    else:
                        self._values.update(values)
                    frame=self._values.copy()
                    if self.interpolate:
                        if other:
                            self._send(other)
                        self._history.append((now,blob,frame))
                    else:
                        self._emit(frame,blob,packet,values)
            except socket.timeout:
                continue
            except (ValueError,struct.error,OSError) as exc:
                if not self._stop.is_set():
                    self.error=str(exc)[:120]

    def configure(self,enabled,strength,curves,groups=None,interpolate=False):
        with self._lock:
            if self.curves is not curves or self.enabled != bool(enabled) or bool(strength)!=bool(self.strength):
                self._stabilizer=MouthStabilizer()
            if self.interpolate != bool(interpolate):
                self._history.clear()
            self.enabled=bool(enabled);self.interpolate=bool(interpolate)
            self.strength=max(0.,min(1.,float(strength)));self.curves=curves
            self.groups=tuple(groups or (1.,)*14)
            if len(self.groups)==13:
                self.groups+=(1.,)  # Legacy catch-all group includes eye channels.

    def close(self):
        self._stop.set();self._socket.close()
        self._thread.join(timeout=1);self._output_thread.join(timeout=1)
        self._output.close()
