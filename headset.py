import ctypes as ct,struct,time,threading,os,math
from pathlib import Path
from collections import deque
names=Path(__file__).with_name('meta70.txt').read_text().split()
assert len(names)==70
def quest():
    lib=ct.WinDLL('kernel32',use_last_error=True)
    op=lib.OpenFileMappingW
    op.restype=ct.c_void_p
    h=op(4,0,'VirtualDesktop.BodyState')
    if not h:raise ct.WinError(ct.get_last_error())
    view=lib.MapViewOfFile
    view.restype=ct.c_void_p
    addr=view(ct.c_void_p(h),4,0,0,292)
    lib.CloseHandle(ct.c_void_p(h))
    if not addr:raise ct.WinError(ct.get_last_error())
    last=None
    try:
        while True:
            time.sleep(.004)
            b=ct.string_at(addr,292)
            if b==last or not b[0]&1 or b!=ct.string_at(addr,292):continue
            last=b
            v=struct.unpack_from('<72f',b,4)
            if all(map(math.isfinite,v)):
                yield dict(zip(names,v)),dict(flags=b[0],eye_following=b[1],confidence=v[70:])
    finally:lib.UnmapViewOfFile(ct.c_void_p(addr))

def pico(path=None,poll=.015,stop=None,latest=False):
    if path is None:
        path=next((Path(os.environ['APPDATA'])/'VRCFaceTracking/CustomLibs').glob('*/PicoRawLog.csv'),None)
    if not path:raise FileNotFoundError('等待 PicoRawLog.csv')
    with path.open('rb') as f:
        keys=f.readline().decode('utf-8-sig').strip().split(',')
        if 'JawOpen' not in keys:raise ValueError('PICO 日志表头不匹配')
        f.seek(0,2)
        while stop is None or not stop.is_set():
            pos=f.tell()
            if latest:
                end=os.fstat(f.fileno()).st_size
                if end-pos>2048:
                    f.seek(end-2048)
                    f.readline()
                    pos=f.tell()
            line=f.readline()
            if not line.endswith(b'\n'):
                f.seek(pos)
                st=path.stat()
                if st.st_size<pos or not os.path.samestat(os.fstat(f.fileno()),st):return
                time.sleep(poll)
                continue
            parts=line.strip().split(b',')
            if len(parts)!=len(keys):continue
            try:v=list(map(float,parts[1:])); stamp=int(parts[0])
            except ValueError:continue
            if all(map(math.isfinite,v)):yield dict(zip(keys[1:],v)),dict(wallclock_ms=stamp)
class Source:
    def __init__(self,reader):
        self.reader=reader
        self.frames=deque(maxlen=1500)
        self.error=''
        threading.Thread(target=self.run,daemon=True).start()
    def run(self):
        while True:
            try:
                for row,meta in self.reader():
                    self.error=''
                    self.frames.append((time.monotonic(),row,meta))
            except (OSError,ValueError) as e:self.error=str(e)
            time.sleep(1)
