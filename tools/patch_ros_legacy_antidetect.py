"""Patch measured ROS Legacy iOS client checks in an exact source IPA.

Python 3; target: RoS-Legacy-iOS.ipa, arm64 Mach-O client.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import zipfile
from pathlib import Path

from patch_v146_full_anticheat import CLIENT_PATCHES, apply_patches

SOURCE_SHA256 = "d1f638ad49387a0bca3b5e391799e07faa12f3dca7db32f9fd22f07db14e8c55"
CLIENT_SHA256 = "51e63bfea67e62f8adf32b0664148576725832761c897216cc526f8814123dd6"
CLIENT_MEMBER = "Payload/client.app/client"
METHODS = {
    "is_outlaw_device": (0x3162007, 0x3850CA0, 0x10104AF70),
    "anti_cheat_check": (0x316254C, 0x3851480, 0x10104CD74),
    "mobile_acsdk_check": (0x316260E, 0x3851580, 0x10104D4BC),
    "inspect_loaded_modules": (0x3162661, 0x3851600, 0x10104D64C),
    "check_graphic_states": (0x316268D, 0x3851640, 0x10104D6E0),
    "inspect_system_processes": (0x31626A2, 0x3851660, 0x10104D728),
    "inspect_system_windows": (0x31626BB, 0x3851680, 0x10104D760),
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_client(data: bytes) -> None:
    if digest(data) != CLIENT_SHA256:
        raise ValueError("client SHA-256 differs from the measured legacy build")
    if struct.unpack_from("<II", data, 0) != (0xFEEDFACF, 0x0100000C):
        raise ValueError("client is not arm64 Mach-O")
    for name, (string_offset, table_offset, function_va) in METHODS.items():
        if data[string_offset:string_offset + len(name) + 1] != name.encode() + b"\0":
            raise ValueError(f"{name}: string mismatch")
        if struct.unpack_from("<QQ", data, table_offset) != (0x100000000 + string_offset, function_va):
            raise ValueError(f"{name}: registration pointer mismatch")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        parser.error("output must differ from source")
    if args.output.exists():
        parser.error("output already exists")
    source_hash = digest(args.source.read_bytes())
    if source_hash != SOURCE_SHA256:
        parser.error(f"source SHA-256 differs from exact legacy build: {source_hash}")
    with zipfile.ZipFile(args.source) as src, zipfile.ZipFile(args.output, "w") as dst:
        dst.comment = src.comment
        for info in src.infolist():
            data = src.read(info)
            if info.filename == CLIENT_MEMBER:
                verify_client(data)
                data = apply_patches(data, CLIENT_PATCHES, "legacy client")
            dst.writestr(info, data)
    with zipfile.ZipFile(args.output) as result:
        if result.testzip() is not None:
            raise RuntimeError("output ZIP integrity failed")
        client = result.read(CLIENT_MEMBER)
        for offset, _, replacement in CLIENT_PATCHES:
            if client[offset:offset + len(replacement)] != replacement:
                raise RuntimeError(f"post-check failed at 0x{offset:x}")
    print(f"source SHA-256: {source_hash}")
    print(f"patched client SHA-256: {digest(client)}")
    print(f"output IPA SHA-256: {digest(args.output.read_bytes())}")


if __name__ == "__main__":
    main()
