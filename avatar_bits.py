"""Discover VRChat OSCQuery over mDNS and read the active avatar's FT/v2 map."""
import http.client
import json
import socket
import struct
import time

from quest_mapping import QUEST, BASE, compact

PREFIX = '/avatar/parameters/FT/v2/'
SERVICE = '_oscjson._tcp.local.'
MDNS = ('224.0.0.251', 5353)


class AvatarError(Exception):
    pass


def _dns_qname(name):
    return b''.join(bytes((len(part),))+part.encode('ascii')
                    for part in name.rstrip('.').split('.')) + b'\0'


def _dns_name(packet, offset):
    labels=[]
    end=None
    for _ in range(128):
        if offset>=len(packet):
            raise ValueError('truncated DNS name')
        length=packet[offset]
        if length & 0xC0 == 0xC0:
            if offset+1>=len(packet):
                raise ValueError('truncated DNS pointer')
            if end is None:
                end=offset+2
            offset=((length & 0x3F)<<8)|packet[offset+1]
            continue
        offset+=1
        if length==0:
            return '.'.join(labels).lower()+'.', end if end is not None else offset
        if length & 0xC0 or offset+length>len(packet):
            raise ValueError('invalid DNS label')
        labels.append(packet[offset:offset+length].decode('ascii','replace'))
        offset+=length
    raise ValueError('DNS compression loop')


def _mdns_records(name=SERVICE,kind=12,timeout=1.1):
    query=(struct.pack('!HHHHHH',0,0,1,0,0,0)+_dns_qname(name)
           +struct.pack('!HH',kind,0x8001))
    records={}
    sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM,socket.IPPROTO_UDP)
    try:
        # QU asks the mDNS responder to reply directly to this ephemeral socket.
        # It avoids binding/joining the shared 5353 listener and its firewall prompt.
        sock.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_TTL,255)
        sock.settimeout(.08)
        deadline=time.monotonic()+timeout
        next_query=0.
        while time.monotonic()<deadline:
            now=time.monotonic()
            if now>=next_query:
                sock.sendto(query,MDNS)
                next_query=now+.3
            try:
                packet,_=sock.recvfrom(9000)
            except socket.timeout:
                continue
            if len(packet)<12 or not struct.unpack_from('!H',packet,2)[0]&0x8000:
                continue
            _,_,questions,answers,authority,additional=struct.unpack_from('!HHHHHH',packet)
            pos=12
            try:
                for _ in range(questions):
                    _,pos=_dns_name(packet,pos)
                    pos+=4
                for _ in range(answers+authority+additional):
                    name,pos=_dns_name(packet,pos)
                    if pos+10>len(packet):
                        raise ValueError('truncated DNS record')
                    kind,_,_,size=struct.unpack_from('!HHIH',packet,pos)
                    pos+=10
                    data=pos
                    finish=data+size
                    if finish>len(packet):
                        raise ValueError('truncated DNS rdata')
                    if kind==12:
                        value=_dns_name(packet,data)[0]
                    elif kind==33 and size>=7:
                        port=struct.unpack_from('!H',packet,data+4)[0]
                        target=_dns_name(packet,data+6)[0]
                        value=(target,port)
                    elif kind==1 and size==4:
                        value=socket.inet_ntoa(packet[data:finish])
                    elif kind==16:
                        values=[]
                        index=data
                        while index<finish:
                            length=packet[index]
                            index+=1
                            if index+length>finish:break
                            values.append(packet[index:index+length].decode('utf-8','replace'))
                            index+=length
                        value=tuple(values)
                    else:
                        value=None
                    if value is not None:
                        records.setdefault((name,kind),[]).append(value)
                    pos=finish
                found=records.get((name,kind),())
                if found and kind!=12:
                    break
                if kind==12 and found and all(
                        records.get((target,33)) for target in found):
                    break
            except (ValueError,IndexError,struct.error):
                continue
        return records
    except OSError as exc:
        raise AvatarError(f'无法监听 VRChat OSCQuery mDNS 广播：{exc}') from exc
    finally:
        sock.close()


def discover_avatar():
    records=_mdns_records()
    service_instances=records.get((SERVICE,12),())
    if not service_instances:
        records=_mdns_records(timeout=1.1)
        service_instances=records.get((SERVICE,12),())
    instances=[]
    for instance in service_instances:
        if not instance.startswith('vrchat-client-'):
            continue
        srvs=records.get((instance,33),())
        if not srvs:
            records.update(_mdns_records(instance,33,timeout=.7))
            srvs=records.get((instance,33),())
        for target,port in srvs:
            if 1024<=port<=65535:
                instances.append((instance,port,target))
    if not instances:
        raise AvatarError('未发现 VRChat OSCQuery mDNS 服务，请检查 VRChat 与 OSC')

    last_error=None
    for instance,port,_ in instances:
        def query(path):
            conn=http.client.HTTPConnection('127.0.0.1',port,timeout=.45)
            try:
                conn.request('GET',path)
                response=conn.getresponse()
                if response.status!=200:
                    raise AvatarError(f'OSCQuery {path} 返回 HTTP {response.status}')
                return json.loads(response.read(2**21))
            except (OSError,http.client.HTTPException,ValueError) as exc:
                raise AvatarError(f'无法连接 VRChat OSCQuery {port}') from exc
            finally:
                conn.close()

        try:
            host=query('/?HOST_INFO')
            if host.get('NAME','').lower()!=instance.split('.',1)[0]:
                continue
            output_port=host.get('OSC_PORT')
            if type(output_port) is not int or not 1<=output_port<=65535:
                raise AvatarError('VRChat 未报告有效的 OSC 接收端口')
            avatar=query('/avatar').get('CONTENTS',{})
            avatar_id=(avatar.get('change',{}).get('VALUE') or [None])[0]
            if 'parameters' not in avatar:
                raise AvatarError('已连接 VRChat，等待头像参数加载')
            nodes=avatar['parameters']
            for name in ('FT','v2'):
                nodes=nodes.get('CONTENTS',{}).get(name,{})
            return output_port,avatar_id,avatar,nodes.get('CONTENTS',{})
        except AvatarError as exc:
            last_error=exc
    if last_error:
        raise last_error
    raise AvatarError('未发现当前 VRChat 的 OSCQuery 服务')


def flatten_parameter_types(tree):
    """Return OSCQuery parameter types indexed by their full avatar-relative path."""
    result = {}

    def visit(contents, parent=''):
        if not isinstance(contents, dict):
            return
        for name, node in contents.items():
            if not isinstance(node, dict):
                continue
            path = f'{parent}/{name}' if parent else name
            kind = node.get('TYPE')
            if kind in ('f', 'T', 'F'):
                result[path] = kind
            visit(node.get('CONTENTS'), path)

    visit(tree)
    return result


def discover_avatar_parameters():
    """Discover all avatar parameters, including legacy and versioned FT paths."""
    port, avatar_id, avatar, _ = discover_avatar()
    tree = avatar.get('parameters', {}).get('CONTENTS', {})
    return port, avatar_id, avatar, flatten_parameter_types(tree)


def avatar_layout(output_port, *, channels=False):
    try:
        port,avatar_id,avatar,nodes=discover_avatar()
    except AvatarError:
        return None,{}
    if port!=output_port:
        return None,{}
    if not channels and avatar.get('avatarfullfacetracking',{}).get('VALUE')==[True]:
        return avatar_id,{}
    if channels:
        return avatar_id,{k:v.get('TYPE') for k,v in nodes.items()}
    return avatar_id,bit_layout(nodes)


def bit_layout(nodes):
    layout={}
    for name in QUEST[BASE]:
        flags=[n for n in (1,2,4,8,16,32,64,128)
               if nodes.get(name+str(n),{}).get('TYPE') in ('T','F')]
        if not flags or flags[-1]!=1<<(len(flags)-1):
            continue
        if nodes.get(name+'Negative',{}).get('TYPE') in ('T','F'):
            flags.append(0)
        layout[name]=flags
    return layout


def encode_bits(layout,values):
    row=compact({k[len(PREFIX):]:v for k,v in values.items() if k.startswith(PREFIX)})
    result={}
    for name,flags in layout.items():
        if name not in row:
            continue
        value=row[name]
        steps=2*max(flags)
        magnitude=abs(value) if 0 in flags else max(0.,value)
        code=min(steps-1,int(magnitude*steps))
        for bit in flags:
            key=PREFIX+name+(str(bit) if bit else 'Negative')
            result[key]=bool(code&bit) if bit else value<0
    return result
