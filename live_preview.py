"""Small live face preview for the calibrated PICO expression stream."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget
from localization import translate


def clamp(value):
    return max(0.0, min(1.0, float(value or 0.0)))


class FacePreview(QWidget):
    def __init__(self):
        super().__init__()
        self.raw = {}
        self.output = {}
        self.calibrated = True
        self.live = False
        self.english = False
        self.setMinimumSize(178, 190)
        self.setMaximumWidth(228)

    def set_frame(self, raw, output, calibrated, live):
        self.raw = raw or {}
        self.output = output or {}
        self.calibrated = bool(calibrated)
        self.live = bool(live)
        self.update()

    def value(self, output_name, raw_name, default=0.0):
        values = self.output if self.calibrated else self.raw
        if output_name in values:
            return clamp(values[output_name])
        if raw_name in values:
            return clamp(values[raw_name])
        return clamp(default)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor('#191919'))
        color = QColor('#69dfbe' if self.calibrated else '#87bcff')
        p.setPen(QPen(color, 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        w, h = self.width(), self.height()
        p.drawText(12, 20, translate('实时表情' if self.calibrated else '头显原始表情',self.english))
        cx, cy = w / 2, h * .53
        sx = min((w - 26) / 190, (h - 45) / 230)
        p.save()
        p.translate(cx, cy)
        p.scale(-sx, sx)

        jaw = self.value('JawOpen', 'JawOpen')
        smile = max(self.value('MouthCornerPullLeft', 'MouthSmile_L'),
                    self.value('MouthCornerPullRight', 'MouthSmile_R'))
        frown = max(self.value('MouthFrownLeft', 'MouthFrown_L'),
                    self.value('MouthFrownRight', 'MouthFrown_R'))
        brow_down = max(self.value('BrowLowererLeft', 'BrowDown_L'),
                        self.value('BrowLowererRight', 'BrowDown_R'))
        brow_up = max(self.value('BrowInnerUpLeft', 'BrowInnerUp'),
                      self.value('BrowInnerUpRight', 'BrowInnerUp'))
        face = QPainterPath(QPointF(-78, -88))
        face.cubicTo(-98, -62, -91, 34, -65, 68)
        face.cubicTo(-40, 98, 40, 98, 65, 68)
        face.cubicTo(91, 34, 98, -62, 78, -88)
        p.drawPath(face)

        for side, x in (('Left', -36), ('Right', 36)):
            suffix = '_' + side[0]
            opened = self.value('EyeOpen' + side, 'Openness' + suffix,
                                1.0 - self.raw.get('EyeBlink' + suffix, 0.0))
            wide = self.value('EyeWide' + side, 'EyeWide' + suffix)
            inner = brow_up * 11
            down = brow_down * 8
            brow = QPainterPath(QPointF(x - 17, -43 + down))
            brow.quadTo(x, -49 + down - inner, x + 17, -43 + down)
            p.drawPath(brow)
            eye_h = 1.0 + opened * 9.0 + wide * 5.0
            if eye_h < 2.4:
                p.drawLine(QPointF(x - 15, -17), QPointF(x + 15, -17))
            else:
                p.drawEllipse(QRectF(x - 15, -17 - eye_h / 2, 30, eye_h))
                p.setBrush(color)
                p.drawEllipse(QPointF(x, -17), 3.3, 3.3)
                p.setBrush(Qt.NoBrush)

        p.drawLine(QPointF(0, -3), QPointF(-4, 17))
        p.drawLine(QPointF(-4, 17), QPointF(5, 19))
        mouth_w = 31 + 13 * smile
        gap = 2 + 19 * jaw
        center_y = 48 + 8 * frown - 4 * smile
        mouth = QPainterPath(QPointF(-mouth_w, center_y))
        mouth.quadTo(0, center_y - 7 * smile, mouth_w, center_y)
        mouth.quadTo(0, center_y + gap, -mouth_w, center_y)
        p.setBrush(QColor('#100d0d'))
        p.drawPath(mouth)
        p.setBrush(Qt.NoBrush)
        p.restore()
        if not self.live:
            p.setPen(QColor('#999999'))
            p.drawText(self.rect(), Qt.AlignCenter, translate('等待头显数据',self.english))
        p.end()
