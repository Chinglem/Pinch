import json
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from osc_settings import defaults, validate, check_bind, load
from pico_solo import route_endpoint
from pinch_osc import Relay, _message

def test_settings():
    d=defaults(True)
    for invalid in [dict(input_ip='no'),dict(output_ip='0.0.0.0'),dict(input_port=-1),
                    dict(output_port=65536),dict(input_port=9010,output_port=9010)]:
        try:validate(dict(d,**invalid),True)
        except ValueError:continue
        raise AssertionError(invalid)
    manual=dict(d,output_port=15098)
    pending=(None,None,{},False,'pending')
    assert route_endpoint(pending,d)==pending
    assert route_endpoint(pending,manual)[:4]==(15098,None,{},True)
    active=(9000,'avatar',{'JawOpen':'f'},False,'')
    assert route_endpoint(active,manual)==(15098,*active[1:])
    with TemporaryDirectory() as root:
        root=Path(root)
        (root/'osc.json').write_text(json.dumps(manual))
        assert load(root,True)==manual
        (root/'osc.json').write_text('bad')
        assert load(root,True)==d

def test_relay_addresses():
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sink:
        sink.bind(('127.0.0.2',0))
        sink.settimeout(2)
        port=sink.getsockname()[1]
        relay=Relay(input_ip='127.0.0.3',input_port=0,output_ip='127.0.0.2',output_port=port)
        try:
            addr=relay._socket.getsockname()
            assert addr[0]=='127.0.0.3'
            packet=_message('/avatar/parameters/FT/v2/JawOpen',.4)
            sink.sendto(packet,addr)
            assert sink.recv(1024)==packet
            try:check_bind(dict(input_ip=addr[0],input_port=addr[1]),defaults(False))
            except OSError:pass
            else:raise AssertionError('busy port accepted')
        finally:relay.close()

if __name__=='__main__':
    test_settings()
    test_relay_addresses()
    print('OSC settings OK')
