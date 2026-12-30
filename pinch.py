import sys,ctypes,os,json,time
from collections import deque
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QPointF,QRectF
from PySide6.QtGui import QPainter,QColor,QPen,QFont,QIcon,QPainterPath,QLinearGradient,QPixmap
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QFrame,QVBoxLayout,QHBoxLayout,QStackedWidget,QSlider,QComboBox,QListWidget,QGridLayout,QMessageBox,QProgressBar,QSizePolicy,QButtonGroup)
import osc_settings
from localization import EN, POSES_EN, translate
from PySide6.QtWidgets import QLineEdit, QSpinBox
from capture import analyze,guides
from pinch_osc import Relay,POSES,Calibration
from quest_mapping import EXTRA
ROOT=Path(__file__).resolve().parent
HOME=Path(os.environ['LOCALAPPDATA'])/'FaceMotion'
HOME.mkdir(parents=True,exist_ok=True)
GROUPS=['张嘴','下巴左右','下巴前伸','嘴巴左右','微笑','嘴角下沉','露齿与咧嘴','嘟嘴','鼓腮','闭唇与抬唇','抬眉','皱眉','提颊与皱鼻','闭眼校准']
def write(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False),'utf8')
    tmp.replace(path)
def read(path,default):
    try:return json.loads(path.read_text('utf8'))
    except (OSError,ValueError):return default
STYLE="""
QWidget{font:14px "Microsoft YaHei UI";color:#efefef;}
QMessageBox,QInputDialog,#main{background:#141414}
QInputDialog QSpinBox{background:#303030;border:1px solid #555;border-radius:6px;padding:6px}
QLabel{background:transparent}
QLabel#title{font-size:23px;font-weight:700}
QLabel#h{font-size:16px;font-weight:600}
QLabel#dim{color:#aeaeae;font-size:13px}
QLabel#mono{font: bold 13px "Segoe UI";color:#aaaaaa;letter-spacing:2px}
QLabel#value{font:600 21px "Segoe UI";color:#fafafa}
QLabel#live{background:#393939;color:#eeeeee;padding:6px 13px;border-radius:15px;font-size:13px}
QFrame#card{background:#212121;border:1px solid #363636;border-radius:17px}
QPushButton{border:0;background:#353535;border-radius:10px;padding:9px 17px;font-weight:500}
QPushButton:hover{background:#484848}
QPushButton#nav{color:#bebebe;background:transparent}
QPushButton#nav:checked,QPushButton#primary{background:#ebebeb;color:#151515}
QPushButton#nav:hover:!checked{background:#313131}
QPushButton#primary:hover{background:#ffffff}
QPushButton:disabled{color:#888888;background:#353535}
QPushButton#text{color:#dddddd;background:transparent;padding:6px 8px}
QPushButton#text:hover{background:#444444}
QSlider{background:transparent}
QComboBox{border:1px solid #505050;padding:8px 14px;background:#303030;border-radius:10px;min-width:152px}
QComboBox QAbstractItemView{background:#262626;selection-background-color:#505050;selection-color:#ebebeb}
QListWidget{border:0;background:transparent;outline:0}
QListWidget::item{height:35px;padding-left:10px;border-radius:7px}
QListWidget::item:selected{background:#494949;color:#ffffff}
QProgressBar{background:#444444;border:none;border-radius:4px;max-height:8px}
QProgressBar::chunk{border-radius:4px;background:#e0e0e0}
"""
def lab(t,kind=''):
    w=QLabel(t);w.setObjectName(kind);return w
def btn(t,fn,kind=''):
    b=QPushButton(t);b.setObjectName(kind);b.clicked.connect(lambda checked=False:fn());b.setCursor(Qt.PointingHandCursor);return b
PROFILE_FILE=HOME/'PinchCalibration.json'
def load_calibration():
    data=read(PROFILE_FILE,None)
    if isinstance(data,list) and len(data)==2 and all(isinstance(v,dict) for v in data):
        return data
    defaults=read(ROOT/'calibration.json',[{},{}])
    reference=defaults[0] if isinstance(defaults,list) and defaults and isinstance(defaults[0],dict) else {}
    data=[reference,{}]
    write(PROFILE_FILE,data)
    return data
def layout(parent=None,h=False,pad=0,gap=12):
    a=(QHBoxLayout if h else QVBoxLayout)(parent);a.setContentsMargins(pad,pad,pad,pad);a.setSpacing(gap);return a
def line(*widgets):
    a=layout(h=True)
    for w in widgets:
        if w is None:a.addStretch()
        else:a.addWidget(w)
    return a
def card(parent,pad=20):
    w=QFrame();w.setObjectName('card');parent.addWidget(w);return layout(w,pad=pad)
class Toggle(QPushButton):
    def __init__(self,title,small=False):
        super().__init__();self.setAccessibleName(title);self.setCheckable(True);self.setChecked(True)
        self.setFixedSize(36 if small else 46,20 if small else 26);self.setCursor(Qt.PointingHandCursor)
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);p.setPen(Qt.NoPen)
        h=self.height();p.setBrush(QColor('#dfdfdf' if self.isChecked() else '#555555'));p.drawRoundedRect(self.rect(),h/2,h/2)
        p.setBrush(QColor('#181818' if self.isChecked() else '#eeeeee'));p.drawEllipse(self.width()-h+3 if self.isChecked() else 3,3,h-6,h-6)
        if self.hasFocus():p.setPen(QPen(QColor('#ffffff'),1));p.setBrush(Qt.NoBrush);p.drawRoundedRect(self.rect().adjusted(1,1,-1,-1),h/2,h/2)
class LineSlider(QSlider):
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        left=8;right=max(left+1,self.width()-8);y=self.height()/2
        fraction=(self.sliderPosition()-self.minimum())/max(1,self.maximum()-self.minimum())
        x=left+(right-left)*fraction
        p.setPen(QPen(QColor('#d0d0d0' if self.isEnabled() else '#777777'),4,Qt.SolidLine,Qt.RoundCap))
        p.drawLine(QPointF(left,y),QPointF(x,y))
        p.setPen(QPen(QColor('#bdbdbd' if self.isEnabled() else '#777777'),2))
        p.setBrush(QColor('#eeeeee' if self.isEnabled() else '#444444'))
        p.drawEllipse(QPointF(x,y),6,6)
        p.end()
def slider(title,value,number):
    s=LineSlider(Qt.Horizontal);s.setAccessibleName(title);s.setRange(0,100);s.setFixedHeight(22)
    s.valueChanged.connect(lambda v:number.setText(str(v)+'%'));s.setValue(value);number.setText(str(value)+'%')
    return s
class Graph(QWidget):
    def __init__(self):
        super().__init__();self.setMinimumHeight(166);self.setMaximumHeight(234)
        self.points=deque([None]*144,maxlen=144);self.rate=(0,0);self.device='VRCFT face data';self.english=False
        self.visible_series=[True,True,True,True]
        self.setMouseTracking(True)
    def legend_items(self):
        items=[(25,'━   嘴部开合','#ffffff'),(133,'┄   嘴角上扬','#aaaaaa')]
        if getattr(self,'eye_tracking',False):
            items.extend([(255,'━   左眼开合','#7fc8ff'),(385,'━   右眼开合','#ffb86b')])
        return items
    def mouseMoveEvent(self,event):
        y=self.height()-19
        self.setCursor(Qt.PointingHandCursor if abs(event.position().y()-y)<15 and any(
            x-7<=event.position().x()<=x+120 for x,_,_ in self.legend_items()) else Qt.ArrowCursor)
    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton and abs(event.position().y()-(self.height()-19))<15:
            for index,(x,_,_) in enumerate(self.legend_items()):
                if x-7<=event.position().x()<=x+120:
                    self.visible_series[index]=not self.visible_series[index]
                    self.update()
                    event.accept()
                    return
        super().mousePressEvent(event)
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        w=self.width();h=self.height()
        p.setPen(Qt.NoPen);p.setBrush(QColor('#0d0d0d'));p.drawRoundedRect(self.rect(),18,18)
        def text(x,y,t,color,size,bold=False):
            p.setPen(QColor(color));f=QFont('Microsoft YaHei UI');f.setPixelSize(size);f.setBold(bold);p.setFont(f);p.drawText(x,y,t)
        text(24,35,translate(self.device,self.english),'#f5f5f5',18,True)
        text(w-255,33,translate('采样   %d Hz     输出   %d Hz',self.english)%self.rate,'#bfbfbf',13)
        for index,(x,label,color) in enumerate(self.legend_items()):
            text(x,h-19,translate(label,self.english),color if self.visible_series[index] else '#555555',12)
        for i in range(4):
            y=56+(h-104)*i/3;p.setPen(QPen(QColor('#303030'),1));p.drawLine(24,int(y),w-24,int(y))
        colors=('#ffffff','#aaaaaa','#7fc8ff','#ffb86b')
        for j,color in enumerate(colors[:4 if getattr(self,'eye_tracking',False) else 2]):
            if not self.visible_series[j]:continue
            path=QPainterPath();new=True
            for i,values in enumerate(self.points):
                if values is None:new=True;continue
                x=24+(w-48)*i/(self.points.maxlen-1);y=h-48-(h-104)*min(1,max(0,values[j]))
                if new:path.moveTo(x,y)
                else:path.lineTo(x,y)
                new=False
            p.setPen(QPen(QColor(color),2.1,Qt.DashLine if j else Qt.SolidLine));p.setBrush(Qt.NoBrush);p.drawPath(path)
            if not new:p.setBrush(QColor(color));p.drawEllipse(QPointF(x,y),3,3)
        p.end()
class ExpressionSketch(QWidget):
    def __init__(self):
        super().__init__()
        self.pose='自然放松'
        self.setMinimumHeight(154)
        self.setMaximumHeight(166)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
    def set_pose(self,pose):
        self.pose=pose
        self.update()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        w,h=self.width(),self.height()
        p.setPen(QPen(QColor('#777777'),1,Qt.DashLine))
        p.drawRoundedRect(1,1,w-2,h-2,12,12)
        scale=min((w-32)/160,(h-22)/190)
        p.save();p.translate(w/2,h/2-7);p.scale(scale,scale)
        ink=QColor('#d4d4d4');soft=QColor('#aaaaaa');dark=QColor('#242424')
        def pen(color=ink,width=2):
            p.setPen(QPen(color,width,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
        face=QPainterPath();face.moveTo(0,-80)
        face.cubicTo(-48,-78,-66,-48,-62,-8)
        face.cubicTo(-60,34,-42,70,0,82)
        face.cubicTo(42,70,60,34,62,-8)
        face.cubicTo(66,-48,48,-78,0,-80)
        pen();p.drawPath(face)
        raised=self.pose=='抬眉';frown=self.pose=='皱眉'
        for side in (-1,1):
            x=side*27
            brow=QPainterPath();brow.moveTo(x-14,-39)
            brow.cubicTo(x-5,-(49 if raised else 43),x+5,-(49 if raised else 43),x+14,-39)
            if frown:
                brow=QPainterPath();brow.moveTo(x-14,-43);brow.lineTo(x+14,-37)
            pen(soft,2.5);p.drawPath(brow)
            eye=QPainterPath();eye.moveTo(x-14,-22)
            if self.pose in ('闭双眼','闭左眼' if side<0 else '闭右眼'):
                eye.quadTo(x,-15,x+14,-22)
                pen(ink,2.5);p.drawPath(eye)
                continue
            eye.cubicTo(x-7,-31,x+7,-31,x+14,-22)
            eye.cubicTo(x+7,-13,x-7,-13,x-14,-22)
            pen();p.drawPath(eye)
            p.setPen(Qt.NoPen);p.setBrush(soft);p.drawEllipse(QPointF(x,-22),3,3)
        nose=QPainterPath();nose.moveTo(-4,-8);nose.cubicTo(-8,5,-9,11,-3,12)
        nose.cubicTo(0,14,3,14,5,11)
        pen(soft,1.8);p.drawPath(nose)
        key=self.pose
        mx=0;my=43
        if '向左' in key:mx=-14
        elif '向右' in key:mx=14
        elif key=='整张嘴下移':my+=8
        p.save();p.translate(mx,my)
        smile=key in ('轻微微笑','咧嘴笑','大笑')
        if key in ('嘴向左','嘴向右'):
            mouth=QPainterPath();mouth.moveTo(-20,0)
            mouth.cubicTo(-10,2,10,2,20,0)
            pen(ink,2.6);p.drawPath(mouth)
        elif key in ('伸舌','舌头向左','舌头向右'):
            dx={'伸舌':0,'舌头向左':-21,'舌头向右':21}[key]
            p.setPen(QPen(ink,2));p.setBrush(dark);p.drawEllipse(QRectF(-21,-6,42,16))
            tongue=QPainterPath();tongue.moveTo(-10,2);tongue.cubicTo(-10,12,dx-12,22,dx,22);tongue.cubicTo(dx+12,22,10,12,10,2);tongue.closeSubpath()
            p.setBrush(QColor('#666666'));p.drawPath(tongue)
        elif key=='嘟嘴':
            p.setPen(QPen(ink,2));p.setBrush(dark);p.drawEllipse(QRectF(-8,-6,16,13))
        elif key.startswith('张嘴') or key=='大笑':
            tall=19 if key in ('张嘴到底','大笑') else 11
            p.setPen(QPen(ink,2));p.setBrush(dark);p.drawEllipse(QRectF(-17,-6,34,tall))
            teeth=QPainterPath();teeth.moveTo(-12,-1);teeth.quadTo(0,2,12,-1)
            pen(soft,1.5);p.drawPath(teeth)
        elif key in ('咧嘴笑','露齿') or key.startswith('呲牙'):
            mouth=QPainterPath();mouth.moveTo(-24,-3)
            mouth.cubicTo(-12,1,12,1,24,-3)
            mouth.cubicTo(21,12,12,14,0,14)
            mouth.cubicTo(-12,14,-21,12,-24,-3)
            p.setPen(QPen(ink,2));p.setBrush(dark);p.drawPath(mouth)
            p.setPen(QPen(soft,1.5));p.drawLine(-19,2,19,2);p.drawLine(-12,3,-12,9);p.drawLine(0,3,0,11);p.drawLine(12,3,12,9)
        elif key=='嘴角下沉':
            # A single closed lip seam. Only the corners move down.
            mouth=QPainterPath();mouth.moveTo(-23,8)
            mouth.cubicTo(-15,-5,-8,-5,0,-5)
            mouth.cubicTo(8,-5,15,-5,23,8)
            pen(QColor('#f4f4f4'),3);p.drawPath(mouth)
            for side in (-1,1):
                p.save();p.scale(side,1)
                pen(soft,2)
                arrow=QPainterPath();arrow.moveTo(35,-10)
                arrow.quadTo(36,-2,32,5)
                arrow.moveTo(29,-1);arrow.lineTo(32,5);arrow.lineTo(38,2)
                p.drawPath(arrow);p.restore()
        else:
            mouth=QPainterPath();mouth.moveTo(-22,0)
            if key.endswith('鼓腮'):mouth.cubicTo(-10,9,10,9,22,0)
            elif key in ('轻微微笑','自然放松'):mouth.cubicTo(-11,(14 if smile else 6),11,(14 if smile else 6),22,0)
            else:mouth.cubicTo(-10,7,10,7,22,0)
            pen();p.drawPath(mouth)
        p.restore()
        if key in ('嘴向左','嘴向右','呲牙向左歪嘴','呲牙向右歪嘴'):
            p.save();p.scale(1 if mx>0 else -1,1)
            pen(soft,2)
            p.drawLine(-9,26,22,26)
            p.drawLine(22,26,16,21);p.drawLine(22,26,16,31)
            p.restore()
        if key=='缩脸颊':
            for x in (-1,1):
                pen(soft,2);p.drawLine(x*49,26,x*31,26)
                p.drawLine(x*31,26,x*37,20);p.drawLine(x*31,26,x*37,32)
        if key=='鼓腮':
            for x in (-1,1):
                cheek=QPainterPath();cheek.moveTo(x*39,23);cheek.cubicTo(x*47,18,x*51,19,x*54,25)
                pen(soft,1.6);p.drawPath(cheek)
        elif key in ('左侧鼓腮','右侧鼓腮'):
            side=-1 if key=='左侧鼓腮' else 1
            cheek=QPainterPath();cheek.addEllipse(QRectF(side*42-8,12,16,17))
            p.setPen(QPen(QColor('#d4d4d4'),1.8));p.setBrush(QColor(210,210,210,45));p.drawPath(cheek)
            pen(soft,1.8)
            p.drawLine(side*49,31,side*59,31)
            p.drawLine(side*59,31,side*54,27);p.drawLine(side*59,31,side*54,35)
        p.restore()
        p.end()

class Window(QWidget):
    calibration_page=1
    default_strength=92
    default_groups={}
    # Single-cheek targets are supplied by the PICO mapper.
    poses=[p for p in POSES if p not in ('左侧鼓腮','右侧鼓腮')]
    settings_dir=HOME
    direct_input=False
    profile=PROFILE_FILE
    load_data=staticmethod(load_calibration)
    interp_hint='关闭时跟随 VRCFT 原生频率'
    no_signal='没有收到 VRCFT 面捕数据，请检查 OSC 目标端口及头像 FullFaceTracking 状态。'

    def __init__(self,relay):
        super().__init__();self.relay=relay;self.setObjectName('main');self.setWindowTitle('Pinch')
        self.setWindowIcon(QIcon(str(ROOT/'pinch.ico')));self.setFixedSize(810,688)
        self.job=None;self.cfg=read(self.settings_dir/'settings.json',{});self.english=self.cfg.get('language')=='en';self.groups=[];self.data=self.load_data();self.rows=self.data[1]
        self.rate_at=time.monotonic();self.rate_counts=(0,0)
        a=layout(self,pad=24,gap=15)
        icon=lab('');icon.setPixmap(self.windowIcon().pixmap(42,42))
        self.status=lab('等待连接','live')
        self.header=line(icon,lab('Pinch','title'),None,self.status)
        a.addLayout(self.header)
        self.stack=QStackedWidget();self.nav=QButtonGroup(self);row=layout(h=True,gap=4)
        pages=[('实时',self.home),('校准',self.calibration),('高级设置',self.advanced),('使用说明',self.help),('设置',self.settings_page)]
        for i,(name,_) in enumerate(pages):
            b=btn(name,lambda k=i:self.page(k),'nav');b.setCheckable(True);self.nav.addButton(b,i);row.addWidget(b)
        row.addStretch();a.addLayout(row);a.addWidget(self.stack,1)
        for _,fn in pages:
            w=QWidget();self.stack.addWidget(w);fn(layout(w,gap=14))
        self.page(0)
        self.static_labels=[(w,w.text()) for w in self.findChildren(QWidget)
                     if isinstance(w,(QLabel,QPushButton)) and w.text() in EN and w is not self.status]
        self.accessible=[(w,w.accessibleName()) for w in self.findChildren(QWidget) if w.accessibleName()]
        self.apply_language()
        self.language.currentIndexChanged.connect(self.change_language)
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(50)
    def text_for(self,text):
        return translate(text,self.english)

    def pose_text(self,pose):
        return POSES_EN[pose] if self.english else guides[pose][:2]

    def change_language(self,index):
        cfg=dict(self.cfg,language='en' if index else 'zh')
        try:
            write(self.settings_dir/'settings.json',cfg)
        except OSError:
            self.language.blockSignals(True)
            self.language.setCurrentIndex(int(self.english))
            self.language.blockSignals(False)
            QMessageBox.warning(self,'Pinch',self.text_for('设置保存失败'))
            return
        self.cfg=cfg
        self.apply_language()

    def apply_language(self):
        self.english=self.graph.english=self.language.currentIndex()==1
        for widget,source in self.static_labels:
            widget.setText(self.text_for(source))
        for widget,source in self.accessible:
            widget.setAccessibleName(self.text_for(source))
        if hasattr(self,'output_target'):
            selected=self.output_target.currentData()
            self.output_target.blockSignals(True)
            self.output_target.clear()
            self.output_target.addItem(self.text_for('VRChat（自动发现）'),'vrchat')
            self.output_target.addItem(self.text_for('Basis VVEStudio'),'basis')
            self.output_target.setCurrentIndex(max(0,self.output_target.findData(selected)))
            self.output_target.blockSignals(False)
        for side,(ip,port) in self.osc_fields.items():
            if self.direct_input:port.setSpecialValueText(self.text_for('自动'))
            if self.english:
                name='OSC Receiver' if side=='input' else 'OSC Send'
            else:
                name='OSC 输入（OSC Receiver）' if side=='input' else 'OSC 输出（OSC Send）'
            self.osc_headings[side].setText(name)
            ip.setAccessibleName(name+' IPv4')
            port.setAccessibleName(name+' UDP')
        self.show_note(self.note_source)
        self.refresh(max(0,self.list.currentRow()))
        self.status.setText(self.text_for('等待连接'))
        self.graph.update()

    def show_note(self,source):
        self.note_source=source
        self.note.setText(self.text_for(source))

    def page(self,k):
        if self.job and k!=self.calibration_page:self.cancel()
        self.stack.setCurrentIndex(k);self.nav.button(k).setChecked(True)
        if k==self.calibration_page:
            self.list.verticalScrollBar().setValue(0)
    def home(self,a):
        self.graph=Graph();a.addWidget(self.graph,1)
        panel=card(a);self.home_panel=panel;self.power=Toggle('启用校准');self.power.setChecked(self.cfg.get('enabled',True))
        panel.addLayout(line(lab('启用校准','h'),None,self.power))
        num=lab('','value');self.master=slider('校准强度',self.cfg.get('strength',self.default_strength),num)
        panel.addLayout(line(lab('校准强度'),None,num));panel.addWidget(self.master)
        self.interp=Toggle('插帧')
        self.interp.setChecked(self.cfg.get('interpolate',True))
        panel.addLayout(line(lab('插帧'),None,self.interp))
        self.caption=lab('','dim')
        a.addLayout(line(self.caption,None,btn('打开校准',lambda:self.page(self.calibration_page),'primary')))
    def settings_page(self,a):
        direct=self.direct_input
        self.osc_current=osc_settings.load(self.settings_dir,direct)
        self.osc_headings={}
        self.osc_fields={}
        self.language=QComboBox()
        self.language.addItems(['简体中文','English'])
        self.language.setCurrentIndex(int(self.cfg.get('language')=='en'))
        self.language.setAccessibleName('界面语言')
        a.addLayout(line(lab('界面语言','h'),None,self.language))
        for side,name,tip in (
            ('input','OSC 输入', '接收 VRChat 头像切换通知。Steam Link 面捕端口在「实时」页设置。'
             if direct else '本机监听地址，接收面捕数据。'),
            ('output','OSC 输出','自动发现 VRChat，也可指定接收设备的端口。' if direct else '面捕数据发送目标。')):
            box=card(a,15)
            heading=lab(name,'h');box.addWidget(heading);self.osc_headings[side]=heading
            box.addWidget(lab(tip,'dim'))
            ip=QLineEdit()
            port=QSpinBox()
            port.setRange(0 if direct else 1,65535)
            for field in (ip,port):
                field.setStyleSheet('background:#303030;border:1px solid #555;border-radius:6px;padding:6px')
                field.setMinimumWidth(145)
            box.addLayout(line(lab('IPv4'),ip,lab('端口'),port))
            self.osc_fields[side]=(ip,port)
            if side=='output' and direct:
                self.output_target=QComboBox()
                self.output_target.addItem('VRChat（自动发现）','vrchat')
                self.output_target.addItem('Basis VVEStudio','basis')
                self.output_target.setAccessibleName('输出应用')
                box.addLayout(line(lab('输出应用'),self.output_target))
        def fill(values):
            for side,(ip,port) in self.osc_fields.items():
                ip.setText(values[side+'_ip'])
                port.setValue(values[side+'_port'])
            if direct:
                index=self.output_target.findData(values.get('output_target','vrchat'))
                self.output_target.setCurrentIndex(max(0,index))
        fill(self.osc_current)
        self.note=note=lab('','dim')
        self.note_source='保存并重启 Pinch 后，端口设置生效。'
        note.setWordWrap(True)
        def save():
            values={}
            for side,(ip,port) in self.osc_fields.items():
                values[side+'_ip']=ip.text()
                values[side+'_port']=port.value()
            if direct:
                values['output_target']=self.output_target.currentData()
            try:
                values=osc_settings.validate(values,direct)
                if direct and self.input_conflict(values):
                    self.show_note('Steam Link 端口与 VRChat 端口冲突')
                    return
                osc_settings.check_bind(values,self.osc_current)
            except ValueError:
                self.show_note('地址无效或输入输出冲突。')
                return
            except OSError:
                self.show_note('本机地址不可用或端口被占用。')
                return
            try:write(self.settings_dir/'osc.json',values)
            except OSError:
                self.show_note('设置保存失败')
                return
            self.show_note('已保存，请重启 Pinch。')
        def reset():
            fill(osc_settings.defaults(direct))
            self.show_note('已填入默认值，请保存。')
        a.addWidget(note)
        a.addLayout(line(btn('恢复默认',reset),None,btn('保存',save,'primary')))
        contributors=card(a,15)
        contributors.addWidget(lab('代码贡献者','h'))
        names=lab(
            '<a href="https://github.com/Chinglem">Chinglem</a>　'
            '<a href="https://github.com/7485qw">7485qw</a><br>'
            '<a href="https://github.com/Pasukalu">Pasukalu</a>　'
            '<a href="https://github.com/daa0v0">daa0v0</a>', 'dim')
        names.setOpenExternalLinks(True)
        names.setWordWrap(True)
        contributors.addWidget(names)
        a.addStretch()

    def advanced(self,a):
        a.addLayout(line(lab('分项校准','h'),None,btn('恢复默认',self.defaults,'text')))
        grid=QGridLayout();grid.setSpacing(14);a.addLayout(grid,1)
        self.group_names=(GROUPS[:12]+['舌头控制','闭眼校准']) if self.direct_input else GROUPS[:-1]
        rows=(len(self.group_names)+1)//2
        for col in range(2):
            w=QFrame();w.setObjectName('card');grid.addWidget(w,0,col);box=layout(w,pad=16,gap=6)
            for name in self.group_names[col*rows:(col+1)*rows]:
                toggle=Toggle(name,True);num=lab('','dim');num.setFixedWidth(44)
                s=slider(name,100,num);s.setMinimumWidth(90)
                t=lab(name);t.setFixedWidth(90)
                box.addLayout(line(toggle,t,s,num))
                toggle.toggled.connect(s.setEnabled)
                self.groups.append((toggle,s))
                enabled,value=self.cfg.get('groups',{}).get(name,self.default_groups.get(name,[True,100]))
                toggle.setChecked(enabled);s.setValue(value)
    def defaults(self):
        for name,(t,s) in zip(self.group_names,self.groups):
            enabled,value=self.default_groups.get(name,[True,100])
            t.setChecked(enabled);s.setValue(value)
    def create_pose_preview(self):
        return ExpressionSketch()

    def calibration(self,a):
        self.source_label=lab('','dim')
        self.count=lab('','dim')
        a.addLayout(line(self.source_label,self.count,None,btn('恢复初始档案',self.restore,'text')))
        row=layout(h=True,gap=14);a.addLayout(row,1)
        left=card(row,10);left_card=left.parentWidget();left_card.setFixedWidth(245)
        self.list=QListWidget();self.list.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding);left.addWidget(self.list,1)
        self.list.currentRowChanged.connect(self.explain)
        right=card(row,24);self.step=lab('','mono');self.heading=lab('','title');self.guide=lab('');self.guide.setWordWrap(True)
        self.msg=lab('','dim');self.msg.setWordWrap(True)
        self.sketch=self.create_pose_preview()
        self.progress=QProgressBar();self.progress.setTextVisible(False);self.progress.setValue(0)
        self.clear_record=btn('清除',self.clear_pose)
        self.record=btn('立即校准',self.start,'primary');self.next_record=btn('校准并切换到下一个',lambda:None)
        self.abort=btn('取消',self.cancel)
        self.abort.hide()
        for x in (self.heading,self.sketch,self.guide):right.addWidget(x)
        right.addStretch(1)
        right.addWidget(self.msg)
        right.addWidget(self.progress)
        controls=line(self.abort,self.clear_record,self.record,self.next_record)
        controls.setAlignment(Qt.AlignRight)
        right.addLayout(controls)
    def refresh(self,k):
        self.rows=self.data[1]
        self.list.clear()
        for p in self.poses:self.list.addItem(('✓    ' if p in self.rows else '○    ')+self.pose_text(p)[0])
        self.list.setCurrentRow(k)
        self.list.verticalScrollBar().setValue(0)
        n=sum(p in self.rows for p in self.poses)
        self.count.setText(self.text_for('已校准 {} / {}').format(n,len(self.poses)))
        self.caption.setText('VRCFT → Pinch → VRChat   /   '+self.text_for('Quest Pro 模板')+'   /   '+self.count.text())
        self.update_profile()
    def update_profile(self):
        self.curves=Calibration(*self.data)
        self.configure()
    def configure(self):
        self.relay.configure(self.power.isChecked(),self.master.value()/100,self.curves,
                             tuple(s.value()/100 if t.isChecked() else 0 for t,s in self.groups),
                             self.interp.isChecked())
    def explain(self,k):
        if k<0:return
        p=self.poses[k];name,t=self.pose_text(p)
        self.heading.setText(name);self.guide.setText(t);self.sketch.set_pose(p)
        self.msg.setText(self.text_for('已载入 Quest Pro 组合模板。保持动作，采集 2 秒。' if p in EXTRA else '摆好表情后按下校准，将立即采集 2 秒。'));self.progress.setValue(0)
        self.record.setText(self.text_for('重新校准' if p in self.rows else '立即校准'))
        self.clear_record.setEnabled(p in self.rows)
        self.clear_record.setText(self.text_for('清除'))
        self.next_record.setText(self.text_for('校准并切换到下一个'))
    def clear_pose(self):
        if self.job:return
        k=self.list.currentRow()
        if not 0<=k<len(self.poses):return
        pose=self.poses[k]
        if pose not in self.rows:return
        updated=dict(self.rows)
        updated.pop(pose,None)
        self.data[1]=updated
        write(self.profile,self.data)
        self.refresh(k)
        self.msg.setText(self.text_for('已清除该表情校准，将按原始输出转发。'))
    def restore(self):
        if self.job:return
        if QMessageBox.question(self,self.text_for('恢复初始档案'),self.text_for('清除当前校准样本并恢复内置参考档案？'))!=QMessageBox.Yes:return
        defaults=read(ROOT/'calibration.json',[{},{}])
        self.data=[defaults[0] if isinstance(defaults,list) and defaults else {},{}]
        write(self.profile,self.data)
        self.refresh(0)
    def lock(self,v):
        self.list.setDisabled(v);self.source_label.setDisabled(v);self.clear_record.setDisabled(v);self.record.setDisabled(v)
        self.next_record.setDisabled(v);self.abort.setVisible(v)
    def start(self):
        k=self.list.currentRow()
        if k and '自然放松' not in self.rows:self.msg.setText(self.text_for('请先录制自然放松。'));return
        if not self.live():self.msg.setText(self.text_for(self.no_signal));return
        self.job=[k,time.monotonic(),[]];self.lock(True)
        self.msg.setText(self.text_for('正在采集表情…'));self.progress.setValue(0)
    def cancel(self,msg='已取消'):
        self.job=None;self.lock(False);self.msg.setText(self.text_for(msg));self.progress.setValue(0)
    def capture(self):
        k,start,frames=self.job;now=time.monotonic();p=self.poses[k]
        if not self.live():self.cancel('面捕数据中断，原记录已保留。');return
        latest=self.relay.latest.copy()
        row={key:(stamp,value) for key,(stamp,value) in latest.items() if now-stamp<.15}
        frames.append((now,row))
        elapsed=now-start
        self.progress.setValue(min(100,int(elapsed*50)))
        self.msg.setText(self.text_for('正在采集   {:.1f} 秒').format(max(0,2-elapsed)))
        if elapsed<2:return
        weights,score,n,dropped=analyze(p,frames)
        if score<65 or n<5 or dropped>len(frames)*.45 or len(frames)<15:
            self.cancel(self.text_for('样本不稳定（{}/100），旧记录已保留，请重录。').format(score));return
        updated=dict(self.rows);updated[p]=weights
        self.data[1]=updated
        write(self.profile,self.data)
        write(self.settings_dir/'samples'/f'{p}-{time.time_ns()}.json',dict(pose=p,frames=frames,score=score,weights=weights))
        self.job=None;self.lock(False);self.refresh(k);self.msg.setText(self.text_for('已保存 · 稳定度 {}/100 · {} 通道').format(score,len(weights)));self.progress.setValue(100);QApplication.beep()
    def help(self,a):
        b=card(a,26);b.addWidget(lab('快速上手','title'))
        for h,t in [('配置 VRCFT','打开 VRCFT 设置中的 OSC Send，将目标设为「设置」中的输入地址和端口（默认 127.0.0.1:9010）。VRCFT 会在头像报告 FullFaceTracking 时发送完整二进制面捕流；否则 Pinch 仍可接收普通表情 OSC。'),('连接 VRChat','启动 Pinch，再启动 VRChat 并启用 OSC。Pinch 会将解码、映射后的表情转发到设置中的输出目标（默认 VRChat 端口 9000）。若启用了旧版 SpaceBridge，请在 VRCFT 模块管理中停用它。'),('校准','进入「校准」，从自然放松开始。先采集自然放松，再按线稿和文字提示逐项保持动作。校准资料保存在本机。'),('调整','校准强度控制整体效果。高级设置可单独调整各类表情。开启插帧后以 100 Hz 输出，关闭时跟随 VRCFT 原生频率。')]:
            b.addWidget(lab(h,'h'));l=lab(t,'dim');l.setWordWrap(True);b.addWidget(l)
        b.addStretch()
        a.addLayout(line(btn('打开校准目录',lambda:os.startfile(HOME)),None,lab('PINCH   /   1.1.2','mono')))
    def live(self):
        return bool(self.relay.last_packet and time.monotonic()-self.relay.last_packet<.4)
    def tick(self):
        self.configure()
        self.update_graph()
        self.finish_tick()
    def update_graph(self):
        online=self.live()
        source=getattr(self.relay,'mode','') if online else ''
        self.graph.device='VRCFT · '+self.text_for(source or '等待面捕')
        self.source_label.setText(self.text_for('输入：')+self.text_for(source or '等待 VRCFT')+'   /   '+self.text_for('Quest Pro 模板'))
        status='等待 VRCFT OSC' if not online else '校准并转发' if self.power.isChecked() and self.master.value()>0 and self.curves else 'OSC 原样转发'
        self.status.setText('●   '+self.text_for('数据异常' if self.relay.error and online else status));self.status.setToolTip(self.relay.error)
        now=time.monotonic();dt=now-self.rate_at
        if dt>=1:
            self.graph.rate=(round((self.relay.count-self.rate_counts[0])/dt),
                             round((self.relay.sent-self.rate_counts[1])/dt))
            self.rate_counts=(self.relay.count,self.relay.sent);self.rate_at=now
        v=None
        if online:
            current={key.rsplit('/',1)[-1]:value for key,value in getattr(self.relay,'output_values',{}).items()}
            jaw=current.get('JawOpen',current.get('JawDrop',0))
            smile=max([current.get(k,0) for k in ('MouthCornerPullLeft','MouthCornerPullRight','SmileFrownLeft','SmileFrownRight')]+[0])
            v=(jaw,smile)
        self.graph.points.append(v);self.graph.update()
    def finish_tick(self):
        if self.job:
            try:self.capture()
            except Exception as ex:self.cancel(str(ex))
        groups=self.cfg.get('groups',{}).copy()
        groups.update({k:[t.isChecked(),s.value()] for k,(t,s) in zip(self.group_names,self.groups)})
        cfg=dict(self.cfg,enabled=self.power.isChecked(),strength=self.master.value(),
                 interpolate=self.interp.isChecked(),groups=groups)
        if cfg!=self.cfg:
            try:write(self.settings_dir/'settings.json',cfg);self.cfg=cfg
            except OSError:self.status.setText(self.text_for('设置保存失败'))
def main():
    english=read(HOME/'settings.json',{}).get('language')=='en'
    app=QApplication(sys.argv);app.setStyle('Fusion');app.setStyleSheet(STYLE)
    lib=ctypes.WinDLL('kernel32',use_last_error=True);lib.CreateMutexW.restype=ctypes.c_void_p
    mutex=lib.CreateMutexW(None,False,'PinchOSCRelayV1')
    if not mutex or ctypes.get_last_error()==183:
        QMessageBox.information(None,'Pinch',translate('输出程序已运行。请先退出已有窗口。',english));return
    relay=None
    try:
        addresses=osc_settings.load(HOME,False)
        try:relay=Relay(**addresses)
        except OSError:
            QMessageBox.warning(None,'Pinch',translate('输入地址不可用，将尝试默认地址。',english))
            relay=Relay()
        win=Window(relay);win.show();app.exec()
    except OSError as e:
        QMessageBox.critical(None,'Pinch',translate('无法启动 OSC 中继（端口 9010 可能正在使用）。',english)+'\n'+str(e))
    finally:
        if relay:relay.close()
if __name__=='__main__':main()
