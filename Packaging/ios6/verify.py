#!/usr/bin/env python3
"""Check the actual deb archive, executable and iPhone 5 resources."""
import hashlib
import io
from pathlib import Path
import plistlib
import re
import struct
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "packages/info.mumble.mumble-ios6_1.2.1-3_iphoneos-arm.deb"
APP = ROOT / "build/ios6/stage/Applications/Mumble.app"


def output(*args):
    return subprocess.check_output([str(a) for a in args], text=True)


def verify():
    members = output("ar", "t", PACKAGE).splitlines()
    assert members == ["debian-binary", "control.tar.gz", "data.tar.gz"], members
    assert subprocess.check_output(["ar", "p", str(PACKAGE), "debian-binary"]) == b"2.0\n"
    archive = subprocess.check_output(["ar", "p", str(PACKAGE), "data.tar.gz"])
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        entries = {m.name.removeprefix("./"): m for m in tar.getmembers()}
        assert all(n.startswith("Applications/") or n in (".", "Applications") for n in entries)
        prefix = "Applications/Mumble.app/"
        info = plistlib.loads(tar.extractfile(entries[prefix + "Info.plist"]).read())
        assert info["MinimumOSVersion"] == "6.0"
        assert info["CFBundleExecutable"] == "Mumble"
        assert info["CFBundleIdentifier"] == "info.mumble.Mumble"
        assert info["CFBundleShortVersionString"] == "1.2.1"
        assert "NSMainNibFile" not in info
        for name, size in [("Default.png", (320, 480)), ("Default@2x.png", (640, 960)),
                           ("Default-568h@2x.png", (640, 1136))]:
            image = tar.extractfile(entries[prefix + name]).read()
            assert image[:8] == b"\x89PNG\r\n\x1a\n"
            assert struct.unpack(">II", image[16:24]) == size, name
        for name in ("Mumble", "MumbleCore"):
            assert entries[prefix + name].mode == 0o755
            assert tar.extractfile(entries[prefix + name]).read() == (APP / name).read_bytes()
            assert "Mach-O executable arm_v7" in output("file", APP / name)
            assert re.search(r"version 6\.0\b", output("xcrun", "vtool", "-show-build", APP / name))
    binary = APP / "MumbleCore"
    architecture = output("file", binary)
    assert "Mach-O executable arm_v7" in architecture, architecture
    minimum = output("xcrun", "vtool", "-show-build", binary)
    assert "LC_VERSION_MIN_IPHONEOS" in minimum and re.search(r"version 6\.0\b", minimum), minimum
    dependencies = output("otool", "-L", binary)
    assert not any(token in dependencies for token in ("@rpath", "@loader_path", "/var/jb", "MumbleKit.framework", "libssl", "libcrypto")), dependencies
    undefined = output("nm", "-u", binary)
    (ROOT / "build/ios6/undefined-symbols.txt").write_text(undefined)
    print(architecture.strip())
    print(minimum.strip())
    print(dependencies.strip())
    print("PASS: gzip deb, /Applications path, bundle metadata, permissions, launch images, ARMv7 and iOS 6.0")
    print("SHA256:", hashlib.sha256(PACKAGE.read_bytes()).hexdigest())


if __name__ == "__main__":
    verify()
