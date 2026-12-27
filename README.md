# Pinch

**PICO 面部追踪工具 · Windows x64**

支持 **PICO 4 Pro** 和 **PICO Space Pro**。Pinch 通过 PICO 互联读取眼动和面部表情，校准后通过 OSC 发送给 VRChat。无需启动 VRCFaceTracking 桌面程序。

模块对比版可在实时页切换 PICO 官方 VRCFT 模块 **1.0.0** 与 **1.0.1**。切换只更换模块 DLL，Pinch 校准和输出设置沿用同一份资料。使用时请保持 VRCFaceTracking 桌面程序关闭，避免与 Pinch 内置采集模块冲突。

**[下载 Windows x64 便携版](https://github.com/Chinglem/Pinch/releases/latest)**　下载发布页中的 `Pinch-Windows-x64.zip`，完整解压后双击 `Pinch.exe`。请保留旁边的 `_internal` 文件夹。无需另装 Python 或 .NET。

便携版内置 22 项校准预设，另可录制左右鼓腮和左右伸舌。已有个人校准优先，可在「校准」页单独重录动作，或使用「恢复初始档案」还原内置动作。

- **嘴部校准**　分别校准露齿、张嘴、微笑和嘴角下垂。左右嘴角独立计算，张嘴时也能保留哭脸。
- **实时调整**　查看采样和输出频率，调整整体或分项校准强度。开启插帧后，目标输出频率为 100 Hz，实际频率取决于设备和系统负载。
- **说话口型增强**　在实时页启用后，Pinch 使用 Windows 默认麦克风估算语音口型，并增强对应的面捕嘴部表情。可调节声音强度；音频只在内存中短暂处理，不保存录音。此功能需要实时页的校准输出开关处于启用状态。
- **实时表情预览**　实时页显示头显原始表情或校准后的输出，并显示左右眼开合比例。
- **头像适配**　通过 OSCQuery 识别旧版参数、v2 参数及 Full Face Tracking，按头像声明选择输出方式。
- **表情录制与重放**　在「录制与重放」页录下最长 60 秒的表情片段，逐帧对比校准前的头显原始值和校准后的输出值；可以拖动时间轴、切换参数条或双脸示意、保存 JSON 片段并再次打开。回放只用于本页检查，不会重复发送到 VRChat。

![Pinch 校准界面](docs/calibration.png)

## 更新检测与 SteamVR 自启动

- Pinch 启动时会检查 GitHub Releases，也可以在「设置」里手动检查。Windows 便携版发现新版时会弹窗询问，点击「下载并更新」后会校验安装包、原地安装并自动重启，保留个人校准和设置。选择「稍后」后可通过窗口顶部按钮重新打开提示。源码版可从同一入口打开发布页。
- 安装 SteamVR 后，打开 Windows 便携版 Pinch 即会在后台注册，首次注册成功后会询问一次是否启用自启动。自启动默认关闭，之后可在 Pinch 的「设置 → 随 SteamVR 启动」或 SteamVR 的「设置 → 启动/关机 → 选择启动叠加应用」修改，两处共用同一设置。移动便携目录后，从新位置打开一次 Pinch 即会更新注册路径，原有自启动偏好会保留。

## 从源码运行

两款头显共用 PICO 官方面捕模块，无需切换型号。仓库提供 Python 界面、映射算法、C# 采集宿主源码和构建脚本。GitHub 的源码压缩包需要先构建才能运行。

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

1. 在 PICO 互联中开启眼动与面捕，选择 VRCFT 兼容模式。退出其他面捕输出程序。
2. 在 VRChat 中启用 OSC，加载支持面捕的头像。确认 Pinch 右上角显示「已连接」。
3. 可直接使用内置动作，也可在「校准」页先录「自然放松」，再单独录制所需动作。闭嘴和龇牙各有左右两项歪嘴校准。摆好表情后按下校准按钮，程序只取按下时最新的一帧。松开按钮后保存，拖出按钮再松开可取消。
4. 要增强哭脸，轻合双唇，放松下巴，左右嘴角自然下垂，校准「不开心 · 嘴角下垂」。如果笑时嘴张得过大，可分别重录「露齿笑」（上下牙轻轻合上，嘴角向两侧拉开并上扬）和「张嘴大笑」。

5. 在「校准」里分别录制「左侧鼓腮」和「右侧鼓腮」。轻闭双唇，只鼓起对应一侧，保持下巴居中。需要时可重录「双侧鼓腮」。三项共用「高级设置」里的「鼓腮」强度。

6. 舌头左右默认可用。PICO 只报告伸舌幅度，Pinch 根据伸舌时嘴角的横向偏移估算方向。如果正前方有偏移，先重录「伸舌」。要调整幅度，选择「舌头向左」或「舌头向右」，让嘴角稍微跟着舌尖移动。看到「可以校准」后点一次，按下时的一帧决定该侧的灵敏度。两侧可分开录制。估算方向只有左、中、右三档。切到左或右需稳定 40 毫秒，回中需稳定 60 毫秒。伸舌短暂丢失时保持原方向和幅度 120 毫秒，超过后回中并平滑收舌。

![单帧校准嘴角下垂](docs/frown.png)

### VRChat 连接排查

Pinch 通过 VRCFaceTracking.Core 在本机发现 VRChat，注册 OSCQuery 和 OSC 服务，收到 `/avatar/change` 后重新加载参数。VRChat 显示的应用名以 `Pinch-` 开头。头像查询进程独立运行，使用本机回环地址，默认输出端口为 9000。

| 提示 | 检查方法 |
| --- | --- |
| 面捕没有数据 | 确认 PICO 互联已连接头显，已开启眼动、面捕和 VRCFT 兼容模式。 |
| 未发现 VRChat OSCQuery | 确认 VRChat 在同一台电脑运行，进入世界后重新启用 OSC。检查网络软件是否阻止本机 mDNS（UDP 5353）。 |
| 等待头像参数 | 等头像加载完成，或切换头像再试。 |
| 未检测到兼容的面部参数 | 确认头像支持 VRCFT 参数或 Full Face Tracking。 |

## 本地数据

设置和校准保存在 `%LOCALAPPDATA%\PicoSolo`。采集期间 PICO 模块会向系统临时目录写入 `SpaceProRaw.csv`，Pinch 正常退出时会尝试清理。提交问题时请勿公开个人采样、校准文件或原始日志。

便携版可通过 `templates/shen-preset.json` 加载作者预设，已有个人动作优先。源码版没有该文件时使用基础参考动作，缺少的动作可以自行录制。

仓库中的 `headset_data/PICOSpacePro/` 只包含内置动作的设备名、动作名和参考权重。`templates/` 保存目标表情权重及映射配置。

## 开发与测试

以下测试可在未连接头显时运行。

```powershell
py -3.12 test_vrcft_protocols.py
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

PICO 互联及官方模块由 PICO 提供，源码仓库不包含其二进制文件。便携版附带 PICO 模块，仍需安装 PICO 互联。分发自行构建的程序前，请核对所附第三方组件的分发条款。Pinch 与 PICO、VRChat 和 VRCFaceTracking 均无官方隶属关系。

## 语言与端口 / Language and ports

打开「设置」，在「界面语言」中选择简体中文或 English。切换立即生效并自动保存，不改变校准档案。

在同一页设置本机输入 IPv4、UDP 端口和输出目标。输入和输出端口可分别设为 1–65535。PICO 版填 0 表示自动。保存后重启 Pinch。PICO 版输入接收头像切换通知，面捕仍来自 PICO 互联。自动端口使用本机 OSCQuery。手动指定输出端口时，有本机头像就沿用其参数布局，没有本机头像则直发原生全脸包。中继版输入接收面捕 OSC，默认端口为 9010，输出默认端口为 9000。仅将面捕数据发给可信设备。

Open **设置** (Settings) and select **English** under **界面语言** (Language). Pinch remembers your choice immediately and keeps your calibration.

Use **Settings** to set the local IPv4 address, UDP listening port and output destination. Choose ports from 1 to 65535 or enter 0 for Auto in PICO mode. Save and restart Pinch. In PICO mode, the input receives avatar change notifications. Tracking still comes from PICO Connect. Auto uses local OSCQuery discovery. A manual output port uses the local avatar layout when available and sends native full-face packets otherwise. The OSC relay receives tracking on port 9010 and sends to port 9000 by default. Only send tracking data to trusted devices.
