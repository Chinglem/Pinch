"""English display strings. Pose IDs and profile keys stay language independent."""

POSES_EN = {
    '自然放松': ('Neutral', 'Look straight ahead. Relax your brows and cheeks. Rest your lips together without clenching your teeth. Blink normally.'),
    '轻微微笑': ('Closed smile', 'Gently lift both corners of your mouth. Keep your lips together and your jaw relaxed.'),
    '咧嘴笑': ('Toothy smile', 'Let your teeth touch gently. Pull both corners of your mouth out and up to show your teeth. Keep your jaw still.'),
    '大笑': ('Open smile', 'Start with a wide smile, then let your jaw drop as if laughing. Lift your cheeks and let your eyes narrow naturally.'),
    '整张嘴下移': ('Lower mouth', 'Keep your head still and lips together. Lower both lips and both corners as a unit. Keep the line between your lips level.'),
    '嘴角下沉': ('Frown', 'Look straight ahead. Gently close your lips and pull both corners down. Relax your jaw and avoid puckering.'),
    '张嘴一半': ('Half open', 'Relax your lips and lower your jaw halfway, as if saying “ah”. Avoid smiling or puckering.'),
    '张嘴到底': ('Wide open', 'Open your mouth as wide as feels comfortable. Keep your jaw centered and your lips relaxed.'),
    '嘴向左': ('Closed lips left', 'Close your lips and move your whole mouth to your left. Keep your head straight.'),
    '嘴向右': ('Closed lips right', 'Close your lips and move your whole mouth to your right. Keep your head straight.'),
    '呲牙向左歪嘴': ('Show teeth left', 'Touch your teeth lightly together and show your front teeth. Shift your lips to your left. Keep your head still.'),
    '呲牙向右歪嘴': ('Show teeth right', 'Touch your teeth lightly together and show your front teeth. Shift your lips to your right. Keep your head still.'),
    '嘟嘴': ('Pucker', 'Bring your lips together and push them forward as if kissing. Draw the corners inward.'),
    '左侧鼓腮': ('Puff left cheek', 'Close your lips and puff out your left cheek. Relax the right cheek and keep your jaw centered.'),
    '右侧鼓腮': ('Puff right cheek', 'Close your lips and puff out your right cheek. Relax the left cheek and keep your jaw centered.'),
    '鼓腮': ('Puff cheeks', 'Close your lips and puff out both cheeks. Keep your lips and brows relaxed.'),
    '露齿': ('Show teeth', 'Bring your teeth close together. Part your lips to show your front teeth. Keep the corners level.'),
    '呲牙笑': ('Grin', 'Touch your teeth lightly together. Pull the corners of your mouth out and up. Keep your jaw still.'),
    '张嘴向左歪嘴': ('Open lips left', 'Open your mouth halfway and shift your lips to your left. Keep your teeth apart.'),
    '张嘴向右歪嘴': ('Open lips right', 'Open your mouth halfway and shift your lips to your right. Keep your teeth apart.'),
    '缩脸颊': ('Suck in cheeks', 'Close your lips gently and draw both cheeks inward. Avoid puckering or biting your cheeks.'),
    '伸舌': ('Tongue out', 'Part your lips and stick your tongue straight out. Skip this if your headset lacks tongue tracking.'),
    '闭双眼': ('Eyes closed', 'Close both eyes gently. Relax your brows and avoid squeezing your eyelids.'),
    '闭左眼': ('Left wink', 'Close your left eye and keep your right eye open. Relax your mouth.'),
    '闭右眼': ('Right wink', 'Close your right eye and keep your left eye open. Relax your mouth.'),
    '睁大眼': ('Wide eyes', 'Look ahead and lift your upper eyelids. Try to keep your brows still.'),
    '抬眉': ('Raise brows', 'Raise both eyebrows as if surprised. Relax your mouth and let your eyes open naturally.'),
    '皱眉': ('Furrow brows', 'Pull your eyebrows together and slightly down. Keep your eyes open.'),
}

EN = {
    '左':'Left', '右':'Right', '居中':'Center', '，原校准已保留。':'. Previous calibration kept.',
    '伸舌 {:.0%}   ·   {} {:.1%}   ·   {}':'Tongue out {:.0%}   ·   {} {:.1%}   ·   {}',
    '请稍微伸出舌头':'Stick your tongue out a little', '方向相反，请换到另一侧':'Move to the opposite side',
    '请让嘴角跟着舌尖稍微移动':'Let your lips follow your tongue slightly', '可以校准':'Ready to capture',
    '实时':'Live', '校准':'Calibration', '高级设置':'Advanced', '使用说明':'Help', '设置':'Settings',
    '界面语言':'Language', '等待连接':'Connecting', '实时数据':'Live tracking',
    '启用校准':'Enable calibration', '校准强度':'Calibration strength', '插帧':'Frame interpolation',
    '打开校准':'Calibrate', '暂停输出':'Pause output', '继续输出':'Resume output',
    '闭眼校准':'Eyelids', '分项校准':'Expression strength', '恢复默认':'Reset to defaults',
    '张嘴':'Jaw open', '下巴左右':'Jaw shift', '下巴前伸':'Jaw forward', '嘴巴左右':'Lip shift',
    '微笑':'Smile', '嘴角下沉':'Frown', '露齿与咧嘴':'Grin', '嘟嘴':'Pucker', '鼓腮':'Puff cheeks',
    '闭唇与抬唇':'Lip lift', '抬眉':'Brow lift', '皱眉':'Brow knit', '提颊与皱鼻':'Scrunch',
    '恢复初始档案':'Restore presets', '立即校准':'Calibrate', '重新校准':'Recalibrate',
    '校准并切换到下一个':'Calibrate and move to next', '取消':'Cancel',
    '舌头控制':'Tongue control',
    '调整舌头左右方向输出强度。':'Adjust inferred left and right tongue output.',
    '声音转口型':'Speaking mouth enhancement', '说话口型增强':'Speaking mouth enhancement',
    '声音强度':'Voice strength', '口型状态':'Viseme status',
    '眼睛开合   左 --   右 --':'Eye openness   L --   R --',
    '眼睛开合   左 {:.0%}   右 {:.0%}':'Eye openness   L {:.0%}   R {:.0%}',
    '根据麦克风中的声音估算口型并增强表情。音频只在内存中短暂处理，不保存录音。':
        'Estimate mouth shapes from the microphone and enhance expressions. Audio is processed briefly in memory and is not recorded.',
    '麦克风不可用':'Microphone unavailable', '关闭':'Off', '音量 {:.0%}':'Level {:.0%}',
    '实时表情':'Live expression', '头显原始表情':'Raw headset expression', '等待头显数据':'Waiting for headset data',
    '用内置动作替换你的所有表情校准？':'Replace all your calibrated expressions with the built-in presets?',
    '清除当前校准样本并恢复内置参考档案？':'Clear your samples and restore the built-in profile?',
    '请先校准自然放松。':'Calibrate Neutral first.', '请先录制自然放松。':'Record Neutral first.',
    '按下时没有新数据，原校准已保留。请重试。':'No fresh frame. Your calibration is unchanged. Please try again.',
    '面捕通道不完整，原校准已保留。':'Missing tracking channels. Your calibration is unchanged.',
    '校准保存失败，原校准已保留。':'Could not save. Your calibration is unchanged.',
    '已保存当前帧':'Frame saved', '恢复失败，原校准已保留。':'Restore failed. Your calibration is unchanged.',
    '面捕没有数据':'No tracking data', '已暂停':'Paused', '已连接':'Connected', 'OSC 发送中':'Sending OSC',
    '未检测到兼容的面部参数':'No compatible face parameters', '未发现 VRChat OSCQuery':'Searching for VRChat OSCQuery',
    '正在读取头像':'Loading avatar', '等待头像参数':'Waiting for avatar parameters', 'VRChat 连接中断':'VRChat disconnected',
    '正在检测 VRChat':'Searching for VRChat', 'OSCQuery 正在重启':'Restarting OSCQuery',
    '正在连接 PICO':'Connecting to PICO', '已暂停发送':'Output paused', '手动直发':'Direct OSC',
    '正在切换 VRCFT 模块':'Switching VRCFT module', '模块切换失败':'Module switch failed', '已恢复原模块。':'Restored the previous module.',
    'VRCFT 模块 {} · 点击切换到 {}':'VRCFT module {} · switch to {}',
    '等待头显数据 · 请检查 PICO 互联':'Waiting for headset data. Check PICO Connect.',
    '采集启动失败，请关闭 VRCFT 并检查 PICO 互联':'Tracking failed. Close VRCFT and check PICO Connect.',
    '采集中断，正在重连':'Tracking interrupted. Reconnecting…',
    'PICO 面捕已在运行。':'PICO tracking is already running.',
    '请先通过官方渠道安装 PICO 面捕模块，或将合法取得的 VRCFTPicoModule.dll 放在 host 目录。':'Install the official PICO tracking module or place VRCFTPicoModule.dll in the host folder.',
    '快速上手':'Quick start', '连接头显':'Connect your headset', '连接 VRChat':'Connect to VRChat',
    '模块对比':'Module comparison',
    '龇牙与张嘴':'Showing teeth and opening your mouth', 'Pinch  ·  作者 Shen':'Pinch  ·  by Shen',
    '第三方许可':'Third-party notices', '许可原文':'Licenses', '校准目录':'Calibration folder',
    '配置 VRCFT':'Configure VRCFT', '调整':'Tuning', '打开校准目录':'Open calibration folder',
    'OSC 输入':'OSC input', 'OSC 输出':'OSC output', '端口':'UDP port', '自动':'Auto', '保存':'Save',
    '接收头像切换通知，面捕来自 PICO 互联。':'Receives avatar changes. Tracking comes from PICO Connect.',
    '自动发现 VRChat，也可指定接收设备的端口。':'Discover VRChat automatically or enter the receiving device’s port.',
    '本机监听地址，接收面捕数据。':'Local address for incoming face tracking.',
    '面捕数据发送目标。':'Destination for outgoing face tracking.',
    '保存并重启 Pinch 后，端口设置生效。':'Save and restart Pinch to apply OSC changes.',
    '地址无效或输入输出冲突。':'Invalid IPv4 address or conflicting endpoints.',
    '本机地址不可用或端口被占用。':'Local address unavailable or port in use.',
    '设置保存失败':'Could not save settings.', '已保存，请重启 Pinch。':'Saved. Restart Pinch to apply.',
    '已填入默认值，请保存。':'Defaults loaded. Save to confirm.',
    '已取消':'Cancelled', '正在采集表情…':'Recording…', '面捕数据中断，原记录已保留。':'Tracking interrupted. Previous sample kept.',
    '已载入 Quest Pro 组合模板。保持动作，采集 2 秒。':'Quest Pro template loaded. Hold this pose for two seconds.',
    '摆好表情后按下校准，将立即采集 2 秒。':'Hold the pose and press Calibrate to record for two seconds.',
    '没有收到 VRCFT 面捕数据，请检查 OSC 目标端口及头像 FullFaceTracking 状态。':'No VRCFT data. Check the OSC destination port and avatar FullFaceTracking support.',
    '等待面捕':'Waiting for tracking', '等待 VRCFT':'Waiting for VRCFT', '等待 VRCFT OSC':'Waiting for VRCFT OSC',
    '校准并转发':'Calibrating and forwarding', 'OSC 原样转发':'OSC passthrough', '数据异常':'Data error',
    '完整面捕':'Full face', '参数 OSC':'OSC parameters', '输出程序已运行。请先退出已有窗口。':'Pinch is already running. Close the existing window first.',
    '输入地址不可用，将尝试默认地址。':'Input unavailable. Trying defaults.',
    '采样   %d Hz     输出   %d Hz':'Input   %d Hz     Output   %d Hz',
    '━   嘴部开合':'━   Jaw open', '┄   嘴角上扬':'┄   Smile',
    '━   左眼开合':'━   Left eye', '━   右眼开合':'━   Right eye',
    '已校准 {} / {}':'Calibrated {} / {}', 'Quest Pro 模板':'Quest Pro template', '输入：':'Input: ',
    '正在采集   {:.1f} 秒':'Recording   {:.1f} s',
    '样本不稳定（{}/100），旧记录已保留，请重录。':'Unstable sample ({}/100). Previous sample kept. Try again.',
    '已保存 · 稳定度 {}/100 · {} 通道':'Saved · Stability {}/100 · {} channels',
    '无法启动 OSC 中继（端口 9010 可能正在使用）。':'Cannot start OSC relay. Port 9010 may be in use.',
    '在 PICO 互联中开启眼动和面捕，选择 VRCFT 兼容模式。保持 VRCFaceTracking 和其他面捕程序关闭。':
        'Enable eye and face tracking in PICO Connect and select VRCFT compatibility mode. Close VRCFaceTracking and other tracking apps.',
    '启用 OSC 并加载兼容 VRCFaceTracking 的头像。Pinch 会按 OSCQuery 选择旧版参数、v2 参数或 Full Face 二进制协议。':
        'Enable OSC and load a VRCFT-compatible avatar. Pinch uses OSCQuery to select legacy, v2 or Full Face output.',
    '可直接使用内置校准，也可以按动作单独重录。按下校准时取最新一帧，松开保存。「恢复初始档案」可还原内置动作。':
        'Use the presets or retake individual poses. Press to capture the latest frame and release to save. Restore presets resets all poses.',
    '露齿时让上下牙自然接触。张嘴一半时放松嘴唇。实时页会显示嘴部开合和嘴角上扬。':
        'Let your teeth touch lightly when showing them. Relax your lips when opening halfway. The Live tab shows jaw opening and smile.',
    '实时页按钮可在 PICO 官方 VRCFT 模块 1.0.0 与 1.0.1 之间切换。切换会先停止当前模块再启动另一版，Pinch 校准与设置保持不变。为避免模块冲突，请关闭 VRCFaceTracking 桌面程序。':
        'Use the Live tab button to switch between the official PICO VRCFT modules 1.0.0 and 1.0.1. Pinch calibration and settings stay the same. Close the VRCFaceTracking app to avoid module conflicts.',
    '打开 VRCFT 设置中的 OSC Send，将目标设为「设置」中的输入地址和端口（默认 127.0.0.1:9010）。VRCFT 会在头像报告 FullFaceTracking 时发送完整二进制面捕流；否则 Pinch 仍可接收普通表情 OSC。':
        'Set OSC Send in VRCFT to the input in Settings (default 127.0.0.1:9010). Pinch accepts FullFaceTracking packets and standard OSC parameters.',
    '启动 Pinch，再启动 VRChat 并启用 OSC。Pinch 会将解码、映射后的表情转发到设置中的输出目标（默认 VRChat 端口 9000）。若启用了旧版 SpaceBridge，请在 VRCFT 模块管理中停用它。':
        'Start Pinch and enable OSC in VRChat. Pinch forwards expressions to the output in Settings (default port 9000). Disable legacy SpaceBridge in VRCFT.',
    '进入「校准」，从自然放松开始。先采集自然放松，再按线稿和文字提示逐项保持动作。校准资料保存在本机。':
        'Start with Neutral. Follow the sketches and hold each pose as instructed. Your samples are saved locally.',
    '校准强度控制整体效果。高级设置可单独调整各类表情。开启插帧后以 100 Hz 输出，关闭时跟随 VRCFT 原生频率。':
        'Use the strength slider for overall tuning and Advanced for individual expressions. Interpolation targets 100 Hz. Disable it to follow VRCFT.',
    '清除该表情校准，将按原始输出转发。':
        'Calibration for this expression was cleared. Original output will be forwarded.',
    '清除': 'Clear',
}


def translate(text, english):
    if not english:
        return text
    if text.startswith('OSC → '):
        return (text.replace('原生全脸包', 'Full Face').replace('浮点', 'floats')
                .replace('布尔', 'booleans').replace('位参数', 'bit parameters'))
    return EN.get(text, text)
