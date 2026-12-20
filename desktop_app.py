"""LrcPress · 幕读字幕工坊 — the desktop companion for LrcHud.

SPDX-License-Identifier: GPL-3.0-only

A pywebview front end over pipeline.py. All audio processing stays in the
WhisperJAV virtual environment; the webview only renders local UI and calls
the methods on Api below.
"""
from __future__ import annotations

import copy
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import webview

ROOT = Path(__file__).resolve().parent
UI_INDEX = ROOT / "ui" / "index.html"
ICON_PATH = ROOT / "ui" / "app.ico"
KEY_PATH = ROOT / "config" / "deepseek.key"
PIPELINE = ROOT / "pipeline.py"
sys.path.insert(0, str(ROOT))
import pipeline  # noqa: E402  (same directory as this launcher)
import phone_import  # noqa: E402  (same directory as this launcher)

PYTHON = Path(sys.executable).with_name("python.exe")
if not PYTHON.exists():
    PYTHON = Path(sys.executable)

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
PHONE_RETURN_RETRY_SECONDS = 2.5

try:
    WHISPERJAV_VERSION = importlib.metadata.version("whisperjav")
except Exception:
    WHISPERJAV_VERSION = "1.10.4"

_HF_HUB = Path.home() / ".cache" / "huggingface" / "hub"
_LARGE_V2 = _HF_HUB / "models--Systran--faster-whisper-large-v2"
_FIRERED_VAD = _HF_HUB / "models--FireRedTeam--FireRedVAD"
_WHISPER_PT = Path.home() / ".cache" / "whisper" / "large-v2.pt"


def _model_ready() -> bool:
    snapshots = _LARGE_V2 / "snapshots"
    try:
        return any(path.is_file() and path.stat().st_size > 1_000_000_000
                   for path in snapshots.glob("*/model.bin"))
    except OSError:
        return False


def _firered_model_ready() -> bool:
    candidates = []
    override = os.environ.get("WHISPERJAV_FIREREDVAD_MODEL_DIR")
    if override:
        candidates += [Path(override), Path(override) / "VAD"]
    try:
        for snapshot in (_FIRERED_VAD / "snapshots").glob("*"):
            candidates += [snapshot / "VAD", snapshot]
        return any(
            (folder / "model.pth.tar").is_file() and (folder / "cmvn.ark").is_file()
            for folder in candidates
        )
    except OSError:
        return False


def _whisper_pt_ready() -> bool:
    try:
        return _WHISPER_PT.is_file() and _WHISPER_PT.stat().st_size > 2_000_000_000
    except OSError:
        return False


def _fidelity_ready() -> bool:
    return _firered_model_ready() and _whisper_pt_ready()


def _detect_gpu() -> str:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL, text=True, timeout=4,
            creationflags=CREATE_NO_WINDOW,
        )
        first = next((line for line in out.splitlines() if line.strip()), "")
        if first:
            name, _, memory = first.rpartition(",")
            if name.strip():
                gb = round(float(memory) / 1024) if memory.strip().replace(".", "", 1).isdigit() else 0
                return f"{name.strip()} · {gb} GB" if gb else name.strip()
    except Exception:
        pass
    return "本机处理"


GPU_LABEL = _detect_gpu()


def _registry_proxy() -> str | None:
    """Return the Windows user proxy URL, if Internet Settings has one."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") as key:
            try:
                enabled = int(winreg.QueryValueEx(key, "ProxyEnable")[0])
            except OSError:
                enabled = 0
            if not enabled:
                return None
            try:
                server = str(winreg.QueryValueEx(key, "ProxyServer")[0]).strip()
            except OSError:
                return None
            if not server:
                return None
            if "=" in server:
                parts = dict(part.split("=", 1) for part in server.split(";") if "=" in part)
                server = parts.get("https") or parts.get("http") or server
            if not server:
                return None
            if "://" not in server:
                server = "http://" + server
            return server
    except Exception:
        return None


class Api:
    def __init__(self) -> None:
        # Keep every non-method attribute private: pywebview recursively
        # introspects public attributes of js_api, and a public Window would
        # send it through the native accessibility object forever.
        self._window = None
        self._lock = threading.Lock()
        self._proc = None
        self._worker = None
        self._cancel_requested = False
        self._active_key = ""
        self._log_lines: list[str] = []
        self._started_monotonic = 0.0
        self._saw_complete = False
        self._last_folder: Path | None = None
        self._last_only_mp3 = False
        self._last_dedupe = False
        self._state = {
            "state": "idle",
            "stage": 1,
            "stageTitle": "听写日文",
            "stageDetail": "",
            "elapsedSec": 0,
            "result": {"audio": 0, "lrcCount": 0, "lrcLines": 0, "lrcFolder": "", "lrcPaths": []},
            "error": "",
        }
        self._phone_lock = threading.Lock()
        self._phone_state: dict = {"state": "idle"}
        self._phone_thread: threading.Thread | None = None
        self._phone_cancel = threading.Event()
        self._phone_return_target: dict | None = None
        self._run_return_target: dict | None = None
        self._pending_return_path = ROOT / "config" / "pending_phone_return.json"
        self._pending_return: dict | None = None
        self._return_wake = threading.Event()
        self._return_cancel = threading.Event()
        self._return_thread: threading.Thread | None = None
        phone_import.cleanup_incomplete_imports(ROOT / "imports")
        self._restore_pending_return()

    # ---------- helpers ----------
    @staticmethod
    def _read_key() -> str:
        try:
            value = KEY_PATH.read_text(encoding="utf-8").strip()
            if value:
                return value
        except OSError:
            pass
        return os.environ.get("DEEPSEEK_API_KEY", "").strip()

    @staticmethod
    def _sanitize(text: str, key: str) -> str:
        text = re.sub(r"\x1b\[[0-9;]*[mK]", "", text)
        if key:
            text = text.replace(key, "***")
        return text

    def _compute_result_counts(self, folder: Path, only_mp3: bool, dedupe: bool) -> dict:
        """Count the final LRC deliverables in the subtitle folder."""
        files = pipeline.discover_audio(folder, {".mp3"} if only_mp3 else set())
        if dedupe:
            groups: dict[str, list[Path]] = {}
            for file in files:
                groups.setdefault(file.stem.casefold(), []).append(file)
            files = [sorted(group, key=lambda path: (pipeline.EXTENSION_PRIORITY.get(path.suffix.lower(), 99), str(path).casefold()))[0]
                     for group in groups.values()]
        lrc_lines = 0
        lrc_paths: list[str] = []
        for audio in files:
            lrc_path = pipeline.lrc_path_for(folder, audio)
            if lrc_path.exists():
                lrc_lines += pipeline.count_lrc_lines(lrc_path)
                lrc_paths.append(str(lrc_path))
        return {
            "audio": len(files),
            "lrcCount": len(lrc_paths),
            "lrcLines": lrc_lines,
            "lrcFolder": str(folder / pipeline.LRC_FOLDER_NAME),
            "lrcPaths": lrc_paths,
        }

    def _append_log(self, line: str) -> None:
        line = self._sanitize(line, self._active_key)
        with self._lock:
            self._log_lines.append(line)
            if len(self._log_lines) > 600:
                self._log_lines = self._log_lines[-600:]
            if "=== 1/3" in line:
                self._state.update(stage=1, stageTitle="听写日文",
                                   stageDetail="WhisperJAV 正在本机分析音频，请让它安静地听完。")
            elif "=== 2/3" in line:
                self._state.update(stage=2, stageTitle="翻译成中文",
                                   stageDetail="DeepSeek 正在逐句推敲语气与停顿。")
            elif "=== 3/3" in line:
                self._state.update(stage=3, stageTitle="写入 LRC",
                                   stageDetail="正在把中文与时间轴整理成幕读可读的字幕。")
            elif "Semantic scene detection complete" in line:
                self._state.update(stage=1, stageTitle="听写日文",
                                   stageDetail="已经找到主要语音段落，正在准备听写。")
            elif "Initializing ASR model" in line:
                self._state.update(stage=1, stageTitle="听写日文",
                                   stageDetail="正在把 large-v2 模型载入显卡。")
            elif "Extracting the audio" in line or "Audio ready:" in line:
                self._state.update(stage=1, stageTitle="听写日文",
                                   stageDetail="正在整理音频与时间轴。")
            elif "TRANSLATION COMPLETE" in line:
                self._state.update(stage=3, stageTitle="写入 LRC",
                                   stageDetail="翻译已经完成，正在落成 LRC 文件。")
            elif "[已有 LRC，跳过]" in line or "[迁移旧 LRC]" in line:
                self._state.update(stage=3, stageTitle="整理字幕文件夹",
                                   stageDetail="已经有可用的 LRC，正在清理旧位置的中间文件。")
            elif "[已删除中间文件]" in line:
                self._state.update(stage=3, stageTitle="整理字幕文件夹",
                                   stageDetail="LRC 已经放好，正在删除中间文件。")
            elif "Download file" in line or "Downloading" in line or "download" in line.lower() and "model" in line.lower():
                self._state.update(stage=1, stageTitle="准备模型",
                                   stageDetail="正在准备语音识别模型，首次使用只需下载一次。")
            if "全部完成" in line:
                self._saw_complete = True

    def _build_env(self, mode: str = "balanced") -> dict[str, str]:
        env = os.environ.copy()
        env.setdefault("WHISPERJAV_HOME", str(Path(sys.executable).resolve().parent))
        key = self._active_key or self._read_key()
        env["DEEPSEEK_API_KEY"] = key
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"
        # DeepSeek is reachable directly here; routing it through the current
        # VPN node produced TLS EOFs. Keep the bypass in the child environment.
        exclude = [part.strip() for part in (env.get("NO_PROXY") or env.get("no_proxy") or "").split(",") if part.strip()]
        for host in ("api.deepseek.com", "localhost", "127.0.0.1"):
            if host not in exclude:
                exclude.append(host)
        env["NO_PROXY"] = ",".join(exclude)
        env["no_proxy"] = env["NO_PROXY"]
        env["HF_HUB_DISABLE_XET"] = "1"
        env["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
        needs_firered = mode == "fidelity" and not _firered_model_ready()
        if _model_ready() and not needs_firered:
            env["HF_HUB_OFFLINE"] = "1"
        else:
            env.pop("HF_HUB_OFFLINE", None)
        proxy = _registry_proxy()
        if proxy:
            env["HTTP_PROXY"] = proxy
            env["HTTPS_PROXY"] = proxy
        return env

    # ---------- called from the page ----------
    def get_initial_state(self) -> dict:
        return {
            "hasKey": bool(self._read_key()),
            "modelReady": _model_ready(),
            "fidelityReady": _fidelity_ready(),
            "version": WHISPERJAV_VERSION,
            "gpu": GPU_LABEL,
        }

    def choose_folder(self) -> dict:
        if self._window is None:
            return {"ok": False, "error": "窗口尚未准备好。"}
        try:
            result = self._window.create_file_dialog(webview.FOLDER_DIALOG, allow_multiple=False)
        except Exception as error:
            return {"ok": False, "error": f"打开文件夹选择器失败：{error}"}
        if not result:
            return {"cancelled": True}
        chosen = result[0] if isinstance(result, (tuple, list)) else result
        return self.scan_folder(str(chosen))

    def scan_folder(self, folder: str) -> dict:
        path = Path(folder)
        if not path.exists() or not path.is_dir():
            return {"ok": False, "error": "这个作品文件夹不存在，或者已经移动了。"}
        try:
            files = pipeline.discover_audio(path, set())
        except Exception as error:
            return {"ok": False, "error": f"读取文件夹失败：{error}"}
        if not files:
            return {"ok": False, "error": "这个文件夹里没有找到支持的音频文件（MP3、WAV、FLAC 等）。"}
        formats = sorted({file.suffix.lower().lstrip(".") for file in files})
        return {
            "ok": True,
            "path": str(path.resolve()),
            "name": path.name or str(path),
            "audioCount": len(files),
            "stemCount": len({file.stem.casefold() for file in files}),
            "formats": formats,
            "preview": [file.name for file in files[:3]],
        }

    # ---------- unified source browser (This PC + USB phone) ----------
    def local_roots(self) -> dict:
        """List Windows drives for LrcPress's own This PC view."""
        if os.name != "nt":
            return {"ok": True, "entries": [{"name": "/", "path": "/", "detail": "本机磁盘"}]}
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            mask = int(kernel32.GetLogicalDrives())
            entries: list[dict[str, str]] = []
            for index in range(26):
                if not mask & (1 << index):
                    continue
                letter = chr(ord("A") + index)
                root = f"{letter}:\\"
                try:
                    if not Path(root).exists():
                        continue
                    drive_type = int(kernel32.GetDriveTypeW(root))
                    if drive_type == 1:
                        continue
                    label_buffer = ctypes.create_unicode_buffer(261)
                    has_label = kernel32.GetVolumeInformationW(
                        root, label_buffer, len(label_buffer), None, None, None, None, 0
                    )
                    label = label_buffer.value.strip() if has_label else ""
                    if label:
                        name = f"{label} ({letter}:)"
                    elif drive_type == 5:
                        name = f"CD 驱动器 ({letter}:)"
                    else:
                        name = f"本地磁盘 ({letter}:)"
                    detail = "本机磁盘"
                    try:
                        usage = shutil.disk_usage(root)
                        detail = (
                            f"{usage.free / 1024 ** 3:.1f} GB 可用，"
                            f"共 {usage.total / 1024 ** 3:.1f} GB"
                        )
                    except OSError:
                        if drive_type == 5:
                            detail = "光驱"
                    entries.append({"name": name, "path": root, "detail": detail})
                except OSError:
                    continue
            return {"ok": True, "entries": entries}
        except Exception as error:
            return {"ok": False, "error": f"无法读取本机磁盘：{error}"}

    def local_list(self, folder: str) -> dict:
        """List subfolders for the local-disk branch of the source browser."""
        try:
            path = Path(str(folder or "")).resolve()
            if not path.is_dir():
                return {"ok": False, "error": "这个本机文件夹不存在，或者已经移动了。"}
            import stat as stat_module
            entries: list[dict[str, str]] = []
            with os.scandir(path) as iterator:
                for entry in iterator:
                    try:
                        if not entry.is_dir() or entry.name.startswith("."):
                            continue
                        if os.name == "nt":
                            try:
                                attributes = entry.stat(follow_symlinks=False).st_file_attributes
                                hidden = stat_module.FILE_ATTRIBUTE_HIDDEN | stat_module.FILE_ATTRIBUTE_SYSTEM
                                if attributes & hidden:
                                    continue
                            except (AttributeError, OSError):
                                pass
                        entries.append({"name": entry.name, "path": str(Path(entry.path))})
                    except OSError:
                        continue
            entries.sort(key=lambda entry: entry["name"].casefold())
            return {
                "ok": True,
                "path": str(path),
                "name": path.name or path.anchor or str(path),
                "entries": entries,
                "parent": str(path.parent) if path.parent != path else None,
                "canPick": True,
            }
        except OSError as error:
            return {"ok": False, "error": f"无法读取这个本机文件夹：{error}"}

    # ---------- phone import (MTP default, ADB advanced) ----------
    def phone_list(self, method: str = "mtp", segments: list[str] | None = None) -> dict:
        if isinstance(segments, str):
            return {"ok": False, "error": "手机文件夹路径无效。"}
        path = [str(part) for part in (segments or [])]
        return phone_import.list_phone(str(method or ""), path)

    @staticmethod
    def _phone_destination(label: str) -> Path:
        imports_dir = ROOT / "imports"
        imports_dir.mkdir(parents=True, exist_ok=True)
        safe = phone_import._safe_windows_parts([label or "手机作品"])[0][:80].rstrip(" .")
        if not safe:
            safe = "手机作品"
        candidate = imports_dir / safe
        suffix = 2
        while candidate.exists():
            candidate = imports_dir / f"{safe} ({suffix})"
            suffix += 1
        return candidate

    def _phone_progress(self, update: dict) -> None:
        with self._phone_lock:
            if self._phone_state.get("state") == "running":
                self._phone_state.update(update)

    def start_phone_import(
        self,
        method: str,
        segments: list[str] | None = None,
        return_to_phone: bool = True,
    ) -> dict:
        method = str(method or "")
        if method not in ("mtp", "adb"):
            return {"ok": False, "error": "不支持的手机导入方式。"}
        if isinstance(segments, str):
            return {"ok": False, "error": "手机文件夹路径无效。"}
        path = [str(part) for part in (segments or [])]
        return_to_phone = bool(return_to_phone)
        minimum = 3 if method == "mtp" else 2
        if len(path) < minimum:
            return {"ok": False, "error": "请先进入具体的作品文件夹，再点“导入这个文件夹”。"}
        with self._lock:
            if self._pending_return is not None:
                return {"ok": False, "error": "还有字幕等待写回手机。请重新连接手机完成回传，或先选择在电脑上保留字幕。"}
            if self._proc is not None and self._proc.poll() is None:
                return {"ok": False, "error": "字幕正在制作中，请完成或取消后再导入手机作品。"}
        with self._phone_lock:
            if self._phone_state.get("state") == "running":
                return {"ok": False, "error": "已经有一个手机导入正在进行。"}
            self._phone_cancel.clear()
            self._phone_return_target = None
            self._phone_state = {
                "state": "running",
                "method": method,
                "returnToPhone": return_to_phone,
                "phase": "starting",
                "message": "正在准备导入…",
                "currentFile": "",
                "filesTotal": 0,
                "filesDone": 0,
                "bytesTotal": 0,
                "bytesDone": 0,
                "destination": "",
                "error": "",
                "result": None,
            }
            self._phone_thread = threading.Thread(
                target=self._phone_import_worker,
                args=(method, path, return_to_phone),
                daemon=True,
            )
            self._phone_thread.start()
        return {"ok": True}

    def _phone_import_worker(self, method: str, segments: list[str], return_to_phone: bool) -> None:
        source_label = segments[-1] if segments else "手机作品"
        final_dir: Path | None = None
        temp_dir: Path | None = None
        moved = False
        try:
            final_dir = self._phone_destination(source_label)
            temp_dir = ROOT / "imports" / f".incoming-{uuid.uuid4().hex[:12]}"
            temp_dir.mkdir(parents=True)
            with self._phone_lock:
                self._phone_state["destination"] = str(final_dir)
            phone_import.import_audio(
                method,
                segments,
                temp_dir,
                self._phone_progress,
                self._phone_cancel.is_set,
            )
            if self._phone_cancel.is_set():
                raise phone_import.PhoneImportCancelled()
            with self._phone_lock:
                self._phone_state.update(phase="scanning_local", message="正在检查导入的音频…")
            if final_dir.exists():
                raise phone_import.PhoneImportError("导入目标文件夹已存在，请重试。")
            temp_dir.rename(final_dir)
            temp_dir = None
            moved = True
            result = self.scan_folder(str(final_dir))
            if not result.get("ok"):
                raise phone_import.PhoneImportError(result.get("error") or "导入的文件没有可处理的音频。")
            result["importedFrom"] = source_label
            if return_to_phone:
                result["phoneReturn"] = {
                    "enabled": True,
                    "method": method,
                    "sourceLabel": source_label,
                }
                self._phone_return_target = {
                    "method": method,
                    "segments": list(segments),
                    "folder": str(final_dir.resolve()),
                    "sourceLabel": source_label,
                }
            else:
                result["phoneReturn"] = {"enabled": False}
            with self._phone_lock:
                self._phone_state.update(
                    state="done",
                    phase="done",
                    message="导入完成，已选择到 LrcPress。",
                    filesDone=self._phone_state.get("filesTotal", 0),
                    result=result,
                )
        except phone_import.PhoneImportCancelled:
            if temp_dir is not None:
                shutil.rmtree(temp_dir, ignore_errors=True)
            if moved and final_dir is not None:
                shutil.rmtree(final_dir, ignore_errors=True)
            with self._phone_lock:
                self._phone_state.update(
                    state="cancelled",
                    phase="cancelled",
                    message="已取消导入，不完整文件已清理。",
                    error="已取消导入，没有保留不完整的文件。",
                    result=None,
                )
        except Exception as error:
            if temp_dir is not None:
                shutil.rmtree(temp_dir, ignore_errors=True)
            if moved and final_dir is not None:
                shutil.rmtree(final_dir, ignore_errors=True)
            with self._phone_lock:
                self._phone_state.update(
                    state="error",
                    phase="error",
                    message="导入没有完成。",
                    error=str(error) or "无法从手机导入这个文件夹。",
                    result=None,
                )

    def get_phone_import_state(self) -> dict:
        with self._phone_lock:
            return copy.deepcopy(self._phone_state)

    def cancel_phone_import(self) -> dict:
        with self._phone_lock:
            if self._phone_state.get("state") != "running":
                return {"ok": False, "error": "当前没有正在进行的手机导入。"}
            self._phone_cancel.set()
            self._phone_state["message"] = "正在取消，当前文件结束后会清理不完整文件…"
        return {"ok": True}

    def save_api_key(self, key: str) -> dict:
        clean = str(key or "").strip()
        if not clean:
            return {"ok": False, "error": "Key 不能为空。"}
        try:
            KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
            KEY_PATH.write_text(clean, encoding="utf-8")
            return {"ok": True}
        except Exception as error:
            return {"ok": False, "error": f"保存 Key 失败：{error}"}

    def start_run(self, config: dict) -> dict:
        if self._window is None:
            return {"ok": False, "error": "窗口尚未准备好。"}
        config = config or {}
        with self._phone_lock:
            if self._phone_state.get("state") == "running":
                return {"ok": False, "error": "手机导入还在进行，请等它完成或取消后再开始制作。"}
        folder = str(config.get("folder") or "").strip()
        path = Path(folder)
        if not path.exists() or not path.is_dir():
            return {"ok": False, "error": "作品文件夹不存在，请重新选择。"}
        self._run_return_target = None
        candidate_target = self._phone_return_target
        if candidate_target is not None:
            try:
                if Path(candidate_target.get("folder", "")).resolve() == path.resolve():
                    self._run_return_target = dict(candidate_target)
            except OSError:
                pass
        key = self._read_key()
        if not key:
            return {"ok": False, "error": "还没有设置 DeepSeek API Key。"}
        mode = str(config.get("mode") or "balanced")
        if mode not in ("balanced", "fidelity"):
            return {"ok": False, "error": "不支持的听写模式。"}
        with self._lock:
            if self._pending_return is not None:
                return {"ok": False, "error": "还有字幕等待写回手机。请重新连接手机完成回传，或先选择在电脑上保留字幕。"}
            if self._proc is not None and self._proc.poll() is None:
                return {"ok": False, "error": "已经有一项任务在制作中。"}
            self._active_key = key
            self._cancel_requested = False
            self._log_lines = []
            self._saw_complete = False
            self._started_monotonic = time.monotonic()
            self._state = {
                "state": "running",
                "stage": 1,
                "stageTitle": "听写日文",
                "stageDetail": "WhisperJAV 正在本机分析音频，请让它安静地听完。",
                "elapsedSec": 0,
                "result": {"audio": 0, "lrcCount": 0, "lrcLines": 0, "lrcFolder": "", "lrcPaths": []},
                "error": "",
            }
            command = [str(PYTHON), str(PIPELINE), str(path), "--mode", mode, "--yes"]
            if config.get("dedupe"):
                command.append("--dedupe-same-name")
            if config.get("only_mp3"):
                command += ["--only-ext", "mp3"]
            env = self._build_env(mode)
            self._last_folder = path
            self._last_only_mp3 = bool(config.get("only_mp3"))
            self._last_dedupe = bool(config.get("dedupe"))
            self._worker = threading.Thread(target=self._run_worker, args=(command, env), daemon=True)
            self._worker.start()
        return {"ok": True}

    def _run_worker(self, command: list[str], env: dict[str, str]) -> None:
        proc = None
        try:
            proc = subprocess.Popen(
                command, cwd=str(ROOT), env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=CREATE_NO_WINDOW,
            )
            with self._lock:
                self._proc = proc
                cancelled_already = self._cancel_requested
            if cancelled_already and proc.poll() is None:
                self._kill_tree(proc.pid)
            assert proc.stdout is not None
            for raw_line in iter(proc.stdout.readline, ""):
                line = raw_line.rstrip("\r\n")
                if line.strip():
                    self._append_log(line)
            return_code = proc.wait()
            upload_error = ""
            upload_count = 0
            with self._lock:
                cancelled_now = self._cancel_requested
                return_target = (
                    self._run_return_target
                    if return_code == 0 and not cancelled_now
                    else None
                )
            if return_target is not None and self._last_folder is not None:
                self._append_log("=== 回传字幕到手机 ===")
                with self._lock:
                    self._state.update(
                        stage=3,
                        stageTitle="回传字幕到手机",
                        stageDetail="正在把生成的 LRC 写入手机原作品的「字幕」文件夹…",
                    )
                try:
                    upload_count = phone_import.upload_lrc(
                        str(return_target.get("method") or ""),
                        list(return_target.get("segments") or []),
                        self._last_folder / pipeline.LRC_FOLDER_NAME,
                        self._phone_upload_progress,
                        lambda: self._cancel_requested,
                    )
                    self._append_log(
                        f"已把 {upload_count} 个 LRC 写入手机原作品的「字幕」文件夹。"
                    )
                except phone_import.PhoneImportCancelled:
                    upload_error = "__cancelled__"
                except Exception as error:
                    upload_error = str(error) or "无法把字幕写回手机。"
                    self._append_log(f"回传手机失败：{upload_error}")
            result_snapshot = None
            local_cleanup_ok = None
            cleanup_error = ""
            waiting_return_pending = None
            if (
                return_code == 0
                and not self._cancel_requested
                and not upload_error
                and return_target is not None
                and self._last_folder is not None
            ):
                try:
                    result_snapshot = self._compute_result_counts(
                        self._last_folder, self._last_only_mp3, self._last_dedupe
                    )
                    shutil.rmtree(self._last_folder)
                    local_cleanup_ok = True
                    self._append_log("已清理电脑上的临时音频副本。")
                except Exception as error:
                    local_cleanup_ok = False
                    cleanup_error = str(error) or "无法清理临时音频副本。"
                    self._append_log(f"清理临时副本失败：{cleanup_error}")
                if local_cleanup_ok:
                    self._phone_return_target = None
            with self._lock:
                cancelled = self._cancel_requested
                error_text = ""
                if cancelled or upload_error == "__cancelled__":
                    final_state = "cancelled"
                    error_text = "任务已取消。"
                elif return_code == 0:
                    final_state = "done"
                    if result_snapshot is not None:
                        self._state["result"] = result_snapshot
                    elif self._last_folder is not None:
                        try:
                            self._state["result"] = self._compute_result_counts(
                                self._last_folder, self._last_only_mp3, self._last_dedupe
                            )
                        except Exception:
                            pass
                    if return_target is not None:
                        result = dict(self._state.get("result") or {})
                        if upload_error:
                            result["phoneUpload"] = {"ok": False, "retryable": True, "error": upload_error}
                            waiting_return_pending = {
                                "id": uuid.uuid4().hex,
                                "target": copy.deepcopy(return_target),
                                "result": copy.deepcopy(result),
                                "onlyMp3": bool(self._last_only_mp3),
                                "dedupe": bool(self._last_dedupe),
                                "lastError": upload_error,
                                "attempts": 1,
                                "elapsedSec": round(time.monotonic() - self._started_monotonic, 1),
                            }
                            self._pending_return = waiting_return_pending
                            final_state = "waiting_phone"
                            error_text = ""
                            self._state.update(
                                stage=3,
                                stageTitle="等待手机重新连接",
                                stageDetail="字幕已经生成在电脑。解锁手机、接上 USB 并选择传输文件，连接后会自动继续回传。",
                                returnRetrying=False,
                                returnAttempts=1,
                                returnLastError=upload_error,
                            )
                        else:
                            result["phoneUpload"] = {"ok": True, "fileCount": upload_count}
                            result["localCopyCleaned"] = bool(local_cleanup_ok)
                            if not local_cleanup_ok:
                                result["localCleanupError"] = cleanup_error
                        self._state["result"] = result
                        if not upload_error:
                            self._state.update(
                                stage=3,
                                stageTitle="回传字幕到手机",
                                stageDetail="字幕已写回手机原作品的「字幕」文件夹。",
                            )
                else:
                    final_state = "error"
                    error_text = f"字幕流水线退出码 {return_code}"
                self._state.update(state=final_state, error=error_text)
                self._state["elapsedSec"] = round(time.monotonic() - self._started_monotonic, 1)
                self._proc = None
            if waiting_return_pending is not None:
                self._persist_pending_return()
                self._start_return_watcher()
        except Exception as error:
            with self._lock:
                self._state.update(state="error", error=f"制作进程异常：{error}")
                self._proc = None
        finally:
            try:
                if proc is not None and proc.stdout is not None:
                    proc.stdout.close()
            except Exception:
                pass

    def _phone_upload_progress(self, update: dict) -> None:
        message = str(update.get("message") or "")
        if not message:
            return
        with self._lock:
            if self._state.get("state") in ("running", "waiting_phone"):
                self._state.update(
                    stage=3,
                    stageTitle="回传字幕到手机",
                    stageDetail=message,
                    returnRetrying=True,
                )

    # ---------- durable, retryable return to a disconnected phone ----------
    @staticmethod
    def _copy_public_result(result: dict) -> dict:
        data = dict(result or {})
        # JSON round-trip also proves the pending manifest stays serializable.
        return copy.deepcopy(data)

    def _persist_pending_return(self) -> None:
        with self._lock:
            pending = copy.deepcopy(self._pending_return)
        path = self._pending_return_path
        if pending is None:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(path.suffix + ".tmp")
            temp.write_text(json.dumps({"version": 1, **pending}, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temp, path)
            with self._lock:
                self._state["pendingReturnSaved"] = True
        except Exception as error:
            with self._lock:
                self._state["pendingReturnSaved"] = False
                self._state["pendingReturnSaveError"] = str(error)
            self._append_log(f"等待回传记录保存失败：{error}")

    def _restore_pending_return(self) -> None:
        path = self._pending_return_path
        if not path.is_file():
            return
        try:
            pending = json.loads(path.read_text(encoding="utf-8"))
            target = pending.get("target") or {}
            method = str(target.get("method") or "")
            segments = target.get("segments")
            folder = Path(str(target.get("folder") or ""))
            imports_root = (ROOT / "imports").resolve()
            inside_imports = folder.resolve().is_relative_to(imports_root)
            if method not in ("mtp", "adb") or not isinstance(segments, list) or not inside_imports or not folder.is_dir():
                raise ValueError("待回传记录已失效")
            if not any((folder / pipeline.LRC_FOLDER_NAME).rglob("*.lrc")):
                raise ValueError("待回传的电脑字幕已不存在")
            if not isinstance(pending.get("result"), dict):
                pending["result"] = self._compute_result_counts(folder, bool(pending.get("onlyMp3")), bool(pending.get("dedupe")))
            pending.setdefault("id", uuid.uuid4().hex)
            pending.setdefault("attempts", 0)
            pending.setdefault("lastError", "手机目前未连接。")
            pending["target"] = {"method": method, "segments": [str(part) for part in segments], "folder": str(folder), "sourceLabel": str(target.get("sourceLabel") or "")}
            self._pending_return = pending
            result = self._copy_public_result(pending["result"])
            result["phoneUpload"] = {"ok": False, "error": pending.get("lastError") or "手机目前未连接。"}
            self._state = {
                "state": "waiting_phone",
                "stage": 3,
                "stageTitle": "等待手机重新连接",
                "stageDetail": "字幕和电脑副本都还在。重新连接手机后会自动继续回传。",
                "elapsedSec": pending.get("elapsedSec", 0),
                "result": result,
                "error": "",
                "returnRetrying": False,
                "returnAttempts": pending.get("attempts", 0),
                "returnLastError": pending.get("lastError") or "",
                "restoredPendingReturn": True,
            }
            self._start_return_watcher()
        except Exception:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
            self._pending_return = None

    def _start_return_watcher(self) -> None:
        with self._lock:
            if self._pending_return is None:
                return
            existing = self._return_thread
            if existing is not None and existing.is_alive():
                self._return_wake.set()
                return
            self._return_wake = threading.Event()
            self._return_cancel = threading.Event()
            thread = threading.Thread(
                target=self._return_watcher_loop,
                args=(self._return_wake, self._return_cancel),
                daemon=True,
            )
            self._return_thread = thread
            thread.start()

    def _return_watcher_loop(self, wake: threading.Event, cancel: threading.Event) -> None:
        attempts_this_watch = 0
        while not cancel.is_set():
            with self._lock:
                pending = copy.deepcopy(self._pending_return)
            if pending is None:
                return
            if attempts_this_watch == 0:
                cancel.wait(0.8)
            else:
                wake.wait(PHONE_RETURN_RETRY_SECONDS)
            wake.clear()
            if cancel.is_set():
                return
            with self._lock:
                pending = copy.deepcopy(self._pending_return)
                if pending is None:
                    return
                self._state.update(
                    stage=3,
                    stageTitle="回传字幕到手机",
                    stageDetail="正在检查手机连接并回传字幕…",
                    returnRetrying=True,
                )
            target = pending.get("target") or {}
            folder = Path(str(target.get("folder") or ""))
            attempts_this_watch += 1
            try:
                imports_root = (ROOT / "imports").resolve()
                if not folder.resolve().is_relative_to(imports_root):
                    raise RuntimeError("电脑副本不在 imports 目录中，已停止自动回传。")
                upload_count = phone_import.upload_lrc(
                    str(target.get("method") or ""),
                    list(target.get("segments") or []),
                    folder / pipeline.LRC_FOLDER_NAME,
                    self._phone_upload_progress,
                    cancel.is_set,
                )
            except Exception as error:
                message = str(error) or "暂时没检测到手机，请重新连接并解锁手机。"
                with self._lock:
                    if self._pending_return is not None and self._pending_return.get("id") == pending.get("id"):
                        self._pending_return["lastError"] = message
                        self._pending_return["attempts"] = attempts_this_watch
                        result = self._copy_public_result(self._state.get("result") or pending.get("result") or {})
                        result["phoneUpload"] = {"ok": False, "retryable": True, "error": message}
                        self._state.update(
                            stage=3,
                            stageTitle="等待手机重新连接",
                            stageDetail="字幕已经生成在电脑。解锁手机、接上 USB 并选择传输文件，连接后会自动继续回传。",
                            result=result,
                            returnRetrying=False,
                            returnAttempts=attempts_this_watch,
                            returnLastError=message,
                        )
                self._persist_pending_return()
                continue
            # Success: remove local intermediate copy only after the phone has the LRCs.
            local_cleanup_ok = True
            cleanup_error = ""
            try:
                shutil.rmtree(folder)
            except Exception as error:
                local_cleanup_ok = False
                cleanup_error = str(error) or "无法清理临时音频副本。"
            with self._lock:
                if self._pending_return is None or self._pending_return.get("id") != pending.get("id"):
                    return
                result = self._copy_public_result(self._state.get("result") or pending.get("result") or {})
                result["phoneUpload"] = {"ok": True, "fileCount": upload_count}
                result["localCopyCleaned"] = local_cleanup_ok
                if not local_cleanup_ok:
                    result["localCleanupError"] = cleanup_error
                self._state.update(
                    state="done",
                    stage=3,
                    stageTitle="回传字幕到手机",
                    stageDetail="字幕已写回手机原作品的「字幕」文件夹。",
                    result=result,
                    returnRetrying=False,
                    returnAttempts=attempts_this_watch,
                    returnLastError="",
                )
                self._pending_return = None
                self._phone_return_target = None
                self._run_return_target = None
            if local_cleanup_ok:
                self._append_log("已清理电脑上的临时音频副本。")
            else:
                self._append_log(f"清理临时副本失败：{cleanup_error}")
            self._persist_pending_return()
            return

    def retry_phone_return(self) -> dict:
        with self._lock:
            if self._pending_return is None:
                return {"ok": False, "error": "现在没有等待回传的字幕。"}
            self._state.update(
                stage=3,
                stageTitle="正在检查手机连接",
                stageDetail="正在立即重试回传，请保持手机解锁并选择“传输文件 / MTP”。",
                returnRetrying=True,
            )
            self._return_wake.set()
        self._start_return_watcher()
        return {"ok": True}

    def dismiss_phone_return(self) -> dict:
        with self._lock:
            if self._pending_return is not None:
                self._pending_return = None
                self._return_cancel.set()
                self._return_wake.set()
                self._phone_return_target = None
                self._run_return_target = None
            self._state = {
                "state": "idle", "stage": 1, "stageTitle": "听写日文", "stageDetail": "",
                "elapsedSec": 0,
                "result": {"audio": 0, "lrcCount": 0, "lrcLines": 0, "lrcFolder": "", "lrcPaths": []},
                "error": "",
            }
            self._log_lines = []
        self._persist_pending_return()
        return {"ok": True}

    @staticmethod
    def _kill_tree(pid: int) -> None:
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=10, creationflags=CREATE_NO_WINDOW,
            )
        except Exception:
            try:
                os.kill(pid, 9)
            except Exception:
                pass

    def get_run_state(self) -> dict:
        with self._lock:
            state = dict(self._state)
            if state["state"] == "running" and self._started_monotonic:
                state["elapsedSec"] = round(time.monotonic() - self._started_monotonic, 1)
            state["logs"] = list(self._log_lines[-260:])
            state["result"] = dict(self._state.get("result", {}))
            return state

    def cancel_run(self) -> dict:
        with self._lock:
            self._cancel_requested = True
            proc = self._proc
        if proc is not None and proc.poll() is None:
            self._kill_tree(proc.pid)
        return {"ok": True}

    def open_folder(self, folder: str) -> dict:
        try:
            path = Path(folder)
            if not path.exists():
                return {"ok": False, "error": "作品文件夹已经不存在了。"}
            os.startfile(str(path))
            return {"ok": True}
        except Exception as error:
            return {"ok": False, "error": f"打开文件夹失败：{error}"}

    def shutdown(self) -> None:
        self.cancel_run()
        self._return_cancel.set()
        self._return_wake.set()
        try:
            self.cancel_phone_import()
            thread = self._phone_thread
            if thread is not None and thread.is_alive():
                thread.join(timeout=2.0)
        except Exception:
            pass


def main() -> int:
    # pywebview's width/height are DIPs while ``webview.screens`` reports
    # physical pixels. Scale down so the window fits a 150%-scaled laptop
    # screen instead of letting WebView2 render past the desktop edge.
    window_width, window_height = 1114, 660
    window_x, window_y = None, None
    try:
        screen = webview.screens[0]
        logical_w = int(screen.width / screen.scale)
        logical_h = int(screen.height / screen.scale)
        window_width = max(880, min(1240, logical_w - 24))
        window_height = max(600, min(840, logical_h - 46))
        # Centering explicitly avoids Windows cascading a reopened window
        # toward the bottom-right edge of the screen.
        window_x = max(0, (logical_w - window_width) // 2)
        window_y = max(0, (logical_h - 32 - window_height) // 2)
    except Exception:
        pass
    api = Api()
    window = webview.create_window(
        "LrcPress · 幕读字幕工坊",
        str(UI_INDEX),
        js_api=api,
        width=window_width,
        height=window_height,
        x=window_x,
        y=window_y,
        min_size=(min(900, window_width), min(580, window_height)),
        resizable=True,
        background_color="#140e1c",
        text_select=True,
        zoomable=False,
        confirm_close=False,
    )
    api._window = window
    icon = str(ICON_PATH) if ICON_PATH.exists() else None
    webview.start(debug=False, icon=icon)
    api.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
