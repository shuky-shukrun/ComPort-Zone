"""Verify the isolated macro runtime in a Windows publish tree, installation or ZIP."""

from __future__ import annotations

import argparse
import hashlib
import os
import socket
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

from ComPort_Zone.ttl import RUNTIME_FOLDER, RUNTIME_HASHES


RUNTIME_PATH = Path("app") / "runtimes" / RUNTIME_FOLDER
EXPECTED = {
    **RUNTIME_HASHES,
    "portable.ini": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "license.txt": "f3c56be87965118e58088edf66e57cbc532e05c216a2ae277ce94eef72a67a35",
    "teraterm.chm": "14ab9a27fc62ba198a524f1ed90eb34fe665924a90a284f00a2df531350985fb",
}


def check_bundle(package: Path) -> None:
    if package.is_dir():
        directory = package / RUNTIME_PATH
        files = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in directory.iterdir()}
    else:
        prefix = RUNTIME_PATH.as_posix() + "/"
        files = {}
        with ZipFile(package) as archive:
            for entry in archive.infolist():
                path = entry.filename.replace("\\", "/")
                if entry.is_dir() or not path.startswith(prefix):
                    continue
                name = path.removeprefix(prefix)
                if name in files:
                    raise ValueError(f"Duplicate Tera Term file in {package}: {name}")
                files[name] = hashlib.sha256(archive.read(entry)).hexdigest()
    if files != EXPECTED:
        invalid = sorted(name for name in files.keys() | EXPECTED.keys() if files.get(name) != EXPECTED.get(name))
        raise ValueError(f"Invalid Tera Term runtime in {package}: {', '.join(invalid)}")


def smoke_test(package: Path) -> None:
    """Run the actual frozen app without access to a developer's runtime or configuration."""
    exe = package.resolve() / "app" / "ComPort Zone.exe"
    with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as device:
        root = Path(tmp)
        env = dict(os.environ, LOCALAPPDATA=tmp)
        env.pop("CPZ_TTL_RUNTIME", None)
        device.bind(("127.0.0.1", 0))
        device.settimeout(20)
        for extension, script, expected in (
            ("ttl", "timeout = 5\nsend 'TTL'\nwait 'OK'\nif result <> 1 setexitcode 13\nend\n", b"TTL"),
            ("cpz", "HEX 43 50 5A\nEXPECT OK\n", b"CPZ"),
        ):
            path = root / f"check.{extension}"
            path.write_text(script, encoding="ascii")
            command = [
                str(exe), "--quiet", "--config", str(root / "settings.json"), "run", str(path),
                "--non-interactive", "--udp-host", "127.0.0.1", "--udp-port", str(device.getsockname()[1]),
            ]
            with subprocess.Popen(command, cwd=root, env=env) as proc:
                try:
                    data, address = device.recvfrom(64)
                    if data != expected:
                        raise RuntimeError(f"Unexpected output from packaged {extension} script: {data!r}")
                    device.sendto(b"OK", address)
                    if proc.wait(timeout=10):
                        raise subprocess.CalledProcessError(proc.returncode, command)
                finally:
                    if proc.poll() is None:
                        proc.kill()
            print(f"Packaged {extension} script passed loopback verification.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--smoke", action="store_true", help="Run TTL and CPZ loopback tests in an installed or extracted tree")
    args = parser.parse_args()
    check_bundle(args.package)
    print(f"Verified {RUNTIME_FOLDER} binaries, portable configuration and notices in {args.package}.")
    if args.smoke:
        smoke_test(args.package)
