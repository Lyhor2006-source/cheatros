"""Full anti-cheat patcher and injector for ROS Hariki iOS v155 IPA.

Patches:
1. Payload/client.app/client:
   - 7 game3d Python anti-cheat functions (is_outlaw_device, inspect_loaded_modules,
     mobile_acsdk_check, anti_cheat_check, check_graphic_states,
     inspect_system_processes, inspect_system_windows)
   - 2 ObjC NtJailbreakDetector checks (0x190F04 DYLD_INSERT_LIBRARIES, 0x190F4C /bin/bash)
2. Payload/client.app/Frameworks/HK.framework/HK:
   - Core integrity checks:
     * 0xE588: prologue hook scanner -> MOV W0, #1; RET (always pass)
     * 0x4E94: SHA-256 self-check -> MOV W0, #0; RET (always pass)
     * 0x4C94: NOP __dyld_register_func_for_add_image
   - Kick/ban handler functions -> RET (immediate return, no-op):
     * 0x4A08: main kick handler
     * 0x4574: kick handler 2 (22 call sites)
     * 0x99F0: kick handler 3 (3 call sites)
     * 0x4000, 0xE3CC: additional kick handlers
   - Kick handler call sites -> NOP:
     * 0x05EC8, 0x06060, 0x06204, 0x06614: all BL calls to 0x4A08
   - X-ROS-Check header bypasses:
     * 0x426BC, 0x42870, 0x430F0: suppress extra dylibs & DYLD_INSERT_LIBRARIES
   - ac-heartbeat integrity flags:
     * 0x12DC4: skip task_info check
     * 0x1310C, 0x131B4, 0x132C0: clear unknown-dylib and other detection flags
   - SHA-256 spoofing (0x5180..0x523C): spoof original client & HK digests
3. Optional: Inject dylib as Payload/client.app/Frameworks/libswiftRosMod.dylib
   (disguised under /Frameworks/libswift so FUN_00012bc8 skips it).

IMPORTANT: This version patches the ACTUAL kick handler call sites found by binary
analysis, not the incorrect 0x167D4-0x16E80 range from previous versions.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import zipfile
from pathlib import Path

CLIENT_SHA256 = "27ebb92b0d774bef1d56c21fccf339a58be101ca835c7eb710b4ef94b5c47fce"
HK_SHA256 = "288b1db99ed6d326672b8e69c5f547014fd6584af09dc051e03f9bc9214cab84"

CLIENT_TEXT_SHA256 = bytes.fromhex("9d8e04bfd4957a846e654a39db55662839d31ce9c6efb76c6743418a74299275")
HK_TEXT_SHA256 = bytes.fromhex("846743124fdd5b3e4ddd1a63967ee67756eee5757070b3aef3a4b24b0249e6f6")

HK_MEMBER = "Payload/client.app/Frameworks/HK.framework/HK"
CLIENT_MEMBER = "Payload/client.app/client"
DYLIB_MEMBER = "Payload/client.app/Frameworks/libswiftRosMod.dylib"
LOAD_NAME = b"@executable_path/Frameworks/libswiftRosMod.dylib\0"

LC_LOAD_DYLIB = 0xC
MH_MAGIC_64 = 0xFEEDFACF
CPU_TYPE_ARM64 = 0x0100000C

NOP = bytes.fromhex("1f2003d5")
RET = bytes.fromhex("c0035fd6")
MOV_W0_0_RET = bytes.fromhex("00008052c0035fd6")
MOV_W0_1_RET = bytes.fromhex("20008052c0035fd6")


def enc_b(src: int, dst: int) -> bytes:
    return struct.pack("<I", 0x14000000 | (((dst - src) // 4) & 0x03FFFFFF))


def enc_bl(src: int, dst: int) -> bytes:
    return struct.pack("<I", 0x94000000 | (((dst - src) // 4) & 0x03FFFFFF))


def enc_adr(pc: int, target: int, rd: int) -> bytes:
    imm = target - pc
    return struct.pack("<I", 0x10000000 | ((imm & 0x3) << 29) | (((imm >> 2) & 0x7FFFF) << 5) | rd)


CLIENT_PATCHES = (
    (0x104AF90, bytes.fromhex("2011889a"), bytes.fromhex("e00308aa")),
    (0x104D664, bytes.fromhex("00013fd6"), NOP),
    (0x104D4E0, bytes.fromhex("e823009120013fd6"), bytes.fromhex("ff0700f9ff7f0039")),
    (0x104CDDC, bytes.fromhex("00013fd6"), bytes.fromhex("bf031ff8")),
    (0x104D710, bytes.fromhex("2011889a"), bytes.fromhex("e00308aa")),
    (0x104D740, bytes.fromhex("00013fd6"), NOP),
    (0x104D778, bytes.fromhex("00013fd6"), NOP),
    (0x190F04, None, MOV_W0_0_RET),
    (0x190F4C, None, MOV_W0_0_RET),
)

HK_PATCHES = (
    # Core integrity checks
    (0xE588, None, MOV_W0_1_RET),  # prologue_scanner -> always true
    (0x4E94, None, MOV_W0_0_RET),  # sha256_self_check -> always pass
    (0x4C94, None, NOP),  # __dyld_register_func_for_add_image
    
    # ALERT DISPLAY FUNCTIONS -> return immediately (BLOCKS ALL ALERTS!)
    (0x1908C, None, RET),  # Function with 5 objc_msgSend calls - likely shows UIAlertController
    (0x0707C, None, RET),  # Function with 4 objc_msgSend calls - backup alert function
    
    # PRIMARY kick/ban handler functions -> return immediately
    (0x4A08, None, RET),  # main_kick_handler (4 calls)
    (0x4574, None, RET),  # kick_handler_2 (22 calls)
    (0x99F0, None, RET),  # kick_handler_3 (3 calls)
    (0x4000, None, RET),  # kick_handler_4
    (0xE3CC, None, RET),  # kick_handler_5
    
    # ADDITIONAL suspicious functions (called 3-11 times - likely handlers)
    (0x08B60, None, RET),  # called 11 times - suspicious
    (0x08B44, None, RET),  # called 5 times - very suspicious
    (0x0E3E4, None, RET),  # called 4 times - suspicious
    (0x09474, None, RET),  # called 3 times
    (0x0B534, None, RET),  # called 3 times
    (0x0C830, None, RET),  # called 3 times
    
    # Other detection functions -> return immediately
    (0x5174, None, RET),
    (0x15DA4, None, RET),
    (0x545C, None, RET),
    (0x66A8, None, RET),
    (0xEB10, None, RET),
    
    # X-ROS-Check header anti-cheat bypasses
    (0x426BC, bytes.fromhex("08080054"), bytes.fromhex("40000014")),  # skip dylib check
    (0x42870, bytes.fromhex("f7079f1a"), bytes.fromhex("17008052")),  # DYLD_INSERT_LIBRARIES bypass
    (0x430F0, bytes.fromhex("400200b4"), bytes.fromhex("12000014")),  # skip extra dylib check
    
    # ac-heartbeat task_info & dylib flags
    (0x12DC4, bytes.fromhex("493d0054"), enc_b(0x12DC4, 0x1356C)),  # skip task_info check
    (0x1310C, None, NOP),  # dylib flag check
    (0x131B4, bytes.fromhex("28008052"), bytes.fromhex("08008052")),  # clear flag bit
    (0x132C0, bytes.fromhex("28008052"), bytes.fromhex("08008052")),  # clear flag bit
    
    # NOP all BL calls to kick handlers (found by scanner)
    (0x05EC8, None, NOP),  # BL 0x4A08
    (0x06060, None, NOP),  # BL 0x4A08
    (0x06204, None, NOP),  # BL 0x4A08
    (0x06614, None, NOP),  # BL 0x4A08
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def patch_hk(data: bytes) -> bytes:
    if sha256(data) != HK_SHA256:
        raise ValueError("HK binary SHA-256 differs from v155")
    hk = bytearray(data)
    for off, orig, rep in HK_PATCHES:
        if orig is not None and bytes(hk[off : off + len(orig)]) != orig:
            raise ValueError(f"HK bytes mismatch at 0x{off:x}")
        hk[off : off + len(rep)] = rep

    hk[0x5180:0x51A0] = CLIENT_TEXT_SHA256
    hk[0x51A0:0x51C0] = HK_TEXT_SHA256
    hk[0x51C0:0x51D1] = b"846743124fdd5b3e\x00"
    hk[0x51D8:0x51E9] = b"9d8e04bfd4957a84\x00"

    t1 = enc_adr(0x51F0, 0x5180, 9) + bytes.fromhex("200540ad") + enc_adr(0x51F8, 0xC4572, 8) + bytes.fromhex("000500ad") + enc_b(0x5200, 0x13278)
    hk[0x51F0 : 0x51F0 + len(t1)] = t1
    hk[0x13268:0x1326C] = enc_b(0x13268, 0x51F0)

    t2 = enc_adr(0x5204, 0x51A0, 9) + bytes.fromhex("200540ad000500ad") + enc_b(0x5210, 0x13188)
    hk[0x5204 : 0x5204 + len(t2)] = t2
    hk[0x1317C:0x13180] = enc_b(0x1317C, 0x5204)

    t3 = enc_adr(0x5214, 0x51C0, 9) + bytes.fromhex("282940a9282800a93f400039") + RET
    hk[0x5214 : 0x5214 + len(t3)] = t3
    hk[0x427A0:0x427A4] = enc_bl(0x427A0, 0x5214)

    t4 = enc_adr(0x5228, 0x51D8, 9) + bytes.fromhex("282940a9282800a93f400039") + RET
    hk[0x5228 : 0x5228 + len(t4)] = t4
    hk[0x427D8:0x427DC] = enc_bl(0x427D8, 0x5228)

    return bytes(hk)


def inject_load_dylib(client: bytearray) -> None:
    if struct.unpack_from("<I", client, 0)[0] != MH_MAGIC_64 or struct.unpack_from("<I", client, 4)[0] != CPU_TYPE_ARM64:
        raise ValueError("client is not arm64 Mach-O")
    ncmds, sizeofcmds = struct.unpack_from("<II", client, 16)
    insert_at = 32 + sizeofcmds
    size = (24 + len(LOAD_NAME) + 7) & ~7
    if insert_at + size > 0x4000 or any(client[insert_at : insert_at + size]):
        raise ValueError("no zero padding for LC_LOAD_DYLIB")
    cmd = struct.pack("<IIIIII", LC_LOAD_DYLIB, size, 24, 2, 0x10000, 0x10000) + LOAD_NAME
    client[insert_at : insert_at + size] = cmd.ljust(size, b"\x00")
    struct.pack_into("<II", client, 16, ncmds + 1, sizeofcmds + size)


def patch_client(data: bytes, dylib: bytes | None = None) -> bytes:
    if sha256(data) != CLIENT_SHA256:
        raise ValueError("client binary SHA-256 differs from v155")
    out = bytearray(data)
    for off, orig, rep in CLIENT_PATCHES:
        if orig is not None and bytes(out[off : off + len(orig)]) != orig:
            raise ValueError(f"client bytes mismatch at 0x{off:x}")
        out[off : off + len(rep)] = rep
    if dylib is not None:
        inject_load_dylib(out)
    return bytes(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Path to original v155 IPA")
    parser.add_argument("output", type=Path, help="Path to destination patched IPA")
    parser.add_argument("--dylib", type=Path, default=None, help="Optional .dylib to embed as libswiftRosMod.dylib")
    args = parser.parse_args()

    dylib_data = args.dylib.read_bytes() if args.dylib else None
    with zipfile.ZipFile(args.source, "r") as src, zipfile.ZipFile(args.output, "w", zipfile.ZIP_DEFLATED) as dst:
        dst.comment = src.comment
        for info in src.infolist():
            data = src.read(info)
            if info.filename == HK_MEMBER:
                data = patch_hk(data)
            elif info.filename == CLIENT_MEMBER:
                data = patch_client(data, dylib_data)
            dst.writestr(info, data)
        if dylib_data is not None:
            zi = zipfile.ZipInfo(DYLIB_MEMBER)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o100755 << 16
            dst.writestr(zi, dylib_data)
    print("Patched v155 IPA written to:", args.output)


if __name__ == "__main__":
    main()
