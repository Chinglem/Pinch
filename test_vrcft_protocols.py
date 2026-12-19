from avatar_bits import flatten_parameter_types
from pico_solo import layout, packets, connection_update
from pinch_osc import _blob_start, face_blob_packet


def test_connection_update():
    import json
    avatar={"parameters":{"CONTENTS":{"JawOpen":{"TYPE":"f"}}}}
    def snapshot():
        return connection_update(b'9015 '+json.dumps({"CONTENTS":avatar}).encode())
    assert snapshot()[:4]==(9015,None,{"JawOpen":"f"},False)
    avatar["change"]={"VALUE":["avtr_example"]}
    avatar["avatarfullfacetracking"]={"VALUE":[True]}
    assert snapshot()[:4]==(9015,"avtr_example",{"JawOpen":"f"},True)
    for state in [b'searching',b'loading',b'pending',b'offline']:
        assert connection_update(state)[:4]==(None,None,{},False)


def test_parameter_tree_flattening():
    tree={"FT":{"CONTENTS":{"v2":{"CONTENTS":{"JawOpen":{"TYPE":"f"}}}}},
          "JawOpen":{"TYPE":"T"}}
    assert flatten_parameter_types(tree)=={"FT/v2/JawOpen":"f","JawOpen":"T"}


def test_vrcft_5_versioned_paths():
    keys=["v2f|v2/JawOpen", "v2b|v2/JawOpen"]
    types={"FT/v2/JawOpen":"f", "FT/v2/JawOpen1":"T",
           "FT/v2/JawOpen2":"T", "FT/v2/JawOpenNegative":"T"}
    floats,booleans,bits=layout(types,keys)
    assert floats==[("v2f|v2/JawOpen", "/avatar/parameters/FT/v2/JawOpen")]
    assert not booleans
    assert bits==[("v2f|v2/JawOpen",
                   [(1,"/avatar/parameters/FT/v2/JawOpen1"),
                    (2,"/avatar/parameters/FT/v2/JawOpen2")],
                   "/avatar/parameters/FT/v2/JawOpenNegative")]

    standard=layout({"v2/JawOpen":"f"},["v2f|v2/JawOpen"])
    assert standard[0]==[("v2f|v2/JawOpen", "/avatar/parameters/v2/JawOpen")]


def test_vrcft_1_to_4_legacy_paths_and_types():
    keys=["v1f|JawOpen", "v1b|JawOpen", "v1f|EyesX", "v1f|LeftEyeLid",
          "v2f|v2/JawOpen"]
    types={"JawOpen":"f", "JawOpen1":"T", "JawOpen2":"T",
           "JawOpenNegative":"T", "EyesX":"f", "LeftEyeLid":"f"}
    floats,booleans,bits=layout(types,keys)
    assert ("v1f|JawOpen", "/avatar/parameters/JawOpen") in floats
    assert ("v1f|EyesX", "/avatar/parameters/EyesX") in floats
    assert ("v1f|LeftEyeLid", "/avatar/parameters/LeftEyeLid") in floats
    assert ("v1b|JawOpen", "/avatar/parameters/JawOpen") not in booleans
    assert not any(key=="v2f|v2/JawOpen" for key,_ in floats)
    assert bits[0][1]==[(1,"/avatar/parameters/JawOpen1"),
                        (2,"/avatar/parameters/JawOpen2")]

    bool_layout=layout({"JawOpen":"T"},["v1b|JawOpen"])
    messages=list(packets({"v1b|JawOpen":1.},bool_layout,{}))
    assert len(messages)==1 and b"/avatar/parameters/JawOpen" in messages[0]
    assert b",T\0\0" in messages[0]


def test_does_not_cross_protocol_prefixes():
    types={"FT/v2/JawOpen":"f", "v2/JawOpen":"f"}
    floats,_,_=layout(types,["v2f|v2/JawOpen", "v1f|JawOpen"])
    assert len(floats)==1
    assert floats[0][1]=="/avatar/parameters/v2/JawOpen"


def test_full_face_native_blob():
    values={f"blob/{index:03d}":index/255 for index in range(102)}
    packet=face_blob_packet(values)
    start=_blob_start(packet)
    assert start is not None
    assert packet.startswith(b"/tracking/face/v1\0")
    assert packet[start:start+102]==bytes(range(102))


def test_interpolated_frames_force_100hz_channel_updates():
    keys=["v1f|JawOpen", "v1b|ExpressionTrackingActive"]
    types={"JawOpen":"f", "ExpressionTrackingActive":"T"}
    plan=layout(types,keys)
    row={"v1f|JawOpen":.375,"v1b|ExpressionTrackingActive":1.}
    previous={}
    first=list(packets(row,plan,previous,force=True))
    second=list(packets(row,plan,previous,force=True))
    assert first and second
    assert first[0]==second[0]


def test_binary_quantization_matches_legacy_and_v2_channels():
    keys=["v1f|JawOpen", "v2f|v2/JawOpen"]
    types={"JawOpen1":"T", "JawOpen2":"T",
           "FT/v2/JawOpen1":"T", "FT/v2/JawOpen2":"T"}
    plan=layout(types,keys)
    by_version={key:(flags,negative) for key,flags,negative in plan[2]}
    assert by_version["v1f|JawOpen"][0]==[(1,"/avatar/parameters/JawOpen1"),
                                             (2,"/avatar/parameters/JawOpen2")]
    assert by_version["v2f|v2/JawOpen"][0]==[(1,"/avatar/parameters/FT/v2/JawOpen1"),
                                               (2,"/avatar/parameters/FT/v2/JawOpen2")]


def test_unhappy_pose_drives_corner_depressors():
    from output_vrcft import data
    from standard_template import load_samples
    from template_map import Mapper

    samples=load_samples("PICOSpacePro")
    baseline=samples["自然放松"]
    frown=baseline.copy()
    for key in ("MouthFrown_L", "MouthFrown_R"):
        frown[key]=min(1.,baseline[key]+.35)
    samples["嘴角下沉"]=frown
    mapper=Mapper(data["reference"],samples)
    output,active=mapper.predict(frown)
    assert "嘴角下沉" in [pose for pose,_ in active.values()]
    assert output["LipCornerDepressorL"]>.99
    assert output["LipCornerDepressorR"]>.99


def test_frown_with_open_jaw():
    from output_vrcft import data
    from standard_template import load_samples
    from template_map import Mapper

    samples=load_samples("PICOSpacePro")
    rest=samples["自然放松"]
    frown=dict(rest,MouthFrown_L=rest["MouthFrown_L"]+.28,
                    MouthFrown_R=rest["MouthFrown_R"]+.13)
    samples["嘴角下沉"]=frown
    mapper=Mapper(data["reference"],samples)
    opened=samples["张嘴到底"]
    for pose in ("自然放松","张嘴一半","张嘴到底","轻微微笑","大笑","嘟嘴","抿嘴"):
        out,_=mapper.predict(samples[pose])
        assert max(out["LipCornerDepressor"+s] for s in "LR")<.06,pose
    row=dict(opened,MouthFrown_L=opened["MouthFrown_L"]+.28,
                    MouthFrown_R=opened["MouthFrown_R"]+.13)
    out,_=mapper.predict(row)
    assert out["JawDrop"]>.75
    assert min(out["LipCornerDepressor"+s] for s in "LR")>.99
    row["MouthFrown_L"]=opened["MouthFrown_L"]+.15
    out,_=mapper.predict(row)
    assert .35<out["LipCornerDepressorL"]<.7
    assert out["LipCornerDepressorR"]>.99


if __name__=="__main__":
    test_connection_update()
    test_parameter_tree_flattening()
    test_vrcft_5_versioned_paths()
    test_vrcft_1_to_4_legacy_paths_and_types()
    test_does_not_cross_protocol_prefixes()
    test_full_face_native_blob()
    test_interpolated_frames_force_100hz_channel_updates()
    test_binary_quantization_matches_legacy_and_v2_channels()
    test_unhappy_pose_drives_corner_depressors()
    test_frown_with_open_jaw()
    print("VRCFT protocol compatibility OK")
