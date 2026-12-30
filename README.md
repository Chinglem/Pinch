# Pinch

**PICO 面部追踪工具 · Windows x64**

支持 **PICO 4 Pro** 和 **PICO Space Pro**。Pinch 可以通过 PICO 互联读取眼动和面部表情，PICO 4 Pro 还可以在 Steam Link 串流时直接接收面捕和眼动数据。校准后通过 OSC 发送给 VRChat 或 Basis VVEStudio。无需启动 VRCFaceTracking 桌面程序。

在「实时 → 面捕来源」选择 **PICO 互联 1.0.0**、**PICO 互联 1.0.1** 或 **Steam Link**。首次升级会沿用之前选择的 PICO 模块。两个互联模块共用原校准，Steam Link 单独保存校准。Pinch 会记住上次选择的来源和端口。

**[下载 Windows x64 便携版](https://github.com/Chinglem/Pinch/releases/latest)**　下载发布页中的 `Pinch-Windows-x64.zip`，完整解压后双击 `Pinch.exe`。请保留旁边的 `_internal` 文件夹。无需另装 Python 或 .NET。

便携版内置 22 项校准预设，另可录制左右鼓腮和左右伸舌。已有个人校准优先，可在「校准」页单独重录动作，或使用「恢复初始档案」还原内置动作。

- **嘴部校准**　分别校准露齿、张嘴、微笑和嘴角下垂。左右嘴角独立计算，张嘴时也能保留哭脸。
- **实时调整**　查看采样和输出频率，调整整体或分项校准强度。开启插帧后，目标输出频率为 100 Hz，实际频率取决于设备和系统负载。
- **说话口型增强**　在实时页启用后，Pinch 使用 Windows 默认麦克风估算语音口型，并增强对应的面捕嘴部表情。可调节声音强度；音频只在内存中短暂处理，不保存录音。此功能需要实时页的校准输出开关处于启用状态。
- **实时表情预览**　实时页显示头显原始表情或校准后的输出，并显示左右眼开合比例。
- **头像适配**　通过 OSCQuery 识别旧版参数、v2 参数及 Full Face Tracking，按头像声明选择输出方式。
- **表情录制与重放**　在「录制与重放」页录下最长 60 秒的表情片段，逐帧对比校准前的头显原始值和校准后的输出值；可以拖动时间轴、切换参数条或双脸示意、保存 JSON 片段并再次打开。回放只用于本页检查，不会重复发送到 VRChat。

![Pinch 校准界面](docs/calibration.png)

## 通过 Steam Link 连接 PICO 4 Pro

1. 在头显上开启眼动和面部追踪。在 Steam Link 高级设置中开启 OSC、眼动数据共享和面部数据共享，将 **OSC 输出端口** 设为 **9015**。
2. 在 Pinch「实时 → 面捕来源」选择 **Steam Link**。如果 Steam Link 使用自定义端口，在「实时」页输入相同端口并按回车。关闭占用该端口的其他接收程序，例如加载了 Steam Link 模块的 VRCFaceTracking。
3. 开始串流后，在「实时」页眨眼、张嘴检查曲线。首次校准时先录「自然放松」，再录闭眼、张嘴和微笑。在 VRChat 中启用 OSC 并加载支持面捕的头像。

Pinch 仅在本机回环地址接收 Steam Link 数据。可以先打开 Pinch 再串流。串流中断后会暂停发送，收到新的面部数据后自动恢复。伸舌校准需要 Steam Link 提供相应权重。

### Steam Link quick start

1. Enable eye and face tracking on your PICO 4 Pro. In Steam Link advanced settings, enable OSC and sharing for both eyes and face. Set the OSC output port to **9015**.
2. Select **Live → Tracking source → Steam Link** in Pinch. For a custom port, enter the same number on the Live tab and press Enter. Close any other receiver listening on that port.
3. Start streaming and check the preview by blinking and opening your mouth. Capture a neutral expression first. Enable OSC in VRChat and load a face-tracking avatar. Steam Link and PICO Connect have separate calibration profiles.

## 更新检测与 SteamVR 自启动

- Pinch 启动时会检查 GitHub Releases，也可以在「设置」里手动检查。Windows 便携版发现新版时会弹窗询问，点击「下载并更新」后会校验安装包、原地安装并自动重启，保留个人校准和设置。选择「稍后」后可通过窗口顶部按钮重新打开提示。源码版可从同一入口打开发布页。
- 安装 SteamVR 后，打开 Windows 便携版 Pinch 即会在后台注册，首次注册成功后会询问一次是否启用自启动。自启动默认关闭，之后可在 Pinch 的「设置 → 随 SteamVR 启动」或 SteamVR 的「设置 → 启动/关机 → 选择启动叠加应用」修改，两处共用同一设置。移动便携目录后，从新位置打开一次 Pinch 即会更新注册路径，原有自启动偏好会保留。

## 从源码运行

两款头显共用 PICO 官方面捕模块，无需切换型号。Pinch 可将面捕发送到 VRChat，或发送到 Basis VVEStudio。仓库提供 Python 界面、映射算法、C# 采集宿主源码和构建脚本。GitHub 的源码压缩包需要先构建才能运行。

### 准备环境

1. 在 Windows x64 安装 Python 3.12 x64（含 Python Launcher 和 pip）、[.NET 10 Runtime x64](https://dotnet.microsoft.com/download/dotnet/10.0/runtime) 和 [PowerShell 7.6 或以上版本](https://github.com/PowerShell/PowerShell/releases)。
2. 安装 [VRCFaceTracking](https://github.com/benaclejames/VRCFaceTracking)，构建时需从其安装目录读取 Core、SDK 和相关依赖。已验证的 Core 对应[这个提交](https://github.com/benaclejames/VRCFaceTracking/tree/3d36379253d26961560d84acecd01d509aea467a)。宿主依赖该版本的参数接口，其他版本可能需要适配。
3. 按 [PICO 官方说明](https://bytedance.larkoffice.com/wiki/T98GwHdHPizpxJkpRaWcJAkEnMc) 获取 PICO 面捕模块（`VRCFTPicoModule.dll`）。可先在 VRCFaceTracking 中安装模块，也可以在构建时指定 DLL 路径。

### 构建与启动

在项目根目录打开 PowerShell 7，运行以下命令。

```powershell
py -3.12 -m pip install -r requirements.txt
.\build_pico.ps1
.\Start-Pinch.cmd
```

如果 Steam 库或模块放在其他位置，请用下面的命令替换第二步，并按本机情况修改路径。

```powershell
.\build_pico.ps1 -VrcftDir 'D:\SteamLibrary\steamapps\common\VRCFaceTracking' -ModulePath 'D:\PICO\VRCFTPicoModule.dll'
```

脚本使用 PowerShell 自带的 Roslyn 编译宿主，将本地依赖复制到 `host/`。首次构建时从 `config.default.ini` 创建 `host/config.ini`，后续构建保留已有文件。升级时可对照新默认值手动合并；如需丢弃本地修改并恢复默认值，在构建命令末尾加 `-ResetConfig`。这不会重置界面中的个人校准。

### 连接与校准

1. 使用 PICO 互联时，开启眼动与面捕并选择 VRCFT 兼容模式。使用 Steam Link 时，按上面的连接步骤设置。退出其他面捕输出程序。
2. 在目标应用启用 OSC 并加载支持面捕的头像。使用 VRChat 时保持默认自动发现。使用 Basis VVEStudio 时，在 Pinch「设置 → OSC 输出」选择「Basis VVEStudio」，确认输出地址和端口与 VVEStudio 的 OSC 接收设置一致（默认本机 UDP 9000），并加载兼容 VRCFaceTracking 的头像。
3. 可直接使用内置动作，也可在「校准」页先录「自然放松」，再单独录制所需动作。闭嘴和龇牙各有左右两项歪嘴校准。摆好表情后按下校准按钮，程序只取按下时最新的一帧。松开按钮后保存，拖出按钮再松开可取消。
4. 要增强哭脸，轻合双唇，放松下巴，左右嘴角自然下垂，校准「不开心 · 嘴角下垂」。如果笑时嘴张得过大，可分别重录「露齿笑」（上下牙轻轻合上，嘴角向两侧拉开并上扬）和「张嘴大笑」。

5. 在「校准」里分别录制「左侧鼓腮」和「右侧鼓腮」。轻闭双唇，只鼓起对应一侧，保持下巴居中。需要时可重录「双侧鼓腮」。三项共用「高级设置」里的「鼓腮」强度。

6. 舌头左右默认可用。PICO 只报告伸舌幅度，Pinch 根据伸舌时嘴角的横向偏移估算方向。如果正前方有偏移，先重录「伸舌」。要调整幅度，选择「舌头向左」或「舌头向右」，让嘴角稍微跟着舌尖移动。看到「可以校准」后点一次，按下时的一帧决定该侧的灵敏度。两侧可分开录制。估算方向只有左、中、右三档。切到左或右需稳定 40 毫秒，回中需稳定 60 毫秒。伸舌短暂丢失时保持原方向和幅度 120 毫秒，超过后回中并平滑收舌。

![单帧校准嘴角下垂](docs/frown.png)

### OSC 连接排查

Pinch 通过 VRCFaceTracking.Core 在本机发现 VRChat，注册 OSCQuery 和 OSC 服务，收到 `/avatar/change` 后重新加载参数。VRChat 显示的应用名以 `Pinch-` 开头。选择 Basis VVEStudio 时，Pinch 不依赖 VRChat 的 OSCQuery 发现，直接向设置的 UDP 端口发送 VRCFT Full Face 数据。两种目标默认端口均为 9000。

| 提示 | 检查方法 |
| --- | --- |
| 等待 Steam Link 串流 | 核对 Steam Link 的 OSC 输出端口和「实时」页端口，确认已开始串流。 |
| 仅收到眼动 | 检查头显面捕权限和 Steam Link 的面部数据共享。 |
| Steam Link 端口不可用 | 退出其他占用端口的接收器。Pinch 每秒重试一次。 |
| 等待头显数据 · 请检查 PICO 互联 | 确认 PICO 互联已连接头显，已开启眼动、面捕和 VRCFT 兼容模式。 |
| 未发现 VRChat OSCQuery | 确认 VRChat 在同一台电脑运行，进入世界后重新启用 OSC。检查网络软件是否阻止本机 mDNS（UDP 5353）。 |
| VVEStudio 没有表情 | 确认 Pinch 的输出应用选为 Basis VVEStudio，输出端口与 VVEStudio 的 OSC 接收端口一致，并启用了 OSC 和兼容 VRCFaceTracking 的头像。 |
| 等待头像参数 | 等头像加载完成，或切换头像再试。 |
| 未检测到兼容的面部参数 | 确认头像支持 VRCFT 参数或 Full Face Tracking。 |

## 本地数据

Steam Link 的校准保存在 `steamlink.json`，PICO 互联沿用 `space-pro.json`。`tracking-input.json` 记录所选来源和端口。Steam Link 的实时输入在内存中处理。

设置和校准保存在 `%LOCALAPPDATA%\PicoSolo`。采集期间 PICO 模块会向系统临时目录写入 `SpaceProRaw.csv`，Pinch 正常退出时会尝试清理。提交问题时请勿公开个人采样、校准文件或原始日志。

便携版可通过 `templates/shen-preset.json` 加载作者预设，已有个人动作优先。源码版没有该文件时使用基础参考动作，缺少的动作可以自行录制。

仓库中的 `headset_data/PICOSpacePro/` 只包含内置动作的设备名、动作名和参考权重。`templates/` 保存目标表情权重及映射配置。

## 开发与测试

以下测试可在未连接头显时运行。

```powershell
py -3.12 test_vrcft_protocols.py
py -3.12 test_steamlink.py
py -3.12 test_pico_contact.py
py -3.12 test_pinch_osc.py
py -3.12 test_single_frame.py
py -3.12 test_language.py
py -3.12 test_osc_settings.py
py -3.12 test_release_check.py
py -3.12 test_steamvr_startup.py
py -3.12 test_portable_update.py
.\test_build_config.ps1
```

如需在本机生成 Windows 程序，先完成宿主构建，再运行以下命令。生成的 `dist/Pinch/` 需要整目录保留，默认使用系统安装的 .NET 10 运行库。打包时始终使用仓库的 `config.default.ini`，无需重置本机的宿主配置。

```powershell
py -3.12 -m pip install PyInstaller==6.22.3
py -3.12 -m PyInstaller Pinch.spec
```

发布新版时，将 `release_check.py` 中的 `APP_VERSION` 与发布 tag 中的版本同步。用 `vX.Y.Z` 格式创建 GitHub Release，并附上 `Pinch-Windows-x64.zip`。

## 许可证

Copyright © 2026 Shen。Pinch 原创部分采用 [MIT 许可证](LICENSE)。第三方组件沿用各自的许可，详见[第三方声明](THIRD_PARTY_NOTICES.txt)和 [licenses](licenses/)。

PICO 互联及官方模块由 PICO 提供，源码仓库不包含其二进制文件。便携版附带 PICO 模块。仅使用 PICO 互联模式时需要安装 PICO 互联。分发自行构建的程序前，请核对所附第三方组件的分发条款。Pinch 与 PICO、VRChat 和 VRCFaceTracking 均无官方隶属关系。

## 语言与端口 / Language and ports

打开「设置」，在「界面语言」中选择简体中文或 English。切换立即生效并自动保存，不改变校准档案。

在同一页设置本机输入 IPv4、UDP 端口和输出目标。输入和输出端口可分别设为 1–65535。PICO 版填 0 表示自动。保存后重启 Pinch。PICO 版的「设置 → OSC 输入」接收 VRChat 头像切换通知，Steam Link 的面捕端口在「实时」页单独设置。自动端口使用本机 OSCQuery。手动指定输出端口时，有本机头像就沿用其参数布局，没有本机头像则直发原生全脸包。中继版输入接收面捕 OSC，默认端口为 9010，输出默认端口为 9000。仅将面捕数据发给可信设备。

Open **设置** (Settings) and select **English** under **界面语言** (Language). Pinch remembers your choice immediately and keeps your calibration.

Use **Settings** to set the local IPv4 address, UDP listening port and output destination. Choose ports from 1 to 65535 or enter 0 for Auto in PICO mode. Save and restart Pinch. In PICO mode, the input receives avatar change notifications. Set the Steam Link tracking port separately on the **Live** tab. Auto uses local OSCQuery discovery. A manual output port uses the local avatar layout when available and sends native full-face packets otherwise. The OSC relay receives tracking on port 9010 and sends to port 9000 by default. Only send tracking data to trusted devices.
