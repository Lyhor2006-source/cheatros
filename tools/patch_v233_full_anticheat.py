"""Full anti-cheat patcher and injector for ROS Hariki iOS v233 IPA.

Verified against ROS-Hariki-v233-Universal-Player-unsigned.ipa:
- Payload/client.app/client: identical SHA-256 to v155 (all 9 client patches apply unchanged).
- Payload/client.app/script.npk: identical SHA-256 to v155.
- Payload/client.app/rosauthhook.dylib: identical SHA-256 to v155.
- Payload/client.app/Frameworks/HK.framework/HK: updated v233 binary (922,384 bytes),
  all integrity, kick/ban, X-ROS-Check, ac-heartbeat, pproof, shotipc, and 0xposeidon
  filter patches ported and byte-verified.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import zipfile
from pathlib import Path

CLIENT_SHA256 = "27ebb92b0d774bef1d56c21fccf339a58be101ca835c7eb710b4ef94b5c47fce"
HK_SHA256 = "4b1811217785d1784650fe0a995ef58780a180dc2bbb554b3975407452ee113f"

CLIENT_TEXT_SHA256 = bytes.fromhex("9d8e04bfd4957a846e654a39db55662839d31ce9c6efb76c6743418a74299275")
HK_TEXT_SHA256 = bytes.fromhex("b0cd29064f935cd24042388bc9e815de683bb93c33cad243a8fb06d33c380905")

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
    (0xACAC, None, MOV_W0_1_RET),   # prologue_scanner -> always true
    (0x48B8, None, MOV_W0_0_RET),   # sha256_self_check -> always pass
    (0xAF14, None, MOV_W0_0_RET),   # sha256_self_check_2 -> always pass
    (0xECB0, None, MOV_W0_0_RET),   # c_func_hook_scanner -> 0 (clean)
    (0xEEC0, None, MOV_W0_0_RET),   # objc_imp_hook_scanner -> 0 (clean)

    # Kick / ban / alert / exit / review-report handlers
    (0x4B98, None, RET),
    (0x8CF4, None, RET),            # HTTP POST review/ban report uploader (ios_module_review, py:*, etc.)
    (0x9880, None, RET),
    (0x140E0, None, RET),

    # Detection routines & shotipc
    (0x4C2C, None, RET),            # det_5174 (leaves 0x4C30..0x4E50 as trampoline cave)
    (0x11C34, None, MOV_W0_0_RET),  # isAcShotPath ("ac_shot.jpg") -> 0 (never composite overlays onto ac_shot.jpg)
    (0x1414C, None, RET),           # det_15DA4
    (0x6204, None, RET),            # det_66A8
    (0x141EC, None, RET),           # com.hariki.ac.shotipc watcher

    # X-ROS-Check header anti-cheat bypasses
    (0x4BA5C, bytes.fromhex("08080054"), bytes.fromhex("40000014")),
    (0x4BC10, bytes.fromhex("f7079f1a"), bytes.fromhex("17008052")),
    (0x4C490, bytes.fromhex("400200b4"), bytes.fromhex("12000014")),

    # ac-heartbeat task_info & dylib flags
    (0xF404, bytes.fromhex("493d0054"), enc_b(0xF404, 0xFBAC)),
    (0xF74C, None, NOP),
    (0xF7F4, bytes.fromhex("28008052"), bytes.fromhex("08008052")),
    (0xF900, bytes.fromhex("28008052"), bytes.fromhex("08008052")),
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def patch_hk(data: bytes) -> bytes:
    if sha256(data) != HK_SHA256:
        raise ValueError("HK binary SHA-256 differs from v233")
    hk = bytearray(data)
    for off, orig, rep in HK_PATCHES:
        if orig is not None and bytes(hk[off : off + len(orig)]) != orig:
            raise ValueError(f"HK bytes mismatch at 0x{off:x}")
        hk[off : off + len(rep)] = rep

    # Trampoline cave inside det_5174 body (0x4C30..0x4E50)
    hk[0x4C30:0x4C50] = CLIENT_TEXT_SHA256
    hk[0x4C50:0x4C70] = HK_TEXT_SHA256
    hk[0x4C70:0x4C81] = b"b0cd29064f935cd2\x00"
    hk[0x4C88:0x4C99] = b"9d8e04bfd4957a84\x00"

    t1 = enc_adr(0x4CA0, 0x4C30, 9) + bytes.fromhex("200540ad") + enc_adr(0x4CA8, 0xD5B1A, 8) + bytes.fromhex("000500ad") + enc_b(0x4CB0, 0xF8B8)
    hk[0x4CA0 : 0x4CA0 + len(t1)] = t1
    hk[0xF8A8:0xF8AC] = enc_b(0xF8A8, 0x4CA0)

    t2 = enc_adr(0x4CB4, 0x4C50, 9) + bytes.fromhex("200540ad000500ad") + enc_b(0x4CC0, 0xF7C8)
    hk[0x4CB4 : 0x4CB4 + len(t2)] = t2
    hk[0xF7BC:0xF7C0] = enc_b(0xF7BC, 0x4CB4)

    t3 = enc_adr(0x4CC4, 0x4C70, 9) + bytes.fromhex("282940a9282800a93f400039") + RET
    hk[0x4CC4 : 0x4CC4 + len(t3)] = t3
    hk[0x4BB40:0x4BB44] = enc_bl(0x4BB40, 0x4CC4)

    t4 = enc_adr(0x4CD8, 0x4C88, 9) + bytes.fromhex("282940a9282800a93f400039") + RET
    hk[0x4CD8 : 0x4CD8 + len(t4)] = t4
    hk[0x4BB78:0x4BB7C] = enc_bl(0x4BB78, 0x4CD8)

    # pproof 4KB-page revert hook at 0x7610 (bl #0xA391C -> bl #0x4CF0)
    hk[0x7610:0x7614] = enc_bl(0x7610, 0x4CF0)

    def enc_bcond(src: int, dst: int, cond: int) -> bytes:
        return struct.pack("<I", 0x54000000 | ((((dst - src) // 4) & 0x7FFFF) << 5) | cond)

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
        ("after_copy", ("adr", 9, 0xC2500)),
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
        (None, ("bl", 0xA391C)),
        (None, bytes.fromhex("fd7b40a9")),  # ldp x29, x30, [sp]
        (None, bytes.fromhex("f35341a9")),  # ldp x19, x20, [sp, #0x10]
        (None, bytes.fromhex("f55b42a9")),  # ldp x21, x22, [sp, #0x20]
        (None, bytes.fromhex("f76343a9")),  # ldp x23, x24, [sp, #0x30]
        (None, bytes.fromhex("ff030191")),  # add sp, sp, #0x40
        (None, bytes.fromhex("ff074091")),  # add sp, sp, #0x1000
        (None, RET),
    ]
    labels = {lbl: 0x4CF0 + idx * 4 for idx, (lbl, _) in enumerate(insns) if lbl is not None}
    cond_map = {"b.eq": 0, "b.hs": 2, "b.lo": 3}
    pproof = bytearray()
    for idx, (_, op) in enumerate(insns):
        pc = 0x4CF0 + idx * 4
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
    assert 0x4CF0 + len(pproof) <= 0x4DD0, f"pproof code too big: {len(pproof)}"
    hk[0x4CF0 : 0x4CF0 + len(pproof)] = pproof

    # 0x4DD0: dual strstr filter for 0xF594 (skip /Frameworks/libswift AND 0xposeidon)
    fcode = (
        bytes.fromhex("fd7bbea9") + # stp x29, x30, [sp, #-0x20]!
        bytes.fromhex("e00b00f9") + # str x0, [sp, #0x10]
        enc_bl(0x4DD8, 0xA3988) +   # bl strstr(x0, x1)
        bytes.fromhex("800000b5") + # cbnz x0, +16
        bytes.fromhex("e00b40f9") + # ldr x0, [sp, #0x10]
        enc_adr(0x4DE4, 0x4DF8, 1) +# adr x1, #0x4DF8
        enc_bl(0x4DE8, 0xA3988) +   # bl strstr(x0, "0xposeidon")
        bytes.fromhex("fd7bc2a8") + # ldp x29, x30, [sp], #0x20
        RET +
        b"0xposeidon\x00\x00"
    )
    hk[0x4DD0 : 0x4DD0 + len(fcode)] = fcode
    hk[0xF594:0xF598] = enc_bl(0xF594, 0x4DD0)

    # Build diff table AFTER all __text edits, stored at 0xC2500..0xC4000 (outside __text)
    diffs = bytearray()
    i = 0x4000
    while i < 0xA3700:
        if hk[i] != data[i]:
            start = i
            while i < 0xA3700 and hk[i] != data[i]:
                i += 1
            length = i - start
            diffs += struct.pack("<II", start - 0x4000, length)
            diffs += data[start:i]
            if len(diffs) % 4:
                diffs += b"\x00" * (4 - (len(diffs) % 4))
        else:
            i += 1
    diffs += struct.pack("<II", 0xFFFFFFFF, 0)
    assert 0xC2500 + len(diffs) <= 0xC4000, f"diff table too big: {len(diffs)}"
    assert all(b == 0 for b in hk[0xC2500 : 0xC2500 + len(diffs)]), "0xC2500..0xC4000 not zero"
    hk[0xC2500 : 0xC2500 + len(diffs)] = diffs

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
        raise ValueError("client binary SHA-256 differs from v233")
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
    parser.add_argument("source", type=Path, help="Path to original v233 IPA")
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
    print("Patched v233 IPA written to:", args.output)


if __name__ == "__main__":
    main()
