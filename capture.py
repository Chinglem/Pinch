from statistics import median
mouth=('mouth','lip','smile','frown','jaw','chin')
eyes=('eyelid','eyeblink','eyeclosed','eyeopen','eyesquint','eyewide')
smile=mouth+('cheek','eyesquint')
guides={
'自然放松':('自然放松','平视前方，放松眉毛和脸颊。嘴唇自然轻合，牙齿不要咬紧。可以正常眨眼，保持安静。',()),
'轻微微笑':('闭嘴微笑','像礼貌打招呼一样，嘴角轻轻向上提。双唇合拢，不露牙，保持下巴放松。',smile),
'露齿':('露齿 · 不笑','上下牙齿靠近，轻提上唇、下拉下唇露出门牙。嘴角保持平直，别往上提。',mouth+('nose',)),
'咧嘴笑':('露齿笑','上下牙轻轻合上，嘴角向两侧拉开并上扬，露出牙齿。保持笑容，下巴不要往下落。',smile),
'大笑':('张嘴大笑','先咧嘴露齿，再让下巴自然落下，牙齿明显分开，像笑出“哈哈”的瞬间。脸颊抬起，眼睛可以自然眯起。停在这个姿势，不用发声。',smile),
'整张嘴下移':('整张嘴下移','保持头部不动，双唇轻合，让上唇、下唇和两侧嘴角一起往下移。想象鼻子和上唇之间的距离变长，嘴缝保持近似水平。下巴可以自然跟随，别刻意撇嘴或张口。',mouth),
'嘴角下沉':('不开心 · 嘴角下垂','平视前方，双唇轻合。像受了委屈一样，把两边嘴角往下拉。下巴放松，别低头、张嘴或噘嘴。',('smilefrown','frown','mouthfrown','mouthcorner','lipcorner','chin')),
'张嘴一半':('张嘴一半','嘴角放松，像轻声说“啊”，把下巴放到舒适张口幅度的一半。不要微笑或噘嘴。',mouth),
'张嘴到底':('张嘴到底','嘴角放松，缓慢张到自己舒适的最大幅度。下巴保持居中，不要用力撑。',mouth),
'嘴向左':('闭嘴 · 向左歪嘴','双唇轻合，不露牙。把整张嘴往自己的左侧移，保持头部正直。',mouth),
'嘴向右':('闭嘴 · 向右歪嘴','双唇轻合，不露牙。把整张嘴往自己的右侧移，保持头部正直。',mouth),
'呲牙向左歪嘴':('龇牙 · 向左歪嘴','上下牙轻碰，拉开双唇露出门牙。保持合齿，把嘴唇往自己的左侧移，头不要跟着转。',mouth+('nose',)),
'呲牙向右歪嘴':('龇牙 · 向右歪嘴','上下牙轻碰，拉开双唇露出门牙。保持合齿，把嘴唇往自己的右侧移，头不要跟着转。',mouth+('nose',)),
'嘟嘴':('嘟嘴','双唇轻合，像要亲吻一样向前噘起。嘴角往中间收，放松下巴，避免张成圆口。',mouth),
'左侧鼓腮':('左侧鼓腮','嘴唇轻轻闭合，把你自己的左侧脸颊鼓起来，右侧脸颊放松。下巴居中，不要噘嘴、张嘴或转头。',('cheek','mouth','lip')),
'右侧鼓腮':('右侧鼓腮','嘴唇轻轻闭合，把你自己的右侧脸颊鼓起来，左侧脸颊放松。下巴居中，不要噘嘴、张嘴或转头。',('cheek','mouth','lip')),
'鼓腮':('双侧鼓腮','轻轻闭住嘴唇，让两侧脸颊同时鼓起。不要噘嘴或抬眉。',('cheek','mouth','lip')),
'呲牙笑':('龇牙笑 · 合齿','让上下牙轻轻相碰，嘴角向两边拉开并上扬，露出牙齿。保持微笑，下巴不要往下落。',smile),
'张嘴向左歪嘴':('张嘴 · 嘴向左','像说“啊”一样张嘴一半，保持牙齿分开，嘴唇向自己的左侧移。下巴可以自然跟随。',mouth),
'张嘴向右歪嘴':('张嘴 · 嘴向右','像说“啊”一样张嘴一半，保持牙齿分开，嘴唇向自己的右侧移。下巴可以自然跟随。',mouth),
'缩脸颊':('缩脸颊 · 吸腮','嘴唇轻合，轻轻向内吸，让两侧脸颊同时凹进去。尽量别噘嘴，不要咬住脸颊。',mouth+('cheek',)),
'伸舌':('伸舌','微微张口，舌尖向正前方伸出嘴唇。下巴不要左右移动。没有舌头通道可跳过。',('tongue',)),
'闭双眼':('闭双眼','轻轻闭上两只眼睛，像准备睡觉。眉毛放松，保持到结束，不要用力挤眼。',eyes),
'闭左眼':('闭左眼','闭上你自己的左眼，右眼自然睁开，保持到结束。尽量不牵动嘴角。',eyes),
'闭右眼':('闭右眼','闭上你自己的右眼，左眼自然睁开，保持到结束。尽量不牵动嘴角。',eyes),
'睁大眼':('睁大眼','平视前方，慢慢抬起上眼皮，像突然注意到远处的东西。尽量不抬眉。',eyes),
'抬眉':('抬眉','两边眉毛一起向上提，像听到意外消息。嘴巴放松，眼睛自然睁开。',('brow',)+eyes),
'皱眉':('皱眉','两侧眉头向中间靠拢并稍微下压，像在认真思考。不要用力闭眼。',('brow',))}
def name(k): return k.rsplit('/',1)[-1].lower()
def relevant(p,k):
    if p not in guides:return False
    n=name(k)
    if n.startswith(('eye','pupil')) and not n.startswith(eyes):return False
    return p=='自然放松' or n.startswith(guides[p][2])
def analyze(p,frames):
    cols={}
    for i,(_,row) in enumerate(frames):
        for k,(t,v) in row.items():cols.setdefault(k,{})[t]=(i,v)
    drop=set()
    if not p.startswith('闭'):
        for k,d in cols.items():
            if not name(k).startswith(('eyelid','eyeblink','eyeclosed','eyeopen')) or len(d)<5:continue
            m=median(v for i,v in d.values())
            for i,v in d.values():
                if (v-m if name(k).startswith(('eyeblink','eyeclosed')) else m-v)>.21:
                    drop.update(range(i-2,i+3))
    out={};noise=[];keep=0
    for k,d in cols.items():
        a=sorted(v for i,v in d.values() if i not in drop)
        if len(a)<5:continue
        out[k]=median(a)
        if relevant(p,k):
            noise.append(a[int(.9*len(a))]-a[int(.1*len(a))])
            keep=max(keep,len(a))
    valid=sum(i not in drop for i in range(len(frames)))
    score=round(max(0,100-180*max(noise,default=1)-30*(1-valid/max(1,len(frames)))))
    return out,score,keep,len(frames)-valid
