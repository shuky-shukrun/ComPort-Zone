"""Runtime discovery and release checks without installing or launching Tera Term."""

import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from ComPort_Zone import ttl
from scripts import check_ttl_bundle


class RuntimeLookupTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.app = self.root / "portable with spaces" / "app"
        self.local = self.root / "local" / "ComPortZone" / "runtimes" / ttl.RUNTIME_FOLDER
        self.bundle = self.app / "runtimes" / ttl.RUNTIME_FOLDER
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(self.root / "local"), CPZ_TTL_RUNTIME=""))
        self.enterContext(patch.object(sys, "executable", str(self.app / "ComPort Zone.exe")))
        self.enterContext(patch.object(sys, "frozen", True, create=True))
        self.enterContext(patch.object(sys, "platform", "win32"))

    def test_override_then_bundle_then_per_user_runtime(self):
        self.local.mkdir(parents=True)
        self.assertEqual(ttl.runtime_directory(), self.local)
        self.bundle.mkdir(parents=True)
        self.assertEqual(ttl.runtime_directory(), self.bundle)
        os.environ["CPZ_TTL_RUNTIME"] = str(self.root / "custom")
        self.assertEqual(ttl.runtime_directory(), self.root / "custom")
        with self.assertRaisesRegex(ttl.MacroError, "CPZ_TTL_RUNTIME"):
            ttl.runtime_executable()

    def test_source_runs_ignore_folders_beside_python(self):
        self.bundle.mkdir(parents=True)
        with patch.object(sys, "frozen", False):
            self.assertEqual(ttl.runtime_directory(), self.local)
            with self.assertRaisesRegex(ttl.MacroError, "install_ttl_runtime"):
                ttl.runtime_executable()

    def test_missing_or_corrupt_bundle_reports_repair_and_never_masks_corruption(self):
        with self.assertRaisesRegex(ttl.MacroError, "portable ZIP"):
            ttl.runtime_executable()
        self.bundle.mkdir(parents=True)
        self.local.mkdir(parents=True)
        with patch.dict(ttl.RUNTIME_HASHES, {name: hashlib.sha256(name.encode()).hexdigest()
                                           for name in ttl.RUNTIME_HASHES}):
            for directory in (self.bundle, self.local):
                for name in ttl.RUNTIME_HASHES:
                    (directory / name).write_bytes(name.encode())
            self.assertEqual(ttl.runtime_executable(), self.bundle / "ttpmacro.exe")
            (self.bundle / "ttpcmn.dll").write_bytes(b"corrupt")
            with self.assertRaisesRegex(ttl.MacroError, "ttpcmn.dll"):
                ttl.runtime_executable()
            (self.bundle / "ttermpro.exe").touch()
            with self.assertRaisesRegex(ttl.MacroError, "isolated"):
                ttl.runtime_executable()


class PackageContentsTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.relative = Path("app") / "runtimes" / ttl.RUNTIME_FOLDER
        names = {"ttpmacro.exe", "ttpcmn.dll", "portable.ini", "teraterm.chm", "license.txt"}
        self.assertEqual(set(check_ttl_bundle.EXPECTED), names)
        self.contents = {name: name.encode() for name in names}
        hashes = {name: hashlib.sha256(data).hexdigest() for name, data in self.contents.items()}
        self.enterContext(patch.dict(check_ttl_bundle.EXPECTED, hashes))

    def test_publish_and_installed_tree_require_all_five_original_files(self):
        directory = self.root / self.relative
        directory.mkdir(parents=True)
        for name, data in self.contents.items():
            (directory / name).write_bytes(data)
        check_ttl_bundle.check_bundle(self.root)
        for name, data in self.contents.items():
            with self.subTest(name=name):
                (directory / name).unlink()
                with self.assertRaisesRegex(ValueError, name):
                    check_ttl_bundle.check_bundle(self.root)
                (directory / name).write_bytes(data)
        (directory / "ttermpro.exe").touch()
        with self.assertRaisesRegex(ValueError, "ttermpro.exe"):
            check_ttl_bundle.check_bundle(self.root)

    def test_zip_checks_paths_and_contents_with_windows_or_posix_separators(self):
        package = self.root / "release.zip"
        for separator in ("\\", "/"):
            with self.subTest(separator=separator):
                with ZipFile(package, "w") as archive:
                    for name, data in self.contents.items():
                        archive.writestr(separator.join((*self.relative.parts, name)), data)
                check_ttl_bundle.check_bundle(package)
        with ZipFile(package, "w") as archive:
            for name, data in self.contents.items():
                archive.writestr((self.relative / name).as_posix(), b"changed" if name == "license.txt" else data)
        with self.assertRaisesRegex(ValueError, "license.txt"):
            check_ttl_bundle.check_bundle(package)
