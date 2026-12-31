# 致谢 / Credits

「LrcPress · 幕读字幕工坊」由 LrcHud 项目维护。它不是从零开始的孤立工作，特别感谢下面这些项目、作者和社区。

## WhisperJAV — meizhong986

- 项目：[meizhong986/WhisperJAV](https://github.com/meizhong986/WhisperJAV)
- 作者：**meizhong986** 及 WhisperJAV 贡献者
- 许可：MIT License，Copyright (c) 2023 meizhong986
- 使用方式：本工具在运行时调用**用户自行安装的** WhisperJAV 命令行程序完成日语听写与日译中翻译。本仓库不包含 WhisperJAV 源码、安装包或模型权重。

特别感谢 WhisperJAV 的作者 **meizhong986**。它的本地日语听写、日译中 CLI、balanced / fidelity 流程和长时间音频的场景处理，让这个桌面伴侣的大部分繁重工作无需重写。谢谢把这个项目开源出来。

## faster-whisper-large-v2 — Systran

- 模型：[Systran/faster-whisper-large-v2](https://huggingface.co/Systran/faster-whisper-large-v2)
- 许可：MIT（2026-12-17 查看模型卡与 Hugging Face API 的 `cardData.license`）
- 上游：OpenAI Whisper 的 large-v2 权重；在此感谢 OpenAI Whisper 的作者和 faster-whisper / CTranslate2 的维护者。
- 使用方式：首次听写时由 WhisperJAV 下载到用户本机的 Hugging Face 缓存，不随本仓库分发。

## OpenAI Whisper large-v2（Fidelity 听写）

- 模型：[openai/whisper-large-v2](https://huggingface.co/openai/whisper-large-v2)
- 许可：模型卡标注 Apache-2.0；OpenAI Whisper 代码为 MIT
- 使用方式：Fidelity 模式通过 WhisperJAV 的 OpenAI Whisper 实现把 `large-v2.pt`（约 3.1GB）下载到用户的 `~/.cache/whisper/`，不随本仓库分发。
- 感谢 OpenAI Whisper 的作者与贡献者。

## FireRedVAD

- 项目：[FireRedTeam/FireRedVAD](https://github.com/FireRedTeam/FireRedVAD) · [模型](https://huggingface.co/FireRedTeam/FireRedVAD)
- 作者：FireRedTeam 及贡献者
- 许可：Apache-2.0
- 使用方式：Fidelity 模式默认的语音活动检测／语音切分器；首次由 WhisperJAV 下载约 2.3MB 的 `VAD` 文件，不随本仓库分发。
- 感谢 FireRedTeam 开源这个轻量多语言 VAD 模型。

## pywebview

- 项目：[r0x0r/pywebview](https://github.com/r0x0r/pywebview)
- 作者：Roman Sirokov 及贡献者
- 许可：BSD-3-Clause
- 使用方式：本工具的桌面窗口（`desktop_app.py` + `ui/`）通过已安装的 pywebview 加载本地 HTML。pywebview 不随本仓库分发。

## DeepSeek

- 服务：[DeepSeek](https://www.deepseek.com/)
- 使用方式：可选的云端翻译服务。WhisperJAV 把转写后的**文字**翻译成中文时调用 DeepSeek API；音频不离开本机。DeepSeek 不是打包进本工具的软件，使用其 API 需遵守 DeepSeek 自己的服务条款并自备 API Key。

## 社区贡献者

- [@laok775](https://github.com/laok775)：提交同目录去重修复和回归测试，帮助多碟、多目录作品保留各自的章节字幕。
- [@imqiuwan](https://github.com/imqiuwan)：复现多碟同名文件被误去重的问题，并提出按父目录分组的建议。

## 其他

- 感谢 WhisperJAV 依赖树中的 PyTorch、torchaudio、CTranslate2、faster-whisper、FFmpeg 等开源项目；它们由 WhisperJAV 的安装环境提供，本仓库不单独分发。
- 界面设计过程中参考了开源设计技能 **impeccable** 与 **design-taste-frontend（taste-skill）** 的方法；没有复制它们的代码到本工具中。

本项目与上述项目、作者或公司没有官方关联，也不表示它们对本项目背书。各依赖仍分别遵循自己的许可证；本项目自身采用 GPL-3.0-only，详见 [LICENSE](LICENSE) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
