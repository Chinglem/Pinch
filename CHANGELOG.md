# 更新日志 / Changelog

## 1.1.2

### 调整

- 移除主界面署名，在「设置」中列出 GitHub 代码贡献者并提供个人主页链接。
- Windows 便携版内置 .NET 运行时，首次使用无需单独安装 .NET。
- 增加向 Basis VVEStudio 发送 VRCFT Full Face OSC 数据的输出选项。

### Changed

- Removed the author credit from the main interface. Added GitHub code contributors and profile links to Settings.
- Bundled the .NET runtime with the Windows portable build, so users do not need a separate .NET installation.
- Added an output option for sending VRCFT Full Face OSC data to Basis VVEStudio.

## 1.1.1

### 调整

- 将界面署名改为「代码贡献者」。
- 更新界面版本号。

### Changed

- Changed the in-app credit to “Code contributors”.
- Updated the in-app version number.
## Unreleased

- 启动时检查 GitHub 上的稳定版更新。Windows 便携版可在确认后下载、安装并自动重启。
- Windows 便携版首次注册到 SteamVR 后，会询问一次是否启用自启动。Pinch 设置页的开关与 SteamVR 同步。
- Check for stable updates on launch. After confirmation, the Windows portable build downloads, installs and restarts.
- Ask once whether to enable startup after the Windows portable build first registers with SteamVR. Keep the Pinch Settings switch in sync with SteamVR.

## 1.1.0

### 新增

- 实时页加入复用校准模板的人脸预览，显示左右眼开合，并支持点击图例独立隐藏或显示波形。
- 校准页用同一张镜像人脸预览展示所选模板，包括鼓腮、嘟嘴、整嘴下移和舌头左右移动。
- 增加左右鼓腮、左右舌头方向校准。
- 增加「说话口型增强」，从系统默认麦克风估算说话口型并增强嘴部动作。音频只在内存中短暂处理。
- 单项校准可清除，清除后该动作恢复原始转发。
- 实时页可切换随包附带的 PICO 官方 VRCFT 模块 1.0.0 和 1.0.1，并保留校准与设置。

### 调整

- OSC 输入默认端口设为 9001，输出默认端口设为 9000。
- 说话口型增强不再推动嘴部闭合或整嘴下移参数。
- 更新中英文界面文字与使用说明。

### 修复

- 修复校准预览的参数映射和镜像方向。
- 修复舌头方向及左右鼓腮在脸部预览中的显示。

### English

### Added

- Added a live face preview driven by calibration templates, separate eye openness readouts, and clickable waveform legends.
- Reused the mirrored face preview on the calibration page for cheek puff, pucker, mouth lowering, and left or right tongue movement.
- Added separate left and right cheek puff and tongue direction calibration.
- Added speaking mouth enhancement using the Windows default microphone. Audio is processed briefly in memory.
- Added per-expression calibration clearing with passthrough restored after clearing.
- Added a Live tab switch between the bundled official PICO VRCFT modules 1.0.0 and 1.0.1 while keeping calibration and settings.

### Changed

- Set OSC input and output defaults to ports 9001 and 9000.
- Speaking mouth enhancement no longer boosts mouth closure or whole-mouth lowering.
- Updated Chinese and English interface text and help content.

### Fixed

- Fixed calibration preview channel mapping and mirrored orientation.
- Fixed tongue direction and cheek puff display in the face preview.
