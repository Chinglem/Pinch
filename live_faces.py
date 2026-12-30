"""Live face line art copied from the complex expressions replay preview."""
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

PAIRS = [
    ('张嘴','JawOpen','JawOpen'), ('闭唇','MouthClose','MouthClosed'),
    ('下巴前伸','JawForward','JawForward'), ('下巴向左','JawLeft','JawLeft'),
    ('下巴向右','JawRight','JawRight'), ('伸舌','TongueOut','TongueOut'),
    ('嘟嘴','MouthPucker','MouthPucker'),
]
for side, short, suffix in [('左','L','Left'),('右','R','Right')]:
    for title, raw, out in [('微笑','MouthSmile','MouthCornerPull'),
                            ('嘴角下沉','MouthFrown','MouthFrown'),
                            ('抬眉','BrowOuterUp','BrowOuterUp'),
                            ('皱眉','BrowDown','BrowLowerer'),
                            ('提颊','CheekSquint','CheekSquint'),
                            ('皱鼻','NoseSneer','NoseSneer')]:
        PAIRS.append((side+title,raw+'_'+short,out+suffix))
    PAIRS.append((side+'鼓腮','CheekPuff_'+short,'CheekPuff'+suffix))
    PAIRS.append((side+'抬上唇','MouthUpperUp_'+short,'MouthUpperUp'+suffix))
    PAIRS.append((side+'下唇下压','MouthLowerDown_'+short,'MouthLowerDown'+suffix))
PAIRS.extend([('嘴向左','MouthLeft','MouthLeft'),('嘴向右','MouthRight','MouthRight'),
              ('舌头向左','TongueLeft','TongueLeft'),('舌头向右','TongueRight','TongueRight'),
              ('收圆','MouthFunnel','MouthFunnel')])

# Convert the target template to the same channel names as the live output.
def template_output(weights, direction=0.):
    def mean(prefix):
        return sum(weights.get(prefix+s,0.) for s in 'LR')*.5
    result={
        'JawOpen':weights.get('JawDrop',0.), 'MouthClosed':weights.get('LipsToward',0.),
        'JawForward':weights.get('JawThrust',0.), 'MouthPucker':mean('LipPucker'),
        'MouthFunnel':sum(weights.get('LipFunneler'+s,0.) for s in ('Lt','Rt','Lb','Rb'))*.25,
        'TongueOut':weights.get('TongueOut',0.),
        'TongueLeft':max(0.,-direction), 'TongueRight':max(0.,direction),
    }
    for side in ('Left','Right'):
        short=side[0]
        result['Jaw'+side]=weights.get('JawSideways'+side,0.)
        result['Mouth'+side]=weights.get('Mouth'+side,0.)
        for dst,src in [('MouthCornerPull','LipCornerPuller'),('MouthFrown','LipCornerDepressor'),
                        ('BrowOuterUp','OuterBrowRaiser'),('BrowLowerer','BrowLowerer'),
                        ('CheekSquint','CheekRaiser'),('NoseSneer','NoseWrinkler'),
                        ('CheekPuff','CheekPuff'),('MouthUpperUp','UpperLipRaiser'),
                        ('MouthLowerDown','LowerLipDepressor')]:
            result[dst+side]=weights.get(src+short,0.)
    return result


def compare(raw, output, direction=0.):
    if 'JawDrop' in output and 'JawOpen' not in output:
        output=template_output(output,direction)
    raw=raw.copy()
    output=output.copy()
    for side,sign in (('Left',-1),('Right',1)):
        raw.setdefault('CheekPuff_'+side[0],raw.get('CheekPuff'))
        output.setdefault('CheekPuff'+side,output.get('CheekPuff',raw['CheekPuff_'+side[0]]))
        raw.setdefault('Tongue'+side,max(0.,sign*direction))
        tx=output.get('TongueX',direction)
        output.setdefault('Tongue'+side,max(0.,sign*tx))
        output.setdefault('MouthFrown'+side,output.get('MouthCornerDepress'+side))
        output.setdefault('BrowLowerer'+side,output.get('BrowDown'+side))
    output.setdefault('TongueOut',raw.get('TongueOut'))
    output.setdefault('MouthClosed',output.get('MouthClose',raw.get('MouthClose')))
    for name in ('MouthPucker','MouthFunnel'):
        if name not in output:
            values=[v for k,v in output.items() if k.startswith(name) and v is not None]
            output[name]=sum(values)/len(values) if values else raw.get(name)
    return [[raw.get(a),output.get(b)] for _,a,b in PAIRS]


class Bars(QWidget):
    pairs = None
    empty_text = '连接头显后开始录制，或打开已有片段'
    lids = None
    show_faces = False
    single = None

    def faces(self,p):
        # Mirror the face preview so its movement matches a front camera view.
        columns=range(2) if self.single is None else (self.single,)
        for col in columns:
            color=('#87bcff','#69dfbe')[col]
            v={key:max(0.,min(1.,pair[col] or 0.))
               for (_,_,key),pair in zip(PAIRS,self.pairs)}
            p.save()
            center=.5 if self.single is not None else .25+.5*col
            p.translate(self.width()*center,self.height()/2)
            scale=min(self.width()/(260 if self.single is not None else 520),self.height()/300)
            p.scale(-scale,scale)
            p.setPen(QPen(QColor(color),3,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            jaw_x=25*(v['JawLeft']-v['JawRight'])
            jaw=v['JawOpen']
            # Shared jaw and closure lower the sealed lips. Only excess jaw opens them.
            down=min(jaw,v['MouthClosed'])
            gap=52*max(0.,jaw-down)
            chin=102+30*jaw-6*v['JawForward']
            face=QPainterPath(QPointF(-94,-14))
            face.cubicTo(-94,-154,94,-154,94,-14)
            for sign,side in ((1,'Left'),(-1,'Right')):
                puff=v['CheekPuff'+side]
                edge=sign*(85+24*puff)
                if sign>0:
                    face.cubicTo(94,6,edge+7*puff,16,edge,38)
                    face.cubicTo(edge-5,69,jaw_x+35,chin,jaw_x,chin)
                else:
                    face.cubicTo(jaw_x-35,chin,edge+5,69,edge,38)
                    face.cubicTo(edge-7*puff,16,-94,6,-94,-14)
            p.drawPath(face)
            mouth_x=jaw_x*.65+25*(v['MouthLeft']-v['MouthRight'])
            mouth_y=43+26*down
            rounded=max(v['MouthPucker'],v['MouthFunnel'])*(1-down)
            corners=[]
            for sign,side in ((-1,'Right'),(1,'Left')):
                x=sign*40
                brow=v['BrowLowerer'+side]
                y=-49-17*v['BrowOuterUp'+side]+10*brow
                p.drawLine(QPointF(x-sign*20,y+9*brow),QPointF(x+sign*18,y))
                opened,wide=self.lids[0 if sign>0 else 1] if self.lids else (1.,0.)
                height=max(0.,min(1.,opened))*(10-5*v['CheekSquint'+side])+8*wide
                if height<1.5:
                    p.drawLine(QPointF(x-9,-19),QPointF(x+9,-19))
                else:
                    p.drawEllipse(QPointF(x,-19),8,height)
                puff=v['CheekPuff'+side]
                if puff>.08:
                    p.save()
                    p.setOpacity(.68*puff)
                    p.setBrush(QColor(color))
                    p.setPen(Qt.NoPen)
                    p.drawEllipse(QPointF(sign*(64+7*puff),31),10+10*puff,7+10*puff)
                    p.restore()
                nose=v['NoseSneer'+side]
                if nose>.1:
                    p.drawLine(QPointF(sign*9,12),QPointF(sign*(9+10*nose),12-8*nose))
                smile=v['MouthCornerPull'+side]
                frown=v['MouthFrown'+side]
                width=(36+14*smile)*(1-.69*rounded)
                corners.append(QPointF(mouth_x+sign*width,mouth_y-25*smile+23*frown+gap*.25))
            upper=(v['MouthUpperUpLeft']+v['MouthUpperUpRight'])*.5
            lower=(v['MouthLowerDownLeft']+v['MouthLowerDownRight'])*.5
            mouth=QPainterPath(corners[0])
            mouth.quadTo(QPointF(mouth_x,mouth_y-gap*.25-17*upper-10*rounded),corners[1])
            mouth.quadTo(QPointF(mouth_x,mouth_y+gap*1.75+17*lower+10*rounded),corners[0])
            p.fillPath(mouth,QColor('#090909'))
            p.drawPath(mouth)
            extension=v['TongueOut']
            if extension>.02:
                p.translate(mouth_x,mouth_y+gap*.2)
                tip=34*(v['TongueLeft']-v['TongueRight'])
                length=37*extension
                tongue=QPainterPath(QPointF(-11,0))
                tongue.cubicTo(-11,length*.55,tip-12,length,tip,length)
                tongue.cubicTo(tip+12,length,11,length*.55,11,0)
                tongue.closeSubpath()
                p.fillPath(tongue,QColor('#eb9398'))
            p.restore()

    def paintEvent(self,event):
        p = QPainter(self)
        if not self.pairs:
            p.setPen(QColor('#aeaeae'))
            p.drawText(self.rect(),Qt.AlignCenter | Qt.TextWordWrap,self.empty_text)
            return
        if self.show_faces:
            p.setRenderHint(QPainter.Antialiasing)
            self.faces(p)
            return
        h = self.height()//(len(PAIRS)//2)
        width = self.width()//2
        for i, ((name,_,_), (a,b)) in enumerate(zip(PAIRS,self.pairs)):
            col, row = divmod(i,len(PAIRS)//2)
            x,y = col*width,row*h
            p.setPen(QColor('#eeeeee'))
            p.drawText(x,y+h//2+5,name)
            for j,(value,color) in enumerate(((a,'#87bcff'),(b,'#69dfbe'))):
                top=y+h//2-12+14*j
                size=width-205
                p.fillRect(x+80,top+3,size,6,QColor('#383838'))
                p.setPen(QColor(color))
                if value is not None:
                    p.fillRect(x+80,top+3,round(size*min(1,max(0,value))),6,QColor(color))
                p.drawText(x+width-117,top+11,'—' if value is None else f'{value:.0%}')
            p.setPen(QColor('#dddddd'))
            p.drawText(x+width-64,y+h//2+5,'—' if None in (a,b) else f'{(b-a)*100:+.1f}')


class TemplateFace(Bars):
    def __init__(self, reference, directions):
        super().__init__()
        self.reference=reference
        self.directions=directions
        self.show_faces=True
        self.single=1
        self.setFixedHeight(166)
        self.set_pose('自然放松')

    def set_pose(self,pose):
        self.pose=pose
        # Side poses share the extension target and add the mapper's signed axis.
        weights=self.reference['伸舌' if pose in self.directions else pose]
        output=template_output(weights,self.directions.get(pose,0.))
        self.pairs=compare({},output)
        self.lids=tuple((1.-weights.get('EyesClosed'+s,0.),weights.get('UpperLidRaiser'+s,0.))
                        for s in 'LR')
        self.update()
