# Third-Party Notices

LrcPress（幕读 · 字幕工坊）使用以下第三方组件、模型和服务。本仓库**不包含**它们的源码、二进制或模型权重；用户需要自行安装或由上游工具下载。

## WhisperJAV 1.10.4

- Project: <https://github.com/meizhong986/WhisperJAV>
- Author: meizhong986 and WhisperJAV contributors
- Copyright: (c) 2023 meizhong986
- License: MIT License (verified from the installed 1.10.4 package metadata on 2026-12-17)
- How this project uses it: invokes the user's installed `whisperjav.exe` and `whisperjav-translate.exe` command-line programs for local Japanese speech recognition and translation.

## Systran/faster-whisper-large-v2 (model weights)

- Model: <https://huggingface.co/Systran/faster-whisper-large-v2>
- License: MIT (verified from the model metadata on 2026-12-17)
- Upstream: converted from OpenAI Whisper's large-v2 weights; thanks to the OpenAI Whisper, faster-whisper and CTranslate2 authors.
- How this project uses it: downloaded by WhisperJAV into the user's local Hugging Face cache on first transcription; not redistributed here.

## OpenAI Whisper large-v2 (Fidelity mode model weights)

- Model: <https://huggingface.co/openai/whisper-large-v2>
- License: Apache-2.0 per the model card; OpenAI Whisper code is MIT
- How this project uses it: when Fidelity mode is selected, WhisperJAV's OpenAI Whisper backend downloads `large-v2.pt` (about 3.1 GB) to the user's `~/.cache/whisper/` on first use; not redistributed here.

## FireRedVAD (Fidelity mode default speech segmenter)

- Project: <https://github.com/FireRedTeam/FireRedVAD>
- Model: <https://huggingface.co/FireRedTeam/FireRedVAD>
- Author: FireRedTeam and contributors
- License: Apache-2.0 (verified from the model metadata on 2026-12-17)
- How this project uses it: WhisperJAV's Fidelity mode uses FireRedVAD to detect speech segments. On first use it downloads the `VAD` files (`model.pth.tar` and `cmvn.ark`, about 2.3 MB total) into the Hugging Face cache; not redistributed here.

## pywebview 6.2.1

- Project: <https://github.com/r0x0r/pywebview>
- Author: Roman Sirokov and contributors
- License: BSD-3-Clause
- How this project uses it: renders the local HTML/CSS/JS interface in a native Windows window. It is installed in the user's WhisperJAV Python environment and is not bundled in this repository.

## Other runtime dependencies and services

- WhisperJAV's installed environment includes PyTorch, torchaudio, CTranslate2, faster-whisper, FFmpeg and other libraries; they remain under their own licenses. See WhisperJAV's LICENSE and NOTICES files for details. They are supplied with the user's WhisperJAV installation, not with this repository.
- DeepSeek provides the optional cloud translation API used by the interface. It is a service, not software bundled with this project; use of that API is subject to DeepSeek's own terms.
- Microsoft Edge WebView2 Runtime is used indirectly by pywebview on Windows and is installed by the user if absent.

See [CREDITS.md](CREDITS.md) for acknowledgements and [README.md](README.md) for how these components are used. The project's own license is GPL-3.0-only; full text in [LICENSE](LICENSE).
