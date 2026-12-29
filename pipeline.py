#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only

"""WhisperJAV -> Chinese SRT -> LrcHud LRC batch pipeline.

Give it one work folder. It transcribes every selected audio file with
WhisperJAV, translates each generated subtitle with WhisperJAV's translation
CLI, writes a standard .lrc under <work>/字幕/, and removes the intermediate
SRT / translation-project / raw WhisperJAV files once that LRC is safe.

The script does not store or print API keys. Set the provider's environment
variable in the terminal before running, e.g. DEEPSEEK_API_KEY.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent


def _default_install() -> Path:
    override = os.environ.get("WHISPERJAV_HOME")
    if override:
        return Path(override)
    exe_parent = Path(sys.executable).resolve().parent
    for candidate in (exe_parent, exe_parent.parent):
        if (candidate / "Scripts" / "whisperjav.exe").is_file():
            return candidate
    return APP_ROOT / "runtime" / "WhisperJAV"


DEFAULT_INSTALL = _default_install()
AUDIO_EXTENSIONS = {
    ".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a", ".m4b", ".opus",
}
EXTENSION_PRIORITY = {
    ".mp3": 0, ".m4a": 1, ".m4b": 2, ".opus": 3, ".ogg": 4,
    ".flac": 5, ".aac": 6, ".wav": 7, ".wma": 8,
}
PROVIDER_ENV = {
    "deepseek": "DEEPSEEK_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "claude": "ANTHROPIC_API_KEY",
    "gpt": "OPENAI_API_KEY",
    "glm": "GLM_API_KEY",
    "groq": "GROQ_API_KEY",
    "opencode": "OPENCODE_API_KEY",
}
PROVIDER_NAMES = ("deepseek", "openrouter", "gemini", "claude", "gpt", "glm", "groq", "opencode", "ollama")
TARGET_NAMES = ("chinese", "english", "korean", "japanese", "indonesian", "portuguese", "spanish", "french", "italian", "thai")
SRT_TIME = re.compile(
    r"^\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*"
    r"\d{1,2}:\d{2}:\d{2}[,.]\d{1,3}\s*$"
)
LRC_FOLDER_NAME = "字幕"
LRC_CREDIT = "该字幕由LrcPress制作"
LOG_KEEP_RUNS = 50


class Logger:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._file = path.open("a", encoding="utf-8", newline="\n")

    def info(self, message: str) -> None:
        print(message, flush=True)
        self._file.write(message + "\n")
        self._file.flush()

    def close(self) -> None:
        self._file.close()


def prune_old_logs(log_directory: Path, keep_runs: int = LOG_KEEP_RUNS) -> int:
    """Keep only the newest run logs/reports so routine use cannot grow them forever."""
    if keep_runs < 1:
        return 0
    pattern = re.compile(r"^pipeline_(\d{8}_\d{6})\.(?:log|report\.json)$")
    runs: dict[str, list[Path]] = {}
    try:
        entries = list(log_directory.glob("pipeline_*"))
    except OSError:
        return 0
    for path in entries:
        if not path.is_file():
            continue
        match = pattern.match(path.name)
        if match:
            runs.setdefault(match.group(1), []).append(path)
    removed = 0
    for stamp in sorted(runs)[:-keep_runs]:
        for path in runs[stamp]:
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    return removed


@dataclass
class AudioItem:
    audio: Path
    source_srt: Path | None = None
    translated_srt: Path | None = None
    translated_title: str = ""
    lrc: Path | None = None
    transcribe_ok: bool = False
    translate_ok: bool = False
    lrc_ok: bool = False
    error: str = ""


def configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="给一个作品文件夹：WhisperJAV 批量转写 → 日译中 → 生成 LRC（放到作品文件夹下的 字幕 文件夹，完成后清理中间文件）。",
    )
    parser.add_argument("work_folder", nargs="?", help="包含音频文件的作品文件夹；会递归查找音频")
    parser.add_argument("--install-dir", default=str(DEFAULT_INSTALL), help="WhisperJAV 安装目录")
    parser.add_argument("--mode", default="balanced", help="WhisperJAV 模式，默认 balanced")
    parser.add_argument("--whisper-model", help="可选：覆盖 WhisperJAV 的识别模型名，例如 small")
    parser.add_argument("--sensitivity", default="aggressive", choices=["aggressive", "balanced", "conservative"], help="VAD 灵敏度")
    parser.add_argument("--provider", default="deepseek", choices=PROVIDER_NAMES, help="翻译服务，默认 deepseek")
    parser.add_argument("--model", help="可选：翻译模型名")
    parser.add_argument("--target", default="chinese", choices=TARGET_NAMES, help="目标语言，默认 chinese")
    parser.add_argument("--tone", default="standard", choices=["standard", "contextual", "pornify"], help="翻译语气风格，默认 standard")
    parser.add_argument("--only-ext", action="append", default=[], help="只处理指定扩展名，可重复，例如 --only-ext mp3")
    parser.add_argument("--dedupe-same-name", action="store_true", help="同一目录内同名的不同格式只处理优先级最高的一份")
    parser.add_argument("--skip-transcribe", action="store_true", help="复用已有 WhisperJAV 日文字幕，只翻译")
    parser.add_argument("--skip-translate", action="store_true", help="只转写，不调用翻译")
    parser.add_argument("--retranslate", action="store_true", help="已有中文 SRT 也重新翻译")
    parser.add_argument("--overwrite-lrc", action="store_true", help="覆盖已存在的同名 .lrc（默认跳过并保留原文件）")
    parser.add_argument("--list-only", action="store_true", help="只列出会处理的音频，不运行任何模型")
    parser.add_argument("--yes", action="store_true", help="不询问确认，直接开始")
    parser.add_argument("--check-environment", action="store_true", help="仅检查安装、显卡与 API Key 环境")
    return parser.parse_args()


def normalize_extension(value: str) -> str:
    value = value.strip().lower()
    if not value.startswith("."):
        value = "." + value
    return value


def discover_audio(work: Path, only_ext: set[str]) -> list[Path]:
    extensions = only_ext or AUDIO_EXTENSIONS
    files = [
        path for path in work.rglob("*")
        if path.is_file() and path.suffix.lower() in extensions
    ]
    files.sort(key=lambda path: str(path).casefold())
    if len(files) > 1:
        files.sort(key=lambda path: (path.suffix.lower(), str(path).casefold()))
    return files


def group_audio_by_chapter(files: list[Path]) -> dict[tuple[Path, str], list[Path]]:
    """Group alternate formats by chapter, mirroring the subfolders kept by lrc_path_for."""
    groups: dict[tuple[Path, str], list[Path]] = {}
    for path in files:
        groups.setdefault((path.parent, path.stem.casefold()), []).append(path)
    for group in groups.values():
        if len(group) > 1:
            group.sort(key=lambda path: (EXTENSION_PRIORITY.get(path.suffix.lower(), 99), str(path).casefold()))
    return groups


def dedupe_same_name(files: list[Path], logger: Logger) -> list[Path]:
    selected: list[Path] = []
    for group in group_audio_by_chapter(files).values():
        selected.append(group[0])
        for skipped in group[1:]:
            logger.info(f"[同名去重] 保留 {group[0]}；跳过 {skipped}")
    selected.sort(key=lambda path: str(path).casefold())
    return selected


def run_child(command: list[str], cwd: Path, logger: Logger) -> int:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"
    logger.info("> " + subprocess.list2cmdline(command))
    try:
        process = subprocess.Popen(
            command,
            cwd=str(cwd),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
    except OSError as error:
        logger.info(f"[启动失败] {error}")
        return 127
    assert process.stdout is not None
    for line in process.stdout:
        logger.info("  " + line.rstrip("\n"))
    return process.wait()


def cli_command(install: Path, exe_name: str) -> list[str]:
    exe = install / "Scripts" / exe_name
    if not exe.is_file():
        raise FileNotFoundError(f"找不到 {exe}；请确认 WhisperJAV 安装目录正确")
    return [str(exe)]


def default_source_srt(audio: Path) -> Path:
    return audio.with_name(f"{audio.stem}.ja.whisperjav.srt")


def find_source_srt(audio: Path) -> Path | None:
    exact = default_source_srt(audio)
    if exact.is_file():
        return exact
    candidates = []
    pattern = re.compile(re.escape(audio.stem) + r"\..*\.whisperjav\.srt$", re.IGNORECASE)
    for candidate in audio.parent.glob(audio.stem + ".*.whisperjav.srt"):
        if pattern.match(candidate.name) and not candidate.name.lower().endswith((".chinese.srt", ".english.srt")):
            candidates.append(candidate)
    if not candidates:
        return None
    candidates.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    return candidates[0]


def parse_srt_text(text: str) -> list[tuple[str, str]]:
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    cues: list[tuple[str, str]] = []
    for block in re.split(r"\n{2,}", text.strip()):
        lines = block.split("\n")
        time_index = None
        match = None
        for index, line in enumerate(lines):
            match = SRT_TIME.match(line)
            if match:
                time_index = index
                break
        if time_index is None or match is None:
            continue
        raw_text = " ".join(line.strip() for line in lines[time_index + 1:] if line.strip())
        raw_text = re.sub(r"<[^>]+>", "", raw_text)
        raw_text = re.sub(r"\{\\[^}]+\}", "", raw_text)
        raw_text = re.sub(r"\s+", " ", raw_text).strip()
        if not raw_text:
            continue
        if raw_text.startswith("WhisperJAV"):
            # WhisperJAV's optional technical signature is not a spoken lyric line.
            continue
        hours, minutes, seconds, millis = match.groups()
        total_ms = ((int(hours) * 60 + int(minutes)) * 60 + int(seconds)) * 1000 + int(millis.ljust(3, "0")[:3])
        lrc_minutes, remainder = divmod(total_ms, 60_000)
        lrc_seconds, lrc_ms = divmod(remainder, 1000)
        centis = lrc_ms // 10
        cues.append((f"[{lrc_minutes:02d}:{lrc_seconds:02d}.{centis:02d}]", raw_text))
    return cues


def _single_line(value: str) -> str:
    """Keep one timed subtitle per line while preserving the visible wording."""
    return re.sub(r"\s+", " ", str(value or "").replace("\ufeff", "")).strip()


def srt_to_lrc_text(text: str, title: str = "") -> str:
    cues = parse_srt_text(text)
    if not cues:
        raise ValueError("字幕里没有可转换的时间轴")
    # These are real timed subtitle lines, not invisible ID tags: LrcHud should
    # display both at the very beginning and include them in its lyric list.
    header = [f"[00:00.00]{LRC_CREDIT}"]
    clean_title = _single_line(title)
    if clean_title:
        header.append(f"[00:00.00]{clean_title}")
    return "\n".join(header + [timestamp + line for timestamp, line in cues]) + "\n"


def build_title_srt(titles: list[str]) -> str:
    """Build a tiny SRT so the existing provider/tone pipeline can translate titles."""
    blocks: list[str] = []
    for index, title in enumerate(titles, 1):
        start_ms = (index - 1) * 2000
        end_ms = start_ms + 1000

        def stamp(value: int) -> str:
            hours, remainder = divmod(value, 3_600_000)
            minutes, remainder = divmod(remainder, 60_000)
            seconds, millis = divmod(remainder, 1000)
            return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"

        blocks.append(f"{index}\n{stamp(start_ms)} --> {stamp(end_ms)}\n{_single_line(title)}\n")
    return "\n".join(blocks)


def translate_audio_titles(
    titles: list[str],
    translator: list[str],
    install: Path,
    logger: Logger,
    args: argparse.Namespace,
) -> list[str]:
    """Translate audio filename titles in one batch; keep originals on failure."""
    originals = [_single_line(title) for title in titles]
    if not originals:
        return []
    with tempfile.TemporaryDirectory(prefix="lrpress-titles-") as temp_dir:
        source = Path(temp_dir) / "audio-titles.srt"
        translated = Path(temp_dir) / "audio-titles-translated.srt"
        source.write_text(build_title_srt(originals), encoding="utf-8", newline="\n")
        command = translator + [
            "-i", str(source),
            "--provider", args.provider,
            "--target", args.target,
            "--source", "japanese",
            "--tone", args.tone,
            "-o", str(translated),
        ]
        if args.model:
            command += ["--model", args.model]
        logger.info(f"--- 翻译 {len(originals)} 个音频标题 ---")
        exit_code = run_child(command, install, logger)
        if exit_code != 0 or not translated.is_file():
            logger.info(f"[标题翻译失败] 退出码 {exit_code}；LRC 标题将保留音频原名。")
            return originals
        try:
            rows = parse_srt_text(translated.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as error:
            logger.info(f"[标题翻译失败] 无法读取译名：{error}；LRC 标题将保留音频原名。")
            return originals
    if len(rows) != len(originals):
        logger.info(f"[标题翻译失败] 返回 {len(rows)} 个标题，预期 {len(originals)} 个；LRC 标题将保留音频原名。")
        return originals
    result: list[str] = []
    for original, (_, translated_title) in zip(originals, rows):
        clean = _single_line(translated_title)
        result.append(clean or original)
    logger.info(f"[标题已翻译] {len(result)} 个音频标题会写入对应 LRC 的第二行。")
    return result


def lrc_path_for(work: Path, audio: Path) -> Path:
    """Put every LRC under <work>/字幕, mirroring nested audio folders."""
    return (work / LRC_FOLDER_NAME / audio.relative_to(work)).with_suffix(".lrc")


def count_lrc_lines(path: Path) -> int:
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return 0
    return len(re.findall(r"(?m)^\[\d{1,3}:\d{2}(?:[.:]\d{1,3})?\][^\r\n]+$", text))


def cleanup_item_intermediates(item: AudioItem, target: str, logger: Logger) -> int:
    """Remove the per-audio WhisperJAV/translation working files after its LRC is safe."""
    audio = item.audio
    stem = audio.stem.casefold()
    candidates: set[Path] = set()
    for path in (
        default_source_srt(audio),
        audio.with_name(f"{audio.stem}.ja.whisperjav.subtrans"),
        audio.with_name(f"{audio.stem}.ja.whisperjav.srt.subtrans"),
        audio.with_name(f"{audio.stem}.{target}.srt"),
    ):
        candidates.add(path)
    try:
        siblings = list(audio.parent.iterdir())
    except OSError as error:
        logger.info(f"[清理失败] 无法读取目录 {audio.parent}: {error}")
        return 0
    for path in siblings:
        if not path.is_file():
            continue
        low = path.name.casefold()
        if low.startswith(stem + ".") and low.endswith(".whisperjav.srt"):
            candidates.add(path)
        if low.startswith(stem + ".") and low.endswith(".subtrans"):
            candidates.add(path)
        if low.startswith(stem + ".lrc.bak_") or low == stem + ".lrc.tmp":
            candidates.add(path)
    removed = 0
    for path in candidates:
        if not path.is_file():
            continue
        try:
            path.unlink()
            removed += 1
            logger.info(f"[已删除中间文件] {path}")
        except OSError as error:
            logger.info(f"[清理失败] {path}: {error}")
    return removed


def cleanup_shared_intermediates(work: Path, logger: Logger) -> int:
    """Remove raw_subs and the run manifest once the whole work folder succeeded."""
    removed = 0
    try:
        raw_dirs = sorted((path for path in work.rglob("raw_subs") if path.is_dir()),
                          key=lambda path: len(path.parts), reverse=True)
    except OSError as error:
        logger.info(f"[清理失败] 无法扫描 raw_subs: {error}")
        raw_dirs = []
    for raw_dir in raw_dirs:
        if not raw_dir.is_dir():
            continue
        try:
            files = [path for path in raw_dir.rglob("*") if path.is_file()]
            for path in files:
                try:
                    path.unlink()
                    removed += 1
                    logger.info(f"[已删除中间文件] {path}")
                except OSError as error:
                    logger.info(f"[清理失败] {path}: {error}")
            directories = sorted((path for path in raw_dir.rglob("*") if path.is_dir()),
                                 key=lambda path: len(path.parts), reverse=True)
            for directory in directories:
                try:
                    directory.rmdir()
                except OSError:
                    pass
            raw_dir.rmdir()
        except OSError as error:
            logger.info(f"[清理失败] {raw_dir}: {error}")
    try:
        manifests = list(work.rglob("whisperjav_run.json"))
    except OSError:
        manifests = []
    for path in manifests:
        if not path.is_file():
            continue
        try:
            path.unlink()
            removed += 1
            logger.info(f"[已删除中间文件] {path}")
        except OSError as error:
            logger.info(f"[清理失败] {path}: {error}")
    return removed


def provider_key_status(provider: str) -> tuple[str | None, bool]:
    env_name = PROVIDER_ENV.get(provider)
    return env_name, bool(env_name and os.environ.get(env_name))


def main() -> int:
    configure_console()
    args = parse_args()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    logger: Logger | None = None
    report = {
        "startedAt": datetime.now().isoformat(timespec="seconds"),
        "mode": args.mode,
        "sensitivity": args.sensitivity,
        "provider": args.provider,
        "target": args.target,
        "tone": args.tone,
        "audio": [],
    }
    try:
        install = Path(args.install_dir).expanduser().resolve()
        env_name, key_present = provider_key_status(args.provider)

        if args.check_environment:
            print(f"安装目录: {install}")
            for path in (install / "Scripts" / "whisperjav.exe", install / "Scripts" / "whisperjav-translate.exe", install / "python.exe"):
                print(f"{'OK' if path.is_file() else 'MISSING'}  {path}")
            print(f"翻译服务: {args.provider}")
            print(f"API Key 环境变量: {env_name or '（此服务不需要 API Key）'}")
            print(f"环境变量已设置: {'是' if key_present else '否'}")
            return 0

        if not args.work_folder:
            print("错误：请提供作品文件夹路径。", file=sys.stderr)
            print("例如: pipeline.py \"D:\\ASMR\\某个作品\"", file=sys.stderr)
            return 2
        work = Path(args.work_folder).expanduser().resolve()
        if not work.is_dir():
            print(f"错误：作品文件夹不存在: {work}", file=sys.stderr)
            return 2
        if not (install / "python.exe").is_file():
            print(f"错误：找不到 WhisperJAV 安装目录: {install}", file=sys.stderr)
            return 2

        only_ext = {normalize_extension(value) for value in args.only_ext}
        files = discover_audio(work, only_ext)
        if not files:
            print("错误：文件夹里没有找到音频文件。", file=sys.stderr)
            return 1
        if args.dedupe_same_name:
            # The logger is created below; print the skipped lines to stdout as well.
            logger_placeholder = Logger(APP_ROOT / "logs" / f"pipeline_{timestamp}.log")
            files = dedupe_same_name(files, logger_placeholder)
            logger_placeholder.close()

        # Put logs outside the work folder so the app's SAF scan never sees them.
        logger = Logger(APP_ROOT / "logs" / f"pipeline_{timestamp}.log")
        pruned_logs = prune_old_logs(logger.path.parent)
        if pruned_logs:
            logger.info(f"[日志清理] 已删除最旧的 {pruned_logs} 个日志/报告文件（只保留最近 {LOG_KEEP_RUNS} 次运行）")
        report["workFolder"] = str(work)
        logger.info(f"作品文件夹: {work}")
        logger.info(f"WhisperJAV: {install}")
        logger.info(f"所选音频: {len(files)} 个")
        logger.info(f"模式={args.mode}  灵敏度={args.sensitivity}  翻译={('跳过' if args.skip_translate else args.provider)} -> {args.target}")
        logger.info(f"日志: {logger.path}")
        for path in files:
            logger.info(f"  - {path.relative_to(work)}")

        if args.list_only:
            return 0

        if not args.skip_translate:
            env_name, key_present = provider_key_status(args.provider)
            if env_name and not key_present:
                logger.info(f"[缺少 API Key] 请在运行前设置环境变量 {env_name}，或改用 --provider ollama。")
                logger.info("例如（当前 PowerShell 窗口）: $env:DEEPSEEK_API_KEY='你的key'")
                return 1
            if args.provider == "ollama":
                logger.info("[Ollama] 需要本机已安装 Ollama 且模型可用；没有时请改用 API 服务。")
        if args.skip_translate:
            logger.info("[只转写] 已跳过翻译，不会生成中文 SRT/LRC。")

        if not args.yes:
            answer = input("开始处理这些文件？ [Y/n] ").strip().lower()
            if answer not in ("", "y", "yes"):
                logger.info("已取消。")
                return 0

        whisperjav = cli_command(install, "whisperjav.exe")
        translator = cli_command(install, "whisperjav-translate.exe")

        items = [AudioItem(audio=path, lrc=lrc_path_for(work, path)) for path in files]
        report["audio"] = [{"audio": str(item.audio)} for item in items]

        (work / LRC_FOLDER_NAME).mkdir(parents=True, exist_ok=True)

        # Old versions wrote <audio>.lrc next to the audio. Move it into 字幕
        # so the finished folder has one clear home for subtitles.
        for item in items:
            legacy = item.audio.with_name(item.audio.stem + ".lrc")
            if item.lrc is None or legacy == item.lrc or not legacy.is_file():
                continue
            if not item.lrc.exists():
                item.lrc.parent.mkdir(parents=True, exist_ok=True)
                os.replace(legacy, item.lrc)
                logger.info(f"[迁移旧 LRC] {legacy} -> {item.lrc}")
            elif legacy.read_bytes() == item.lrc.read_bytes():
                legacy.unlink()
                logger.info(f"[删除旧位置重复 LRC] {legacy}")
            else:
                logger.info(f"[注意] 旧位置与新位置各有一份不同的 LRC，旧文件先保留: {legacy}")

        active_items: list[AudioItem] = []
        ready_items: list[AudioItem] = []
        for item in items:
            if item.lrc is not None and item.lrc.is_file() and not args.overwrite_lrc:
                item.lrc_ok = True
                item.transcribe_ok = True
                item.translate_ok = True
                ready_items.append(item)
                logger.info(f"[已有 LRC，跳过] {item.lrc}")
            else:
                active_items.append(item)

        if active_items and not args.skip_transcribe:
            transcribe_command = whisperjav + [str(item.audio) for item in active_items]
            transcribe_command += [
                "--mode", args.mode,
                "--sensitivity", args.sensitivity,
                "--language", "japanese",
                "--output-format", "srt",
                "--output-dir", "source",
                "--skip-existing",
                "--no-signature",
            ]
            if args.whisper_model:
                transcribe_command += ["--model", args.whisper_model]
            logger.info("=== 1/3 WhisperJAV 日文转写 ===")
            exit_code = run_child(transcribe_command, install, logger)
            logger.info(f"WhisperJAV 转写退出码: {exit_code}")
            if exit_code != 0:
                logger.info("转写没有正常结束；仍会检查已经生成的字幕并继续。")

        for item in active_items:
            item.source_srt = find_source_srt(item.audio)
            item.transcribe_ok = item.source_srt is not None
            if not item.transcribe_ok:
                item.error = "没有找到 WhisperJAV 生成的日文字幕"
                logger.info(f"[缺少原文字幕] {item.audio}")

        if args.skip_translate:
            report["audio"] = [describe_item(item) for item in items]
            write_report(report, logger)
            return 0 if all(item.transcribe_ok for item in items) else 1

        if active_items:
            logger.info("=== 2/3 WhisperJAV 日->中翻译 ===")
            for item in active_items:
                if item.source_srt is None:
                    continue
                translated = item.audio.with_name(f"{item.audio.stem}.{args.target}.srt")
                item.translated_srt = translated
                if translated.is_file() and not args.retranslate:
                    item.translate_ok = True
                    logger.info(f"[已有中文 SRT，跳过] {translated}")
                    continue
                command = translator + [
                    "-i", str(item.source_srt),
                    "--provider", args.provider,
                    "--target", args.target,
                    "--source", "japanese",
                    "--tone", args.tone,
                    "-o", str(translated),
                ]
                if args.model:
                    command += ["--model", args.model]
                logger.info(f"--- 翻译 {item.audio.name} ---")
                exit_code = run_child(command, install, logger)
                item.translate_ok = exit_code == 0 and translated.is_file()
                if not item.translate_ok:
                    item.error = f"翻译失败（退出码 {exit_code}）"
                    logger.info(f"[翻译失败] {item.audio.name}: {item.error}")

            headed_items = [
                item for item in active_items
                if item.translate_ok and item.translated_srt is not None and item.translated_srt.is_file()
            ]
            if headed_items:
                translated_titles = translate_audio_titles(
                    [item.audio.stem for item in headed_items], translator, install, logger, args
                )
                for item, translated_title in zip(headed_items, translated_titles):
                    item.translated_title = translated_title

            logger.info("=== 3/3 中文 SRT -> LRC ===")
            for item in active_items:
                if not item.translate_ok or item.translated_srt is None or not item.translated_srt.is_file():
                    continue
                lrc_path = item.lrc
                if lrc_path is None:
                    continue
                try:
                    lrc_text = srt_to_lrc_text(
                        item.translated_srt.read_text(encoding="utf-8-sig"),
                        title=item.translated_title or item.audio.stem,
                    )
                    if lrc_path.exists():
                        # With --overwrite-lrc the old copy is safe in logs, not
                        # beside the audio; the work folder stays clean.
                        backup = APP_ROOT / "logs" / "lrc_backups" / timestamp / lrc_path.relative_to(work)
                        backup.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(lrc_path, backup)
                        logger.info(f"[备份旧 LRC] {backup}")
                    lrc_path.parent.mkdir(parents=True, exist_ok=True)
                    temporary = lrc_path.with_name(lrc_path.name + ".tmp")
                    temporary.write_text(lrc_text, encoding="utf-8", newline="\n")
                    os.replace(temporary, lrc_path)
                    item.lrc_ok = True
                    logger.info(f"[LRC 已生成] {lrc_path}")
                except Exception as error:
                    item.error = f"LRC 转换失败: {error}"
                    logger.info(f"[LRC 转换失败] {lrc_path}: {error}")

        removed_files = 0
        for item in items:
            if item.lrc_ok and item.lrc is not None and item.lrc.is_file():
                removed_files += cleanup_item_intermediates(item, args.target, logger)

        failures = [item for item in items if not (item.lrc_ok and item.lrc is not None and item.lrc.is_file())]
        if not failures:
            removed_files += cleanup_shared_intermediates(work, logger)

        ready = len(items) - len(failures)
        line_count = sum(count_lrc_lines(item.lrc) for item in items if item.lrc is not None and item.lrc.is_file())
        new_count = sum(1 for item in active_items if item.lrc_ok)
        logger.info("")
        logger.info(
            f"汇总: 音频 {len(items)}；LRC 就绪 {ready}（新生成 {new_count}，已有 {len(ready_items)}）；"
            f"LRC 行数 {line_count}；已清理中间文件 {removed_files} 个"
        )
        report["audio"] = [describe_item(item) for item in items]
        report["lrcFolder"] = str(work / LRC_FOLDER_NAME)
        report["cleanedIntermediates"] = removed_files
        report["finishedAt"] = datetime.now().isoformat(timespec="seconds")
        write_report(report, logger)

        if failures:
            logger.info("未完成:")
            for item in failures:
                logger.info(f"  - {item.audio.name}: {item.error or '未生成中文 LRC'}")
            logger.info("失败项的中间文件已保留，便于排查；成功项的中间文件已清理。")
            return 1
        logger.info("全部完成。字幕已放入作品文件夹下的「字幕」文件夹；把作品文件夹导入幕读的“作品字幕夹”即可。")
        return 0
    finally:
        if logger is not None:
            logger.close()


def describe_item(item: AudioItem) -> dict:
    return {
        "audio": str(item.audio),
        "sourceSrt": str(item.source_srt) if item.source_srt else None,
        "translatedSrt": str(item.translated_srt) if item.translated_srt else None,
        "lrc": str(item.lrc) if item.lrc else None,
        "transcribeOk": item.transcribe_ok,
        "translateOk": item.translate_ok,
        "lrcOk": item.lrc_ok,
        "error": item.error,
    }


def write_report(report: dict, logger: Logger) -> None:
    path = logger.path.with_suffix(".report.json")
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(f"报告: {path}")


if __name__ == "__main__":
    raise SystemExit(main())
