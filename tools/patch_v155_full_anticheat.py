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
DEFAULT_DYLIB_NAME = "0xposeidon.dylib"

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
    (0xE588, None, MOV_W0_1_RET),   # prologue_scanner -> always true
    (0x4E94, None, MOV_W0_0_RET),   # sha256_self_check -> always pass
    (0xE7F0, None, MOV_W0_0_RET),   # sha256_self_check_2 -> always pass
    (0x126BC, None, MOV_W0_0_RET),  # c_func_hook_scanner -> 0 (clean)
    (0x128CC, None, MOV_W0_0_RET),  # objc_imp_hook_scanner -> 0 (clean)
    (0x4C94, None, NOP),            # __dyld_register_func_for_add_image

    # Kick / ban / alert / exit handlers
    (0x4A08, None, RET),
    (0x4574, None, RET),
    (0x99F0, None, RET),
    (0x4000, None, RET),
    (0xE3CC, None, RET),

    # Detection routines
    (0x5174, None, RET),
    (0x15DA4, None, RET),
    (0x545C, None, RET),
    (0x66A8, None, RET),
    (0xEB10, None, RET),

    # X-ROS-Check header anti-cheat bypasses
    (0x426BC, bytes.fromhex("08080054"), bytes.fromhex("40000014")),
    (0x42870, bytes.fromhex("f7079f1a"), bytes.fromhex("17008052")),
    (0x430F0, bytes.fromhex("400200b4"), bytes.fromhex("12000014")),

    # ac-heartbeat task_info & dylib flags
    (0x12DC4, bytes.fromhex("493d0054"), enc_b(0x12DC4, 0x1356C)),
    (0x1310C, None, NOP),
    (0x131B4, bytes.fromhex("28008052"), bytes.fromhex("08008052")),
    (0x132C0, bytes.fromhex("28008052"), bytes.fromhex("08008052")),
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

    # pproof 4KB-page revert hook at 0x7A08 (bl #0x97ff4 -> bl #0x5240)
    hk[0x7A08:0x7A0C] = enc_bl(0x7A08, 0x5240)

    # 0x5240: pproof_hmac_update(x0=ctx, x1=page_ptr, x2=len, x22=page_off)
    def enc_bcond(src: int, dst: int, cond: int) -> bytes:
        return struct.pack("<I", 0x54000000 | ((((dst - src) // 4) & 0x7FFFF) << 5) | cond)

    # Assemble with two-pass label resolution
    insns: list[tuple[str | None, object]] = [
        (None, bytes.fromhex("ff0740d1")),  # sub sp, sp, #0x1000
        (None, bytes.fromhex("ff0301d1")),  # sub sp, sp, #0x40
        (None, bytes.fromhex("fd7b00a9")),  # stp x29, x30, [sp]
        (None, bytes.fromhex("f35301a9")),  # stp x19, x20, [sp, #0x10]
        (None, bytes.fromhex("f55b02a9")),  # stp x21, x22, [sp, #0x20]
        (None, bytes.fromhex("f76303a9")),  # stp x23, x24, [sp, #0x30]
        (None, bytes.fromhex("f30300aa")),  # mov x19, x0
        (None, bytes.fromhex("f40301aa")),  # mov x20, x1
        (None, bytes.fromhex("f50302aa")),  # mov x21, x2
        (None, struct.pack("<I", 0x910003E8 | (0x40 << 10))),  # add x8, sp, #0x40
        (None, bytes.fromhex("e9031f2a")),  # mov w9, wzr
        ("loop_copy", bytes.fromhex("3f0115eb")),  # cmp x9, x21
        (None, ("b.hs", "after_copy")),
        (None, bytes.fromhex("8a6a6938")),  # ldrb w10, [x20, x9]
        (None, bytes.fromhex("0a692938")),  # strb w10, [x8, x9]
        (None, bytes.fromhex("29050091")),  # add x9, x9, #1
        (None, ("b", "loop_copy")),
        ("after_copy", ("adr", 9, 0xB2500)),
        ("loop_diff", bytes.fromhex("2a0140b9")),  # ldr w10, [x9]
        (None, bytes.fromhex("5f050031")),  # cmn w10, #1
        (None, ("b.eq", "done")),
        (None, bytes.fromhex("2b0540b9")),  # ldr w11, [x9, #4]
        (None, bytes.fromhex("29210091")),  # add x9, x9, #8
        (None, bytes.fromhex("5f0116eb")),  # cmp x10, x22
        (None, ("b.lo", "next_diff")),
        (None, bytes.fromhex("cc02158b")),  # add x12, x22, x21
        (None, bytes.fromhex("5f010ceb")),  # cmp x10, x12
        (None, ("b.hs", "next_diff")),
        (None, bytes.fromhex("4c0116cb")),  # sub x12, x10, x22
        (None, bytes.fromhex("0c010c8b")),  # add x12, x8, x12
        (None, bytes.fromhex("ed031f2a")),  # mov w13, wzr
        ("inner_copy", bytes.fromhex("bf010beb")),  # cmp x13, x11
        (None, ("b.hs", "next_diff")),
        (None, bytes.fromhex("2e696d38")),  # ldrb w14, [x9, x13]
        (None, bytes.fromhex("8e692d38")),  # strb w14, [x12, x13]
        (None, bytes.fromhex("ad050091")),  # add x13, x13, #1
        (None, ("b", "inner_copy")),
        ("next_diff", bytes.fromhex("6b0d0011")),  # add w11, w11, #3
        (None, bytes.fromhex("6c050012")),  # and w12, w11, #3
        (None, bytes.fromhex("6b010c4b")),  # sub w11, w11, w12
        (None, bytes.fromhex("29010b8b")),  # add x9, x9, x11
        (None, ("b", "loop_diff")),
        ("done", bytes.fromhex("e00313aa")),  # mov x0, x19
        (None, bytes.fromhex("e10308aa")),  # mov x1, x8
        (None, bytes.fromhex("e20315aa")),  # mov x2, x21
        (None, ("bl", 0x97FF4)),
        (None, bytes.fromhex("fd7b40a9")),  # ldp x29, x30, [sp]
        (None, bytes.fromhex("f35341a9")),  # ldp x19, x20, [sp, #0x10]
        (None, bytes.fromhex("f55b42a9")),  # ldp x21, x22, [sp, #0x20]
        (None, bytes.fromhex("f76343a9")),  # ldp x23, x24, [sp, #0x30]
        (None, bytes.fromhex("ff030191")),  # add sp, sp, #0x40
        (None, bytes.fromhex("ff074091")),  # add sp, sp, #0x1000
        (None, RET),
    ]
    labels = {lbl: 0x5240 + idx * 4 for idx, (lbl, _) in enumerate(insns) if lbl is not None}
    cond_map = {"b.eq": 0, "b.hs": 2, "b.lo": 3}
    pproof = bytearray()
    for idx, (_, op) in enumerate(insns):
        pc = 0x5240 + idx * 4
        if isinstance(op, bytes):
            pproof += op
        elif op[0] == "b":
            pproof += enc_b(pc, labels[op[1]])
        elif op[0] == "bl":
            pproof += enc_bl(pc, op[1])
        elif op[0] == "adr":
            pproof += enc_adr(pc, op[2], op[1])
        else:
            pproof += enc_bcond(pc, labels[op[1]], cond_map[op[0]])
    assert 0x5240 + len(pproof) <= 0x5320, f"pproof code too big: {len(pproof)}"
    hk[0x5240 : 0x5240 + len(pproof)] = pproof

    # 0x15364: isAcShotPath ("ac_shot.jpg") -> MOV W0, #0; RET
    # Prevents HK from compositing UIKit/Metal ESP overlays onto admin ac_shot.jpg screenshots.
    hk[0x15364:0x1536C] = MOV_W0_0_RET

    # 0x15E44: com.hariki.ac.shotipc (".ac_shot_ipc") block invoke -> RET
    # Disables the HK background IPC admin-screenshot watcher launched at 0x04E80.
    hk[0x15E44:0x15E48] = RET

    # 0x5320: dual strstr filter for 0x12F54 (skip /Frameworks/libswift AND 0xposeidon)
    fcode = (
        bytes.fromhex("fd7bbea9") + # stp x29, x30, [sp, #-0x20]!
        bytes.fromhex("e00b00f9") + # str x0, [sp, #0x10]
        enc_bl(0x5328, 0x98024) +   # bl strstr(x0, x1)
        bytes.fromhex("800000b5") + # cbnz x0, +16 (0x533c)
        bytes.fromhex("e00b40f9") + # ldr x0, [sp, #0x10]
        enc_adr(0x5334, 0x5344, 1) +# adr x1, #0x5344 ("0xposeidon")
        enc_bl(0x5338, 0x98024) +   # bl strstr(x0, "0xposeidon")
        bytes.fromhex("fd7bc2a8") + # ldp x29, x30, [sp], #0x20
        RET +
        b"0xposeidon\x00\x00"
    )
    hk[0x5320 : 0x5320 + len(fcode)] = fcode
    hk[0x12F54:0x12F58] = enc_bl(0x12F54, 0x5320)

    # Build diff table AFTER all __text edits (including pproof at 0x5240), stored at 0xB2500 (outside __text)
    diffs = bytearray()
    i = 0x4000
    while i < 0x97DE4:
        if hk[i] != data[i]:
            start = i
            while i < 0x97DE4 and hk[i] != data[i]:
                i += 1
            length = i - start
            diffs += struct.pack("<II", start - 0x4000, length)
            diffs += data[start:i]
            if len(diffs) % 4:
                diffs += b"\x00" * (4 - (len(diffs) % 4))
        else:
            i += 1
    diffs += struct.pack("<II", 0xFFFFFFFF, 0)
    assert 0xB2500 + len(diffs) <= 0xB4000, f"diff table too big: {len(diffs)}"
    assert all(b == 0 for b in hk[0xB2500 : 0xB2500 + len(diffs)]), "0xB2500..0xB4000 not zero"
    hk[0xB2500 : 0xB2500 + len(diffs)] = diffs

    return bytes(hk)


def inject_load_dylib(client: bytearray, dylib_name: str = DEFAULT_DYLIB_NAME) -> None:
    if struct.unpack_from("<I", client, 0)[0] != MH_MAGIC_64 or struct.unpack_from("<I", client, 4)[0] != CPU_TYPE_ARM64:
        raise ValueError("client is not arm64 Mach-O")
    load_name = f"@executable_path/Frameworks/{dylib_name}\0".encode("utf-8")
    ncmds, sizeofcmds = struct.unpack_from("<II", client, 16)
    insert_at = 32 + sizeofcmds
    size = (24 + len(load_name) + 7) & ~7
    if insert_at + size > 0x4000 or any(client[insert_at : insert_at + size]):
        raise ValueError("no zero padding for LC_LOAD_DYLIB")
    cmd = struct.pack("<IIIIII", LC_LOAD_DYLIB, size, 24, 0, 0, 0) + load_name
    client[insert_at : insert_at + size] = cmd.ljust(size, b"\x00")
    struct.pack_into("<II", client, 16, ncmds + 1, sizeofcmds + size)


def patch_client(data: bytes, dylib: bytes | None = None, dylib_name: str = DEFAULT_DYLIB_NAME) -> bytes:
    if sha256(data) != CLIENT_SHA256:
        raise ValueError("client binary SHA-256 differs from v155")
    out = bytearray(data)
    for off, orig, rep in CLIENT_PATCHES:
        if orig is not None and bytes(out[off : off + len(orig)]) != orig:
            raise ValueError(f"client bytes mismatch at 0x{off:x}")
        out[off : off + len(rep)] = rep
    if dylib is not None:
        inject_load_dylib(out, dylib_name)
    return bytes(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Path to original v155 IPA")
    parser.add_argument("output", type=Path, help="Path to destination patched IPA")
    parser.add_argument("--dylib", type=Path, default=None, help="Optional .dylib to embed into Frameworks/")
    parser.add_argument("--dylib-name", default=DEFAULT_DYLIB_NAME, help="Embedded framework filename (default: 0xposeidon.dylib)")
    args = parser.parse_args()

    dylib_data = args.dylib.read_bytes() if args.dylib else None
    dylib_member = f"Payload/client.app/Frameworks/{args.dylib_name}"
    with zipfile.ZipFile(args.source, "r") as src, zipfile.ZipFile(args.output, "w", zipfile.ZIP_DEFLATED) as dst:
        dst.comment = src.comment
        for info in src.infolist():
            data = src.read(info)
            if info.filename == HK_MEMBER:
                data = patch_hk(data)
            elif info.filename == CLIENT_MEMBER:
                data = patch_client(data, dylib_data, args.dylib_name)
            dst.writestr(info, data)
        if dylib_data is not None:
            zi = zipfile.ZipInfo(dylib_member)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o100755 << 16
            dst.writestr(zi, dylib_data)
    print("Patched v155 IPA written to:", args.output)


if __name__ == "__main__":
    main()
