"""OSC endpoint settings shared by direct PICO and OSC relay windows."""
from ipaddress import IPv4Address
import json
import socket

def defaults(direct):
    return dict(input_ip='127.0.0.1',input_port=0 if direct else 9010,
                output_ip='127.0.0.1',output_port=0 if direct else 9000)

def validate(data,direct):
    result={}
    for side in ('input','output'):
        ip=IPv4Address(str(data[side+'_ip']).strip())
        port=data[side+'_port']
        if type(port)!=int or not (0 if direct else 1)<=port<=65535:
            raise ValueError
        if ip.is_multicast or ip.is_reserved or (ip.is_unspecified and side=='output'):
            raise ValueError
        result[side+'_ip']=str(ip)
        result[side+'_port']=port
    if result['input_port'] and result['input_port']==result['output_port']:
        if result['input_ip'] in ('0.0.0.0',result['output_ip']):
            raise ValueError
    return result

def load(directory,direct):
    try:
        return validate(json.loads((directory/'osc.json').read_text('utf8')),direct)
    except (ValueError,KeyError,TypeError,OSError):
        return defaults(direct)

def check_bind(values,current):
    addr=values['input_ip'],values['input_port']
    if addr!=(current['input_ip'],current['input_port']):
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as probe:
            probe.bind(addr)
