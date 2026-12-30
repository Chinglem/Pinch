import json, ctypes, math, mmap, os, shutil, socket, struct, subprocess, tempfile, threading, time
from pathlib import Path
from output_vrcft import mapping_loop
from headset import pico
import osc_settings
import steamlink
from avatar_bits import flatten_parameter_types
from pinch_osc import _message, _boolean, _bundle, face_blob_packet
from collections import deque

ROOT=Path(__file__).resolve().parent
LOCAL=Path(os.environ['LOCALAPPDATA'])/'PicoSolo'
MODULE_ID='f3df57d5-1c5b-887d-abb0-be555e14bf09'
MODULE_VERSIONS=('1.0.0','1.0.1')
OSC_PARAMETER_ROOT='/avatar/parameters/'

def selected_module_version(directory=LOCAL):
    try:
        version=json.loads((directory/'module-version.json').read_text('utf8'))['version']
    except (OSError,ValueError,KeyError,TypeError):
        return '1.0.0'
    return version if version in MODULE_VERSIONS else '1.0.0'

def connection_update(line):
    """Decode one snapshot from the dedicated VRCFT OSCQuery process."""
    states={
        b'searching':'未发现 VRChat OSCQuery',
        b'loading':'正在读取头像',
        b'pending':'等待头像参数',
        b'offline':'VRChat 连接中断',
    }
    if line in states:
        return None,None,{},False,states[line]
    number,body=line.split(b' ',1)
    port=int(number)
    if not 1<=port<=65535:raise ValueError('Invalid OSC port')
    avatar=json.loads(body)['CONTENTS']
    avatar_id=(avatar.get('change',{}).get('VALUE') or [None])[0]
    types=flatten_parameter_types(avatar['parameters'].get('CONTENTS',{}))
    full_face=avatar.get('avatarfullfacetracking',{}).get('VALUE')==[True]
    # Some clients omit /avatar/change until the first switch. Core still
    # accepts the parameter tree when the identity is unavailable.
    return port,avatar_id,types,full_face,'未检测到兼容的面部参数'


def route_endpoint(update,osc):
    if osc.get('output_target')=='basis':
        return osc['output_port'],None,{},False,'Basis VVEStudio · VRCFT v2 OSC'
    # A manual receiver can use native face packets without a local OSCQuery server.
    port=osc['output_port']
    if not port:return update
    if update[0] is None:
        return port,None,{},True,'手动直发'
    return (port,*update[1:])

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


def basis_layout(keys):
    """Route VRCFT v2 float channels to Basis-compatible avatar parameters."""
    types={}
    for key in keys:
        version,kind,name=_channel(key)
        if version=='v2' and kind=='f' and name:
            path='FT/v2/'+name.removeprefix('v2/')
            types[path]='f'
    return layout(types,keys)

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

def pico_module(module_version):
    module_dir=ROOT/'modules'/module_version
    module_path=module_dir/'VRCFTPicoModule.dll'
    try:
        metadata=json.loads((module_dir/'module.json').read_text('utf8'))
    except (OSError,ValueError) as exc:
        raise FileNotFoundError(f'缺少 PICO VRCFT {module_version} 模块文件。') from exc
    if (metadata.get('Version')!=module_version or metadata.get('ModuleId')!=MODULE_ID or
            metadata.get('DllFileName')!='VRCFTPicoModule.dll' or not module_path.is_file()):
        raise FileNotFoundError(f'PICO VRCFT {module_version} 模块文件不完整。')
    return module_path


class Session:
    def __init__(self,module_version='1.0.0',steamlink_port=None,send=True,*,osc=None):
        if module_version not in MODULE_VERSIONS:
            raise ValueError('不支持的 PICO VRCFT 模块版本。')
        LOCAL.mkdir(exist_ok=True)
        self.steamlink=steamlink.SteamLink(steamlink_port) if steamlink_port is not None else None
        module_path=None if self.steamlink else pico_module(module_version)
        self.module_version=module_version
        self.osc=osc_settings.load(LOCAL,True) if osc is None else osc
        self.tmp=tempfile.TemporaryDirectory(prefix='PicoSolo-',ignore_cleanup_errors=True)
        self.dir=Path(self.tmp.name)
        for f in (ROOT/'host').iterdir():
            if f.is_file() and f.name!='VRCFTPicoModule.dll' and f.suffix in ('.dll','.ini','.json','.exe'):
                shutil.copyfile(f,self.dir/f.name)
        if module_path:
            shutil.copyfile(module_path,self.dir/'VRCFTPicoModule.dll')
        self.csv=self.dir/'SpaceProRaw.csv'
        size=steamlink.RAW_OFFSET+steamlink.RAW_FRAME.size if self.steamlink else 512
        self.mem=mmap.mmap(-1,size,tagname='PicoSoloTemplateV1')
        self.mem[:]=bytes(size)
        self.frames=deque(maxlen=3)
        self.settings=True,.92,True,0.
        self.speech_config=None
        self.speech_mode=''
        self.contact=JawContact()
        self.send=send
        self.report=['','']
        self.stop=threading.Event()
        self.endpoint=(None,None,{},False,'正在检测 VRChat')
        self.row={}
        self.compatible=False
        self.native_face=False
        self.status='等待 Steam Link 串流' if self.steamlink else '正在连接 PICO'
        self.host_ready=False
        self.count=0
        self.samples=0
        self.configure_groups((1.,)*15)
        self.proc=None
        self.query_proc=None
        self.closed=False
        self.threads=[threading.Thread(target=f,daemon=True) for f in (self.read,self.query,self.map,self.run)]
        for t in self.threads:t.start()

    def read(self):
        if self.steamlink:
            if steamlink.port_conflict(self.osc,self.steamlink.port):
                self.steamlink.error='Steam Link 端口与 VRChat 端口冲突'
                return
            self.steamlink.listen(self.stop,self.publish_steamlink)
            return
        while not self.stop.is_set():
            try:
                for row,meta in pico(self.csv,.004,self.stop,latest=True):
                    if self.stop.is_set():return
                    if tick_ms()-meta["wallclock_ms"]>65:continue
                    self.samples+=1
                    stamp=time.monotonic()
                    self.frames.append((stamp,row,meta))
            except (OSError,ValueError):pass
            self.stop.wait(.15)

    def publish_steamlink(self,row,meta,raw):
        # A zero sequence invalidates the frame while its floats are copied.
        stamp=time.monotonic()
        steamlink.RAW_FRAME.pack_into(self.mem,steamlink.RAW_OFFSET,0,tick_ms(),*raw)
        struct.pack_into('<q',self.mem,steamlink.RAW_OFFSET,time.monotonic_ns())
        self.frames.append((stamp,row,meta))
        self.samples+=1

    def start_host(self,log,*args):
        portable=ROOT/'host'/'runtime'/'dotnet.exe'
        if not portable.is_file():portable=self.dir/'dotnet.exe'
        env=os.environ.copy()
        if portable.is_file():
            env.update(DOTNET_ROOT=str(portable.parent),DOTNET_ROOT_X64=str(portable.parent),
                       DOTNET_MULTILEVEL_LOOKUP='0')
        command=[str(portable) if portable.is_file() else 'dotnet','PicoHost.dll',str(os.getpid()),*args]
        return subprocess.Popen(command,env=env,cwd=self.dir,stdout=subprocess.PIPE,
                                stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)

    def query(self):
        while not self.stop.is_set():
            try:
                with open(LOCAL/'oscquery.log','wb') as log:
                    self.query_proc=self.start_host(log,'--oscquery',self.osc['input_ip'],str(self.osc['input_port']))
                    if self.stop.is_set():return
                    for line in self.query_proc.stdout:
                        if self.stop.is_set():return
                        update=route_endpoint(connection_update(line.strip()),self.osc)
                        if self.steamlink and update[0]==self.steamlink.port and self.osc['output_ip']=='127.0.0.1':
                            update=(None,None,{},False,'Steam Link 端口与 VRChat 端口冲突')
                        if update!=self.endpoint:self.endpoint=update
            except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError) as exc:
                self.status=str(exc)[:80]
            finally:
                if self.query_proc:
                    self.query_proc.kill()
                    self.query_proc.wait()
                    self.query_proc.stdout.close()
                    self.query_proc=None
                self.endpoint=(None,None,{},False,'OSCQuery 正在重启')
            self.stop.wait(3)

    def configure_groups(self,groups):
        struct.pack_into('<I15f',self.mem,352,0x464D3031,*groups)
        self.groups=groups

    def map(self):
        mapping_loop(self,self.mem,self.stop,lambda:self.settings,self.report,lambda w,t:self.contact.mark(w*self.groups[0],t))

    def run(self):
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            while not self.stop.is_set():
                try:
                    with open(LOCAL/'host.log','wb') as log:
                        self.proc=self.start_host(log,'--steamlink') if self.steamlink else self.start_host(log)
                        if self.stop.is_set():return
                        pipe=self.proc.stdout
                        keys=pipe.readline().decode().strip().split(',')
                        if not any(k in keys for k in ('v1f|JawOpen','v2f|v2/JawOpen')):
                            if self.steamlink:raise RuntimeError('面捕输出组件启动失败')
                            raise RuntimeError('采集启动失败，请关闭 VRCFT 并检查 PICO 互联')
                        self.host_ready=True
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
                                self.status='等待 Steam Link 串流' if self.steamlink else '等待头显数据 · 请检查 PICO 互联'
                                self.row={}
                                continue
                            endpoint=self.endpoint
                            if last is not endpoint:
                                if last!=endpoint:refresh=0
                                last=endpoint
                                port,_,types,full_face,reason=endpoint
                                plan=(basis_layout(keys) if self.osc.get('output_target')=='basis'
                                      else layout(types,keys))
                                self.native_face=full_face and all(f'blob/{i:03d}' in keys for i in range(102))
                                self.compatible=bool(port and (self.native_face or any(plan)))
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
                            elif not self.compatible or self.endpoint is not endpoint:self.status=reason
                            else:
                                if self.native_face:
                                    sock.sendto(face_blob_packet(channels),(self.osc['output_ip'],port))
                                    sent=True
                                else:
                                    now=time.monotonic()
                                    if now>=refresh:
                                        previous.clear()
                                        refresh=now+1.
                                    sent=False
                                    for packet in packets(channels,plan,previous,force=self.settings[2]):
                                        sock.sendto(packet,(self.osc['output_ip'],port))
                                        sent=True
                                self.count+=int(sent)
                                kind='原生全脸包' if full_face else f'{len(plan[0])} 浮点  {len(plan[1])} 布尔  {len(plan[2])} 位参数'
                                self.status=f"OSC → {self.osc['output_ip']}:{port} · {kind}"
                except (OSError,RuntimeError,ValueError) as e:self.status=str(e)[:48]
                finally:
                    self.host_ready=False
                    self.row={}
                    if self.proc:
                        self.proc.kill()
                        self.proc.wait()
                        self.proc.stdout.close()
                self.stop.wait(2)

    def close(self):
        if self.closed:return
        self.closed=True
        self.stop.set()
        processes=tuple(p for p in (self.proc,self.query_proc) if p)
        for proc in processes:
            if proc.poll() is None:proc.kill()
        for proc in processes:
            try:proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill();proc.wait()
        for t in self.threads:t.join(3)
        self.mem.close()
        self.tmp.cleanup()
