import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import pentad_storage as storage


class StorageTest(unittest.TestCase):
    def test_shared_full_and_removed_volumes(self):
        lines = [f"1 0 0:1 / {target} rw - btrfs {device} rw"
                 for target, device in [("/", "/dev/a"), ("/home", "/dev/a"),
                                        ("/mnt/b", "/dev/b"), ("/proc", "proc")]]
        full = os.statvfs_result((1, 1, 10, 1, 0, 0, 0, 0, 0, 0))
        with patch.object(os, "statvfs", side_effect=[full, OSError(), full, full]):
            volumes, boundaries = storage.mounts(lines, "/home/user")
            self.assertEqual(volumes, [dict(name="/ · /home", total=10, used=9, free=0)])
            self.assertIn("/mnt/b", boundaries)
            self.assertEqual(len(storage.mounts(lines, "/home/user")[0]), 2)

    def test_empty_nested_link_and_mount(self):
        with tempfile.TemporaryDirectory() as home:
            self.assertEqual(storage.scan(home, set()), dict(partial=False, folders=[]))
            folder = Path(home, "a #")
            folder.mkdir()
            file = folder / "data"
            file.write_bytes(b"x" * 8192)
            (folder / "copy").hardlink_to(file)
            (folder / "loop").symlink_to(home)
            excluded = Path(home, "mounted")
            excluded.mkdir()
            rows = storage.scan(home, {str(excluded)})["folders"]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["size"], file.stat().st_blocks * 512)
            self.assertTrue(rows[0]["url"].endswith("a%20%23"))
            with patch.object(os, "fwalk", return_value=[(home, [], ["gone"], -1)]):
                self.assertTrue(storage.scan(home, set())["partial"])
        with self.assertRaises(FileNotFoundError):
            storage.scan(home, set())

    def test_cache_review_rejects_changes_and_unsafe_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            cache = home / ".cache/thumbnails"
            cache.mkdir(parents=True)
            file = cache / "preview"
            file.write_bytes(b"abc")
            request = dict(action="clean", source=".cache/thumbnails")
            review = storage.plan(home, request, set(), [])
            self.assertTrue(file.exists())
            file.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                storage.execute(home, review, set(), [])
            for unsafe in ("..", ".cache", "/"):
                with self.assertRaises(ValueError):
                    storage.plan(home, dict(request, source=unsafe), set(), [])
            storage.execute(home, storage.plan(home, request, set(), []), set(), [])
            self.assertFalse(cache.exists())

    def test_move_with_verification_and_recovery(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / "user"
            folder = home / "example"
            folder.mkdir(parents=True)
            file = folder / "data"
            file.write_bytes(b"abc")
            # A second temporary directory stands in for another mount.
            target = Path(directory) / "disk"
            target.mkdir()
            request = dict(action="move", source="example", target=str(target), device="other")
            volumes = [dict(path=str(target), device="other", free=1000)]
            with self.assertRaises(ValueError):
                storage.plan(home, request, {str(folder / "nested")}, volumes)
            link = folder / "loop"
            link.symlink_to(folder)
            with self.assertRaises(ValueError):
                storage.plan(home, request, set(), volumes)
            link.unlink()
            reviewed = storage.plan(home, request, set(), volumes)
            with self.assertRaises(ValueError):
                storage.execute(home, reviewed, set(), [])
            with patch.object(storage, "file_hash", side_effect=[b"a", b"b"]):
                with self.assertRaises(ValueError):
                    storage.execute(home, reviewed, set(), volumes)
            self.assertEqual(file.read_bytes(), b"abc")
            self.assertFalse((target / "example").exists())
            with patch.object(storage, "plan", return_value=reviewed):
                reviewed["device"] = str(target.stat().st_dev)
                storage.execute(home, reviewed, set(), volumes)
            self.assertTrue(folder.is_symlink())
            self.assertEqual(file.read_bytes(), b"abc")
            self.assertTrue(folder.samefile(target / "example"))

    def test_scan_files_and_caches(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory, ".cache", "thumbnails")
            cache.mkdir(parents=True)
            (cache / "preview").write_bytes(b"x" * 8192)
            result = storage.scan(directory, set(), True)
            self.assertEqual(result["caches"][0]["name"], ".cache/thumbnails")
            self.assertEqual(result["files"][0]["name"], ".cache/thumbnails/preview")
