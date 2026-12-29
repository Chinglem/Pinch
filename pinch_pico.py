"""Pinch UI with direct PICO tracking."""
import sys, os, ctypes, time
from functools import partial
from pathlib import Path
from shutil import rmtree
from threading import Event
from localization import translate
from PySide6.QtCore import QSignalBlocker, QThreadPool, QTimer, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QComboBox, QInputDialog, QProgressDialog, QSpinBox, QWidget
from pinch import Window, Toggle, QApplication, QMessageBox, STYLE, btn, lab, card, line, layout, slider, read, write, POSES
from pico_solo import Session, LOCAL, MODULE_VERSIONS, selected_module_version
import osc_settings
import steamlink
import output_vrcft as mapping
import speech
from microphone import Microphone
from live_faces import Bars, TemplateFace, compare
from portable_update import UpdateCancelled, launch_updater, prepare_update
from release_check import APP_VERSION, ReleaseCheck, release_url
from steamvr_startup import LAUNCH_ARG, register_startup, startup_preference
from update_helper import APP_MUTEX, UPDATE_STAGE_ARG, mark_update_ready


def input_preferences(directory):
    saved = read(directory/'tracking-input.json', {})
    if not isinstance(saved, dict):
        saved = {}
    source = saved.get('source')
    port = saved.get('port')
    if source != 'steamlink' and source not in MODULE_VERSIONS:
        source = selected_module_version(directory)
    if type(port) is not int or not 1 <= port <= 65535:
        port = steamlink.DEFAULT_PORT
    return source, port


class Direct(Session):
    @classmethod
    def connect(cls, source, port, send=True, *, osc=None):
        if source == 'steamlink':
            return cls(steamlink_port=port, send=send, osc=osc)
        return cls(source, send=send, osc=osc)

    @property
    def latest(self):
        if not self.frames:return {}
        stamp,row,_=self.frames[-1]
        return {k:(stamp,v) for k,v in row.items()}

class PinchPico(Window):
    steamvr_registered = Signal(bool)
    steamvr_startup_enabled = Signal(bool)
    steamvr_preference_loaded = Signal(object, object)
    update_progressed = Signal(int)
    update_prepared = Signal(object, str)
    settings_dir=LOCAL
    direct_input=True
    profile=LOCAL/'space-pro.json'
    poses=[p for p in POSES if p in mapping.reference]
    tongue_index=poses.index('伸舌')+1
    poses[tongue_index:tongue_index]=list(mapping.TONGUE_SIDES)
    default_strength=mapping.preset.get('strength',92)
    default_groups=mapping.preset.get('groups',{})
    interp_hint='平滑相邻采样之间的表情变化'
    no_signal='请在 PICO 互联开启面捕并连接头显。'

    def __init__(self, relay):
        self.pico_profile = self.profile
        if getattr(relay, 'steamlink', None):
            self.profile = self.settings_dir/'steamlink.json'
        self.update_tag = ''
        self.update_message = ''
        self.offered_update = ''
        self.update_cancel = None
        self.portable = bool(getattr(sys, 'frozen', False))
        self.steamvr_busy = False
        self.steamvr_writing = False
        self.steamvr_message = '正在读取 SteamVR 状态…'
        super().__init__(relay)
        self.update_link = btn('', self.offer_release_update, 'text')
        self.update_link.hide()
        self.header.insertWidget(self.header.count() - 1, self.update_link)
        self.release_check = ReleaseCheck(self)
        self.release_check.finished.connect(self.release_checked)
        self.update_progressed.connect(self.show_update_progress, Qt.ConnectionType.QueuedConnection)
        self.update_prepared.connect(self.install_prepared_update, Qt.ConnectionType.QueuedConnection)
        self.steamvr_registered.connect(self.offer_steamvr_startup, Qt.ConnectionType.QueuedConnection)
        self.steamvr_startup_enabled.connect(self.finish_steamvr_startup, Qt.ConnectionType.QueuedConnection)
        if self.portable:
            self.steamvr_worker = QThreadPool(self)
            self.steamvr_worker.setMaxThreadCount(1)
            self.steamvr_preference_loaded.connect(self.show_steamvr_preference, Qt.ConnectionType.QueuedConnection)
            self.stack.currentChanged.connect(lambda _: self.refresh_steamvr_preference())
            self.steamvr_refresh = QTimer(self)
            self.steamvr_refresh.setInterval(3_000)
            self.steamvr_refresh.timeout.connect(self.refresh_steamvr_preference)
            self.steamvr_refresh.start()

    def register_with_steamvr(self):
        self.steamvr_busy = True
        executable = Path(sys.executable)
        manifest_path = self.settings_dir / 'pinch.vrmanifest'

        def register():
            self.steamvr_registered.emit(register_startup(executable, manifest_path))

        self.steamvr_worker.start(register)

    def offer_steamvr_startup(self, first_registration):
        if not self.isVisible():
            return
        if first_registration:
            prompt = QMessageBox(self)
            prompt.setWindowTitle(self.text_for('SteamVR 自启动'))
            prompt.setText(self.text_for('要让 Pinch 随 SteamVR 启动吗？'))
            prompt.setInformativeText(self.text_for('可在 Pinch 或 SteamVR 设置中更改。'))
            enable = prompt.addButton(self.text_for('启用自启动'), QMessageBox.ButtonRole.AcceptRole)
            decline = prompt.addButton(self.text_for('保持关闭'), QMessageBox.ButtonRole.RejectRole)
            prompt.setDefaultButton(decline)
            prompt.setEscapeButton(decline)
            prompt.exec()
            if prompt.clickedButton() == enable:
                self.steamvr_worker.start(lambda: self.steamvr_startup_enabled.emit(startup_preference(True) is True))
                return
        self.finish_steamvr_startup(True)

    def finish_steamvr_startup(self, enabled):
        self.steamvr_busy = False
        if not self.isVisible():
            return
        if not enabled:
            QMessageBox.warning(self, self.text_for('SteamVR 自启动'),
                                self.text_for('未能启用自启动。请在 Pinch 设置中重试。'))
        self.refresh_steamvr_preference()
        self.check_release()

    def refresh_steamvr_preference(self):
        if self.portable and self.steamvr_toggle.isVisible() and not self.isMinimized():
            self.load_steamvr_preference()

    def load_steamvr_preference(self, requested=None):
        if requested is not None:
            self.steamvr_writing = True
            self.steamvr_toggle.setEnabled(False)
            self.steamvr_message = '正在保存…'
            self.steamvr_status.setText(self.text_for(self.steamvr_message))
        elif self.steamvr_busy:
            return
        self.steamvr_busy = True
        self.steamvr_worker.start(
            lambda: self.steamvr_preference_loaded.emit(startup_preference(requested), requested))

    def show_steamvr_preference(self, enabled, requested):
        if requested is None and self.steamvr_writing:
            # A click made during a read takes precedence over that read's result.
            return
        self.steamvr_busy = False
        self.steamvr_writing = False
        if enabled is not None:
            self.steamvr_toggle.setChecked(enabled)
        elif requested is not None:
            self.steamvr_toggle.setChecked(not requested)
        self.steamvr_toggle.setEnabled(enabled is not None)
        if requested is not None and enabled != requested:
            self.steamvr_message = '未能修改 SteamVR 自启动。'
        elif enabled is None:
            self.steamvr_message = 'SteamVR 状态不可用。'
        else:
            self.steamvr_message = '已与 SteamVR 同步'
        self.steamvr_status.setText(self.text_for(self.steamvr_message))

    def settings_page(self, a):
        super().settings_page(a)
        if self.portable:
            self.steamvr_toggle = Toggle('随 SteamVR 启动')
            self.steamvr_toggle.setChecked(False)
            self.steamvr_toggle.setEnabled(False)
            self.steamvr_toggle.clicked.connect(self.load_steamvr_preference)
            self.steamvr_status = lab(self.steamvr_message, 'dim')
            a.insertLayout(a.count() - 1, line(lab('随 SteamVR 启动', 'h'), None, self.steamvr_status, self.steamvr_toggle))
        self.update_status = lab('', 'dim')
        self.update_button = btn('检查更新', self.check_release)
        a.insertLayout(a.count() - 1, line(lab('Pinch ' + APP_VERSION, 'h'), self.update_status, None, self.update_button))

    def check_release(self):
        if self.update_cancel is not None:
            return
        self.update_message = '正在检查更新…'
        self.update_button.setEnabled(False)
        self.update_link.setEnabled(False)
        self.render_release()
        self.release_check.check()

    def release_checked(self, tag):
        idle = self.update_cancel is None
        self.update_button.setEnabled(idle)
        self.update_link.setEnabled(idle)
        if tag is None:
            self.update_message = '检查更新失败，请重试。'
        else:
            self.update_tag = tag
            self.update_message = '发现新版本 {}' if tag else '已是最新版本。'
        self.render_release()
        if self.portable and tag and tag != self.offered_update:
            self.offered_update = tag
            QTimer.singleShot(0, self, self.offer_release_update)

    def render_release(self):
        self.update_status.setText(self.text_for(self.update_message).format(self.update_tag))
        if hasattr(self, 'update_link'):
            label = '更新至 {}' if self.portable else '查看更新 {}'
            self.update_link.setText(self.text_for(label).format(self.update_tag))
            self.update_link.setVisible(bool(self.update_tag))

    def offer_release_update(self):
        if not self.update_tag or self.update_cancel is not None:
            return
        if not self.portable:
            QDesktopServices.openUrl(release_url(self.update_tag))
            return

        prompt = QMessageBox(self)
        prompt.setWindowTitle(self.text_for('Pinch 更新'))
        prompt.setText(self.text_for('发现新版本 {}').format(self.update_tag))
        prompt.setInformativeText(self.text_for('要下载并安装新版吗？安装完成后 Pinch 会自动重启。'))
        accept = prompt.addButton(self.text_for('下载并更新'), QMessageBox.ButtonRole.AcceptRole)
        later = prompt.addButton(self.text_for('稍后'), QMessageBox.ButtonRole.RejectRole)
        prompt.setDefaultButton(later)
        prompt.exec()
        if prompt.clickedButton() == accept:
            self.download_release(self.update_tag)

    def download_release(self, tag):
        self.update_cancel = cancelled = Event()
        self.update_button.setEnabled(False)
        self.update_link.setEnabled(False)
        dialog = QProgressDialog(self.text_for('正在下载更新…'), self.text_for('取消'), 0, 100, self)
        dialog.setWindowTitle(self.text_for('Pinch 更新'))
        dialog.setMinimumDuration(0)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)
        dialog.canceled.connect(cancelled.set)
        dialog.setValue(0)
        self.update_dialog = dialog
        install_dir = Path(sys.executable).resolve().parent
        progress, prepared = self.update_progressed, self.update_prepared

        def download():
            try:
                stage = prepare_update(tag, install_dir, cancelled.is_set, progress.emit)
                if cancelled.is_set():
                    rmtree(stage, ignore_errors=True)
                    raise UpdateCancelled
            except UpdateCancelled:
                prepared.emit(None, '')
            except Exception as exc:
                prepared.emit(None, str(exc) or type(exc).__name__)
            else:
                prepared.emit(stage, '')

        QThreadPool.globalInstance().start(download)

    def show_update_progress(self, percent):
        if self.update_cancel is not None and not self.update_cancel.is_set():
            self.update_dialog.setValue(percent)
            if percent == 100:
                self.update_dialog.setLabelText(self.text_for('正在验证并准备更新…'))

    def install_prepared_update(self, stage, error):
        cancelled = self.update_cancel.is_set()
        self.update_cancel = None
        self.update_dialog.hide()
        self.update_dialog.deleteLater()
        self.update_button.setEnabled(True)
        self.update_link.setEnabled(True)
        if cancelled:
            if stage is not None:
                rmtree(stage, ignore_errors=True)
            return
        if stage is not None:
            try:
                launch_updater(stage.parent, stage, os.getpid(), self.english)
            except (OSError, ValueError) as exc:
                rmtree(stage, ignore_errors=True)
                error = str(exc)
            else:
                self.close()
                return
        if error:
            QMessageBox.warning(self, self.text_for('Pinch 更新'),
                                self.text_for('更新失败，请重试。') + '\n\n' + error)

    def load_data(self):
        saved=read(self.profile,[{},{}])
        rows=mapping.data['samples'].copy()
        if isinstance(saved,list) and len(saved)==2 and isinstance(saved[1],dict):
            for pose,weights in saved[1].items():
                if (pose in self.poses or pose=='抿嘴') and isinstance(weights,dict) and rows['自然放松'].keys()<=weights.keys():
                    rows[pose]=weights
            # Older builds saved the explicit closed grin separately. Prefer it
            # over the bundled toothy smile only when it has usable corner lift.
            legacy=saved[1].get('呲牙笑')
            if (isinstance(legacy,dict) and rows['自然放松'].keys()<=legacy.keys()
                    and all(isinstance(legacy[k],(int,float)) for k in rows['自然放松'])
                    and any(legacy['MouthSmile_'+s]-rows['露齿']['MouthSmile_'+s]>.05 for s in 'LR')):
                rows['咧嘴笑']=legacy
        return [{},rows]

    def home(self,a):
        super().home(a)
        self.caption.hide()
        self.live_compare=compare
        self.live_faces=Bars()
        self.live_faces.show_faces=True
        self.live_faces.single=0
        self.live_faces.setMinimumWidth(180)
        self.live_faces.setMinimumHeight(150)
        panel=self.home_panel
        old=panel.layout()
        items=[]
        while old.count():
            items.append(old.takeAt(0))
        holder=QWidget()
        outer=layout(holder,h=True,gap=14)
        controls=QWidget()
        control_layout=layout(controls)
        for item in items:
            if item.layout():
                control_layout.addLayout(item.layout())
            elif item.widget():
                control_layout.addWidget(item.widget())
        outer.addWidget(controls,1)
        outer.addWidget(self.live_faces,0)
        old.addWidget(holder)
        self.graph.device='实时数据'
        self.graph.eye_tracking=True
        self.visemes_toggle=Toggle('说话口型增强')
        self.visemes_toggle.setChecked(self.cfg.get('visemes_enabled',False))
        self.visemes_toggle.setToolTip(self.text_for('根据麦克风中的声音估算口型并增强表情。音频只在内存中短暂处理，不保存录音。'))
        self.visemes_value=lab('','dim')
        self.visemes_value.setFixedWidth(44)
        self.visemes_strength=slider('声音强度',self.cfg.get('visemes_strength',300),self.visemes_value)
        self.visemes_strength.setRange(100,500)
        self.visemes_strength.setValue(self.cfg.get('visemes_strength',300))
        self.visemes_strength.setEnabled(self.visemes_toggle.isChecked())
        self.visemes_toggle.toggled.connect(self.visemes_strength.setEnabled)
        self.visemes_note=lab('关闭','dim')
        self.visemes_note.setFixedWidth(112)
        a.insertLayout(1,line(lab('说话口型增强','h'),self.visemes_toggle,
                              lab('声音强度'),self.visemes_strength,self.visemes_value,
                              lab('口型状态'),self.visemes_note))
        self.mic=None
        self.mic_error=False
        self.pause=btn('暂停输出',self.toggle)
        controls=a.itemAt(a.count()-1).layout()
        controls.insertWidget(2,self.pause)
        self.input_source=QComboBox()
        self.input_source.setAccessibleName('面捕来源')
        for version in MODULE_VERSIONS:
            self.input_source.addItem('',version)
        self.input_source.addItem('Steam Link','steamlink')
        self.port_label=lab('端口','dim')
        self.link_port=QSpinBox()
        self.link_port.setAccessibleName('Steam Link 面捕端口')
        self.link_port.setRange(1,65535)
        self.link_port.setStyleSheet('background:#303030;border:1px solid #555;border-radius:6px;padding:6px')
        self.link_port.setMinimumWidth(90)
        for index,widget in enumerate((lab('面捕来源','h'),self.input_source,self.port_label,self.link_port)):
            controls.insertWidget(index,widget)
        self.show_input()
        self.input_source.activated.connect(self.switch_input)
        self.link_port.editingFinished.connect(self.switch_input)

    def show_input(self):
        link=getattr(self.relay,'steamlink',None)
        source='steamlink' if link else getattr(self.relay,'module_version',MODULE_VERSIONS[0])
        self.input_source.setCurrentIndex(self.input_source.findData(source))
        for index,version in enumerate(MODULE_VERSIONS):
            self.input_source.setItemText(index,self.text_for('PICO 互联')+' '+version)
        self.link_port.setValue(link.port if link else input_preferences(self.settings_dir)[1])
        self.link_port.setToolTip(self.text_for('与 Steam Link 的 OSC 输出端口保持一致。按回车生效。'))
        self.link_port.setVisible(bool(link))
        self.port_label.setVisible(bool(link))

    def input_conflict(self,values):
        link=getattr(self.relay,'steamlink',None)
        return link and steamlink.port_conflict(values,link.port)

    def switch_input(self):
        old=self.relay
        previous='steamlink' if old.steamlink else old.module_version
        previous_port=old.steamlink.port if old.steamlink else input_preferences(self.settings_dir)[1]
        source=self.input_source.currentData()
        port=self.link_port.value()
        if (source,port)==(previous,previous_port):return
        # Settings saved since startup apply to the next session. Validate and
        # start it with the same snapshot, keeping the active session until then.
        osc = osc_settings.load(self.settings_dir, True)
        if source == 'steamlink':
            # Opening a modal dialog can fire editingFinished again on focus loss.
            with QSignalBlocker(self.link_port):
                while steamlink.port_conflict(osc, port):
                    port, accepted = QInputDialog.getInt(
                        self, self.text_for('Steam Link 面捕端口'),
                        self.text_for('端口 {} 已用于 VRChat。请输入其他端口，并同步修改 Steam Link 的 OSC 输出端口。').format(port),
                        port, 1, 65535)
                    if not accepted or (previous == source and port == previous_port):
                        self.show_input()
                        return
        self.snapshot=None
        self.status.setText(self.text_for('正在切换面捕来源'))
        old.close()
        try:
            self.relay=Direct.connect(source,port,old.send,osc=osc)
        except (OSError,ValueError) as exc:
            try:
                self.relay=Direct.connect(previous,previous_port,old.send,osc=old.osc)
            except (OSError,ValueError) as restore_exc:
                QMessageBox.critical(self,self.text_for('模块切换失败'),str(restore_exc))
                self.close()
                return
            self.show_input()
            QMessageBox.warning(self,self.text_for('模块切换失败'),self.text_for('已恢复原模块。')+'\n'+str(exc))
        else:
            self.osc_current=self.relay.osc
            self.profile=self.settings_dir/'steamlink.json' if self.relay.steamlink else self.pico_profile
            self.data=self.load_data()
            try:
                write(self.settings_dir/'tracking-input.json',dict(source=source,port=port))
            except OSError:
                QMessageBox.warning(self,'Pinch',self.text_for('设置保存失败'))
        self.refresh(max(0,self.list.currentRow()))
        self.rate_at=time.monotonic()
        self.rate_counts=(self.relay.samples,self.relay.count)
        self.graph.points.clear()
        self.graph.rate=(0,0)
        self.show_input()
        self.update_graph()

    def apply_language(self):
        super().apply_language()
        self.live_faces.empty_text=self.text_for('等待头显数据')
        self.update_pause()
        self.show_input()
        self.render_release()
        if self.portable:
            self.steamvr_status.setText(self.text_for(self.steamvr_message))

    def toggle(self):
        self.relay.send=not self.relay.send
        self.update_pause()

    def update_pause(self):
        self.pause.setText(self.text_for('暂停输出' if getattr(self.relay,'send',True) else '继续输出'))

    def advanced(self,a):
        super().advanced(a)
        for toggle,_ in self.groups:
            if toggle.text()=='舌头控制':
                toggle.setToolTip(self.text_for('调整舌头左右方向输出强度。'))

    def create_pose_preview(self):
        self.template_face=TemplateFace(mapping.reference, mapping.TONGUE_SIDES)
        return self.template_face

    def calibration(self,a):
        super().calibration(a)
        self.source_label.hide()
        self.count.hide()
        self.snapshot=None
        self.direction_hint=lab('','dim'); self.direction_hint.hide(); a.insertWidget(1,self.direction_hint)
        self.record.pressed.connect(self.take_snapshot)
        self.next_record.pressed.connect(self.take_snapshot)
        self.next_record.released.connect(self.start_next)
        self.progress.hide()
        self.abort.hide()

    def explain(self,k):
        super().explain(k)
        self.msg.clear()
        self.update_direction_hint()

    def pose_text(self,pose):
        if pose not in mapping.TONGUE_SIDES:return super().pose_text(pose)
        if self.english:
            side='left' if pose=='舌头向左' else 'right'
            return 'Tongue '+side,f'Stick your tongue out to your {side} and let your lips follow slightly. Press once when ready to capture that frame.'
        side='左' if pose=='舌头向左' else '右'
        return pose,f'向自己的{side}侧伸舌，嘴角稍微跟着移动。看到“可以校准”后点击，只取按下时的一帧。'

    def update_direction_hint(self):
        k=self.list.currentRow()
        if k<0 or self.poses[k] not in mapping.TONGUE_SIDES:
            self.direction_hint.hide(); return
        self.direction_hint.show()
        if not self.live():
            self.direction_hint.setText(self.text_for(self.waiting_state()))
            return
        _,row,meta=self.relay.frames[-1]
        if not meta.get('complete',True) or not {'TongueOut','MouthLeft','MouthRight'}<=row.keys():
            self.direction_hint.setText(self.text_for('面捕通道不完整，原校准已保留。'))
            return
        if not meta.get('tongue',True):
            self.direction_hint.setText(self.text_for('Steam Link 未提供伸舌数据，原校准已保留。'))
            return
        dx=mapping.tongue_offset(row,self.rows)
        direction='左' if dx<=-.018 else '右' if dx>=.018 else '居中'
        hint=mapping.tongue_hint(self.poses[k],row,self.rows) or '可以校准'
        self.direction_hint.setText(self.text_for('伸舌 {:.0%}   ·   {} {:.1%}   ·   {}').format(
            row['TongueOut'],self.text_for(direction),abs(dx),self.text_for(hint)))

    def take_snapshot(self):
        # Freeze on press. A cancelled click never commits the frame.
        self.snapshot=None
        if not self.relay.frames:return
        stamp,row,meta=self.relay.frames[-1]
        if time.monotonic()-stamp<.15:
            self.snapshot=(self.list.currentRow(),row.copy(),meta)

    def start(self):
        k=self.list.currentRow()
        snapshot,self.snapshot=self.snapshot,None
        if k<0:return
        if k and '自然放松' not in self.rows:
            self.msg.setText(self.text_for('请先校准自然放松。'))
            return
        if not snapshot or snapshot[0]!=k:
            self.msg.setText(self.text_for('按下时没有新数据，原校准已保留。请重试。'))
            return
        pose=self.poses[k]
        weights=snapshot[1]
        required=mapping.data['samples']['自然放松'].keys()
        if not required<=weights.keys() or not snapshot[2].get('complete',True):
            self.msg.setText(self.text_for('面捕通道不完整，原校准已保留。'))
            return
        if not snapshot[2].get('tongue',True):
            if pose in mapping.TONGUE_SIDES or pose=='伸舌':
                self.msg.setText(self.text_for('Steam Link 未提供伸舌数据，原校准已保留。'))
                return
            # Older 63-channel senders can still calibrate non-tongue poses.
            weights['TongueOut']=0.
        if pose in mapping.TONGUE_SIDES:
            hint=mapping.tongue_hint(pose,weights,self.rows)
            if hint:
                self.msg.setText(self.text_for(hint)+self.text_for('，原校准已保留。'))
                return
        updated=dict(self.rows)
        updated[pose]=weights
        try:
            write(self.profile,[self.data[0],updated])
        except OSError:
            self.msg.setText(self.text_for('校准保存失败，原校准已保留。'))
            return
        self.data[1]=updated
        self.refresh(k)
        self.msg.setText(self.text_for('已保存当前帧'))
        self.progress.hide()
        QApplication.beep()

    def start_next(self):
        current=self.list.currentRow()
        self.start()
        if self.list.currentRow()==current and self.msg.text()==self.text_for('已保存当前帧'):
            if current+1<self.list.count():
                self.list.setCurrentRow(current+1)

    def clear_pose(self):
        # The PICO mapper needs its neutral, jaw and smile anchors at all times.
        index=self.list.currentRow()
        if index<0 or self.job:return
        pose=self.poses[index]
        presets=mapping.data['samples']
        if pose not in presets:
            super().clear_pose()
            return
        updated=dict(self.rows)
        updated[pose]=presets[pose]
        try:
            write(self.profile,[self.data[0],updated])
        except OSError:
            self.msg.setText(self.text_for('校准保存失败，原校准已保留。'))
            return
        self.data[1]=updated
        self.refresh(index)
        self.msg.setText(self.text_for('已恢复此动作的内置校准。'))

    def restore(self):
        if self.job:return
        if QMessageBox.question(self,self.text_for('恢复初始档案'),self.text_for('用内置动作替换你的所有表情校准？'))!=QMessageBox.Yes:return
        defaults=[{},mapping.data['samples'].copy()]
        try:
            write(self.profile,defaults)
        except OSError:
            self.msg.setText(self.text_for('恢复失败，原校准已保留。'))
            return
        self.data=defaults
        self.refresh(0)

    def update_profile(self):
        model=mapping.Mapper(mapping.data['reference'],self.rows)
        mapping.mapper=model
        mapping.teeth_contact=model.contact
        self.caption.clear()
        self.configure()

    def configure(self):
        self.relay.settings=(self.power.isChecked(),self.master.value()/100,self.interp.isChecked(),0.)
        enabled=self.power.isChecked() and self.visemes_toggle.isChecked() and self.master.value()>0
        if enabled:
            audio=self.audio_level()
        else:
            audio=None
            if self.mic is not None:self.mic.close();self.mic=None
            self.visemes_note.setText(self.text_for('关闭'))
        options={'gate':8,'sim':100,'hold_ms':120,'opening':100,'lips':100,'smile':85}
        self.relay.speech_config=(
            *speech.DEFAULT,self.visemes_strength.value()/100,audio,options
        ) if enabled else None
        groups=tuple(s.value()/100 if t.isChecked() else 0 for t,s in self.groups)
        # Keep the bridge's lip-roll slot on native passthrough. Eyelids stay at 14.
        groups=groups[:-1]+(0.,groups[-1])
        if enabled:
            groups=tuple(0. if i in (1,3) else value for i,value in enumerate(groups))
        if groups!=self.relay.groups:self.relay.configure_groups(groups)

    def audio_level(self):
        try:
            if self.mic is None:self.mic=Microphone()
            level,shape=self.mic.read()
            self.mic_error=False
            mode=getattr(self.relay,'speech_mode','') if level>0.08 else ''
            self.visemes_note.setText(self.text_for(mode) if mode else
                                      self.text_for('音量 {:.0%}').format(level))
            return level,shape,time.monotonic()
        except OSError as exc:
            if self.mic is not None:self.mic.close();self.mic=None
            self.mic_error=True
            self.visemes_note.setText(self.text_for('麦克风不可用'))
            self.visemes_note.setToolTip(str(exc))
            self.status.setToolTip(str(exc))
            return None

    def live(self):
        return bool(self.relay.frames and time.monotonic()-self.relay.frames[-1][0]<.15)

    def waiting_state(self):
        link=getattr(self.relay,'steamlink',None)
        if not link:return '等待头显数据 · 请检查 PICO 互联'
        if link.error:return link.error
        if time.monotonic()-link.last_eye<.3:return '仅收到眼动，请开启面捕共享'
        if link.last_face:return 'Steam Link 数据中断，等待恢复'
        return '等待 Steam Link 串流'

    def preview_face(self,raw,output):
        calibrated=self.power.isChecked()
        # PICO supplies extension, with lateral direction inferred by the output mapper.
        direction=0.
        if {'TongueOut','MouthLeft','MouthRight'} <= raw.keys():
            anchors=self.rows if '自然放松' in self.rows else mapping.data['samples']
            direction=mapping.tongue_x(raw,anchors)
        self.live_faces.single=int(calibrated)
        self.live_faces.pairs=self.live_compare(raw,output,direction)
        self.live_faces.lids=tuple(
            (output.get('EyeOpen'+side,opened),output.get('EyeWide'+side,wide))
            if calibrated else (opened,wide)
            for side,opened,wide in (
                (side,raw.get('Openness_'+side[0],1.-raw.get('EyeBlink_'+side[0],0.)),
                 raw.get('EyeWide_'+side[0],0.)) for side in ('Left','Right')))

    def update_graph(self):
        if self.stack.currentIndex()==self.calibration_page:self.update_direction_hint()
        r=self.relay
        now=time.monotonic()
        dt=now-self.rate_at
        if dt>=1:
            self.graph.rate=tuple(round((v-old)/dt) for v,old in zip((r.samples,r.count),self.rate_counts))
            self.rate_counts=r.samples,r.count
            self.rate_at=now
        row=r.row
        port,_,_,_,reason=r.endpoint
        live=self.live()
        raw=r.frames[-1][1] if live else {}
        if live:
            left=raw.get('Openness_L',1.-raw.get('EyeBlink_L',0.))
            right=raw.get('Openness_R',1.-raw.get('EyeBlink_R',0.))
            if self.power.isChecked():
                left=row.get('EyeOpenLeft',left)
                right=row.get('EyeOpenRight',right)
            left=max(0.,min(1.,left));right=max(0.,min(1.,right))
        else:
            left=right=None
        if live:
            self.preview_face(raw,row)
        else:
            self.live_faces.pairs=None
        if not live:
            state=self.waiting_state()
        elif not row:
            state=r.status if not getattr(r,'host_ready',True) else '等待面捕输出'
        elif port is None:
            state=reason
        elif not r.compatible:
            state='未检测到兼容的面部参数'
        elif not r.send:
            state='已暂停'
        else:
            state='OSC 发送中' if getattr(r,'osc',{}).get('output_port') else '已连接'
        self.status.setText(self.text_for(state))
        self.status.setToolTip(self.text_for(state if not live else reason if not port else r.status))
        link=getattr(r,'steamlink',None)
        self.graph.device='实时数据'
        if link:
            if live:
                self.graph.device='Steam Link · 面捕与视线' if now-link.last_eye<.3 else 'Steam Link · 面捕'
            else:
                self.graph.device=f'Steam Link  ·  127.0.0.1:{link.port}'
        point=None
        if live and row:
            point=(row.get('JawOpen',0),
                   max(row.get('MouthCornerPull'+side,0) for side in ('Left','Right')),
                   left,right)
        self.graph.points.append(point)
        self.graph.update()
        self.live_faces.update()

    def finish_tick(self):
        super().finish_tick()
        cfg=dict(self.cfg,visemes_enabled=self.visemes_toggle.isChecked(),
                 visemes_strength=self.visemes_strength.value())
        if cfg!=self.cfg:
            try:write(self.settings_dir/'settings.json',cfg);self.cfg=cfg
            except OSError:self.status.setText(self.text_for('设置保存失败'))

    def closeEvent(self,event):
        if self.update_cancel is not None:
            self.update_cancel.set()
        if self.mic is not None:self.mic.close();self.mic=None
        super().closeEvent(event)

    def help(self,a):
        b=card(a,26)
        b.addWidget(lab('快速上手','title'))
        for h,t in [('Steam Link','在「实时」页选择 Steam Link。开启 Steam Link 的 OSC、眼动和面捕共享，输出端口设为 9015。关闭占用该端口的 VRCFaceTracking。'),
                    ('PICO 互联','在「实时」页选择 PICO 互联模块版本，开启互联的眼动和面捕，选择 VRCFT 兼容模式。两种来源各自保存校准。'),
                    ('连接 VRChat','启用 OSC 并加载兼容 VRCFaceTracking 的头像。Pinch 会按 OSCQuery 选择旧版参数、v2 参数或 Full Face 二进制协议。'),
                    ('校准','可直接使用内置校准，也可以按动作单独重录。按下校准时取最新一帧，松开保存。「恢复初始档案」可还原内置动作。'),
                    ('龇牙与张嘴','露齿时让上下牙自然接触。张嘴一半时放松嘴唇。实时页会显示嘴部开合和嘴角上扬。')]:
            b.addWidget(lab(h,'h'))
            text=lab(t,'dim')
            text.setWordWrap(True)
            b.addWidget(text)
        b.addStretch()
        root=Path(__file__).resolve().parent
        a.addLayout(line(lab('Pinch  ·  作者 Shen','h'),None,
                         btn('第三方许可',lambda:os.startfile(root/'THIRD_PARTY_NOTICES.txt')),
                         btn('许可原文',lambda:os.startfile(root/'licenses')),
                         btn('校准目录',lambda:os.startfile(LOCAL))))

def main():
    english=read(LOCAL/'settings.json',{}).get('language')=='en'
    steamvr_launch = LAUNCH_ARG in sys.argv[1:]
    stage_name = next((arg.removeprefix(UPDATE_STAGE_ARG) for arg in sys.argv[1:]
                       if arg.startswith(UPDATE_STAGE_ARG)), '')
    app=QApplication([arg for arg in sys.argv if arg != LAUNCH_ARG and not arg.startswith(UPDATE_STAGE_ARG)])
    app.setApplicationVersion(APP_VERSION)
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    lib=ctypes.WinDLL('kernel32',use_last_error=True)
    lib.CreateMutexW.restype=ctypes.c_void_p
    lock=lib.CreateMutexW(None,False,APP_MUTEX)
    already_running = ctypes.get_last_error()==183
    if steamvr_launch and already_running:
        return
    if not lock or already_running:
        QMessageBox.information(None,'Pinch',translate('PICO 面捕已在运行。',english))
        return
    try:
        relay=Direct.connect(*input_preferences(LOCAL))
    except OSError as e:
        QMessageBox.critical(None,'Pinch',translate(str(e),english))
        return
    win=None
    try:
        win=PinchPico(relay)
        win.show()
        if stage_name and getattr(sys, 'frozen', False):
            QTimer.singleShot(0, win, partial(mark_update_ready, Path(sys.executable).resolve().parent, stage_name))
        if getattr(sys, 'frozen', False) and not steamvr_launch:
            win.register_with_steamvr()
        else:
            QTimer.singleShot(0, win, win.check_release)
        app.exec()
    finally:
        (win.relay if win else relay).close()
        if win is not None and win.portable:
            win.steamvr_worker.waitForDone()

if __name__=='__main__':main()
