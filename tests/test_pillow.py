"""Exercise the pantheme entry point without changing desktop settings or using the network."""
import builtins
import contextlib
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.request
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BRANCH = "https://api.github.com/repos/omacom/omarchy/contents/themes"


class PillowTests(unittest.TestCase):
    def run_theme(self, filenames=(), lang="C"):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            theme = home / ".local/share/tema/mine"
            theme.mkdir(parents=True)
            shutil.copyfile(ROOT / "temas/matrix/colors.toml", theme / "colors.toml")
            walls = home / "wallpapers"
            index = [{"name": f, "download_url": f"https://example.test/{f}"} for f in filenames]
            fixtures = {
                BRANCH: b"[]",
                f"{BRANCH}/mine/backgrounds": json.dumps(index).encode(),
                **{f"https://example.test/{f}": b"fake wallpaper" for f in filenames},
            }
            import_original = builtins.__import__

            def import_without_pillow(name, *args, **kwargs):
                if name == "PIL":
                    raise ModuleNotFoundError("No module named 'PIL'", name="PIL")
                return import_original(name, *args, **kwargs)

            def open_fixture(request, **_kwargs):
                return io.BytesIO(fixtures[request.full_url])

            stdout = io.StringIO()
            error = None
            with (
                patch.dict(os.environ, {"HOME": tmp, "LC_ALL": lang, "PANTHEME_WALLPAPERS": str(walls)}, clear=True),
                patch.object(sys, "argv", ["pantheme", "mine"]),
                patch.object(builtins, "__import__", side_effect=import_without_pillow),
                patch.object(urllib.request, "urlopen", side_effect=open_fixture) as urlopen,
                patch.object(subprocess, "run"),
                patch.object(os, "kill"),
                contextlib.redirect_stdout(stdout),
            ):
                try:
                    runpy.run_path(str(ROOT / "bin/pantheme"), run_name="__main__")
                except SystemExit as exc:
                    error = exc.code
            saved = sorted(f.name for f in (walls / "mine").iterdir())
            requested = [call.args[0].full_url for call in urlopen.call_args_list]
            return error, stdout.getvalue(), saved, requested

    def test_no_wallpaper_does_not_require_pillow(self):
        error, output, saved, _ = self.run_theme()
        self.assertIsNone(error)
        self.assertIn("Theme mine applied", output)
        self.assertEqual(saved, [])

    def test_jpg_download_does_not_require_pillow(self):
        error, output, saved, _ = self.run_theme(["background.jpg"])
        self.assertIsNone(error)
        self.assertIn("wallpaper background.jpg", output)
        self.assertEqual(saved, ["background.jpg"])

    def test_conversion_requires_pillow_with_localized_message(self):
        for lang, expected in (
            ("C", "requires Pillow"),
            ("es_AR.UTF-8", "requiere Pillow"),
        ):
            with self.subTest(lang=lang):
                error, output, saved, requested = self.run_theme(["background.png"], lang=lang)
                self.assertIn(expected, error)
                self.assertIn("sudo apt install python3-pil", error)
                self.assertNotIn("mine applied", output)
                self.assertEqual(saved, [])
                self.assertNotIn("https://example.test/background.png", requested)
