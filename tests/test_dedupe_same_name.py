import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pipeline


class DedupeSameNameTests(unittest.TestCase):
    def test_same_stem_on_different_discs_keeps_both_outputs(self):
        tracks = [Path("CD2/01.wav"), Path("CD1/01.wav")]
        logger = mock.Mock()
        self.assertEqual(pipeline.dedupe_same_name(tracks, logger), [tracks[1], tracks[0]])
        logger.info.assert_not_called()

    def test_same_directory_still_prefers_mp3_and_ignores_case(self):
        wav = Path("CD1/Part.01.wav")
        mp3 = Path("CD1/part.01.MP3")
        logger = mock.Mock()
        self.assertEqual(pipeline.dedupe_same_name([wav, mp3], logger), [mp3])
        logger.info.assert_called_once()


class DesktopCountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Avoid webview, GPU detection and the phone recovery started by Api.__init__.
        with mock.patch.dict(sys.modules, {"webview": mock.Mock()}), \
                mock.patch("subprocess.check_output", return_value=""):
            from desktop_app import Api
        cls.api = Api.__new__(Api)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        files = [self.folder / name for name in ("CD1/01.mp3", "CD1/01.wav", "CD2/01.wav")]
        discovery = mock.patch.object(pipeline, "discover_audio", return_value=files)
        discovery.start()
        self.addCleanup(discovery.stop)

    def test_preview_counts_files_and_chapters_separately(self):
        preview = self.api.scan_folder(str(self.folder))
        self.assertEqual(preview["audioCount"], 3)
        self.assertEqual(preview["stemCount"], 2)

    def test_results_keep_both_discs_and_respect_the_toggle(self):
        with mock.patch.object(Path, "exists", return_value=True), \
                mock.patch.object(pipeline, "count_lrc_lines", return_value=0):
            result = self.api._compute_result_counts(self.folder, only_mp3=False, dedupe=True)
        self.assertEqual(result["audio"], 2)
        self.assertEqual(result["lrcCount"], 2)
        self.assertCountEqual(result["lrcPaths"], [
            str(self.folder / "字幕" / "CD1" / "01.lrc"),
            str(self.folder / "字幕" / "CD2" / "01.lrc"),
        ])
        unfiltered = self.api._compute_result_counts(self.folder, only_mp3=False, dedupe=False)
        self.assertEqual(unfiltered["audio"], 3)


if __name__ == "__main__":
    unittest.main()
