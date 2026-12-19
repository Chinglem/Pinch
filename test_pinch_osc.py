import socket
import struct
import time
from avatar_bits import bit_layout, encode_bits
from quest_mapping import MouthStabilizer

from pinch_osc import (BASE, FACE_SHAPES, FT, Calibration, Relay, fit,
                       normalize_input_packet, patch_face_packet, patch_packet, transform)


def message(key, value):
    address = key.encode() + b'\0'
    address += b'\0' * (-len(address) % 4)
    return address + b',f\0\0' + struct.pack('>f', value)


def bundle(*messages):
    return b'#bundle\0' + bytes(8) + b''.join(
        struct.pack('>I', len(packet)) + packet for packet in messages
    )


def osc_blob(address, payload):
    address = address.encode() + b'\0'
    address += b'\0' * (-len(address) % 4)
    tags = b',b\0\0'
    return address + tags + struct.pack('>I', len(payload)) + payload + b'\0' * (-len(payload) % 4)


key = '/avatar/parameters/FT/v2/JawOpen'
reference = {BASE: {key: 0.0}, '张嘴到底': {key: 1.0}}
current = {BASE: {key: 0.0}, '张嘴到底': {key: 0.5}}
curves = fit(reference, current)
assert len(FACE_SHAPES) == 88
face = bytearray(102)
face[8] = 64
face[14 + FACE_SHAPES.index('JawOpen')] = 192
face_packet = osc_blob('/tracking/face/v1', face)
decoded = normalize_input_packet(face_packet)
decoded_values = {}
patch_packet(bytearray(decoded), {}, values=decoded_values)
jaw_key = '/avatar/parameters/FT/v2/JawOpen'
assert abs(decoded_values[jaw_key] - 192 / 255) < 1e-6
assert abs(decoded_values['/avatar/parameters/FT/v2/EyeClosedRight'] - 64 / 255) < 1e-6
assert abs(decoded_values['/avatar/parameters/FT/v2/EyeOpenRight'] - (1 - 64 / 255)) < 1e-6
assert decoded_values[FT+'LipPucker'] == decoded_values[FT+'LipFunnel'] == 0.
assert decoded_values[FT+'JawX'] == decoded_values[FT+'MouthX'] == 0.
mapped_face = patch_face_packet(face_packet, curves)
assert mapped_face.startswith(face_packet[:20])
mapped_values = {}
patch_packet(bytearray(normalize_input_packet(mapped_face)), {}, values=mapped_values)
assert mapped_values[jaw_key] == 1.0
assert abs(mapped_values['/avatar/parameters/FT/v2/EyeClosedRight'] - 64 / 255) < 1e-6

# The same strong pucker signal appears on both PICO poses. Only the
# joint model can send a compact Kiss on one and a lateral shift on the other.
def row(**values):
    return {FT+k:v for k,v in values.items()}

rest = row(LipPucker=.2, MouthX=.1, JawX=.05, JawOpen=.1, MouthClosed=.1)
pout = row(LipPucker=.76, LipFunnel=.76, MouthX=.1, JawX=.05, JawOpen=.15, MouthClosed=.15)
right = dict(pout, **row(MouthX=.91, JawX=.73))
poses = {BASE:rest, '嘟嘴':pout, '嘴向右':right}
for direction, sign in [('左', -1), ('右', 1)]:
    for action, jaw in [('呲牙',.32), ('张嘴',.68)]:
        poses[action+'向'+direction+'歪嘴'] = row(MouthX=sign*.8,JawX=sign*.55,JawOpen=jaw,
                                                MouthClosed=.12,LipPucker=.28,LipFunnel=.1)
profile = Calibration({}, poses)
for p, sample in poses.items():
    output = transform(sample, profile, 1, None)
    if p.endswith('歪嘴'):
        assert output[FT+'MouthX'] * (-1 if '左' in p else 1) > .5
        assert (output[key] < .01 if p.startswith('呲牙') else output[key] > .14), (p,output)
assert transform(right, profile, 1, None)[FT+'LipPucker'] < .05
assert transform(pout, profile, 1, [1.]*7+[0.])[FT+'LipPucker'] == .76
assert transform(pout, profile, 0, None) == pout
neutral = row(JawOpen=.12,MouthUpperUpRight=.33,MouthUpperUpLeft=.45,MouthUpperUp=.39,LipPucker=.21)
neutral_profile = Calibration({}, {BASE:neutral,'嘟嘴':dict(neutral, **row(LipPucker=.76))})
near_rest = [dict(neutral, **row(LipPucker=.21-v)) for v in (.185,.189,.186)]
levels = [transform(item,neutral_profile,.9,None)[FT+'MouthUpperUpRight'] for item in near_rest]
assert max(levels)-min(levels)<.005 and max(levels)<.05,levels
stabilizer = MouthStabilizer()
assert stabilizer.update({'JawOpen':0.,'MouthClosed':0.},.95,0.,0.)['JawOpen']==0
assert stabilizer.update({'JawOpen':.06,'MouthClosed':.02},0.,0.,.01)['JawOpen']==0
assert stabilizer.update({'JawOpen':.5,'MouthClosed':.02},0.,0.,.02)['JawOpen']>.2
bits = bit_layout({k:{'TYPE':'T'} for k in ('MouthX1','MouthX2','MouthX4','MouthXNegative',
                                            'LipPucker1','LipPucker2','LipPucker4','Hat1')})
flags = encode_bits(bits, row(MouthX=-.54,LipPucker=1.))
assert flags[FT+'MouthXNegative'] and flags[FT+'MouthX4'] and not flags[FT+'MouthX2']
assert all(flags[FT+'LipPucker'+s] for s in '124') and len(flags)==7

lip_blob = bytearray(102)
lip_blob[:8] = bytes(range(8))
lip_blob[10:14] = bytes(range(4))
for i,name in enumerate(FACE_SHAPES):
    if name.startswith(('LipPucker','LipFunnel')):
        lip_blob[14+i] = 194
    if name=='TongueOut':
        lip_blob[14+i]=95
lip_packet = osc_blob('/tracking/face/v1',lip_blob)
lip_profile = Calibration({}, {BASE:row(LipPucker=.2), '嘟嘴':row(LipPucker=.76,LipFunnel=.76)})
blob_values = {}
patch_packet(normalize_input_packet(lip_packet),{},values=blob_values)
patched = patch_face_packet(lip_packet,{},overrides=transform(blob_values,lip_profile,1,None))
assert patched[:42] == lip_packet[:42]
assert patched[42+FACE_SHAPES.index('TongueOut')] == 95
assert patched[42+FACE_SHAPES.index('LipPuckerLowerLeft')] == 255
assert 85 <= patched[42+FACE_SHAPES.index('LipFunnelUpperLeft')] <= 90
assert 12 <= patched[42+FACE_SHAPES.index('LipFunnelLowerLeft')] <= 17
raw = bundle(message('/avatar/parameters/Unrelated', .25), message(key, .25))
changed = bytearray(raw)
values = {}
patch_packet(changed, curves, 1.0, values, (1.0,) * 14)
assert abs(struct.unpack('>f', changed[-4:])[0] - .5) < 1e-6
assert values[key] == .25

sink = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sink.bind(('127.0.0.1', 0))
sink.settimeout(2)
relay = Relay(input_port=0, output_port=sink.getsockname()[1])
sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    relay.configure(True, 1.0, curves)
    sender.sendto(raw, ('127.0.0.1', relay._socket.getsockname()[1]))
    forwarded, _ = sink.recvfrom(65535)
    assert abs(struct.unpack('>f', forwarded[-4:])[0] - .5) < 1e-6
    deadline = time.monotonic() + 1
    # The receiver can wake up before the relay increments its send counter.
    while (relay.count < 1 or relay.sent < 1) and time.monotonic() < deadline:
        time.sleep(.005)
    assert relay.count == relay.sent == 1
    sender.sendto(face_packet, ('127.0.0.1', relay._socket.getsockname()[1]))
    forwarded, _ = sink.recvfrom(65535)
    assert forwarded.startswith(face_packet[:20])
    forwarded_values = {}
    patch_packet(bytearray(normalize_input_packet(forwarded)), {}, values=forwarded_values)
    assert forwarded_values[jaw_key] == 1.0
    assert abs(forwarded_values['/avatar/parameters/FT/v2/EyeClosedRight'] - 64 / 255) < 1e-6
    relay.configure(True,1,profile)
    sender.sendto(bundle(*(message(k,v) for k,v in pout.items())),relay._socket.getsockname())
    output = {}
    patch_packet(sink.recv(65535),{},values=output)
    assert output[FT+'LipPucker'] > .99 and .18 < output[FT+'LipFunnel'] < .21
    # Sparse input changes only the axes. Pucker must smoothly decay too.
    for i in range(15):
        time.sleep(.01)
        sender.sendto(bundle(message(FT+'MouthX',.91),message(FT+'JawX',.73)),relay._socket.getsockname())
        patch_packet(sink.recv(65535),{},values=output)
        if i==0:
            assert 0 < output[FT+'LipPucker'] < 1
    assert output[FT+'LipPucker'] < .05 and output[FT+'MouthX'] > .95
    relay.configure(False, 1.0, {}, interpolate=True)
    sent_before=relay.sent
    values_seen=[]
    for value in (0.0,.25,.5,.75,1.0):
        sender.sendto(message(key,value),('127.0.0.1',relay._socket.getsockname()[1]))
        time.sleep(.02)
    deadline=time.monotonic()+.25
    while time.monotonic()<deadline:
        try:
            sample,_=sink.recvfrom(65535)
            output = {}
            patch_packet(sample,{},values=output)
            values_seen.append(output[key])
        except socket.timeout:
            break
    assert len(values_seen)>=10,(len(values_seen),values_seen)
    assert any(.01 < value < .99 and abs(value*4-round(value*4))>.01 for value in values_seen),values_seen
    assert relay.sent-sent_before>=10
finally:
    relay.close()
    sender.close()
    sink.close()
print('OSC relay OK')
