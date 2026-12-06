# Python 3, ROS Hariki iOS v148 Ultra, iOS arm64, proprietary engine.
"""Embed a freshly built UI dylib into the measured v148 Ultra IPA."""
import argparse
import hashlib
import shutil
import struct
import sys
import zipfile
from pathlib import Path

from inject_v146_dylib import CLIENT_MEMBER, DYLIB_MEMBER, LOAD_NAME, load_names, patch_client

SOURCE_SHA256 = "9c22d0c3b3696dfce299a97aa6626e6e860779a143e94d6f9810c1304eca50d1"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("dylib", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if len({p.resolve() for p in (args.source, args.dylib, args.output)}) != 3:
        parser.error("source, dylib, and output must differ")
    if args.output.exists():
        parser.error("output already exists")
    if digest(args.source.read_bytes()) != SOURCE_SHA256:
        parser.error("source is not the measured v148 Ultra IPA")
    dylib = args.dylib.read_bytes()
    if len(dylib) < 32 or struct.unpack_from("<IIII", dylib)[:2] != (0xFEEDFACF, 0x0100000C):
        parser.error("dylib must be an arm64 Mach-O")
    if struct.unpack_from("<I", dylib, 12)[0] != 6:
        parser.error("Mach-O is not a dylib")
    load_names(dylib)
    partial = args.output.with_suffix(".ipa.partial")
    if partial.exists():
        parser.error("partial output already exists")
    try:
        with zipfile.ZipFile(args.source) as src:
            if len(src.namelist()) != len(set(src.namelist())) or DYLIB_MEMBER in src.namelist():
                raise ValueError("unexpected source member inventory")
            with zipfile.ZipFile(partial, "x", allowZip64=True) as dst:
                dst.comment = src.comment
                for info in src.infolist():
                    if info.filename == CLIENT_MEMBER:
                        dst.writestr(info, patch_client(src.read(info)))
                    else:
                        with src.open(info) as reader, dst.open(info, "w") as writer:
                            shutil.copyfileobj(reader, writer, 1024 * 1024)
                info = zipfile.ZipInfo(DYLIB_MEMBER)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100755 << 16
                dst.writestr(info, dylib)
            with zipfile.ZipFile(partial) as result:
                if result.testzip() is not None or result.read(DYLIB_MEMBER) != dylib:
                    raise ValueError("output integrity check failed")
                if LOAD_NAME.decode().rstrip("\0") not in load_names(result.read(CLIENT_MEMBER)):
                    raise ValueError("client does not load the new dylib")
                if set(result.namelist()) != set(src.namelist()) | {DYLIB_MEMBER}:
                    raise ValueError("unexpected output member inventory")
        partial.rename(args.output)
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    print("Created:", args.output)
    print("SHA256:", digest(args.output.read_bytes()))
    print("Unsigned IPA; sign before installation.")


if __name__ == "__main__":
    main()
