"""Package an exact patched ROS Legacy IPA with a built arm64 dylib.

Python 3; target: unsigned RoS Legacy iOS IPA.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import zipfile
from pathlib import Path

from inject_v146_dylib import load_names

PATCHED_SHA256 = "1c45666638997b5eb748330e1451059faed2cf74d839574001eb5f1acc49a4a8"
ORIGINAL_CLIENT_SHA256 = "51e63bfea67e62f8adf32b0664148576725832761c897216cc526f8814123dd6"
PATCHED_CLIENT_SHA256 = "e01fc89753034d634704b5973407188bf783e920684041dc0f1d4ec448af9117"
CLIENT = "Payload/client.app/client"
CLIENT_ORIG = "Payload/client.app/client_orig"
DYLIB = "Payload/client.app/Frameworks/0xposeidon.dylib"
LOAD_NAME = b"@executable_path/Frameworks/0xposeidon.dylib\0"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inject(client: bytes) -> bytes:
    if digest(client) != PATCHED_CLIENT_SHA256:
        raise ValueError("patched client hash mismatch")
    if struct.unpack_from("<II", client) != (0xFEEDFACF, 0x0100000C):
        raise ValueError("client is not arm64 Mach-O")
    name = LOAD_NAME.rstrip(b"\0").decode()
    if name in load_names(client):
        raise ValueError("dylib already loaded")
    ncmds, sizeofcmds = struct.unpack_from("<II", client, 16)
    start = 32 + sizeofcmds
    size = (24 + len(LOAD_NAME) + 7) & ~7
    if start + size > 0x4000 or any(client[start:start + size]):
        raise ValueError("no zero-padded room for load command")
    command = struct.pack("<IIIIII", 0xC, size, 24, 0, 0, 0) + LOAD_NAME
    command += bytes(size - len(command))
    out = bytearray(client)
    out[start:start + size] = command
    struct.pack_into("<II", out, 16, ncmds + 1, sizeofcmds + size)
    if name not in load_names(out):
        raise RuntimeError("load command verification failed")
    return bytes(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("patched", type=Path)
    parser.add_argument("dylib", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if len({p.resolve() for p in (args.original, args.patched, args.dylib, args.output)}) != 4:
        parser.error("all paths must differ")
    if args.output.exists():
        parser.error("output already exists")
    if digest(args.patched.read_bytes()) != PATCHED_SHA256:
        parser.error("patched IPA hash mismatch")
    dylib = args.dylib.read_bytes()
    header = struct.unpack_from("<IIII", dylib)
    if (header[0], header[1], header[3]) != (0xFEEDFACF, 0x0100000C, 6):
        parser.error("dylib is not thin arm64 Mach-O MH_DYLIB")
    load_names(dylib)
    with zipfile.ZipFile(args.original) as original, zipfile.ZipFile(args.patched) as patched:
        original_client = original.read(CLIENT)
        if digest(original_client) != ORIGINAL_CLIENT_SHA256:
            raise ValueError("original client hash mismatch")
        if CLIENT_ORIG in patched.namelist() or DYLIB in patched.namelist():
            raise ValueError("target already contains package additions")
        with zipfile.ZipFile(args.output, "w") as result:
            result.comment = patched.comment
            for info in patched.infolist():
                data = patched.read(info)
                if info.filename == CLIENT:
                    data = inject(data)
                result.writestr(info, data)
            for name, data in ((CLIENT_ORIG, original_client), (DYLIB, dylib)):
                info = zipfile.ZipInfo(name)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100755 << 16
                result.writestr(info, data)
    with zipfile.ZipFile(args.output) as result:
        if result.testzip() is not None:
            raise RuntimeError("output ZIP integrity failed")
        if digest(result.read(CLIENT_ORIG)) != ORIGINAL_CLIENT_SHA256:
            raise RuntimeError("original client copy mismatch")
        if result.read(DYLIB) != dylib:
            raise RuntimeError("embedded dylib mismatch")
        if LOAD_NAME.rstrip(b"\0").decode() not in load_names(result.read(CLIENT)):
            raise RuntimeError("client load command missing")
    print(f"dylib SHA-256: {digest(dylib)}")
    print(f"output IPA SHA-256: {digest(args.output.read_bytes())}")
    print(f"created {args.output}")


if __name__ == "__main__":
    main()
