# SPDX-License-Identifier: GPL-3.0-only
"""Import audio from a USB-connected Android phone into a local work folder.

Two transports are supported:

* MTP (default): uses the Windows Shell portable-device namespace through
  pywin32. It does not require USB debugging.
* ADB (advanced): uses the Android Debug Bridge command line when the user
  has enabled USB debugging. adb.exe is discovered from ADB_PATH, PATH or a
  few common SDK locations.

Audio is copied from the phone for local processing. When requested, finished
LRC files are written back to the original work's 字幕 folder; original audio
and other phone files are never modified.
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent
AUDIO_EXTENSIONS = {
    ".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a", ".m4b", ".opus",
}
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_COPY_FLAGS = 4 | 16 | 1024       # no progress UI, yes-to-all, no error UI
_MTP_MAX_DEPTH = 16
_WINDOWS_BAD_NAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


class PhoneImportError(Exception):
    pass


class PhoneImportCancelled(Exception):
    pass


# ---------------------------------------------------------------------------
# Public discovery API used by the desktop UI

def list_phone(method: str, segments: list[str] | None = None) -> dict:
    """Return a JSON-safe folder listing for the selected USB transport."""
    path = [str(part) for part in (segments or [])]
    try:
        if method == "mtp":
            return _list_mtp(path)
        if method == "adb":
            return _list_adb(path)
        return {"ok": False, "error": "不支持的手机导入方式。"}
    except PhoneImportError as error:
        return {"ok": False, "error": str(error)}
    except Exception as error:
        return {"ok": False, "error": f"读取手机文件夹失败：{error}"}


# ---------------------------------------------------------------------------
# MTP / Windows Shell

@contextmanager
def _mtp_shell():
    try:
        import pythoncom
        import win32com.client
    except ImportError as error:
        raise PhoneImportError(
            "MTP 导入需要 Windows 的 pywin32 组件。请重新运行一键安装器，"
            "或在 WhisperJAV 环境中安装 pywin32。",
        ) from error
    try:
        pythoncom.CoInitialize()
        shell = win32com.client.Dispatch("Shell.Application")
        yield shell
    except PhoneImportError:
        raise
    except Exception as error:
        raise PhoneImportError(f"无法访问 Windows 的手机文件接口：{error}") from error
    finally:
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def _mtp_is_device(item: Any) -> bool:
    try:
        if not item.IsFolder:
            return False
        path = str(getattr(item, "Path", "") or "").lower()
        type_name = str(getattr(item, "Type", "") or "")
        return (
            "usb#" in path
            or "phone" in type_name.lower()
            or "phone" in path
            or "手机" in type_name
            or "电话" in type_name
        )
    except Exception:
        return False


def _mtp_devices(shell: Any) -> list[Any]:
    pc = shell.Namespace(17)              # CSIDL_DRIVES / "This PC"
    if pc is None:
        raise PhoneImportError("Windows 的“此电脑”无法访问。")
    return [item for item in pc.Items() if _mtp_is_device(item)]


def _mtp_find_folder(items: list[Any], name: str) -> Any | None:
    exact = None
    folded = None
    for item in items:
        try:
            candidate = str(item.Name)
            if candidate == name:
                exact = item
                break
            if folded is None and candidate.casefold() == name.casefold():
                folded = item
        except Exception:
            continue
    return exact or folded


def _mtp_resolve(shell: Any, segments: list[str]) -> tuple[Any, list[Any]]:
    if not segments:
        return None, _mtp_devices(shell)
    items = _mtp_devices(shell)
    folder = None
    for name in segments:
        item = _mtp_find_folder(items, name)
        if item is None:
            raise PhoneImportError("找不到这个手机文件夹，手机可能已断开或文件已移动。请点“刷新”。")
        try:
            if not item.IsFolder:
                raise PhoneImportError("这个位置不是手机文件夹，请点“刷新”。")
            folder = item.GetFolder
            items = list(folder.Items())
        except PhoneImportError:
            raise
        except Exception as error:
            raise PhoneImportError(f"无法读取手机文件夹：{error}") from error
    return folder, items


def _mtp_entries(items: list[Any]) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for item in items:
        try:
            if not item.IsFolder:
                continue
            name = str(item.Name)
        except Exception:
            continue
        if name.startswith("."):
            continue
        result.append({"name": name})
    result.sort(key=lambda entry: entry["name"].casefold())
    return result


def _list_mtp(segments: list[str]) -> dict:
    with _mtp_shell() as shell:
        _, items = _mtp_resolve(shell, segments)
        entries = _mtp_entries(items)
        if not segments and not entries:
            return {
                "ok": True,
                "method": "mtp",
                "segments": [],
                "entries": [],
                "canImport": False,
                "note": "未发现 MTP 手机。请解锁手机、用数据线连接，并在手机通知栏选择“传输文件（MTP）”，然后点“刷新”。",
            }
        return {
            "ok": True,
            "method": "mtp",
            "segments": list(segments),
            "entries": entries,
            "canImport": len(segments) >= 3,
            "note": "没有子文件夹" if not entries else "",
        }


def _mtp_size(item: Any) -> int | None:
    try:
        value = item.ExtendedProperty("System.Size")
        return int(value) if value is not None else None
    except Exception:
        return None


def _is_audio(name: str) -> bool:
    return os.path.splitext(name)[1].lower() in AUDIO_EXTENSIONS


def _report(progress: Callable[[dict], None], **fields: Any) -> None:
    try:
        progress(fields)
    except Exception:
        pass


def _check_cancel(cancelled: Callable[[], bool]) -> None:
    if cancelled():
        raise PhoneImportCancelled()


def _mtp_collect_audio(
    folder: Any,
    prefix: list[str],
    found: list[dict],
    progress: Callable[[dict], None],
    cancelled: Callable[[], bool],
) -> None:
    if len(prefix) > _MTP_MAX_DEPTH:
        return
    _check_cancel(cancelled)
    try:
        items = list(folder.Items())
    except Exception as error:
        raise PhoneImportError(f"读取手机目录失败：{error}") from error
    try:
        items.sort(key=lambda item: str(item.Name).casefold())
    except Exception:
        pass
    _report(progress, phase="scanning", message=f"正在手机上查找音频（已发现 {len(found)} 个）…")
    for item in items:
        _check_cancel(cancelled)
        try:
            name = str(item.Name)
            is_folder = bool(item.IsFolder)
        except Exception:
            continue
        if is_folder:
            if name.startswith("."):
                continue
            try:
                child = item.GetFolder
            except Exception:
                continue
            if child is not None:
                _mtp_collect_audio(child, prefix + [name], found, progress, cancelled)
        elif _is_audio(name):
            found.append({
                "item": item,
                "parts": prefix + [name],
                "size": _mtp_size(item),
            })
def _safe_windows_parts(parts: list[str]) -> list[str]:
    result: list[str] = []
    for part in parts:
        cleaned = _WINDOWS_BAD_NAME_CHARS.sub("_", part).rstrip(" .")
        if not cleaned:
            cleaned = "_"
        if cleaned.upper() in _WINDOWS_RESERVED_NAMES:
            cleaned = "_" + cleaned
        result.append(cleaned)
    return result


def _mtp_import(
    segments: list[str],
    destination: Path,
    progress: Callable[[dict], None],
    cancelled: Callable[[], bool],
) -> int:
    with _mtp_shell() as shell:
        folder, _ = _mtp_resolve(shell, segments)
        if folder is None:
            raise PhoneImportError("请进入具体作品文件夹后再导入。")
        _report(progress, phase="scanning", message="正在手机上查找音频…")
        audio: list[dict] = []
        _mtp_collect_audio(folder, [], audio, progress, cancelled)
        if not audio:
            raise PhoneImportError("这个手机文件夹里没有找到支持的音频文件（MP3、WAV、FLAC 等）。")
        total_bytes = sum(entry["size"] or 0 for entry in audio)
        _report(
            progress,
            phase="copying",
            filesTotal=len(audio),
            filesDone=0,
            bytesTotal=total_bytes,
            bytesDone=0,
            message="正在准备复制…",
        )
        done_bytes = 0
        for index, entry in enumerate(audio):
            _check_cancel(cancelled)
            parts = _safe_windows_parts(entry["parts"])
            local = destination.joinpath(*parts)
            local.parent.mkdir(parents=True, exist_ok=True)
            _report(
                progress,
                phase="copying",
                currentFile=parts[-1],
                filesDone=index,
                bytesDone=done_bytes,
                message=f"正在复制到电脑（{index + 1}/{len(audio)}）：{parts[-1]}",
            )
            namespace = shell.Namespace(str(local.parent))
            if namespace is None:
                raise PhoneImportError("无法打开本地导入目录。")
            try:
                namespace.CopyHere(entry["item"], _COPY_FLAGS)
            except Exception as error:
                raise PhoneImportError(f"复制失败：{parts[-1]}：{error}") from error
            if not local.is_file():
                raise PhoneImportError(f"复制后找不到文件：{parts[-1]}")
            expected = entry["size"]
            actual = local.stat().st_size
            if expected is not None and expected >= 0 and actual != expected:
                raise PhoneImportError(f"复制不完整：{parts[-1]}（{actual} / {expected} 字节）")
            done_bytes += actual
            _report(
                progress,
                phase="copying",
                filesDone=index + 1,
                bytesDone=done_bytes,
                message=f"已从手机复制 {index + 1}/{len(audio)} 个音频",
            )
        return len(audio)


# ---------------------------------------------------------------------------
# ADB (advanced option)

def find_adb() -> Path | None:
    candidates: list[str] = []
    if os.environ.get("ADB_PATH"):
        candidates.append(os.environ["ADB_PATH"])
    which = shutil.which("adb")
    if which:
        candidates.append(which)
    candidates += [
        str(ROOT / "runtime" / "platform-tools" / "adb.exe"),
        str(Path.home() / "AppData" / "Local" / "Android" / "Sdk" / "platform-tools" / "adb.exe"),
        r"D:\Android\Sdk\platform-tools\adb.exe",
    ]
    for env_name in ("ANDROID_SDK_ROOT", "ANDROID_HOME"):
        value = os.environ.get(env_name)
        if value:
            candidates.append(str(Path(value) / "platform-tools" / "adb.exe"))
    for candidate in candidates:
        path = Path(candidate).expanduser()
        if path.is_file():
            return path
    return None


def _adb_require() -> Path:
    adb = find_adb()
    if adb is None:
        raise PhoneImportError(
            "没有找到 adb.exe。请安装 Android SDK Platform-Tools，并把它加入 PATH；"
            "也可以把 ADB_PATH 环境变量设为 adb.exe 的完整路径，或放到 "
            "LrcPress\\runtime\\platform-tools\\adb.exe。",
        )
    return adb


def _adb_run(extra: list[str], timeout: float = 20.0) -> subprocess.CompletedProcess:
    adb = _adb_require()
    try:
        return subprocess.run(
            [str(adb), *extra],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            creationflags=_CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired as error:
        raise PhoneImportError("ADB 命令超时。请确认手机仍连接，正在解锁并已允许 USB 调试。") from error
    except OSError as error:
        raise PhoneImportError(f"无法运行 adb.exe：{error}") from error


def _adb_authorized_devices() -> tuple[list[tuple[str, str]], list[str]]:
    result = _adb_run(["devices", "-l"])
    if result.returncode != 0:
        detail = result.stdout.decode("utf-8", "replace") + result.stderr.decode("utf-8", "replace")
        raise PhoneImportError(f"ADB 连接失败：{detail.strip() or '无法启动 ADB 服务'}")
    devices: list[tuple[str, str]] = []
    unauthorized: list[str] = []
    for line in result.stdout.decode("utf-8", "replace").splitlines():
        parts = line.split()
        if not parts or parts[0] == "List":
            continue
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        if state == "device":
            devices.append((serial, " ".join(parts[2:])))
        elif state == "unauthorized":
            unauthorized.append(serial)
    return devices, unauthorized


def _adb_device_model(serial: str) -> str:
    result = _adb_run(["-s", serial, "shell", "getprop", "ro.product.model"], timeout=10.0)
    if result.returncode != 0:
        return ""
    return result.stdout.decode("utf-8", "replace").strip()


def _adb_need_device_message(unauthorized: list[str]) -> str:
    if unauthorized:
        return "检测到手机，但还没有允许 USB 调试。请解锁手机，在“允许 USB 调试吗？”弹窗中勾选“始终允许”并点“允许”，然后点“刷新”。"
    return "没有检测到已授权的 ADB 手机。请开启“开发者选项 → USB 调试”，连接后点“刷新”；首次连接请在手机上允许 USB 调试。"


def _adb_root(segments: list[str]) -> str:
    if len(segments) < 2:
        return "/sdcard"
    for part in segments[1:]:
        if not part or part in (".", "..") or "/" in part or "\\" in part or "\x00" in part:
            raise PhoneImportError("手机文件夹路径无效。")
    return "/sdcard/" + "/".join(segments[1:])


def _list_adb(segments: list[str]) -> dict:
    devices, unauthorized = _adb_authorized_devices()
    if not segments:
        if not devices:
            return {"ok": True, "method": "adb", "segments": [], "entries": [],
                    "canImport": False, "note": _adb_need_device_message(unauthorized)}
        entries = []
        for serial, _ in devices:
            model = _adb_device_model(serial)
            entries.append({"name": serial, "detail": model or "Android 设备"})
        entries.sort(key=lambda entry: entry["name"].casefold())
        return {"ok": True, "method": "adb", "segments": [], "entries": entries,
                "canImport": False, "note": ""}
    serial = segments[0]
    if serial not in {device for device, _ in devices}:
        raise PhoneImportError("这部 ADB 手机已断开或未获授权。请重新连接并点“刷新”。")
    remote = _adb_root(segments)
    result = _adb_run(["-s", serial, "shell", "ls -1p " + shlex.quote(remote)], timeout=15.0)
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise PhoneImportError(f"无法读取手机文件夹：{detail or '目录不存在或连接已断开'}")
    entries: list[dict[str, str]] = []
    for raw in result.stdout.decode("utf-8", "replace").splitlines():
        name = raw.rstrip("\r")
        if not name.endswith("/"):
            continue
        name = name[:-1]
        if not name or name.startswith("."):
            continue
        entries.append({"name": name})
    entries.sort(key=lambda entry: entry["name"].casefold())
    return {"ok": True, "method": "adb", "segments": list(segments), "entries": entries,
            "canImport": len(segments) >= 2, "note": "没有子文件夹" if not entries else ""}


def _adb_import(
    segments: list[str],
    destination: Path,
    progress: Callable[[dict], None],
    cancelled: Callable[[], bool],
) -> int:
    adb = _adb_require()
    if len(segments) < 2:
        raise PhoneImportError("请进入具体作品文件夹后再导入。")
    devices, unauthorized = _adb_authorized_devices()
    serial = segments[0]
    if serial not in {device for device, _ in devices}:
        raise PhoneImportError(_adb_need_device_message(unauthorized))
    remote_root = _adb_root(segments)
    _report(progress, phase="scanning", message="正在手机上查找音频…")
    command = "find " + shlex.quote(remote_root) + " -type f -print0"
    try:
        result = subprocess.run(
            [str(adb), "-s", serial, "shell", command],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=120,
            creationflags=_CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired as error:
        raise PhoneImportError("在手机上查找文件超时，请进入具体作品文件夹后重试。") from error
    except OSError as error:
        raise PhoneImportError(f"无法运行 adb.exe：{error}") from error
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise PhoneImportError(f"无法读取手机文件夹：{detail or '目录不存在或连接已断开'}")
    files: list[str] = []
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        name = raw.decode("utf-8", "surrogateescape")
        if _is_audio(name):
            files.append(name)
    files.sort(key=str.casefold)
    if not files:
        raise PhoneImportError("这个手机文件夹里没有找到支持的音频文件（MP3、WAV、FLAC 等）。")
    _report(progress, phase="copying", filesTotal=len(files), filesDone=0, bytesDone=0,
            bytesTotal=0, message="正在准备复制…")
    done_bytes = 0
    for index, remote in enumerate(files):
        _check_cancel(cancelled)
        relative = remote[len(remote_root):].lstrip("/")
        if not relative:
            continue
        parts = _safe_windows_parts(relative.split("/"))
        local = destination.joinpath(*parts)
        local.parent.mkdir(parents=True, exist_ok=True)
        _report(progress, phase="copying", currentFile=parts[-1], filesDone=index,
                bytesDone=done_bytes, message=f"正在复制到电脑（{index + 1}/{len(files)}）：{parts[-1]}")
        process = None
        last_report = 0.0
        try:
            process = subprocess.Popen(
                [str(adb), "-s", serial, "exec-out", "cat", remote],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=_CREATE_NO_WINDOW,
            )
            assert process.stdout is not None
            with local.open("wb") as output:
                while True:
                    chunk = process.stdout.read(1024 * 1024)
                    if not chunk:
                        break
                    output.write(chunk)
                    done_bytes += len(chunk)
                    now = time.monotonic()
                    if now - last_report >= 0.25:
                        _report(progress, phase="copying", filesDone=index, bytesDone=done_bytes,
                                message=f"正在复制到电脑（{index + 1}/{len(files)}）：{parts[-1]}")
                        last_report = now
                    if cancelled():
                        process.kill()
                        raise PhoneImportCancelled()
            error_detail = process.stderr.read().decode("utf-8", "replace") if process.stderr else ""
            code = process.wait()
        finally:
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()
        if code != 0:
            raise PhoneImportError(f"复制失败：{parts[-1]}：{error_detail.strip() or 'ADB 退出码 ' + str(code)}")
        if not local.is_file() or local.stat().st_size == 0:
            raise PhoneImportError(f"复制后文件为空或不存在：{parts[-1]}")
        _report(progress, phase="copying", filesDone=index + 1, bytesDone=done_bytes,
                message=f"已从手机复制 {index + 1}/{len(files)} 个音频")
    return len(files)


def import_audio(
    method: str,
    segments: list[str],
    destination: Path,
    progress: Callable[[dict], None],
    cancelled: Callable[[], bool],
) -> int:
    """Copy only audio files from the selected phone folder to [destination]."""
    _check_cancel(cancelled)
    destination.mkdir(parents=True, exist_ok=True)
    if method == "mtp":
        return _mtp_import(segments, destination, progress, cancelled)
    if method == "adb":
        return _adb_import(segments, destination, progress, cancelled)
    raise PhoneImportError("不支持的手机导入方式。")


# ---------------------------------------------------------------------------
# Return finished LRC files to the phone

_FILE_OPERATION_FLAGS = 0x4 | 0x10 | 0x200 | 0x400  # silent, no confirmation/error UI


def _mtp_item_in_folder(folder: Any, name: str) -> Any | None:
    try:
        for item in list(folder.Items()):
            try:
                if str(item.Name).casefold() == name.casefold():
                    return item
            except Exception:
                continue
    except Exception:
        pass
    return None


def _mtp_ensure_subfolder(parent: Any, name: str) -> Any:
    existing = _mtp_item_in_folder(parent, name)
    if existing is not None:
        try:
            if existing.IsFolder:
                return existing.GetFolder
        except Exception:
            pass
    try:
        parent.NewFolder(name)  # returns before the MTP device reflects the new item
    except Exception as error:
        raise PhoneImportError(f"无法在手机上创建字幕文件夹：{error}") from error
    deadline = time.monotonic() + 6.0
    while time.monotonic() < deadline:
        time.sleep(0.2)
        created = _mtp_item_in_folder(parent, name)
        if created is not None:
            try:
                if created.IsFolder:
                    return created.GetFolder
            except Exception:
                pass
    raise PhoneImportError(f"手机上创建字幕文件夹超时：{name}")


def _upload_mtp(
    segments: list[str],
    local_root: Path,
    files: list[Path],
    progress: Callable[[dict], None],
    cancelled: Callable[[], bool],
) -> int:
    with _mtp_shell() as shell_app:
        import pythoncom
        from win32com.shell import shell as shell32

        folder, _ = _mtp_resolve(shell_app, segments)
        if folder is None:
            raise PhoneImportError("请重新选择手机里的作品文件夹。")
        for index, path in enumerate(files):
            _check_cancel(cancelled)
            relative = path.relative_to(local_root)
            parts = list(relative.parts)
            _report(
                progress,
                phase="uploading",
                filesTotal=len(files),
                filesDone=index,
                currentFile=path.name,
                message=f"正在回传字幕（{index + 1}/{len(files)}）：{path.name}",
            )
            target = _mtp_ensure_subfolder(folder, "字幕")
            for part in parts[:-1]:
                target = _mtp_ensure_subfolder(target, part)
            try:
                destination_pidl = shell32.SHGetIDListFromObject(target)
                destination_item = shell32.SHCreateItemFromIDList(destination_pidl, shell32.IID_IShellItem)
                source_item = shell32.SHCreateItemFromParsingName(str(path), None, shell32.IID_IShellItem)
                operation = pythoncom.CoCreateInstance(
                    shell32.CLSID_FileOperation,
                    None,
                    pythoncom.CLSCTX_ALL,
                    shell32.IID_IFileOperation,
                )
                operation.SetOperationFlags(_FILE_OPERATION_FLAGS)
                operation.CopyItem(source_item, destination_item, None)
                operation.PerformOperations()
                if operation.GetAnyOperationsAborted():
                    raise PhoneImportError("Windows 中止了字幕复制。")
            except PhoneImportError:
                raise
            except Exception as error:
                raise PhoneImportError(f"回传字幕失败（{path.name}）：{error}") from error
            _report(progress, filesDone=index + 1)
        return len(files)


def _upload_adb(
    segments: list[str],
    local_root: Path,
    files: list[Path],
    progress: Callable[[dict], None],
    cancelled: Callable[[], bool],
) -> int:
    adb = _adb_require()
    if len(segments) < 2:
        raise PhoneImportError("手机文件夹路径无效。")
    devices, unauthorized = _adb_authorized_devices()
    serial = segments[0]
    if serial not in {device for device, _ in devices}:
        raise PhoneImportError(_adb_need_device_message(unauthorized))
    remote_work = _adb_root(segments)
    for index, path in enumerate(files):
        _check_cancel(cancelled)
        relative = path.relative_to(local_root).as_posix()
        remote_file = f"{remote_work}/字幕/{relative}"
        remote_parent = remote_file.rsplit("/", 1)[0]
        _report(
            progress,
            phase="uploading",
            filesTotal=len(files),
            filesDone=index,
            currentFile=path.name,
            message=f"正在回传字幕（{index + 1}/{len(files)}）：{path.name}",
        )
        made = _adb_run(["-s", serial, "shell", "mkdir -p " + shlex.quote(remote_parent)], timeout=20.0)
        if made.returncode != 0:
            detail = made.stderr.decode("utf-8", "replace").strip()
            raise PhoneImportError(f"无法在手机上创建字幕文件夹：{detail or 'ADB 返回错误'}")
        pushed = _adb_run(["-s", serial, "push", str(path), remote_file], timeout=30.0)
        if pushed.returncode != 0:
            detail = pushed.stderr.decode("utf-8", "replace").strip()
            raise PhoneImportError(f"回传字幕失败（{path.name}）：{detail or 'ADB 返回错误'}")
        _report(progress, filesDone=index + 1)
    return len(files)


def upload_lrc(
    method: str,
    segments: list[str],
    local_root: Path,
    progress: Callable[[dict], None],
    cancelled: Callable[[], bool],
) -> int:
    """Copy generated .lrc files into the selected phone work's 字幕 folder."""
    if not local_root.is_dir():
        raise PhoneImportError("电脑副本里还没有「字幕」文件夹。")
    files = sorted(
        path for path in local_root.rglob("*")
        if path.is_file() and path.suffix.lower() == ".lrc"
    )
    if not files:
        raise PhoneImportError("没有找到可回传的 LRC 字幕文件。")
    if method == "mtp":
        return _upload_mtp(segments, local_root, files, progress, cancelled)
    if method == "adb":
        return _upload_adb(segments, local_root, files, progress, cancelled)
    raise PhoneImportError("不支持的手机导入方式。")


def cleanup_incomplete_imports(imports_dir: Path) -> None:
    """Remove only hidden working folders left by an interrupted import."""
    try:
        if not imports_dir.is_dir():
            return
        for path in imports_dir.glob(".incoming-*"):
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
    except OSError:
        pass
