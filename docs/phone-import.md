# USB 手机导入（MTP 默认 / ADB 高级）

LrcPress 首页的「从 USB 手机导入」可以把手机里的作品音频复制到电脑工作目录，然后直接进入现有的 WhisperJAV → DeepSeek → LRC 流程。实现位于 `phone_import.py` 和 `desktop_app.py` 的手机导入方法，界面位于 `ui/index.html`、`ui/app.js` 与 `ui/styles.css`。

## 选择方式

- **MTP（默认）**：使用 Windows Shell 的便携设备接口。普通用户只需解锁手机、连接 USB 并选择「传输文件 / MTP」，不需要开启开发者选项或 USB 调试。Windows 通过 `Shell.Application` 访问手机；它是虚拟设备，不是盘符路径。
- **ADB（高级）**：使用 `adb.exe` 枚举并复制文件，适合已经使用 USB 调试的用户。需要在手机开启开发者选项 → USB 调试，并在「允许 USB 调试吗？」中选择允许。电脑需要 Android SDK Platform-Tools；查找顺序为 `ADB_PATH`、`PATH`、`%ANDROID_HOME%` / `%ANDROID_SDK_ROOT%`、`LrcPress\runtime\platform-tools\` 及常见的 Android SDK 目录。

界面的默认标签是 MTP，切换 ADB 时会显示手机端权限设置步骤。

## 浏览与复制

- MTP 通过 `pywin32`（`pythoncom` / `win32com.client.Shell.Application`）枚举「此电脑」下的手机设备。目录路径用显示名组成的数组表示；每次请求重新解析，手机断开或目录移动时返回友好错误。
- ADB 用 `adb devices -l` 找到已授权设备，用 `adb -s <serial> shell ls -1p <path>` 列目录（显示名包含空格和中文时通过 shell quoting 处理），用 `find <path> -type f -print0` 找音频。
- 只接受 `pipeline.AUDIO_EXTENSIONS` 中列出的音频扩展名（MP3、WAV、FLAC、AAC、OGG、WMA、M4A、M4B、OPUS）。不复制封面、已有字幕、说明文件；手机上的文件不会被修改。
- 复制时保留所选作品文件夹内部的相对子目录。MTP 用 `Folder.CopyHere(item, 4|16|1024)` 按文件复制并通过 `System.Size` 检查大小；ADB 用 `adb exec-out cat` 流式写入本地并检查流退出码。
- 目标根目录是 `LrcPress 安装目录\imports\`，同名作品再次导入会得到 `作品名 (2)` 等后缀，不覆盖已有副本。复制过程使用隐藏的临时目录 `.incoming-<id>`，成功后改名为正式目录；取消或失败会删除临时目录。应用下次启动时会扫描并清理残留的 `.incoming-*` 目录。
- 导入进度通过 `get_phone_import_state` 轮询：阶段（查找→复制→本地扫描）、当前文件、已完成/总音频数和字节数。完成后自动返回首页并把导入的作品设为当前选择。`cancel_phone_import` 会设置取消标记；MTP 正在进行的单个 `CopyHere` 调用要等当前文件完成才返回，ADB 会终止当前读取进程。
- 导入期间禁用开始生成；正在制作字幕时也会拒绝导入，避免两个任务争用资源。导入的副本和普通本机作品一样可以开始生成，输出 LRC 在 `imports\<作品>\字幕\`。

## 真机验证（2026-12-17，iQOO Neo10 / Android 16 / Windows 11）

- 手机通过 USB 连接，`adb devices` 识别为 `10CF581GAQ002LN`，MTP 设备显示为 `iQOO Neo10`。
- 从手机作品「治愈护士（柚木燕）/ RJ241335 / くのいち音声予告（スタジオバイノーラル）」实际导入 3 个音频（共 14,989,337 字节）。MTP 与 ADB 都成功，文件列表和总字节一致；该文件夹内的三个 MP3 分别以 01、02、04 开头（没有 03）。
- 通过真实 pywebview 窗口走完两条界面流程：点「从 USB 手机导入」→ 默认 MTP；逐级进入 `内部存储设备 / ASMR / 治愈护士（柚木燕） / RJ241335 / くのいち音声予告（スタジオバイノーラル）`（使用筛选框），或切到 ADB 后进入相同位置 → 点「导入这个文件夹」→ 进度结束、对话框关闭、首页自动显示导入的作品，`audioCount=3`。MTP 结果保存到 `imports\...`，ADB 再次导入时保存为 `... (2)`。
- MTP 递归检查了另一部包含嵌套 `RJ01473335/wav/` 的作品：找到 5 个 WAV，总大小 1609.3 MB；未整批复制到电脑以免占用大量磁盘。MTP 单文件复制速度在 USB 3 环境下约 30 MB/s（276 MB 音频约 9 秒）。
- 取消导入测试：开始 MTP 导入后立即取消，状态变为 `cancelled`，错误内容为「已取消导入，没有保留不完整的文件。」；`imports\` 没有留下新文件或临时目录。
- 对话框宽度 720px；在 1114×665 测试窗口中实际布局不产生内部滚动（600/600px 或 553/553px），筛选框/列表/导入按钮均可见。
- 全部临时导入副本、截图和测试脚本已清理；手机未被修改。

## 已知限制

- 目前只有手机 → 电脑；生成的 `字幕\` 需要用户自行复制回手机再添加到 LrcHud。没有自动回传。
- 只复制音频；不导入或转换已有字幕、封面等文件。
- ADB 依赖外部安装的 platform-tools 或 `ADB_PATH`。普通用户应优先使用 MTP。
- MTP 由 Windows 便携设备驱动处理，大文件/大量文件可能比普通本机盘符复制慢，连接中断时需刷新重试。
- 导入副本占据 `imports\` 下的本地磁盘空间，不会自动过期；用户可在资源管理器删除不需要的副本。
