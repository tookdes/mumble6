#!/usr/bin/env python3
"""Build the pinned Mumble 1.2.1 sources directly for jailbroken iOS 6."""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shlex
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "build/ios6"
SRC = WORK / "upstream"
KIT = SRC / "MumbleKit"
THIRD = KIT / "3rdparty"
THEOS = Path(os.environ.get("THEOS", str(Path.home() / "theos"))).expanduser()
SDK = THEOS / "sdks/iPhoneOS10.3.sdk"
REV = "2db6b93a790398d00ec726d6163082b7f95c5aa5"


def run(args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


def prepare():
    """Restore exact, hash-checked historical sources without changing the checkout."""
    lock = json.loads((ROOT / "Packaging/ios6/sources.lock.json").read_text())
    patch = ROOT / "Packaging/ios6/legacy-ios6.patch"
    fingerprint = hashlib.sha256((REV + json.dumps(lock, sort_keys=True)).encode() + patch.read_bytes()).hexdigest()
    marker = SRC / ".ios6-source-fingerprint"
    if marker.exists() and marker.read_text() == fingerprint:
        return
    downloads = WORK / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    temporary = WORK / "preparing"
    if temporary.exists():
        shutil.rmtree(temporary)
    temporary.mkdir()
    with subprocess.Popen(["git", "-C", str(ROOT), "archive", REV], stdout=subprocess.PIPE) as archive:
        run(["tar", "-xf", "-", "-C", temporary], stdin=archive.stdout)
        archive.stdout.close()
        if archive.wait():
            raise RuntimeError("Unable to archive the pinned Mumble revision")
    for name, source in lock.items():
        archive = downloads / (name + ".tar.gz")
        if not archive.exists() or hashlib.sha256(archive.read_bytes()).hexdigest() != source["sha256"]:
            run(["curl", "-fL", "--retry", "2", "--connect-timeout", "10", "--max-time", "120",
                 source["url"], "-o", archive])
        if hashlib.sha256(archive.read_bytes()).hexdigest() != source["sha256"]:
            raise RuntimeError(f"Source archive checksum mismatch: {name}")
        dest = temporary / source["path"]
        dest.mkdir(parents=True, exist_ok=True)
        run(["tar", "-xzf", archive, "--strip-components=1", "-C", dest])
    with patch.open("rb") as stream:
        run(["patch", "-p1"], cwd=temporary, stdin=stream)
    (temporary / marker.name).write_text(fingerprint)
    if SRC.exists():
        shutil.rmtree(SRC)
    temporary.rename(SRC)


def sources(project, target_name):
    """Use the original iOS target's source membership and per-file ARC flags."""
    data = json.loads(subprocess.check_output(
        ["plutil", "-convert", "json", "-o", "-", str(project)]))
    objs = data["objects"]
    parents = {child: key for key, obj in objs.items()
               for child in obj.get("children", [])}
    base = project.parent.parent

    def resolve(key):
        obj = objs[key]
        tree = obj.get("sourceTree", "<group>")
        if tree in ("SOURCE_ROOT", "<absolute>") or key not in parents:
            folder = base
        else:
            folder = resolve(parents[key])
        return (folder / obj.get("path", "")).resolve()

    target = next(obj for obj in objs.values()
                  if obj.get("isa") == "PBXNativeTarget" and obj["name"] == target_name)
    result = []
    for phase_id in target["buildPhases"]:
        phase = objs[phase_id]
        if phase["isa"] != "PBXSourcesBuildPhase":
            continue
        for key in phase["files"]:
            obj = objs[key]
            result.append((resolve(obj["fileRef"]),
                           shlex.split(obj.get("settings", {}).get("COMPILER_FLAGS", ""))))
    return result


def build(jobs, tls_smoke=False):
    if not SDK.is_dir():
        raise SystemExit(f"Missing required SDK: {SDK}")
    clang = subprocess.check_output(["xcrun", "--find", "clang"], text=True).strip()
    common = [clang, "-target", "armv7-apple-ios6.0", "-isysroot", str(SDK),
              "-miphoneos-version-min=6.0", "-O2", "-g", "-fblocks", "-fno-modules",
              "-fexceptions", "-fobjc-exceptions",
              "-fno-common", "-fno-stack-protector", "-Wno-deprecated-declarations",
              "-Wno-error=implicit-function-declaration", "-Wno-error=int-conversion",
              "-Wno-error=incompatible-pointer-types", "-Wno-error=implicit-int"]
    includes = [KIT / "src", KIT / "src/MumbleKit", KIT / "proto", THIRD / "speex/include",
                THIRD / "celt-0.7.0/libcelt", THIRD / "opus/include",
                THIRD / "openssl/include", THIRD / "protobuf/src/runtime/Classes"]
    kit_flags = [f"-I{x}" for x in includes] + ["-include", str(KIT / "src/MumbleKit.pch")]
    configurations = [
        ("Speex", "speexbuild/Speex.xcodeproj/project.pbxproj", ["-DHAVE_CONFIG_H", "-include", str(THIRD / "speexbuild/Speex.pch")], ["speexbuild", "speex/include", "speex/libspeex"]),
        ("SpeexDSP", "speexdspbuild/SpeexDSP.xcodeproj/project.pbxproj", ["-DHAVE_CONFIG_H", "-include", str(THIRD / "speexdspbuild/SpeexDSP.pch")], ["speexdspbuild", "speex/include", "speex/libspeex"]),
        ("CELT-0.7", "celt-0.7.0-build/CELT-0.7.xcodeproj/project.pbxproj", ["-DHAVE_CONFIG_H"], ["celt-0.7.0-build", "celt-0.7.0/libcelt"]),
        ("Opus", "opusbuild/Opus.xcodeproj/project.pbxproj", ["-DHAVE_CONFIG_H", "-x", "c++"], ["opusbuild", "opus/silk/float", "opus/silk", "opus/include", "opus/celt"]),
        ("OpenSSL", "opensslbuild/OpenSSL.xcodeproj/project.pbxproj", ["-DNO_WINDOWS_BRAINDEATH=1", "-DOPENSSL_NO_INLINE_ASM=1", "-DOPENSSL_NO_ASM=1"], ["openssl", "openssl/include", "openssl/crypto", "openssl/crypto/asn1", "openssl/crypto/evp"]),
        ("ProtocolBuffers", "protobufbuild/ProtocolBuffers.xcodeproj/project.pbxproj", ["-include", str(KIT / "src/MumbleKit.pch")], ["protobuf/src/runtime/Classes"]),
    ]
    tasks = []
    for name, project, flags, folders in configurations:
        flags += [f"-I{THIRD / p}" for p in folders]
        for source, extra in sources(THIRD / project, name + " (iOS)"):
            tasks.append((name, source, flags + extra))
    for source, extra in sources(KIT / "MumbleKit.xcodeproj/project.pbxproj", "MumbleKit (iOS)"):
        tasks.append(("MumbleKit", source, kit_flags + extra))
    app_flags = kit_flags[:-2] + ["-include", str(SRC / "Source/Mumble.pch"), "-DNS_BLOCK_ASSERTIONS=1"]
    app_flags += [f"-I{SRC / p}" for p in ["Source/Classes", "Dependencies/fmdb/src", "Dependencies/gtm", "Dependencies/MKNumberBadgeView"]]
    for source, extra in sources(SRC / "Mumble.xcodeproj/project.pbxproj", "Mumble"):
        if "plcrashreporter" not in source.parts:
            tasks.append(("Mumble", source, app_flags + extra))
    objdir = WORK / "objects"
    objdir.mkdir(parents=True, exist_ok=True)

    def compile_one(task):
        group, source, flags = task
        if not source.is_file():
            raise RuntimeError(f"Missing source: {source}")
        key = hashlib.sha256(str(source).encode()).hexdigest()[:12]
        out = objdir / f"{group}-{source.stem}-{key}.o"
        command = common + flags
        if source.suffix in (".cpp", ".mm") or "-x" in flags:
            command += ["-std=gnu++98", "-stdlib=libc++"]
        depfile = out.with_suffix(".d")
        command += ["-MMD", "-MF", str(depfile), "-c", str(source), "-o", str(out)]
        signature = hashlib.sha256((json.dumps(command) + source.read_text(errors="replace")).encode()).hexdigest()
        stamp = out.with_suffix(".sha256")
        if out.exists() and stamp.exists() and depfile.exists() and stamp.read_text() == signature:
            dependencies = shlex.split(depfile.read_text().replace("\\\n", " ").split(":", 1)[1])
            if all(Path(p).exists() and Path(p).stat().st_mtime <= out.stat().st_mtime for p in dependencies):
                return out
        proc = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        (objdir / (out.stem + ".log")).write_text(proc.stdout)
        if proc.returncode:
            raise RuntimeError(f"{source}\n{proc.stdout}")
        stamp.write_text(signature)
        return out

    print(f"Compiling {len(tasks)} source files for ARMv7 / iOS 6.0", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        objects = list(pool.map(compile_one, tasks))
    app = WORK / "stage/Applications/Mumble.app"
    app.mkdir(parents=True, exist_ok=True)
    frameworks = ["UIKit", "Foundation", "CoreGraphics", "QuartzCore", "AudioToolbox",
                  "AVFoundation", "CFNetwork", "Security", "MobileCoreServices", "SystemConfiguration"]
    link = common + [str(p) for p in objects] + ["-o", str(app / "MumbleCore"),
            "-Wl,-U,_objc_msgSend_stret", "-Wl,-U,_objc_msgSendSuper2_stret",
            "-Wl,-exported_symbol,__mh_execute_header",
            "-lsqlite3", "-lz", "-lc++", "-lresolv", "-lgcc_s.1"]
    for framework in frameworks:
        link += ["-framework", framework]
    run(link)
    run(common + [str(ROOT / "Packaging/ios6/launcher.c"), "-o", str(app / "Mumble")])
    if tls_smoke:
        smoke = WORK / "mumble-tls-smoke"
        command = common + kit_flags + [str(ROOT / "Packaging/ios6/tls_smoke.m")]
        command += [str(p) for p in objects if not p.name.startswith("Mumble-")]
        command += link[link.index("-Wl,-U,_objc_msgSend_stret"):] + ["-o", str(smoke)]
        run(command)
        run(["ldid", "-S", smoke])
    for item in (SRC / "Resources").iterdir():
        if item.name in ("UIElements", "README"):
            continue
        if item.is_dir():
            shutil.copytree(item, app / item.name, dirs_exist_ok=True)
        else:
            shutil.copy2(item, app / item.name)
    # Xcode copied these Apple UI assets individually into the bundle root.
    for item in (SRC / "Resources/Apple").glob("*.png"):
        shutil.copy2(item, app / item.name)
    for pattern in ("Default*.png", "icon*.png"):
        for item in SRC.glob(pattern):
            shutil.copy2(item, app / item.name)
    info = plistlib.loads((SRC / "Source/Info.plist").read_bytes())
    info.update(CFBundleIdentifier="info.mumble.Mumble", CFBundleName="Mumble",
                CFBundleDisplayName="Mumble", CFBundleExecutable="Mumble",
                MinimumOSVersion="6.0", UIDeviceFamily=[1], CFBundleSupportedPlatforms=["iPhoneOS"],
                DTPlatformName="iphoneos", MumbleGitRevision=REV,
                CFBundleIconFiles=["icon.png", "icon@2x.png", "iconpad.png", "iconpad@2x.png"])
    info["CFBundleIcons"]["CFBundlePrimaryIcon"]["CFBundleIconFiles"] = info["CFBundleIconFiles"]
    info.pop("NSMainNibFile", None)
    (app / "Info.plist").write_bytes(plistlib.dumps(info))
    (app / "PkgInfo").write_bytes(b"APPL????")
    run(["ldid", "-S", app / "Mumble"])
    run(["ldid", "-S", app / "MumbleCore"])
    print(f"Built {app}", flush=True)
    return app


def package():
    stage = WORK / "stage"
    control = stage / "DEBIAN"
    control.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "Packaging/ios6/control", control / "control")
    shutil.copy2(ROOT / "Packaging/ios6/postinst", control / "postinst")
    (control / "postinst").chmod(0o755)
    for item in stage.rglob("*"):
        if item.is_dir():
            item.chmod(0o755)
        elif item.name not in ("Mumble", "MumbleCore", "postinst"):
            item.chmod(0o644)
    (stage / "Applications/Mumble.app/Mumble").chmod(0o755)
    (stage / "Applications/Mumble.app/MumbleCore").chmod(0o755)
    output = ROOT / "packages/info.mumble.mumble-ios6_1.2.1-3_iphoneos-arm.deb"
    output.parent.mkdir(exist_ok=True)
    run([THEOS / "bin/dm.pl", "-Zgzip", "-b", stage, output])
    print(f"Package: {output}\nSHA256: {hashlib.sha256(output.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=min(os.cpu_count() or 4, 8))
    parser.add_argument("--tls-smoke", action="store_true", help="Also build a credential-free TLS smoke probe")
    args = parser.parse_args()
    prepare()
    build(args.jobs, args.tls_smoke)
    package()
