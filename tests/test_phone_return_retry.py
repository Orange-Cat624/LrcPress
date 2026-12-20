"""Regression tests for retryable phone return after processing has finished."""
import copy
import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import desktop_app
import phone_import


class PhoneReturnRetryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.original_root = desktop_app.ROOT
        desktop_app.ROOT = self.root
        desktop_app.PHONE_RETURN_RETRY_SECONDS = 0.05
        self.work = self.root / "imports" / "Hina ASMR"
        (self.work / "字幕").mkdir(parents=True)
        (self.work / "01.mp3").write_bytes(b"fake local working-copy audio")
        (self.work / "字幕" / "01.lrc").write_text("[00:00.00]测试字幕", encoding="utf-8")
        self.api = desktop_app.Api()
        self.pending = {
            "id": "pending-test", "attempts": 1, "lastError": "未发现 MTP 手机。",
            "target": {"method": "mtp", "segments": ["Phone", "内部存储", "ASMR", "Hina ASMR"],
                       "folder": str(self.work), "sourceLabel": "Phone"},
            "result": {"audio": 1, "lrcCount": 1, "lrcLines": 1, "lrcFolder": str(self.work / "字幕"),
                       "lrcPaths": [str(self.work / "字幕" / "01.lrc")], "phoneUpload": {"ok": False, "error": "未发现 MTP 手机。"}},
        }
        self.api._pending_return = copy.deepcopy(self.pending)
        self.api._state = {"state": "waiting_phone", "stage": 3, "result": copy.deepcopy(self.pending["result"]),
                           "stageTitle": "等待手机重新连接", "stageDetail": "", "returnRetrying": False}
        self.api._persist_pending_return()
        self.api._pending_return = None
        self.api._state = {"state": "idle", "stage": 1, "result": {}}

    def tearDown(self):
        self.api._return_cancel.set()
        self.api._return_wake.set()
        thread = self.api._return_thread
        if thread is not None:
            thread.join(timeout=1.0)
        desktop_app.ROOT = self.original_root
        self.temp.cleanup()

    def _wait_for(self, condition, timeout=3.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if condition():
                return True
            time.sleep(0.02)
        return condition()

    def test_waiting_is_restored_and_manual_retry_writes_back_then_cleans(self):
        calls = []

        def fake_upload(method, segments, local_root, progress, cancelled):
            calls.append((method, list(segments), Path(local_root)))
            if len(calls) == 1:
                raise phone_import.PhoneImportError("未发现 MTP 手机。")
            return 1

        with mock.patch.object(desktop_app.phone_import, "upload_lrc", side_effect=fake_upload):
            self.api._restore_pending_return()
            restored = self.api.get_run_state()
            self.assertEqual("waiting_phone", restored["state"])
            self.assertEqual(1, restored["result"]["lrcCount"])
            self.assertTrue((self.work / "字幕" / "01.lrc").exists())
            self.assertTrue(self._wait_for(lambda: len(calls) >= 1))
            # Failed automatic attempt keeps the full local copy and durable wait record.
            self.assertTrue(self._wait_for(lambda: self.api.get_run_state()["state"] == "waiting_phone" and len(calls) >= 1))
            self.assertTrue((self.work / "字幕" / "01.lrc").exists())
            self.assertTrue(self.api._pending_return_path.exists())
            # User reconnects and taps "立即重试回传".
            reply = self.api.retry_phone_return()
            self.assertTrue(reply["ok"])
            self.assertTrue(self._wait_for(lambda: self.api.get_run_state()["state"] == "done"))
            done = self.api.get_run_state()
            self.assertTrue(done["result"]["phoneUpload"]["ok"])
            self.assertEqual(1, done["result"]["phoneUpload"]["fileCount"])
            self.assertTrue(done["result"]["localCopyCleaned"])
            self.assertFalse(self.work.exists())
            self.assertFalse(self.api._pending_return_path.exists())
            self.assertEqual(str(self.work / "字幕"), str(calls[-1][2]))

    def test_local_copy_survives_when_user_keeps_it_on_computer(self):
        self.api._pending_return = copy.deepcopy(self.pending)
        self.api._state = {"state": "waiting_phone", "stage": 3, "result": copy.deepcopy(self.pending["result"])}
        reply = self.api.dismiss_phone_return()
        self.assertTrue(reply["ok"])
        self.assertEqual("idle", self.api.get_run_state()["state"])
        self.assertIsNone(self.api._pending_return)
        self.assertFalse(self.api._pending_return_path.exists())
        self.assertTrue((self.work / "字幕" / "01.lrc").exists())

    def test_successful_pipeline_with_missing_phone_enters_waiting_state(self):
        class FakeProcess:
            def __init__(self):
                self.stdout = io.StringIO("=== 3/3 LRC ===\n全部完成\n")

            def wait(self):
                return 0

            def poll(self):
                return 0

        self.api._run_return_target = copy.deepcopy(self.pending["target"])
        self.api._last_folder = self.work
        self.api._last_only_mp3 = False
        self.api._last_dedupe = False
        self.api._cancel_requested = False
        self.api._started_monotonic = time.monotonic()
        with mock.patch.object(desktop_app.subprocess, "Popen", return_value=FakeProcess()), \
             mock.patch.object(desktop_app.phone_import, "upload_lrc", side_effect=phone_import.PhoneImportError("未发现 MTP 手机。")):
            self.api._run_worker(["unused"], {})
        state = self.api.get_run_state()
        self.assertEqual("waiting_phone", state["state"])
        self.assertFalse(state["returnRetrying"])
        self.assertEqual("未发现 MTP 手机。", state["result"]["phoneUpload"]["error"])
        self.assertTrue(state["result"]["phoneUpload"]["retryable"])
        self.assertEqual(1, state["result"]["lrcCount"])
        self.assertTrue((self.work / "字幕" / "01.lrc").exists())
        self.assertTrue(self.api._pending_return_path.exists())
        saved = json.loads(self.api._pending_return_path.read_text(encoding="utf-8"))
        self.assertEqual(str(self.work), saved["target"]["folder"])
        self.assertEqual(["Phone", "内部存储", "ASMR", "Hina ASMR"], saved["target"]["segments"])


if __name__ == "__main__":
    unittest.main()
