"""Verify the lazygit renderer and its Stow installation without modifying HOME."""

import os
from pathlib import Path
import re
import runpy
import shlex
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
WRAPPER = REPO / "lazygit/.local/bin/difft-highlight"
highlight = runpy.run_path(str(WRAPPER))["highlight"]
SGR = re.compile(rb"\x1b\[[0-9;]*m")


class HighlightTests(unittest.TestCase):
    def test_changed_tokens_get_backgrounds_and_resets(self):
        self.assertEqual(
            highlight(b"\x1b[91mold\x1b[0m plain", "dark"),
            b"\x1b[39;48;2;112;35;48mold\x1b[0m plain",
        )
        self.assertEqual(
            highlight(b"\x1b[32;1mnew\x1b[39m plain", "light"),
            b"\x1b[39;48;2;166;232;182;1mnew\x1b[39;49m plain",
        )

    def test_other_colors_and_extended_color_arguments_pass_through(self):
        data = b"\x1b[35mstring\x1b[0m \x1b[38;2;31;32;91mRGB\x1b[0m"
        self.assertEqual(highlight(data, "dark"), data)


class RendererIntegrationTests(unittest.TestCase):
    def setUp(self):
        if not shutil.which("difft"):
            self.skipTest("requires difftastic")
        self.temp = tempfile.TemporaryDirectory(prefix="lazygit test ")
        self.addCleanup(self.temp.cleanup)
        self.old = Path(self.temp.name) / "old.py"
        self.new = Path(self.temp.name) / "new.py"
        self.old.write_text('# unchanged comment\nx = "same"\ny = 1\n')
        self.new.write_text('# unchanged comment\nx = "same"\ny = 2\nadded = True\n')

    def run_diff(self, executable, *args):
        return subprocess.run(
            [str(executable), *map(str, args)], capture_output=True, check=False
        )

    def test_both_themes_preserve_text_and_layout(self):
        for theme in ("dark", "light"):
            with self.subTest(theme=theme):
                args = [
                    "--color=always", "--syntax-highlight=off", "--width=100",
                    "--background=" + theme, "--display=side-by-side-show-both",
                    self.old, self.new,
                ]
                original = self.run_diff("difft", *args)
                actual = self.run_diff(WRAPPER, *args)
                self.assertEqual(actual.returncode, 0, actual.stderr)
                self.assertEqual(SGR.sub(b"", actual.stdout), SGR.sub(b"", original.stdout))
                self.assertIn(b"48;2;", actual.stdout)
                self.assertNotRegex(actual.stdout, rb"\x1b\[(?:31|32|91|92)(?:;|m)")
                self.assertIn(b'# unchanged comment', actual.stdout)
                self.assertIn(b'x = "same"', actual.stdout)

    def test_git_external_diff_interface(self):
        result = self.run_diff(
            WRAPPER, "--color=always", "--syntax-highlight=off",
            "sample.py", self.old, "0" * 40, "100644",
            self.new, "0" * 40, "100644",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"48;2;", result.stdout)

    def test_no_color_and_exit_statuses(self):
        result = self.run_diff(WRAPPER, "--color=never", self.old, self.new)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(b"\x1b[", result.stdout)
        result = self.run_diff(WRAPPER, "--exit-code", self.old, self.new)
        self.assertEqual(result.returncode, 1)
        result = self.run_diff(WRAPPER, self.old, self.new.parent / "missing.py")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(result.stderr)

    def test_stow_installs_one_config_and_executable_renderer(self):
        if not shutil.which("stow"):
            self.skipTest("requires GNU Stow")
        home = Path(self.temp.name) / "home"
        home.mkdir()
        subprocess.run(
            ["stow", "--no-folding", "--dir", str(REPO), "--target", str(home), "lazygit"],
            capture_output=True, check=True,
        )
        canonical = home / ".config/lazygit/config.yml"
        mac = home / "Library/Application Support/lazygit/config.yml"
        self.assertEqual(mac.resolve(strict=True), canonical.resolve(strict=True))
        executable = home / ".local/bin/difft-highlight"
        self.assertTrue(os.access(executable, os.X_OK))
        command = next(
            line.split("command: ", 1)[1] for line in mac.read_text().splitlines()
            if "command:" in line and "difft-highlight" in line
        ).replace("{{colorScheme}}", "dark").replace("{{diffContext}}", "3")
        env = dict(os.environ, PATH=str(executable.parent) + os.pathsep + os.environ["PATH"])
        result = subprocess.run(
            shlex.split(command) + [str(self.old), str(self.new)],
            env=env, capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"48;2;112;35;48m1", result.stdout)
        self.assertIn(b"48;2;25;92;49m2", result.stdout)
        self.assertNotIn(b"\x1b[95m", result.stdout)
        self.assertNotIn(b"\x1b[35m", result.stdout)


if __name__ == "__main__":
    unittest.main()
