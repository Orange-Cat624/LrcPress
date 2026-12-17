# SPDX-License-Identifier: GPL-3.0-only
"""Fetch the Hugging Face weights needed by LrcPress.

Run this with the WhisperJAV environment's python.exe.  The Windows installer
also calls it, but it can be run manually if a download was interrupted.
"""
from __future__ import annotations

import argparse
import os
import sys

from huggingface_hub import snapshot_download


def main() -> int:
    parser = argparse.ArgumentParser(description="Download LrcPress Hugging Face models")
    parser.add_argument("--skip-fidelity", action="store_true",
                        help="only download the Balanced faster-whisper model")
    args = parser.parse_args()

    tasks = [
        ("Systran/faster-whisper-large-v2", None,
         "Balanced / faster-whisper large-v2 (about 3.1 GB)"),
    ]
    if not args.skip_fidelity:
        tasks.append(("FireRedTeam/FireRedVAD", ["VAD/*"],
                      "Fidelity / FireRedVAD speech detector (about 2.3 MB)"))

    endpoint = os.environ.get("HF_ENDPOINT") or "https://huggingface.co"
    print(f"[models] endpoint: {endpoint}", flush=True)
    for repo_id, allow_patterns, label in tasks:
        print(f"[models] {label}: {repo_id}", flush=True)
        kwargs = {"repo_id": repo_id}
        if allow_patterns:
            kwargs["allow_patterns"] = allow_patterns
        try:
            cached = snapshot_download(local_files_only=True, **kwargs)
            print(f"[models] already cached: {cached}", flush=True)
            continue
        except Exception:
            pass
        try:
            path = snapshot_download(**kwargs)
        except Exception as error:
            print(f"[models] FAILED: {repo_id}: {error}", file=sys.stderr, flush=True)
            return 1
        print(f"[models] downloaded: {path}", flush=True)
    print("[models] Hugging Face downloads complete.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
