import ctypes, math, mmap, os, shutil, socket, struct, subprocess, tempfile, threading, time
from pathlib import Path
from output_vrcft import mapping_loop
from headset import pico
from avatar_bits import discover_avatar_parameters, AvatarError
from pinch_osc import _message, _boolean, _bundle, face_blob_packet
from collections import deque

ROOT=Path(__file__).resolve().parent
LOCAL=Path(os.environ['LOCALAPPDATA'])/'PicoSolo'
OSC_PARAMETER_ROOT='/avatar/parameters/'

def _channel(key):
    try:
        kind,name=key.split('|',1)
        return kind[:2],kind[2:],name
    except (AttributeError,ValueError):
        return '', '', ''


def _matches(path,version,name):
    parts=path.split('/')
    wanted=name.split('/')
    if version=='v2':
        return len(parts)>=len(wanted) and parts[-len(wanted):]==wanted
    if not parts or parts[-1]!=name:
        return False
    # VRCFT's v2 parameter family must stay separate from its old unprefixed names.
    return len(parts)<2 or not (len(parts[-2])>1 and parts[-2][0]=='v' and parts[-2][1:].isdigit())


def _route_rank(path,version,name):
    parts=path.split('/')
    parent=parts[:-len(name.split('/'))]
    if not parent:return 0
    if parent==['FT']:return 1
    return 2


def _resolve(types,version,name,allowed,by_leaf=None):
    leaf=name.rsplit('/',1)[-1]
    candidates=([path for kind in allowed for path in by_leaf.get((kind,leaf),())]
                if by_leaf is not None else
                [path for path,kind in types.items() if kind in allowed])
    matches=[path for path in candidates if _matches(path,version,name)]
    if not matches:return None
    return min(matches,key=lambda path:(_route_rank(path,version,name),path))


def layout(types,keys):
    """Match VRCFT 5.x names and legacy VRCFT 1.x–4.x names to avatar paths."""
    floats=[];booleans=[];bits=[]
    by_leaf={}
    for path,kind in types.items():
        by_leaf.setdefault((kind,path.rsplit('/',1)[-1]),[]).append(path)
    for key in keys:
        version,kind,name=_channel(key)
        if version not in ('v1','v2') or kind not in ('f','b') or not name:
            continue
        path=_resolve(types,version,name,('f',),by_leaf) if kind=='f' else _resolve(types,version,name,('T','F'),by_leaf)
        if path:
            address=OSC_PARAMETER_ROOT+path
            if kind=='f':floats.append((key,address))
            else:booleans.append((key,address))
        if kind!='f':
            continue
        flag_paths=[]
        for flag in (1,2,4,8,16,32,64,128):
            flag_path=_resolve(types,version,name+str(flag),('T','F'),by_leaf)
            if flag_path:flag_paths.append((flag,OSC_PARAMETER_ROOT+flag_path))
        if flag_paths:
            negative=_resolve(types,version,name+'Negative',('T','F'),by_leaf)
            bits.append((key,flag_paths,OSC_PARAMETER_ROOT+negative if negative else None))
    return floats,booleans,bits

def packets(row,plan,previous=None,force=False):
    floats,booleans,bits=plan
    if previous is None:previous={}
    msgs=[]
    for key,address in floats:
        value=row[key]
        cache=('f',key,address)
        if force or cache not in previous or abs(previous[cache]-value)>=.001 or (value==0 and previous[cache]!=0):
            msgs.append(_message(address,value))
            previous[cache]=value
    for key,address in booleans:
        state=row[key]>=.5
        cache=('b',key,address)
        if force or previous.get(cache)!=state:
            msgs.append(_boolean(address,state))
            previous[cache]=state
    for key,flags,negative in bits:
        value=row[key]
        range_size=1<<len(flags)
        magnitude=abs(value) if negative else max(0.,value)
        version,_,_=_channel(key)
        scale=range_size if version=='v2' else range_size-1
        code=min(range_size-1,int(max(0.,min(1.,magnitude))*scale))
        for bit,address in flags:
            cache=('bit',key,bit,address)
            state=bool(code&bit)
            if force or previous.get(cache)!=state:
                msgs.append(_boolean(address,state))
                previous[cache]=state
        if negative:
            cache=('negative',key,negative)
            state=value<0
            if force or previous.get(cache)!=state:
                msgs.append(_boolean(negative,state))
                previous[cache]=state
    for i in range(0,len(msgs),16):
        yield _bundle(msgs[i:i+16])

tick_ms=ctypes.windll.kernel32.GetTickCount64
tick_ms.restype=ctypes.c_ulonglong

class JawContact:
    def __init__(self):
        self.target=0.
        self.stamp=0.
        self.amount=0.
        self.last=0.

    def mark(self,weight,now):
        self.target=1. if weight>.995 else 0. if weight<.005 else weight
        self.stamp=now

    def apply(self,row,now,settings):
        # Apply after the template mix, before both float and binary encoding.
        if not settings[0] or settings[1]<=0 or now-self.stamp>.15:
            self.amount=0.
        else:
            dt=max(0,min(.025,now-self.last))
            delta=self.target-self.amount
            step=dt/(.045 if delta>0 else .085)
            self.amount+=max(-step,min(step,delta))
        self.last=now
        t=self.amount
        row['JawOpen']*=1-t

class Session:
    def __init__(self):
        LOCAL.mkdir(exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(prefix='PicoSolo-',ignore_cleanup_errors=True)
        self.dir=Path(self.tmp.name)
        for f in (ROOT/'host').iterdir():
            if f.is_file() and f.suffix in ('.dll','.ini','.json','.exe'):
                shutil.copyfile(f,self.dir/f.name)
        runtime=ROOT/'host'/'runtime'
        if runtime.is_dir():
            shutil.copytree(runtime,self.dir,dirs_exist_ok=True)
        module='VRCFTPicoModule.dll'
        if not (self.dir/module).exists():
            source=Path(os.environ['APPDATA'])/'VRCFaceTracking/CustomLibs/f3df57d5-1c5b-887d-abb0-be555e14bf09'/module
            if not source.is_file():
                raise FileNotFoundError('请先通过官方渠道安装 PICO Space Pro FT Module，或将合法取得的 VRCFTPicoModule.dll 放在 host 目录。')
            shutil.copyfile(source,self.dir/module)
        self.csv=self.dir/'SpaceProRaw.csv'
        self.mem=mmap.mmap(-1,512,tagname='PicoSoloTemplateV1')
        self.mem[:]=bytes(512)
        self.frames=deque(maxlen=3)
        self.capture_history=deque(maxlen=120)
        self.settings=True,.92,True,0.
        self.contact=JawContact()
        self.send=True
        self.report=['','']
        self.stop=threading.Event()
        self.endpoint=(None,None,{},False,'正在检测 VRChat')
        self.row={}
        self.compatible=False
        self.native_face=False
        self.status='正在连接 PICO'
        self.count=0
        self.samples=0
        self.groups=(1.,)*14
        self.proc=None
        self.threads=[threading.Thread(target=f,daemon=True) for f in (self.read,self.query,self.map,self.run)]
        for t in self.threads:t.start()

    def read(self):
        while not self.stop.is_set():
            try:
                for row,meta in pico(self.csv,.004,self.stop,latest=True):
                    if self.stop.is_set():return
                    if tick_ms()-meta["wallclock_ms"]>65:continue
                    self.samples+=1
                    stamp=time.monotonic()
                    self.frames.append((stamp,row,meta))
                    self.capture_history.append((stamp,row.copy(),meta))
            except (OSError,ValueError):pass
            self.stop.wait(.15)

    def query(self):
        while not self.stop.is_set():
            try:
                port,avatar_id,avatar,types=discover_avatar_parameters()
                full_face=(avatar.get('avatarfullfacetracking',{}).get('VALUE') or [False])[0] is True
                reason='没有匹配的 VRCFaceTracking 表情参数' if types else '当前头像没有可读取的面部参数'
                self.endpoint=(port,avatar_id,types,full_face,f'已连接 {port} · {reason}')
            except AvatarError as exc:
                self.endpoint=(None,None,{},False,str(exc))
            except OSError:
                self.endpoint=(None,None,{},False,'无法连接 VRChat OSCQuery mDNS 服务，请检查 OSC')
            except Exception as exc:
                self.endpoint=(None,None,{},False,f'解析 OSCQuery 失败 · {type(exc).__name__}')
            self.stop.wait(3)

    def configure_groups(self,groups):
        self.groups=groups
        struct.pack_into('<I14f',self.mem,352,0x464D3031,*groups)

    def map(self):
        mapping_loop(self,self.mem,self.stop,lambda:self.settings,self.report,lambda w,t:self.contact.mark(w*self.groups[0],t))

    def run(self):
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            while not self.stop.is_set():
                try:
                    with open(LOCAL/'host.log','wb') as log:
                        host_exe=self.dir/'PicoHost.exe'
                        portable_dotnet=self.dir/'dotnet.exe'
                        env=os.environ.copy()
                        if host_exe.is_file():
                            command=[str(host_exe),str(os.getpid())]
                        elif portable_dotnet.is_file():
                            env['DOTNET_ROOT']=str(self.dir)
                            env['DOTNET_ROOT_X64']=str(self.dir)
                            env['DOTNET_MULTILEVEL_LOOKUP']='0'
                            command=[str(portable_dotnet),'PicoHost.dll',str(os.getpid())]
                        else:
                            command=['dotnet','PicoHost.dll',str(os.getpid())]
                        self.proc=subprocess.Popen(command,env=env,
                            cwd=self.dir,stdout=subprocess.PIPE,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
                        pipe=self.proc.stdout
                        keys=pipe.readline().decode().strip().split(',')
                        if not any(k in keys for k in ('v1f|JawOpen','v2f|v2/JawOpen')):
                            raise RuntimeError('采集启动失败，请关闭 VRCFT 并检查 PICO 互联')
                        decoder=struct.Struct('<q%df'%len(keys))
                        previous={}
                        refresh=0
                        last=None
                        while not self.stop.is_set():
                            data=pipe.read(decoder.size)
                            if len(data)!=decoder.size:raise RuntimeError('采集中断，正在重连')
                            values=decoder.unpack(data)
                            if tick_ms()-values[0]>35:continue
                            if not self.frames or time.monotonic()-self.frames[-1][0]>.15:
                                self.status='等待头显数据 · 请检查 PICO 互联'
                                self.row={}
                                continue
                            endpoint=self.endpoint
                            if last is not endpoint:
                                if last!=endpoint:refresh=0
                                last=endpoint
                                port,_,types,full_face,reason=endpoint
                                plan=layout(types,keys)
                                self.native_face=full_face and all(f'blob/{i:03d}' in keys for i in range(102))
                                self.compatible=self.native_face or any(plan)
                            channels=dict(zip(keys,values[1:]))
                            if not all(map(math.isfinite,channels.values())):continue
                            row={}
                            for key,value in channels.items():
                                version,kind,name=_channel(key)
                                if kind!='f':continue
                                display=name.removeprefix('v2/')
                                if version=='v2':row[display]=value
                                elif display not in row:row[display]=value
                            self.contact.apply(row,time.monotonic(),self.settings)
                            self.row=row
                            jaw=row.get('JawOpen')
                            if jaw is not None:
                                for key in channels:
                                    version,kind,name=_channel(key)
                                    if (version=='v2' and name=='v2/JawOpen') or (version=='v1' and name=='JawOpen'):
                                        if kind=='f':channels[key]=jaw
                            if not self.send:refresh=0;self.status='已暂停发送'
                            elif not self.compatible:self.status=reason
                            else:
                                if self.native_face:
                                    sock.sendto(face_blob_packet(channels),('127.0.0.1',port))
                                    sent=True
                                else:
                                    now=time.monotonic()
                                    if now>=refresh:
                                        previous.clear()
                                        refresh=now+1.
                                    sent=False
                                    for packet in packets(channels,plan,previous,force=self.settings[2]):
                                        sock.sendto(packet,('127.0.0.1',port))
                                        sent=True
                                self.count+=int(sent)
                                kind='原生全脸包' if full_face else f'{len(plan[0])} 浮点  {len(plan[1])} 布尔  {len(plan[2])} 位参数'
                                self.status=f'正在发送至 {port} · {kind}'
                except (OSError,RuntimeError,ValueError) as e:self.status=str(e)[:48]
                finally:
                    if self.proc:
                        self.proc.kill()
                        self.proc.wait()
                        self.proc.stdout.close()
                self.stop.wait(2)

    def close(self):
        self.stop.set()
        if self.proc:self.proc.kill()
        for t in self.threads:t.join(.6)
        self.mem.close()
        self.tmp.cleanup()
