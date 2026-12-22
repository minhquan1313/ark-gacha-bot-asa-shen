import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

from source.utility import local_player


class InputSettingsCacheTests(unittest.TestCase):
    def setUp(self):
        self.cache_patch = patch.object(local_player, "_input_settings_cache", {})
        self.cache_patch.start()
        self.addCleanup(self.cache_patch.stop)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.input_path = self.root / "Input.ini"
        self.input_path.write_text(
            'ActionMappings=(ActionName="Use",Key=E)\n'
            'ActionMappings=(ActionName="Use",Key=F)\n'
            'ActionMappings=(ActionName="Run",bShift=False,Key=LeftShift)\n'
            'ConsoleKeys=Tilde\n'
            'ConsoleKeys=Tab\n',
            encoding="utf-8",
        )

    def test_all_bindings_load_in_one_read(self):
        """Different actions and repeated transitions share one file read."""
        with patch("builtins.open", wraps=open) as read:
            self.assertEqual(local_player.get_input_settings("Use", self.input_path), "E")
            self.assertEqual(local_player.get_input_settings("Use", self.input_path), "E")
            self.assertEqual(local_player.get_input_settings("Run", self.input_path), "LeftShift")
            self.assertEqual(local_player.get_input_settings("ConsoleKeys", self.input_path), "Tilde")
            self.assertEqual(local_player.get_input_settings("use", self.input_path), "use")
            self.assertEqual(local_player.get_input_settings("Unknown", self.input_path), "Unknown")
        read.assert_called_once()

    def test_cached_lookup_does_not_touch_file_after_changes(self):
        """Edits and removal leave the first successful snapshot intact."""
        self.assertEqual(local_player.get_input_settings("Use", self.input_path), "E")
        self.input_path.write_text('ActionMappings=(ActionName="Use",Key=F)\n', encoding="utf-8")
        with patch("builtins.open") as read, patch.object(os.path, "exists") as exists, patch.object(os, "stat") as stat:
            self.assertEqual(local_player.get_input_settings("Use", self.input_path), "E")
        read.assert_not_called()
        exists.assert_not_called()
        stat.assert_not_called()
        self.input_path.unlink()
        self.assertEqual(local_player.get_input_settings("Use", self.input_path), "E")

    def test_empty_file_is_cached(self):
        """An empty snapshot is successful and does not trigger another read."""
        self.input_path.write_text("", encoding="utf-8")
        with patch("builtins.open", wraps=open) as read:
            self.assertEqual(local_player.get_input_settings("Use", self.input_path), "Use")
            self.assertEqual(local_player.get_input_settings("ConsoleKeys", self.input_path), "ConsoleKeys")
        read.assert_called_once()

    def test_default_and_explicit_paths_share_cache(self):
        """Running-game and equivalent explicit paths identify one snapshot."""
        game_input = self.root / "ShooterGame" / "Saved" / "Config" / "Windows" / "input.ini"
        game_input.parent.mkdir(parents=True)
        game_input.write_text('ActionMappings=(ActionName="Use",Key=E)\n', encoding="utf-8")
        relative_path = game_input.relative_to(self.root)
        with (
            patch.object(local_player, "get_base_path", return_value=self.root),
            chdir(self.root),
            patch("builtins.open", wraps=open) as read,
        ):
            self.assertEqual(local_player.get_input_settings("Use"), "E")
            self.assertEqual(local_player.get_input_settings("Use", relative_path), "E")
            self.assertEqual(local_player.get_input_settings("Use", game_input), "E")
        read.assert_called_once()

    def test_separate_files_have_separate_snapshots(self):
        """Loading a second file does not reuse the first file's bindings."""
        other_path = self.root / "Other.ini"
        other_path.write_text('ActionMappings=(ActionName="Use",Key=F)\n', encoding="utf-8")
        with patch("builtins.open", wraps=open) as read:
            self.assertEqual(local_player.get_input_settings("Use", self.input_path), "E")
            self.assertEqual(local_player.get_input_settings("Use", other_path), "F")
            self.assertEqual(local_player.get_input_settings("Use", self.input_path), "E")
        self.assertEqual(read.call_count, 2)

    def test_missing_file_can_be_retried(self):
        """A file missing during startup can be loaded after it appears."""
        self.input_path.unlink()
        with self.assertRaises(FileNotFoundError):
            local_player.get_input_settings("Use", self.input_path)
        self.input_path.write_text('ActionMappings=(ActionName="Use",Key=F)\n', encoding="utf-8")
        self.assertEqual(local_player.get_input_settings("Use", self.input_path), "F")

    def test_read_error_can_be_retried(self):
        """An unsuccessful read never publishes a cache entry."""
        with patch("builtins.open", side_effect=PermissionError("File unavailable")):
            with self.assertRaises(PermissionError):
                local_player.get_input_settings("Use", self.input_path)
        self.assertEqual(local_player.get_input_settings("Use", self.input_path), "E")

    def test_concurrent_first_lookups_read_once(self):
        """Simultaneous callers receive bindings from one initialized snapshot."""
        barrier = threading.Barrier(8)

        def resolve(action: str):
            """Start each lookup together to exercise cache initialization."""
            barrier.wait(timeout=5)
            return local_player.get_input_settings(action, self.input_path)

        with patch("builtins.open", wraps=open) as read, ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(resolve, ["Use", "Run"] * 4))
        self.assertEqual(results, ["E", "LeftShift"] * 4)
        read.assert_called_once()


if __name__ == "__main__":
    unittest.main()
