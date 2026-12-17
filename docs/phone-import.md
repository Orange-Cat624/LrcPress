# USB 手机导入与字幕回传（MTP 默认 / ADB 高级）

LrcPress 首页的「从 USB 手机导入」可以把手机里的作品音频复制到电脑工作目录，然后直接进入现有的 WhisperJAV → DeepSeek → LRC 流程。导入窗口底部默认勾选「完成后把字幕写回手机」：生成成功后会把 `字幕\*.lrc` 写回手机原作品的「字幕」文件夹。取消勾选则保留原来的“只导入到电脑”行为。实现位于 `phone_import.py` 和 `desktop_app.py` 的手机导入方法，界面位于 `ui/index.html`、`ui/app.js` 与 `ui/styles.css`。

Windows 自带的“选择文件夹”对话框不显示 MTP 手机（虽然资源管理器“此电脑”里能看到手机），所以手机入口是 LrcPress 自己的「从 USB 手机导入」窗口，而不是系统文件夹选择框。

## 选择方式

- **MTP（默认）**：使用 Windows Shell 的便携设备接口。普通用户只需解锁手机、连接 USB 并选择「传输文件 / MTP」，不需要开启开发者选项或 USB 调试。Windows 通过 `Shell.Application` 访问手机；它是虚拟设备，不是盘符路径。
- **ADB（高级）**：使用 `adb.exe` 枚举并复制文件，适合已经使用 USB 调试的用户。需要在手机开启开发者选项 → USB 调试，并在「允许 USB 调试吗？」中选择允许。电脑需要 Android SDK Platform-Tools；查找顺序为 `ADB_PATH`、`PATH`、`%ANDROID_HOME%` / `%ANDROID_SDK_ROOT%`、`LrcPress\runtime\platform-tools\` 及常见的 Android SDK 目录。

界面的默认标签是 MTP，切换 ADB 时会显示手机端权限设置步骤。

## 浏览与复制

- MTP 通过 `pywin32`（`pythoncom` / `win32com.client.Shell.Application`）枚举「此电脑」下的手机设备。目录路径用显示名组成的数组表示；每次请求重新解析，手机断开或目录移动时返回友好错误。
- ADB 用 `adb devices -l` 找到已授权设备，用 `adb -s <serial> shell ls -1p <path>` 列目录（显示名包含空格和中文时通过 shell quoting 处理），用 `find <path> -type f -print0` 找音频。
- 只接受 `pipeline.AUDIO_EXTENSIONS` 中列出的音频扩展名（MP3、WAV、FLAC、AAC、OGG、WMA、M4A、M4B、OPUS）。不复制封面、说明文件或手机里已有的字幕；手机里的音频原文件不会被修改。
- 复制时保留所选作品文件夹内部的相对子目录。MTP 用 `Folder.CopyHere(item, 4|16|1024)` 按文件复制并通过 `System.Size` 检查大小；ADB 用 `adb exec-out cat` 流式写入本地并检查流退出码。
- 目标根目录是 `LrcPress 安装目录\imports\`，同名作品再次导入会得到 `作品名 (2)` 等后缀，不覆盖已有副本。复制过程使用隐藏的临时目录 `.incoming-<id>`，成功后改名为正式目录；取消或失败会删除临时目录。应用下次启动时会扫描并清理残留的 `.incoming-*` 目录。
- 导入进度通过 `get_phone_import_state` 轮询：阶段（查找→复制→本地扫描）、当前文件、已完成/总音频数和字节数。完成后自动返回首页并把导入的作品设为当前选择。`cancel_phone_import` 会设置取消标记；MTP 正在进行的单个 `CopyHere` 调用要等当前文件完成才返回，ADB 会终止当前读取进程。
- 导入期间禁用开始生成；正在制作字幕时也会拒绝导入，避免两个任务争用资源。导入的副本和普通本机作品一样可以开始生成，本地 LRC 位于 `imports\<作品>\字幕\`。

## 字幕写回手机

- `start_phone_import(method, segments, return_to_phone)` 的 `return_to_phone` 来自界面底部复选框，默认 `True`。勾选时，成功导入的 `result` 带有 `phoneReturn: {enabled: True, method, sourceLabel}`，后端把手机路径和对应的本地导入文件夹保存在 `_phone_return_target`。
- 之后照常点「开始生成字幕」。`start_run` 只有在当前作品路径匹配该导入副本时才启用回传；流水线成功结束后，`_run_worker` 会把状态设为第 3 阶段「回传字幕到手机」，调用 `phone_import.upload_lrc(...)` 写入生成的所有 `.lrc`（递归保留 `字幕\` 内的子目录）。结果对象的 `phoneUpload` 为 `{ok: True, fileCount}` 或 `{ok: False, error}`。
- 回传成功时，完成页会显示字幕已写回手机；回传失败时，本地副本和 LRC 仍保留，完成页显示失败原因。`cancel_run` 设置的取消标记也会传进上传过程，文件之间可中止。
- **MTP 回传**：从电脑向 MTP 文件夹调用 `Folder.CopyHere` 在实测中会直接返回但不传文件，所以写入改用 Windows 的 `IFileOperation`：用 `Folder.NewFolder("字幕")` 创建目录并轮询等待 MTP 设备反映（`NewFolder` 的返回值在同步时是 `None`）；通过 `shell.SHGetIDListFromObject` + `SHCreateItemFromIDList` 得到手机文件夹的 `IShellItem`，通过 `SHCreateItemFromParsingName` 得到本地 LRC 的 `IShellItem`，调用 `IFileOperation.CopyItem` + `PerformOperations`。使用静默、无确认、无错误 UI 的标志（`0x614`）。同名 LRC 会被覆盖。这些 COM 调用都放在同一次 `CoInitialize` 线程上下文内。
- **ADB 回传**：`adb shell mkdir -p <引号转义目录>` 后用 `adb push <本地 lrc> <手机工作目录>/字幕/<相对路径>` 逐个推送；已实测包含中文、空格的目录和文件名，`adb push` 默认覆盖同名 LRC。
- 取消勾选「完成后把字幕写回手机」时不设置 `phoneReturn`、不保存回传目标、也不在手机创建「字幕」文件夹；功能与此前的“仅导入到电脑”相同。

## 真机验证（2026-12-17，iQOO Neo10 / Android 16 / Windows 11）

- 手机通过 USB 连接，`adb devices` 识别为 `10CF581GAQ002LN`，MTP 设备显示为 `iQOO Neo10`。
- 从手机作品「治愈护士（柚木燕）/ RJ241335 / くのいち音声予告（スタジオバイノーラル）」实际导入 3 个音频（共 14,989,337 字节）。MTP 与 ADB 都成功，文件列表和总字节一致；该文件夹内的三个 MP3 分别以 01、02、04 开头（没有 03）。
- 通过真实 pywebview 窗口走完两条界面流程：点「从 USB 手机导入」→ 默认 MTP；逐级进入 `内部存储设备 / ASMR / 治愈护士（柚木燕） / RJ241335 / くのいち音声予告（スタジオバイノーラル）`（使用筛选框），或切到 ADB 后进入相同位置 → 点「导入这个文件夹」→ 进度结束、对话框关闭、首页自动显示导入的作品，`audioCount=3`。MTP 结果保存到 `imports\...`，ADB 再次导入时保存为 `... (2)`。
- MTP 递归检查了另一部包含嵌套 `RJ01473335/wav/` 的作品：找到 5 个 WAV，总大小 1609.3 MB；未整批复制到电脑以免占用大量磁盘。MTP 单文件复制速度在 USB 3 环境下约 30 MB/s（276 MB 音频约 9 秒）。
- 取消导入测试：开始 MTP 导入后立即取消，状态变为 `cancelled`，错误内容为「已取消导入，没有保留不完整的文件。」；`imports\` 没有留下新文件或临时目录。
- 字幕回传底层：分别用 MTP 与 ADB 把临时测试 LRC 写入手机的临时作品目录，包含嵌套子目录、中文和带空格文件名，读取回来内容一致；另测了 MTP 覆盖同名 LRC 成功。MTP 的 `Folder.CopyHere` 上传没有产生文件，改用 `IFileOperation` 后才成功。
- 回传集成（使用临时 stub 流水线生成测试 LRC，未重复跑 Whisper）：通过真实 pywebview 窗口用默认 MTP 勾选回传，进入同一部小作品，导入后首页显示「准备就绪 · 完成后会把字幕写回手机」，点「开始生成字幕」→ 状态变为完成，完成页显示「已生成并写回手机原作品的「字幕」文件夹」，并用 `adb shell find` 确认手机出现 3 个 LRC。取消勾选时运行完成不会在手机创建「字幕」文件夹，也不产生 `phoneUpload`。
- 对话框宽度 720px；在 1114×665 测试窗口中实际布局不产生内部滚动（600/600px 或 553/553px），增加回传复选框后仍保持，筛选框/列表/导入按钮均可见。
- 所有临时导入副本、测试 LRC、临时 stub 和测试脚本已清理；手机原音频未被修改。

## 已知限制

- 回传只写入/更新手机原作品的 `字幕\` 文件夹中的 `.lrc`，不复制封面或其它字幕格式；同名 LRC 会被覆盖。
- 回传失败不会删除本地副本或本地字幕，完成页会给出错误原因；目前没有单独的“只重试回传”按钮，需要重新制作或手动把本地 `字幕\` 复制回手机。
- ADB 依赖外部安装的 platform-tools 或 `ADB_PATH`。普通用户应优先使用 MTP。
- MTP 由 Windows 便携设备驱动处理，大文件/大量文件可能比普通本机盘符复制慢，连接中断时需刷新重试。写入使用 `IFileOperation`，已用带嵌套目录的少量测试 LRC 验证，未用非常大的结果集复测。
- 导入副本占据 `imports\` 下的本地磁盘空间，不会自动过期；用户可在资源管理器删除不需要的副本（手机上的字幕不受影响）。
