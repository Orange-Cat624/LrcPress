# 统一文件夹选择器（本机磁盘 + USB 手机）

LrcPress 首页的「选择作品文件夹」打开 LrcPress 自己的“此电脑”窗口，而不是 Windows 自带的文件夹选择框。顶层同时列出本机磁盘和 USB 手机；选中手机作品后，音频会临时复制到电脑供 WhisperJAV 处理，生成成功后把 LRC 写回手机原作品的「字幕」文件夹，并清理电脑上的临时音频副本。

这样做的原因：Windows 系统文件夹选择框不显示 MTP 手机，即使资源管理器“此电脑”里能看到 `iQOO Neo10`。另外，MTP 设备不是带盘符的文件系统路径，WhisperJAV 不能像访问 D 盘一样直接读取，需要在电脑上有一段临时音频副本。

主要实现：`desktop_app.py` 的 `local_roots` / `local_list` 与手机导入方法，`phone_import.py` 的 MTP / ADB 浏览、复制和回传，界面位于 `ui/index.html`、`ui/app.js` 与 `ui/styles.css`。

## 此电脑窗口

- **根目录**：`loadPcRoot` 同时调用 `local_roots()` 与 `phone_list("mtp", [])`，合并为「设备/磁盘 + USB 手机」。本机磁盘来自 Windows `GetLogicalDrives` / `GetDriveTypeW` / `GetVolumeInformationW`，附带盘符、卷标与可用容量；手机以「USB 手机 · MTP」显示。
- **本机分支**：进入磁盘后调用 `local_list(path)`，只列非隐藏/非系统子文件夹。可以逐层进入、回到上一层、刷新、筛选，最后点「选择这个文件夹」。本地选择仍调用已有的 `scan_folder(path)`，因此和原来的本机作品流程一致。
- **USB 手机（MTP）分支**：点手机后使用 Windows Shell COM 逐层读取 MTP 文件夹。路径由显示名数组组成，每次请求重新解析；手机断开或目录移动时给出可读的错误。MTP 普通模式不需要开启开发者选项或 USB 调试。
- **ADB 高级分支**：顶部「ADB 调试」标签调用 `phone_list("adb", ...)`，使用 `adb devices -l`、`adb shell ls -1p` 和 `find ... -print0`。界面显示开启开发者选项、USB 调试和「始终允许这台电脑调试」的步骤。
- 顶层面包屑始终是「此电脑」；切到 ADB 标签的面包屑以「ADB 调试」为根。筛选框按当前显示的文件夹名（以及显示出来的详情）过滤。
- 首页只保留一个「选择作品文件夹」入口；手机上方的「选择这个文件夹」按钮同时用于手机和本机分支。点手机作品不是点击“导入”，而是完成选择后自动在后台准备音频。

## 临时副本与字幕回传

1. 在手机作品文件夹点「选择这个文件夹」会调用 `start_phone_import(method, segments)`，默认 `return_to_phone=True`。
2. 后端把支持的音频递归复制到 `LrcPress 安装目录\imports\<作品名>\`（若重名会加 `(2)` 等），过程中使用 `.incoming-*` 临时目录；完成后 `scan_folder` 并把结果自动设为当前作品。
3. 生成前，`result.phoneReturn` 提示首页“完成后会把字幕写回手机”。流水线成功后 `_run_worker` 进入第 3 阶段「回传字幕到手机」，调用 `upload_lrc(...)` 把 `字幕\` 中所有 `.lrc`（含子目录）写回手机原作品。
4. 回传成功且结果统计完成后，`_run_worker` 会 `shutil.rmtree` 删除电脑上的临时音频副本，并在结果里标记 `phoneUpload: {ok: True, fileCount}`、`localCopyCleaned: True`；随后清空回传目标。完成页隐藏「打开作品文件夹」按钮（临时目录已删），并显示临时副本已清理。
5. 如果流水线成功后手机不在线，状态改为 `waiting_phone`，电脑副本和本地 LRC 保留，不会降级为失败或清理文件。回传目标、结果计数与错误会保存到 `config\pending_phone_return.json`；界面显示「等待回传」，后台每隔约 2.5 秒重试，用户也可点「立即重试回传」立即唤醒。
6. 回传成功后状态转为 `done`、`phoneUpload.ok=True`、`localCopyCleaned=True`，随后删除等待回传记录。回传成功但清理电脑副本失败时仍标记已写回并提示清理原因。等待期间关闭并重新打开 LrcPress 会读取待回传记录并恢复自动重试。
7. 重试回传会把本地所有 LRC 再次写入同一手机目标，因此中途回传断开后重连也能覆盖修正不完整文件。用户可以选「先保存在电脑」取消等待，字幕与 `imports\` 副本保留供手动处理。若生成失败/取消，临时副本同样保留，日志可用。
8. 手机同名 LRC 会被覆盖；手机音频原文件、封面不会改动。

### MTP 回传

`Folder.CopyHere` 从电脑复制到 MTP 的目的文件夹时，实测会返回但不传文件；`Folder.NewFolder` 的同步返回值是 `None`，需要轮询手机目录才能看到新建的文件夹。因此 MTP 写回使用 Windows 的 `IFileOperation`：

- `Folder.NewFolder("字幕")` 创建目录并轮询等待；
- `shell.SHGetIDListFromObject` + `SHCreateItemFromIDList` 得到手机文件夹的 `IShellItem`；
- `SHCreateItemFromParsingName` 得到本地 LRC 的 `IShellItem`；
- `IFileOperation.CopyItem` + `PerformOperations`，标志为静默、无确认、无错误 UI 的 `0x614`。

这些调用都放在同一次 COM 线程初始化上下文中。同名 LRC 已实测可覆盖。

### ADB 回传

`adb shell mkdir -p <引号转义目录>` 后用 `adb push <本地 lrc> <手机作品>/字幕/<相对路径>` 逐个推送。子目录、中文与带空格的文件名均已验证；`adb push` 默认覆盖同名 LRC。

## 真机验证（iQOO Neo10 / Android 16 / Windows 11）

- **统一选择窗口**：在 1114×665 的真实 pywebview 测试窗口中点「选择作品文件夹」，根目录同时显示 `Windows-SSD (C:)`、`Data (D:)`、`vivo办公套件 (E:)`、`iQOO Neo10`，`iQOO Neo10` 的详情为 `USB 手机 · MTP`；没有出现旧版独立「从 USB 手机导入」按钮或回传复选框。
- **本机分支**：点 `Data (D:)`，用筛选进入一个临时本地测试作品文件夹并选中，首页正确得到 `audioCount=1`；随后点「更换作品」能回到显示磁盘和手机的统一窗口。
- **MTP 分支**：从 `此电脑 → iQOO Neo10 → 内部存储设备 → ASMR → 治愈护士（柚木燕） → RJ241335 → くのいち音声予告（スタジオバイノーラル）` 逐层进入并点「选择这个文件夹」。后台实际复制 3 个 MP3（约 15MB），回到首页显示 3 个音频、「完成后会把字幕写回手机」。用临时 stub 流水线生成 3 个测试 LRC 后，状态页显示写回成功且临时音频副本已清理；`adb shell find` 确认手机出现 3 个 LRC，电脑 `imports\` 副本已删除。v1.0.1 真机实测一部 14 音频作品时，在听写/翻译阶段拔掉 USB，进度继续；完成前重新连接后自动回传 14 个 LRC（1401 行）并清理电脑副本。另一部 10 音频作品断开到生成完成，真实界面进入「等待回传」并保留 10 个本地 LRC（369 行）；重新连接后自动写回手机并清理电脑副本。`tests/test_phone_return_retry.py` 还覆盖失败保留副本与待回传记录、重启可恢复、手动重试成功后清理。
- **ADB 分支**：在同一统一窗口点「ADB 调试」，看到设备序列号/型号，经 `/sdcard` 的同一作品路径完成相同选择、临时复制、stub 流水线、回传与临时副本清理；手机同样确认 3 个 LRC。
- **更早的专项验证**：MTP 和 ADB 导入同一作品产生的 3 个音频，文件列表与 14,989,337 字节总大小一致；MTP 递归检查了 5 个 WAV（1609.3 MB）的嵌套作品但没有整批复制；MTP 的 `Folder.CopyHere` 上传确实不产生文件，改用 `IFileOperation` 后才成功。MTP/ADB 回传底层都验证过带嵌套子目录、中文和空格文件名以及覆盖同名 LRC。
- **界面尺寸**：根列表对话框 720×587px，在 1114×665 的测试窗口中 `scrollHeight == clientHeight`，无内部滚动；手机作品目录为空列表时为 720×553px。屏幕上窗口高度 665，对话框都在可视范围内。
- 临时本地文件夹、临时导入副本、临时 stub 和测试脚本都已清理；手机上的 3 个测试 LRC（`字幕\` 目录）在验证后删除，原音频未修改。

## 已知限制

- 手机端仍然必须是 MTP（普通 USB 文件传输）；ADB 需要电脑上可用的 platform-tools 或 `ADB_PATH`、以及手机开启 USB 调试。日常使用优先选 MTP。
- MTP 由 Windows 便携设备驱动处理，大量/大文件复制可能较慢，连接中断时会保留副本并重试。本次没有用超大的真实作品整批回传复测；v1.0.1 的延迟重连已用真实作品验证通过。
- 需要约一份作品大小的临时磁盘空间；成功回传后会清理临时音频副本。失败/取消时副本保留，供排错或手动处理。
- 回传只写入/更新原作品 `字幕\` 中的 `.lrc`，不复制封面、其它字幕格式；同名 LRC 会被覆盖。提供自动重试和「立即重试回传」按钮。
- 如果手机作品文件名含 Windows 不允许的字符，本地临时名称会做替换；当前测试作品没有涉及这种极端文件名，写回字幕时使用本地生成的 LRC 名称。
