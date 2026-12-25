"""Windows default microphone, short in-memory buffers only."""
import ctypes as c
import math
import time
from speech_shapes import estimate

class Header(c.Structure):
    _fields_=[('data',c.c_void_p),('length',c.c_uint32),('used',c.c_uint32),
              ('user',c.c_size_t),('flags',c.c_uint32),('loops',c.c_uint32),
              ('next',c.c_void_p),('reserved',c.c_size_t)]

def loudness(samples):
    if not samples:
        return 0.
    rms=math.sqrt(sum(v*v for v in samples)/len(samples))/32768
    # Ignore quiet background below -48 dBFS, reach full gain at -20 dBFS.
    return max(0.,min(1.,(20*math.log10(max(rms,1e-6))+48)/28))

def check(code):
    if code:
        raise OSError(f'Windows 音频错误 {code}')

class Microphone:
    def __init__(self):
        self.api=c.WinDLL('winmm')
        self.handle=c.c_void_p()
        self.buffers=[]
        self.last=time.monotonic()
        # WAVEFORMATEX, 16 kHz mono PCM, 20 ms per buffer.
        import struct
        fmt=c.create_string_buffer(struct.pack('<HHIIHHH',1,1,16000,32000,2,16,0))
        check(self.api.waveInOpen(c.byref(self.handle),-1,fmt,c.c_size_t(),c.c_size_t(),0))
        try:
            for _ in range(10):
                pcm=(c.c_int16*320)()
                header=Header(c.addressof(pcm),c.sizeof(pcm))
                check(self.api.waveInPrepareHeader(self.handle,c.byref(header),c.sizeof(header)))
                self.buffers.append((pcm,header))
                self.queue(header)
            check(self.api.waveInStart(self.handle))
        except Exception:
            self.close()
            raise

    def queue(self,header):
        header.used=0
        check(self.api.waveInAddBuffer(self.handle,c.byref(header),c.sizeof(header)))

    def read(self):
        now=time.monotonic()
        value=0.
        strongest=None
        for pcm,header in self.buffers:
            if header.flags & 1:  # WHDR_DONE
                if header.used:
                    self.last=now
                    samples=pcm[:header.used//2]
                    level=loudness(samples)
                    if level>value:
                        value=level
                        strongest=samples
                self.queue(header)
        if now-self.last>1.:
            raise OSError('麦克风未返回数据')
        return value,estimate(strongest) if value>0 else ""

    def close(self):
        if self.handle.value:
            self.api.waveInReset(self.handle)
            for pcm,header in self.buffers:
                self.api.waveInUnprepareHeader(self.handle,c.byref(header),c.sizeof(header))
            self.api.waveInClose(self.handle)
            self.handle.value=None
            self.buffers.clear()
