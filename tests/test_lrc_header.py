"""Tests for the LrcPress provenance header and translated audio titles."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pipeline


class LrcHeaderTests(unittest.TestCase):
    SRT = (
        "1\n00:00:00,000 --> 00:00:01,250\nおはよう\n\n"
        "2\n00:00:01,300 --> 00:00:03,000\n今日も頑張ろう\n"
    )

    def test_credit_and_translated_title_are_timed_subtitle_lines_at_the_start(self):
        text = pipeline.srt_to_lrc_text(self.SRT, title="早安，今天也加油")
        lines = text.splitlines()
        self.assertEqual("[00:00.00]该字幕由LrcPress制作", lines[0])
        self.assertEqual("[00:00.00]早安，今天也加油", lines[1])
        self.assertEqual("[00:00.00]おはよう", lines[2])
        self.assertEqual("[00:01.30]今日も頑張ろう", lines[3])
        self.assertNotIn("[by:", text)
        self.assertNotIn("[ti:", text)
        self.assertEqual(4, len(lines))

    def test_count_lrc_lines_includes_the_two_visible_intro_lines(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "sample.lrc"
            path.write_text(pipeline.srt_to_lrc_text(self.SRT, title="标题"), encoding="utf-8")
            self.assertEqual(4, pipeline.count_lrc_lines(path))

    def test_visible_title_is_a_single_timed_line(self):
        text = pipeline.srt_to_lrc_text(self.SRT, title="  第一行\n第二行\t标题  ")
        lines = text.splitlines()
        self.assertEqual("[00:00.00]该字幕由LrcPress制作", lines[0])
        self.assertEqual("[00:00.00]第一行 第二行 标题", lines[1])
        self.assertTrue(lines[2].startswith("[00:00.00]"))

    def test_titles_are_translated_in_one_batch_with_the_same_provider_options(self):
        originals = ["01.『シャーレをお手伝い』", "02.『風紀委員会をお手伝い』"]
        translated = ["01.『帮夏莱的忙』", "02.『帮风纪委员会的忙』"]
        seen = []

        def fake_runner(command, install, logger):
            seen.append(command)
            source = Path(command[command.index("-i") + 1])
            output = Path(command[command.index("-o") + 1])
            rows = pipeline.parse_srt_text(source.read_text(encoding="utf-8"))
            self.assertEqual(originals, [row[1] for row in rows])
            output.write_text(pipeline.build_title_srt(translated), encoding="utf-8")
            return 0

        with tempfile.TemporaryDirectory() as temp:
            logger = pipeline.Logger(Path(temp) / "titles.log")
            try:
                args = SimpleNamespace(provider="deepseek", target="chinese", tone="standard", model="deepseek-flash")
                with mock.patch.object(pipeline, "run_child", side_effect=fake_runner):
                    result = pipeline.translate_audio_titles(originals, ["translator.exe"], Path(temp), logger, args)
            finally:
                logger.close()
            self.assertEqual(translated, result)
        self.assertEqual(1, len(seen))
        command = seen[0]
        self.assertIn("--provider", command)
        self.assertIn("deepseek", command)
        self.assertIn("--tone", command)
        self.assertIn("standard", command)
        self.assertIn("--model", command)
        self.assertIn("deepseek-flash", command)
        self.assertFalse(Path(command[command.index("-i") + 1]).exists())

    def test_title_translation_fallback_keeps_audio_titles_on_failure(self):
        originals = ["01.タイトル", "02.別のタイトル"]
        with tempfile.TemporaryDirectory() as temp:
            logger = pipeline.Logger(Path(temp) / "titles.log")
            try:
                args = SimpleNamespace(provider="deepseek", target="chinese", tone="standard", model=None)
                with mock.patch.object(pipeline, "run_child", return_value=1):
                    result = pipeline.translate_audio_titles(originals, ["translator.exe"], Path(temp), logger, args)
            finally:
                logger.close()
        self.assertEqual(originals, result)


if __name__ == "__main__":
    unittest.main()
