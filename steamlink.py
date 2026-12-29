"""Steam Link OSC input and conversion to Pinch's PICO calibration channels."""
import math
import select
import socket
import struct
import time

from headset import names
from pinch_osc import BUNDLE, _children


DEFAULT_PORT = 9015
RAW_OFFSET = 512
# Sequence, Windows tick count, meta70.txt in order, then four gaze angles in radians.
RAW_FRAME = struct.Struct('<qq74f')
FACE_PREFIX = b'/sl/xrfb/facew/'
GAZE_POINT = b'/sl/eyeTrackedGazePoint'
FACE_KEYS = {FACE_PREFIX + name.encode(): name for name in names}
for name in names:
    # SteamVR uses LB/LT instead of Lb/Lt, and both spellings of "tongue".
    if name.startswith(('LipFunneler', 'LipSuck')):
        FACE_KEYS[FACE_PREFIX + (name[:-1] + name[-1].upper()).encode()] = name
    if name.startswith('Tongue'):
        FACE_KEYS[FACE_PREFIX + name.replace('Tongue', 'Tounge').encode()] = name
        if name.endswith(('Palate', 'Velar')):
            FACE_KEYS[FACE_PREFIX + name.removeprefix('Tongue').encode()] = name

EYE_KEYS = {('/avatar/parameters/' + side + 'Eye' + axis).encode(): side[0] + axis
            for side in ('Left', 'Right') for axis in 'XY'}
EYE_KEYS[GAZE_POINT] = 'gaze'
CORE_WEIGHTS = frozenset(names[:63])
MAX_AGE = .15


def port_conflict(osc, port):
    return ((osc['input_port'] == port and osc['input_ip'] in ('127.0.0.1', '0.0.0.0'))
            or (osc['output_port'] == port and osc['output_ip'] == '127.0.0.1'))


def parse_osc(packet, depth=0):
    """Yield only finite Steam Link face and eye values from an OSC datagram."""
    if packet.startswith(BUNDLE):
        for child in _children(packet, depth):
            yield from parse_osc(child, depth + 1)
        return
    end = packet.find(b'\0')
    if end < 1:
        return
    address = packet[:end]
    key = FACE_KEYS.get(address) or EYE_KEYS.get(address)
    if not key:
        return
    offset = (end + 4) & ~3
    if address == GAZE_POINT:
        if len(packet) != offset + 20 or packet[offset:offset+8] != b',fff\0\0\0\0':
            return
        x, y, z = struct.unpack_from('>fff', packet, offset + 8)
        if z < 0 and all(map(math.isfinite, (x, y, z))):
            yield key, (math.atan2(x, -z), math.atan2(y, -z))
    elif len(packet) == offset + 8 and packet[offset:offset+4] == b',f\0\0':
        value, = struct.unpack_from('>f', packet, offset + 4)
        if math.isfinite(value):
            low = -1.0 if address in EYE_KEYS else 0.0
            yield key, max(low, min(1.0, value))


SIDE_MAP = {
    'BrowDown': 'BrowLowerer', 'BrowOuterUp': 'OuterBrowRaiser',
    'CheekSquint': 'CheekRaiser', 'EyeBlink': 'EyesClosed',
    'EyeLookDown': 'EyesLookDown', 'EyeLookUp': 'EyesLookUp',
    'EyeSquint': 'LidTightener', 'EyeWide': 'UpperLidRaiser',
    'MouthDimple': 'Dimpler', 'MouthFrown': 'LipCornerDepressor',
    'MouthLowerDown': 'LowerLipDepressor', 'MouthPress': 'LipPressor',
    'MouthSmile': 'LipCornerPuller', 'MouthStretch': 'LipStretcher',
    'MouthUpperUp': 'UpperLipRaiser', 'NoseSneer': 'NoseWrinkler',
}


def pico_row(weights, gaze):
    """Keep the two raw sides for VRCFT, merge only the PICO single-value channels."""
    row = {
        'JawForward': weights['JawThrust'], 'JawOpen': weights['JawDrop'],
        'JawLeft': weights['JawSidewaysLeft'], 'JawRight': weights['JawSidewaysRight'],
        'MouthLeft': weights['MouthLeft'], 'MouthRight': weights['MouthRight'],
        'MouthClose': weights['LipsToward'], 'MouthShrugLower': weights['ChinRaiserB'],
        'MouthShrugUpper': weights['ChinRaiserT'], 'TongueOut': weights['TongueOut'],
        'CheekPuff': max(weights['CheekPuffL'], weights['CheekPuffR']),
        'BrowInnerUp': (weights['InnerBrowRaiserL'] + weights['InnerBrowRaiserR']) * .5,
        'MouthPucker': (weights['LipPuckerL'] + weights['LipPuckerR']) * .5,
        'MouthFunnel': sum(weights['LipFunneler' + s] for s in ('Lt', 'Lb', 'Rt', 'Rb')) * .25,
        'MouthRollUpper': (weights['LipSuckLt'] + weights['LipSuckRt']) * .5,
        'MouthRollLower': (weights['LipSuckLb'] + weights['LipSuckRb']) * .5,
    }
    for side, inward, outward in (('L', 'Right', 'Left'), ('R', 'Left', 'Right')):
        for dest, source in SIDE_MAP.items():
            row[dest + '_' + side] = weights[source + side]
        row['EyeLookIn_' + side] = weights['EyesLook' + inward + side]
        row['EyeLookOut_' + side] = weights['EyesLook' + outward + side]
        row['Openness_' + side] = 1.0 - weights['EyesClosed' + side]
        row['GazeX_' + side], row['GazeY_' + side] = gaze[side]
    return row


class SteamLink:
    def __init__(self, port):
        self.port = port
        self.error = ''
        self.last_eye = self.last_face = 0.
        self.values = {}
        self.timestamps = {}
        self.pending = set()

    def ingest(self, packet, now):
        try:
            changes = dict(parse_osc(packet))
        except ValueError:
            return
        for key, value in changes.items():
            self.values[key] = value
            self.timestamps[key] = now
            if key in CORE_WEIGHTS or key.startswith('Tongue'):
                self.pending.add(key)
            else:
                self.last_eye = now

    def take_frame(self, now):
        # A face frame spans several UDP bundles. Eye-only updates must never
        # refresh a frozen expression or enable saving an incomplete calibration.
        pending, self.pending = self.pending, set()
        if 'JawDrop' not in pending:
            return None
        fresh = {key: value for key, value in self.values.items()
                 if now - self.timestamps[key] < MAX_AGE}
        weights = {key: fresh.get(key, 0.) for key in names}
        gaze = {}
        for side in 'LR':
            if 'gaze' in fresh:
                gaze[side] = fresh['gaze']
            elif side+'X' in fresh and side+'Y' in fresh:
                gaze[side] = (fresh[side+'X'] * math.pi/4, fresh[side+'Y'] * math.pi/4)
            else:
                gaze[side] = (
                    (weights['EyesLookRight'+side] - weights['EyesLookLeft'+side]) * math.pi/4,
                    (weights['EyesLookUp'+side] - weights['EyesLookDown'+side]) * math.pi/4,
                )
        self.last_face = now
        raw = (*weights.values(), *gaze['L'], *gaze['R'])
        # The preview can bridge a lost bundle, but calibration needs this burst's samples.
        received = pending.intersection(fresh)
        meta = {'complete': CORE_WEIGHTS <= received, 'tongue': 'TongueOut' in received}
        return pico_row(weights, gaze), meta, raw

    def listen(self, stop, publish):
        while not stop.is_set():
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                    sock.bind(('127.0.0.1', self.port))
                    self.error = ''
                    self.receive(sock, stop, publish)
            except OSError:
                self.error = 'Steam Link 端口不可用，请关闭占用端口的程序'
                stop.wait(1)

    def receive(self, sock, stop, publish):
        deadline = None
        while not stop.is_set():
            timeout = .08 if deadline is None else max(0., deadline - time.monotonic())
            if select.select([sock], [], [], timeout)[0]:
                packet = sock.recv(65535)
                self.ingest(packet, time.monotonic())
                if self.pending and deadline is None:
                    deadline = time.monotonic() + .002
            # Flush complete 70-weight bursts at once. Older 63-weight senders
            # and dropped packets get a small, bounded coalescing window.
            if deadline is not None and (len(self.pending) == len(names) or time.monotonic() >= deadline):
                frame = self.take_frame(time.monotonic())
                if frame is not None:
                    publish(*frame)
                deadline = None
