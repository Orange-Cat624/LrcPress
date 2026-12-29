# LrcPress · 幕读字幕工坊

> **LrcPress** — Set sound in type. 把声音，排成字幕。
> LrcHud 负责读，LrcPress 负责把声音做成字幕。一个独立开源的 Windows 桌面伴侣，和 Android 应用 [LrcHud · 幕读](https://github.com/Orange-Cat624/LrcHud) 配合使用。

![platform](https://img.shields.io/badge/platform-Windows%2010%2F11-5b3a7a)
![python](https://img.shields.io/badge/python-3.13%20%C2%B7%20WhisperJAV%201.10.4-f3a05c)
![license](https://img.shields.io/badge/license-GPL--3.0--only-31233f)

LrcPress（幕读 · 字幕工坊）是一个轻量的 Windows 窗口。你选一个作品文件夹，它调用本机安装的 **WhisperJAV** 做日语听写，再调用 **DeepSeek** 把转写文字译成中文，最后把结果写成 LRC。成功之后，只保留干净的 `字幕\` 文件夹，SRT、翻译项目缓存和 `raw_subs` 等中间文件自动删除。

> **当前版本 v1.0.1（2026-12-20）**：手机作品复制到电脑后可断开 USB，生成结束时若手机未连接会进入可恢复的「等待回传」，重连后自动写回。详见 [更新记录](CHANGELOG.md)。

> 这是独立项目，不是 WhisperJAV 官方产品，与 WhisperJAV、DeepSeek、Systran 等均无官方关联。项目内的中文名称、界面和图标属于幕读项目。

## 目录

- [功能一览](#功能一览)
- [一键安装（推荐）](#一键安装推荐)
- [手动安装（备用）](#手动安装备用)
  - [第 0 步：准备](#第-0-步准备)
  - [第 1 步：安装 WhisperJAV](#第-1-步安装-whisperjav)
  - [第 2 步：确认桌面窗口依赖](#第-2-步确认桌面窗口依赖)
  - [第 3 步：下载本项目](#第-3-步下载本项目)
  - [第 4 步：启动字幕工坊](#第-4-步启动字幕工坊)
  - [第 5 步：设置 DeepSeek Key](#第-5-步设置-deepseek-key)
  - [第 6 步：生成字幕](#第-6-步生成字幕)
  - [第 7 步：导入幕读](#第-7-步导入幕读)
- [选择作品文件夹](#选择作品文件夹)
- [输出规则与自动清理](#输出规则与自动清理)
- [命令行高级用法](#命令行高级用法)
- [常见问题与排错](#常见问题与排错)
- [隐私与版权](#隐私与版权)
- [项目结构](#项目结构)
- [致谢与许可](#致谢与许可)

## 功能一览

- **一键安装**：运行一个安装脚本，自动下载程序、WhisperJAV、运行依赖和两种听写模式的模型，并创建快捷方式。
- **一个文件夹完成全部流程**：递归发现 MP3、WAV、FLAC、M4A 等音频；显示音频数、章节数和格式。
- **本机磁盘 + USB 手机统一选择器**：点「选择作品文件夹」打开 LrcPress 自己的“此电脑”窗口，同时列出本机磁盘和 USB 手机；MTP 是默认方式，不需要开启 USB 调试，ADB 是高级选项。选手机作品后临时复制音频到电脑，复制完成后就可以拔掉 USB；生成成功后把 `字幕\*.lrc` 写回手机原作品，再清理电脑上的临时音频副本。若生成完成时手机未连接，字幕和电脑副本会保留并等待回传，重新连接后自动重试，也可以手动点「立即重试回传」。
- **两种听写模式可切换**：均衡 `Balanced`（默认，快而稳）或高保真 `Fidelity`（更细致、更慢，适合耳语和安静场景）；界面会显示所选模式的状态与首次下载提示。
- **默认高质量路线**：WhisperJAV `balanced` + `aggressive` 敏感度 + `large-v2`；DeepSeek 日译中；`standard` 语气；简体中文。
- **安静的桌面体验**：深茄紫的夜间录音间、暖橙色信号波形、右侧一张浅色「制作工单」；听写、翻译、写入 LRC 三阶段和实时日志在同一个窗口里完成。
- **Key 不用每次输入**：首次在界面里填一次 DeepSeek API Key，之后自动从本机读取。
- **随时取消**：任务进行中可以点「取消任务」，它会结束整个字幕流水线。
- **更多选项**：同名副本只处理一份；只处理 MP3。
- **干净的输出**：成功音频的 LRC 统一放进 `作品文件夹\字幕\`；不再留 SRT、`.subtrans`、`raw_subs` 等中间文件。
- **失败可重试**：有失败项时保留中间文件，方便从上次结果继续或排查问题。
- **旧输出自动迁移**：旧版本放在音频旁的 `.lrc` 会自动移入 `字幕\`，不重新听写。
- **隐私**：音频只在本机处理；只把转写后的字幕文字和音频标题发给 DeepSeek 做翻译。

## 一键安装（推荐）

**[下载 Install-LrcPress.cmd](https://github.com/Orange-Cat624/LrcPress/releases/latest/download/Install-LrcPress.cmd)**（如果浏览器不直接下载，可在 [Releases 页面](https://github.com/Orange-Cat624/LrcPress/releases/latest) 下载 `LrcPress-Setup.zip`，解压后双击其中的 `Install-LrcPress.cmd`。）

1. 双击 `Install-LrcPress.cmd`。Windows 如果弹出 SmartScreen 提示，点「更多信息 → 仍要运行」——脚本没有代码签名，源码就在本仓库的 `installer\` 里，可自行检查。
2. 等待安装器完成。它会自动：
   - 下载最新 LrcPress 程序源码；
   - 如果没有 WhisperJAV，会下载并静默安装官方 1.10.4 版本；
   - 确认界面所需的 pywebview 和 MTP 所需的 pywin32 已安装；
   - 下载 Balanced 的 faster-whisper `large-v2` 和 Fidelity 所需的 FireRedVAD、OpenAI Whisper `large-v2.pt`；
   - 创建桌面和开始菜单快捷方式，并打开 LrcPress。
3. 在 LrcPress 右侧点「设置 Key」，填入你自己的 DeepSeek API Key，就可以开始生成字幕了。

默认安装到 `%LOCALAPPDATA%\LrcPress`。两种模式的模型共约 **6.2GB**，WhisperJAV 运行环境约 **8.3GB**；安装盘最好预留 **17GB 以上**空闲空间。下载时间取决于网络；窗口看起来没动时请不要关闭，也可以看任务管理器的网络活动确认仍在下载。

一键安装器只负责下载和安装，不会上传你的文件，也不会内置 API Key。它需要访问 GitHub、Hugging Face（失败时会尝试 hf-mirror.com 镜像）和 OpenAI Whisper 的模型下载地址。

**可选参数**（下载本仓库源码或 `LrcPress-Setup.zip` 后，在解压目录打开 PowerShell）：

```powershell
# 只安装 Balanced 所需模型，少下载约 3.1GB；以后使用 Fidelity 时首次会自动补齐
powershell -NoProfile -ExecutionPolicy Bypass -File .\installer\install.ps1 -SkipFidelityModels
# 安装到指定目录
powershell -NoProfile -ExecutionPolicy Bypass -File .\installer\install.ps1 -InstallDir D:\projects\LrcPress
```

如果一键安装器因为网络、权限或其它原因无法使用，下面保留了完整的手动安装方法。

## 手动安装（备用）

如果一键安装器因为网络、权限、公司电脑限制或其他原因无法使用，可以按下面步骤手动安装所有组件。步骤较多，但每一步都可控。

下面以 Windows 10/11 x64 为例。命令在普通 PowerShell 窗口执行。**请把示例路径换成你自己的路径**。

### 第 0 步：准备

需要的环境：

| 项目 | 说明 |
|---|---|
| 操作系统 | Windows 10/11 x64。本项目在 Windows 11、中文界面、150% 显示缩放上验证过 |
| 显卡 | 推荐 NVIDIA CUDA 显卡；已验证 RTX 4060 Laptop GPU 8GB。WhisperJAV 自带 CUDA 运行环境 |
| 磁盘 | 常规使用预留约 14 GB 以上：WhisperJAV 安装约 8.3 GB、faster-whisper `large-v2` 模型约 3.1 GB，以及运行时临时空间。若要使用 Fidelity，首次还需额外约 3.1 GB 的 OpenAI Whisper `large-v2.pt` 和约 2.3 MB 的 FireRedVAD 模型 |
| 网络 | 首次下载 WhisperJAV 及其模型；翻译需要访问 DeepSeek API |
| 翻译服务 | 一个自己的 DeepSeek API Key（需要少量余额） |
| WebView2 | Windows 10/11 一般自带 Microsoft Edge WebView2 Runtime；没有时界面会显示空白，需要安装 |
| 待处理音频 | 你合法拥有、用于个人收听的音频文件 |

> 本项目**没有**内置 WhisperJAV、模型或 API Key，也不随仓库分发这些内容。你需要让 WhisperJAV 先在自己的电脑上正常工作。

### 第 1 步：安装 WhisperJAV

1. 打开 WhisperJAV 的官方发布页：<https://github.com/meizhong986/WhisperJAV/releases/tag/v1.10.4>。
2. 下载 `WhisperJAV-1.10.4-Windows-x86_64.exe`（大约 350 MB）并运行。
3. 建议安装到没有空格的短路径，例如 `C:\Tools\WhisperJAV`，或者放在本项目的 `runtime\WhisperJAV`（本机就是这样管理；`runtime\` 已被 `.gitignore` 忽略）。请记住你的安装目录。
4. 首次安装会下载 PyTorch、CUDA 运行库、FFmpeg 等依赖，需要联网并等待一段时间。官方发布页和项目 README 有它自己的安装说明；如果安装器网络失败，优先按照 WhisperJAV 的官方说明处理。
5. 安装完成后，在 PowerShell 中把安装目录记到一个变量，并执行自检：

```powershell
$whisperjav = 'C:\Tools\WhisperJAV'   # ← 改成你的 WhisperJAV 安装目录

& "$whisperjav\Scripts\whisperjav.exe" --version
& "$whisperjav\Scripts\whisperjav.exe" --check
```

`--version` 应该显示 `WhisperJAV 1.10.4` 左右；`--check` 会检查 PyTorch、CUDA、FFmpeg、依赖等，最后退出码为 0 才算就绪。本项目在 **WhisperJAV 1.10.4** 上验证；其它版本的命令行参数可能变化，未经验证。

第一次真正听写时，WhisperJAV 会下载默认模型 `Systran/faster-whisper-large-v2`，大约 3.1 GB。它缓存在：

```text
C:\Users\你的用户名\.cache\huggingface\hub\models--Systran--faster-whisper-large-v2
```

下载完成后请不要删除这个缓存，否则下次要重新下载。本项目会开启普通 HTTP 下载并关闭 Hugging Face 的 Xet 传输，以兼容不方便访问 Xet 的网络。

### 第 2 步：确认桌面窗口依赖

本工具使用 WhisperJAV 自带 Python 环境里的 `pywebview` 来显示桌面窗口。先在 PowerShell 执行：

```powershell
& "$whisperjav\python.exe" -c "import webview; print('pywebview OK')"
```

看到 `pywebview OK` 就可以继续。如果提示 `No module named 'webview'`：

```powershell
& "$whisperjav\python.exe" -m pip install -r "$repo\requirements.txt"
# 还没下载本项目之前，也可以直接：
& "$whisperjav\python.exe" -m pip install "pywebview>=6.2,<7"
```

本项目实测 `pywebview 6.2.1`。还需要 Windows 上的 WebView2 Runtime；若窗口打开后一片空白，请先安装微软官方 WebView2 Runtime：<https://developer.microsoft.com/microsoft-edge/webview2/>。

### 第 3 步：下载本项目

任选一种方式：

**方式 A：git clone（推荐）**

```powershell
cd $HOME\Documents
git clone https://github.com/Orange-Cat624/LrcPress.git
$repo = "$HOME\Documents\LrcPress"
```

**方式 B：下载 ZIP**

在仓库页面点 **Code → Download ZIP**，解压到一个固定目录，例如 `C:\Tools\LrcPress`，然后：

```powershell
$repo = 'C:\Tools\LrcPress'   # ← 改成你实际解压的目录
```

> 下载仓库的源文件即可；不需要单独下载 `wheels`、模型或任何二进制。`config\deepseek.key`、`logs\` 这类本机文件本来就不在仓库里。

### 第 4 步：启动字幕工坊

在已经设置好 `$whisperjav` 和 `$repo` 的 PowerShell 窗口执行：

```powershell
# 有控制台，出错时能看到提示，第一次启动推荐
& "$whisperjav\python.exe" "$repo\desktop_app.py"

# 无控制台运行（日常使用）
& "$whisperjav\pythonw.exe" "$repo\desktop_app.py"
```

正常情况下会弹出「幕读 · 字幕工坊」窗口。

**创建桌面快捷方式（可选）**：

1. 右键桌面 → **新建 → 快捷方式**。
2. 「目标」填：`C:\Tools\WhisperJAV\pythonw.exe`（换成你的路径）。
3. 「参数」填：`"C:\Tools\LrcPress\desktop_app.py"`（带双引号）。
4. 「起始位置」填：`C:\Tools\LrcPress`。
5. 名称填「幕读字幕工坊」。右键快捷方式 → 属性 → 更改图标，选本项目里的 `ui\app.ico`。

以后双击这个快捷方式就可以打开，不需要先开 PowerShell。

小提示：程序会自动把当前 Python 所在目录作为 `WHISPERJAV_HOME` 传给流水线，所以不要求你装在 `D:\App\...`。如果启动时仍提示找不到 WhisperJAV，请先手动设置：

```powershell
$env:WHISPERJAV_HOME = $whisperjav
```

### 第 5 步：设置 DeepSeek Key

1. 在浏览器打开 DeepSeek 开放平台：<https://platform.deepseek.com/api_keys>。
2. 登录并创建一个 API Key（只显示一次，请立刻自己保存好）。
3. 回到字幕工坊，点右侧「设置 Key」，粘贴刚才的 Key，点「保存 Key」。
4. 成功后右侧会显示「API Key 已保存在本机」。

Key 保存在本机的 `$repo\config\deepseek.key`（不要把它发给别人，也不要提交到 Git）。这不是密码管理器，只是本机文本文件；请保护你的 Windows 账户和这台电脑。API Key 已经在聊天或其它地方公开过的话，建议去 DeepSeek 后台轮换它。

### 听写模式怎么选

右侧「听写模式」有两个选项，点选后按所选模式生成字幕：

| 模式 | 听写引擎 | 速度 | 适合什么 |
|---|---|---|---|
| **均衡 Balanced**（默认） | faster-whisper / CTranslate2，`large-v2` | 更快、更稳 | 大多数作品；已经经过多章节和完整音频实测 |
| **高保真 Fidelity** | OpenAI Whisper `large-v2`，VAD 增强；默认用 FireRedVAD 语音切分 | 最慢、最彻底，需要更多时间和显存 | 耳语、气声、安静场景；想尽量听清细节时 |

两种模式只是**日文听写**这一段不同；之后都用 DeepSeek 译成中文，也都遵循同一套 `字幕\` 输出和清理规则。日常建议先选 Balanced；如果发现耳语或气声漏听，再试 Fidelity。

**Fidelity 第一次使用要下载模型**。界面此时会显示「首次将下载」；开始后会先下载，完成后自动继续听写：

- OpenAI Whisper `large-v2.pt`：约 3.1 GB，保存在 `C:\Users\你的用户名\.cache\whisper\large-v2.pt`
- FireRedVAD 语音活动检测模型：`model.pth.tar` + `cmvn.ark`，合计约 2.3 MB，保存在 Hugging Face 缓存的 `models--FireRedTeam--FireRedVAD` 下

注意：Balanced 用的 faster-whisper 模型和 Fidelity 用的 OpenAI Whisper `.pt` 是两套不同格式的权重，名字都叫 large-v2，但不能互相替代。下载一次后会留在本机，以后切到 Fidelity 不再重复下载。下载耗时取决于网络，日志里会显示进度。

WhisperJAV 还有 `fast`、`faster`、`transformers`、`qwen` 等模式，本工具的界面只提供经过本项目实测的 Balanced 和 Fidelity。

### 模型缓存放在哪里

默认情况下这些缓存放在系统盘：

- `%USERPROFILE%\.cache\huggingface\hub\`：Balanced 的 faster-whisper `large-v2`，以及 Fidelity 的 FireRedVAD
- `%USERPROFILE%\.cache\whisper\large-v2.pt`：Fidelity 的 OpenAI Whisper 权重

如果不想占用 C 盘，可以关闭 LrcPress 和 WhisperJAV，把这两个缓存目录移到其他盘，再在原位置创建指向新位置的**目录联接（junction）**。例如：

```powershell
New-Item -ItemType Junction -Path "$env:USERPROFILE\.cache\huggingface" -Target 'D:\projects\LrcPress\runtime\models\huggingface'
New-Item -ItemType Junction -Path "$env:USERPROFILE\.cache\whisper" -Target 'D:\projects\LrcPress\runtime\models\whisper'
```

移动后建议重新运行一次 `whisperjav --check` 并打开 LrcPress，确认模型仍显示「已就绪」。在本项目的维护机上，实际模型已经放在 `D:\projects\LrcPress\runtime\models\` 下的 `huggingface\` 和 `whisper\` 里，C 盘的这两个路径只是 junction，程序仍然按默认路径读取。

### 第 6 步：生成字幕

1. 点左侧大按钮 **选择一部作品**，选中包含音频的作品文件夹。界面会显示音频数量、章节数、格式以及前几个文件名。
2. 右侧确认语言是 日本語 → 简体中文、翻译服务是 DeepSeek，并选择听写模式（默认 Balanced；点「高保真 Fidelity」切换）。
3. 点橙色的 **开始生成字幕**。
4. 窗口会依次进入：
   - **听写日文**：按所选模式运行 WhisperJAV 的 `large-v2` 分析音频；
   - **翻译成中文**：把转写文字发给 DeepSeek；
   - **写入 LRC**：整理时间轴并写入 `字幕\`。
5. 成功后完成页会显示音频数、LRC 文件数和总行数，点 **打开作品文件夹** 查看结果。

第一次模型下载可能比较久，日志短暂没有新行不代表一定卡住，可以看右侧是否仍在计时；真的不想等再点「取消任务」。中途取消不会破坏已经完成的其它音频，重新选择同一文件夹再运行会继续处理剩余项。

「更多选项」里可以勾：

- 打开 **同名副本只留一份** 后，同一目录中的 `01.wav` 和 `01.mp3` 只处理 MP3。不同目录中的 `CD1/01.wav` 和 `CD2/01.wav` 会分别处理。
- **只处理 MP3**：跳过 WAV/FLAC 等。

默认会处理文件夹内所有支持的音频格式。如果同一目录中有 MP3 和 WAV 两套同名文件，建议打开「同名副本只留一份」，避免重复听写和 LRC 同名覆盖。

### 第 7 步：导入幕读

1. 把整个作品文件夹复制到手机（包括里面的 `字幕\` 文件夹）。
2. 打开手机上的 **LrcHud · 幕读**。
3. 从首页或「更多 → 作品字幕夹」进入，点「添加作品」，选择这个作品文件夹。
4. 幕读会递归扫描里面的 `.lrc`，按 DLsite Sound 当前章节标题自动匹配 `字幕\` 里的文件名。
5. 如果标题对不上，点「手动匹配」；也可以把作品改名、换封面、重新扫描。

不需要把 LRC 从 `字幕\` 里挑出来，也不需要改动原音频。示例：原音频 `#1.図書室での告白.wav` 对应 `字幕\#1.図書室での告白.lrc`。

## 选择作品文件夹

LrcPress 首页的「**选择作品文件夹**」会打开 LrcPress 自己的“此电脑”窗口，不再调用不显示 MTP 设备的 Windows 系统文件夹选择框。顶层同时列出：

- 本机磁盘，例如 `Windows-SSD (C:)`、`Data (D:)`；
- USB 手机（MTP），显示手机名，例如 `iQOO Neo10`。

本机磁盘可以逐层进入作品文件夹；手机点进去后依次进入 `内部存储设备 → 作品文件夹`。用筛选框可按名称找文件夹，点面包屑或「上一层」可以返回。

### 选择手机作品后会发生什么

1. 在手机作品文件夹里点「**选择这个文件夹**」。LrcPress 会在后台把支持的音频临时复制到 `LrcPress 安装目录\imports\<作品名>\`，供 WhisperJAV 处理；不需要再点额外的“导入”按钮。
2. 完成后自动回到首页并选好作品。之后照常点「**开始生成字幕**」；页面会提示“完成后会把字幕写回手机”。
3. 流水线成功后，LrcPress 把 `字幕\*.lrc` 写回手机原作品的 `字幕\` 文件夹（子目录结构保持不变），再清理电脑上的临时音频副本。
4. 手机里的音频原文件、封面不会修改；只把新生成的字幕写回。**手机里已有的同名 LRC 会被覆盖。**

请给 `imports\` 预留约一份作品大小的磁盘空间。选择作品时和最后的回传阶段需要手机连接；**临时复制完成后，听写和翻译都在电脑副本上进行，可以拔掉 USB**。生成完成时如果手机仍未连接，LrcPress 会保留电脑副本和全部本地 LRC，进入「等待回传」页；重新插上手机、解锁并选择「传输文件 / MTP」后会自动重试回传，也可以点「立即重试回传」。如果回传途中又断开，字幕和副本仍不会丢，重连后可重试。若生成失败或取消，本机副本同样保留。

### USB 连接手机（MTP，默认，不需要 USB 调试）

1. 解锁手机，用能传输数据的 USB 线连接电脑。
2. 在手机通知栏点「USB 用途」→ 选择「**传输文件 / MTP**」。如果手机询问是否允许访问数据，选择「允许」。
3. 在 LrcPress 点「**选择作品文件夹**」。如果刚插上手机，点一下窗口里的「刷新」。
4. 在“此电脑”里点手机 `iQOO Neo10`，再进入「内部存储设备 → 作品所在文件夹 → 具体作品文件夹」。例如：`iQOO Neo10 → 内部存储设备 → ASMR → 某部作品`。
5. 点「**选择这个文件夹**」。窗口会显示查找/临时复制音频的进度；完成后自动回到首页并选好作品。
6. 音频复制完成后即可拔线。照常点「**开始生成字幕**」；如果翻译结束时手机已经重新连接，会自动把字幕写回手机原作品的「字幕」文件夹并清理电脑临时音频副本。若还没连接，重新插线后会自动重试；也可以点页面上的「立即重试回传」，或「先保存在电脑」保留副本稍后手动处理。

**不需要开启开发者选项或 USB 调试。** 如果“此电脑”里看不到手机：确认手机已解锁并选择了“传输文件”，换一根支持数据传输的线，或换一个 USB 接口后点「刷新」。如果只看到手机设备名、看不到存储，也通常是 USB 模式或数据线的问题。

### 高级方式：ADB 调试

ADB 是一种调试连接，适合已经在用 USB 调试的用户。它同样支持生成后把字幕写回手机原作品。

手机端设置：

1. **开启开发者选项**：设置 → 关于手机 → 连续点「版本号」7 次（部分手机叫「软件版本号」），按提示输入锁屏密码。
2. **打开 USB 调试**：设置 → 系统管理 / 更多设置 → 开发人员选项 → 打开「USB 调试」。
3. 用数据线连接电脑并解锁手机。手机弹出「**允许 USB 调试吗？**」时，勾选「**始终允许使用这台计算机进行调试**」→「允许」。
4. **如果没有弹窗**：在开发人员选项里点「撤销 USB 调试授权」，拔掉数据线再重新连接，解锁后查看通知。
5. 回到 LrcPress，点「选择作品文件夹」→「**ADB 调试**」→「刷新」，进入作品文件夹后点「选择这个文件夹」。

电脑端需要能运行 `adb.exe`。LrcPress 会从 `ADB_PATH`、`PATH`、`%ANDROID_HOME%` / `%ANDROID_SDK_ROOT%` 的 `platform-tools`、`runtime\platform-tools\` 等位置查找。最省事的安装方式是从 Google 官方下载 [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools)，解压后把 `platform-tools` 文件夹放到 `LrcPress\runtime\platform-tools\`，或把它的路径加入系统 `PATH`。ADB 是高级选项；日常使用优先选 MTP。

- 回传只写入原作品的 `字幕\` 文件夹，不改音频原文件或封面；如果回传失败，电脑临时副本和本地 LRC 仍保留，并进入等待回传状态。待回传记录会保存到本机 `config\pending_phone_return.json`，关闭并重新打开 LrcPress 后仍可继续重试。
- 详细的技术说明和测试记录见 [docs/phone-import.md](docs/phone-import.md)。

## 输出规则与自动清理

### 最终保留什么

每个处理成功的音频旁最终只保留：

```text
作品文件夹\
├─ 原音频.wav                 ← 原文件，不动
├─ 字幕\
│  └─ 原音频.lrc               ← 唯一保留的字幕文件
└─ 其它原有文件…               ← 不碰
```

嵌套目录会保留相对结构：`作品\第2章\a.wav` → `作品\字幕\第2章\a.lrc`。幕读仍按文件名匹配，所以这种结构不会影响自动匹配。

每个新生成的 LRC 最开头都有两条真正带时间轴的可见字幕行，随后才是逐句台词：

```lrc
[00:00.00]该字幕由LrcPress制作
[00:00.00]标题的中文译文
[00:00.80]第一句译文
```

署名和标题都是普通的 `[mm:ss.xx]文本` 字幕行，会在幕读的字幕列表、主界面和悬浮字幕中显示，并计入 LRC 行数。标题来自音频文件名（不含扩展名），会使用与正文相同的翻译服务、模型和目标语言批量翻译；标题翻译失败时保留音频原名，不阻止字幕生成。两行都放在开头 `00:00.00`；幕读遇到同一时间戳时会保留原始顺序并把它们作为开头相邻字幕显示。已有 LRC 仍按原规则跳过，不会在续跑时被改写；需要新格式时可用 `--overwrite-lrc` 重新生成（旧文件仍会先备份）。

### 自动删除什么

一个音频的 LRC 成功写出后，会删除它的：

- `<音频>.ja.whisperjav.srt`
- `<音频>.chinese.srt`（或其它目标语言 SRT）
- `<音频>.ja.whisperjav.subtrans` / 其它 `.subtrans` 翻译项目状态
- 旧的 `<音频>.lrc.bak_*` 备份

整个作品文件夹全部成功时，还会删除：

- `raw_subs\`：WhisperJAV 的 ASR 遥测、清洗前字幕、清洗记录；
- `whisperjav_run.json`：本次 WhisperJAV 运行清单。

**有失败项时不会删 `raw_subs\` 和运行清单**；成功项的 SRT/.subtrans 仍会清理，失败项的中间文件保留，便于查看失败原因和重跑。点击「再试一次」或重新运行同一文件夹即可重试。

旧版本放在音频旁的 `<音频>.lrc` 会自动迁移到 `字幕\`；内容保持不变，无需重新听写。使用命令行 `--overwrite-lrc` 覆盖已有 LRC 时，旧 LRC 会备份到本项目的 `logs\lrc_backups\<时间戳>\`，不留在作品文件夹里。

## 命令行高级用法

图形界面日常使用已经足够；如果需要批量、换翻译服务或强制重做，可以直接调用 `pipeline.py`。**必须用 WhisperJAV 环境的 Python 运行**，因为它会调用该环境里的 WhisperJAV：

```powershell
$env:DEEPSEEK_API_KEY = '你自己的 DeepSeek Key'
$env:WHISPERJAV_HOME = $whisperjav
$env:NO_PROXY = 'api.deepseek.com,localhost,127.0.0.1'

& "$whisperjav\python.exe" "$repo\pipeline.py" `
  "D:\ASMR\某个作品文件夹" --provider deepseek --target chinese --yes
```

如果只是要换翻译模型或重新处理已有 LRC：

```powershell
& "$whisperjav\python.exe" "$repo\pipeline.py" `
  "D:\ASMR\某个作品文件夹" --overwrite-lrc --yes
```

常用参数：

| 参数 | 作用 |
|---|---|
| `--mode balanced` | 听写模式，默认 `balanced`；`--mode fidelity` 为高保真模式，首次需下载约 3.1 GB 的 OpenAI Whisper 模型和 2.3 MB 的 FireRedVAD 模型；两种模式均已实测 |
| `--sensitivity aggressive` | VAD 灵敏度，默认 `aggressive` |
| `--provider deepseek` | 默认 DeepSeek；其它服务器需在环境里设置自己的 Key，详见 WhisperJAV 文档 |
| `--target chinese` | 目标语言，默认简体中文 |
| `--only-ext mp3` | 只处理指定扩展名，可重复，如 `--only-ext mp3 --only-ext m4a` |
| `--dedupe-same-name` | 同一目录内同名的不同格式只保留优先级最高的一份 |
| `--overwrite-lrc` | 强制重新生成并覆盖已有 LRC（旧 LRC 备份到 `logs\lrc_backups\`） |
| `--list-only` | 只列出会处理的音频，不加载模型 |
| `--check-environment` | 检查 WhisperJAV 路径、可执行文件和 API Key 环境变量 |
| `--yes` | 不询问确认，直接开始 |
| `--skip-transcribe` | 复用已有日文字幕 SRT（成功后仍会清理中间文件） |
| `--skip-translate` | 只转写，不翻译（不会生成 LRC，也不清理中间文件） |
| `--retranslate` | 已有中文 SRT 也强制重新翻译 |
| `--whisper-model` | 覆盖 Whisper 模型（默认 `large-v2`，强烈建议不要换成更小的模型） |

也可以在命令行运行 `--help` 查看当前版本支持的完整参数。

## 常见问题与排错

**双击后没有窗口 / 窗口一闪而过**
：先用 `python.exe`（不是 `pythonw.exe`）在 PowerShell 里运行 `desktop_app.py`，看控制台报错。最常见是 `No module named 'webview'`，按第 2 步安装 pywebview；或者找不到 WebView2 Runtime。

**窗口出现但一片空白**
：安装或修复 Microsoft Edge WebView2 Runtime 后重新打开。

**提示 `找不到 WhisperJAV 安装目录`**
：用 WhisperJAV 自己的 `python.exe` / `pythonw.exe` 启动；或者手动设置 `$env:WHISPERJAV_HOME = '...\WhisperJAV'`。

**提示没有 API Key / 翻译失败**
：点「更换 Key」检查 Key 是否正确、DeepSeek 账户是否有余额。界面将 Key 保存在 `config\deepseek.key`。如果 Key 曾经泄露，请在 DeepSeek 后台删除旧 Key 并创建新 Key。

**DeepSeek 报 SSL / TLS handshake / EOF**
：常见于系统代理或 VPN 节点无法正确转发 DeepSeek。图形界面会自动把 `api.deepseek.com` 加到 `NO_PROXY` 直连；使用命令行时请像上面的例子那样设置 `$env:NO_PROXY`。如果仍失败，换一个 VPN 节点或先关闭需要代理的翻译链路。

**首次听写一直停在「正在载入模型 / 正在听写」**
：首次需要下载约 3.1GB 的 `large-v2` 模型。保持网络畅通，耐心等待；不要因为日志几分钟没有新行就急着杀进程。下载完整后，以后启动会直接使用本地缓存。如果反复失败，确认 `%USERPROFILE%\.cache\huggingface\hub\models--Systran--faster-whisper-large-v2` 所在磁盘有足够空间，并检查网络/代理。

**完成后没有字幕 / 某些音频失败**
：看失败页或 `logs\pipeline_*.log` 的最后几行。失败的音频中间文件会保留，可以修好 Key、网络或模型后点「再试一次」。输入文件夹需要包含受支持的音频格式。

**同一目录中有 WAV、MP3 等多种格式的同名文件**
：打开「同名副本只留一份」，或使用 `--dedupe-same-name`；否则同名的 LRC 会互相覆盖，也会浪费时间重复听写。

**想重新生成已有 LRC**
：界面会跳过已有 LRC。请用命令行加 `--overwrite-lrc`；由于中间文件已被清理，会重新听写和翻译。旧 LRC 备份在 `logs\lrc_backups\`。

**为什么不是把 SRT 留下来方便校对？**
：这是本项目的有意设计——幕读只需要 LRC，成功后保留 `字幕\` 里的 LRC 与原始音频。失败时会自动保留中间文件；如果确实要检查听写原文，可在命令行使用 `--skip-translate` 只做听写（不会生成 LRC），或在运行中途取消以保留当时已生成的 SRT。

**它和 LrcHud 是什么关系？**
：LrcHud 是手机上的 Android 悬浮字幕应用；本项目是可选 PC 伴侣，负责生成 LRC。它们分别维护：手机应用在 <https://github.com/Orange-Cat624/LrcHud>。

## 隐私与版权

- 音频只交给本机的 WhisperJAV 处理，不上传到本项目或 DeepSeek。
- USB 手机导入只在本机通过 Windows MTP 或 ADB 访问你选择的手机文件夹，不会上传音频或连接信息。只有生成的字幕会写回手机原作品的 `字幕\` 文件夹，手机里的音频原文件不会被修改。
- 选择 DeepSeek 翻译时，只有转写出的文字会发送到 DeepSeek API；请自行遵守 DeepSeek 的服务条款。
- API Key 保存在本机 `config\deepseek.key`，不会写入 LRC、日志或界面。不要提交 Key，不要分享它。
- 运行时会在 `logs\` 写入处理记录和报告；旧 LRC 覆盖备份在 `logs\lrc_backups\`。
- 请只处理你合法拥有的音频和字幕。不要把他人的付费作品、受版权保护的音频或字幕提交到这个仓库。

## 项目结构

```text
Install-LrcPress.cmd    一键安装入口；单独下载也可运行
installer/
  install.ps1           自动下载源码、WhisperJAV、模型并创建快捷方式
  fetch_models.py       下载 Hugging Face 模型（Balanced / FireRedVAD）
docs\phone-import.md    USB 手机导入（MTP / ADB）的实现和验证记录
desktop_app.py          pywebview 窗口启动器 + Api（文件夹选择、运行、取消、Key 存储）
phone_import.py         USB 手机导入（MTP 默认 / ADB 高级）
pipeline.py             WhisperJAV 听写 → 翻译 → LRC → 清理
ui/
  index.html            主界面
  styles.css            界面样式
  app.js                界面状态、轮询、对话框
  app.ico / app-icon.png  应用图标
  make_icon.py          重新生成图标（可选）
requirements.txt        pywebview / pywin32 依赖
LICENSE                 GPL-3.0-only 全文
THIRD_PARTY_NOTICES.md  第三方许可证
CREDITS.md              致谢名单
CHANGELOG.md            版本更新记录
tests/
  test_dedupe_same_name.py    同目录去重、跨目录保留与桌面端计数测试
  test_phone_return_retry.py  等待回传、重启恢复与重试清理的自动化测试
```

运行时才出现的本地文件：`config\deepseek.key`、`config\pending_phone_return.json`、`logs\pipeline_*.log/.report.json`、`logs\lrc_backups\`、`imports\`、`__pycache__\`。这些已被 `.gitignore` 排除。`imports\` 里的手机导入副本是你的作品数据：回传成功并清理后会删除，回传失败、等待手机或取消时会保留；不再需要时可在资源管理器手动删除。未完成的导入使用隐藏的 `.incoming-*` 目录，会在取消/失败时清理，应用下次启动时也会清理遗留项。

**定时清理：** 每次运行会写一对 `pipeline_<时间>.log` 和 `.report.json`。流水线启动时会自动只保留**最近 50 次运行**的日志和报告，更早的自动删除，所以长期使用不会无限累积。`logs\lrc_backups\` 里的旧 LRC 备份属于你主动覆盖前的安全副本，不参与自动删除。

正常成功的作品文件夹里不会再有任何运行时残留：只保留原音频、你自己的文件，以及 `字幕\` 中的 `.lrc`。`%TEMP%\whisperjav_translate\` 可能有约 6 KB 的翻译提示缓存，由 WhisperJAV 复用；不属于大量累积文件。

## 已验证范围与已知限制

- 实测环境：Windows 11 中文界面，150% 缩放，RTX 4060 Laptop GPU 8GB，WhisperJAV 1.10.4，pywebview 6.2.1，Python 3.13。
- 实测样本：一条 90 秒片段（9 条日文、12 条中文、12 行 LRC）、一条完整 453.7 秒音频（57 行 LRC）；用户也实测了一部多章节作品的整批处理，结果正常。
- 默认 `balanced` 模式已验证；`fidelity` 模式也用 30 秒音频实测通过（FireRedVAD 切分 → OpenAI Whisper large-v2 听写 → DeepSeek 翻译 → 3 行 LRC → 自动清理），但尚未用它跑完整作品，耗时/显存占用会高于 Balanced。
- 一键安装器已在本机现有安装目录实际跑通：下载最新源码、识别已有 WhisperJAV / pywebview、检查模型、创建快捷方式，退出码 0。全新电脑上通过官方安装器静默安装 WhisperJAV 的路径尚未在另一台干净机器上复测；如果受网络或权限限制，请使用上面的手动安装方法。
- 统一选择器：真机（iQOO Neo10）和本机磁盘同时在测试窗口的“此电脑”里出现（Windows-SSD (C:) / Data (D:) / vivo办公套件 (E:) / iQOO Neo10），本机磁盘可进入子文件夹并成功选中一个临时测试作品文件夹。MTP 与 ADB 两条路径均可从同一窗口进入手机作品。
- MTP 和 ADB 两条路径都在真机上实际复制了同一部作品的 3 个音频（约 15MB）；目录筛选、逐层进入、临时复制进度、完成后自动选中均已通过真实 pywebview 界面验证。MTP 为免调试默认方式；ADB 需要电脑上可用的 platform-tools。MTP 经 Windows Shell 复制，大作品可能比普通磁盘复制慢；尚未用非常大的作品整批验证。
- 手机字幕回传：MTP 与 ADB 都在真机上实际写入了嵌套字幕目录（中文与带空格的文件名）、更新了同名文件。通过真实界面并用临时 stub 流水线生成测试 LRC，验证了 MTP 与 ADB 两种流程的「选择手机作品 → 开始生成字幕 → 状态页显示写回成功 → 手机出现 3 个 LRC → 电脑临时副本被清理」。v1.0.1 还用真实 Whisper 产物实测了先断后连：14 音频作品在翻译中拔线、完成前重连，14 个 LRC（1401 行）自动写回并清理副本；10 音频作品断开到生成完成，进入「等待回传」，重新连接后自动写回 10 个 LRC（369 行）并清理副本。
- 选择手机作品时会临时复制音频到 `imports\`，不复制封面和手机已有字幕；生成成功后写入/更新手机原作品的 `字幕\` 里的 LRC，不写回其它文件。回传失败或生成失败时，电脑临时副本和本地 LRC 仍保留。
- 语音识别可能漏掉耳语、喘息、音效或认错词；自动翻译也会有误。正式使用前请抽听校对。
- 界面目前只接 DeepSeek 作为翻译服务；其他服务可通过命令行使用 WhisperJAV 支持的 provider，但未在本项目逐项验证。
- 本项目提供源码启动方式，没有打包成独立 `.exe` 安装包。

## 致谢与许可

特别感谢 [WhisperJAV](https://github.com/meizhong986/WhisperJAV) 的作者 **meizhong986** 及其贡献者。WhisperJAV 的日语听写、翻译 CLI 和工程经验是这套工作流的根基；本项目通过命令行调用用户自行安装的 WhisperJAV，没有把它的源码或安装包打进仓库。

也感谢 `Systran/faster-whisper-large-v2`、上游 OpenAI Whisper、faster-whisper / CTranslate2 的作者、pywebview 的作者 Roman Sirokov 和贡献者、DeepSeek 提供的翻译 API，以及 WhisperJAV 依赖树中的 PyTorch、torchaudio、FFmpeg 等项目。完整名单与许可信息见 [CREDITS.md](CREDITS.md) 和 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

本项目采用 **GNU General Public License v3.0（SPDX：GPL-3.0-only）**，完整文本见 [LICENSE](LICENSE)。WhisperJAV 为 MIT 许可，`faster-whisper-large-v2` 模型为 MIT，OpenAI Whisper large-v2 模型与 FireRedVAD 为 Apache-2.0，pywebview 为 BSD-3-Clause；这些依赖按各自的许可证使用和分发。

---

**项目地址**：<https://github.com/Orange-Cat624/LrcPress>
**相关项目**：[LrcHud · 幕读](https://github.com/Orange-Cat624/LrcHud)
**曾用仓库名**：`mudu-subtitle-workshop`（GitHub 旧地址会自动重定向到 LrcPress）
**Copyright (C) 2026 Orange-Cat624**
