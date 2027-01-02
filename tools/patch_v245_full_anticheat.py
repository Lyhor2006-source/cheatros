"""Full anti-cheat patcher and injector for ROS Hariki iOS v245 IPA.

Verified against ROS-Hariki-v245-Universal-Player-unsigned.ipa:
- Payload/client.app/client: identical SHA-256 to v233/v155 (all 9 client patches apply unchanged).
- Payload/client.app/script.npk: identical SHA-256 to v233/v155.
- Payload/client.app/rosauthhook.dylib: identical SHA-256 to v233/v155.
- Payload/client.app/Frameworks/HK.framework/HK: updated v245 binary (922,384 bytes),
  all integrity, Mach-O LC_LOAD_DYLIB/segment tamper scanner (FUN_0000ece4),
  kick/ban/review-report, X-ROS-Check, ac-heartbeat, pproof, shotipc, and 0xposeidon
  filter patches ported and byte-verified.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import zipfile
from pathlib import Path

CLIENT_SHA256 = "27ebb92b0d774bef1d56c21fccf339a58be101ca835c7eb710b4ef94b5c47fce"
HK_SHA256 = "e29a45e15c5f0d2b43d65a58036a28d30617ee4f1cbdcbeaca543ecaf36e0f39"

CLIENT_TEXT_SHA256 = bytes.fromhex("9d8e04bfd4957a846e654a39db55662839d31ce9c6efb76c6743418a74299275")
HK_TEXT_SHA256 = bytes.fromhex("6182d63d4fcdafc920a1a79c0fd6466359a78a9530681ec67010d57ae8f6f79d")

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
    (0xACE0, None, MOV_W0_1_RET),   # prologue_scanner -> always true
    (0x48B8, None, MOV_W0_0_RET),   # sha256_self_check -> always pass
    (0xAF48, None, MOV_W0_0_RET),   # sha256_self_check_2 -> always pass
    (0xECE4, None, MOV_W0_1_RET),   # NEW v245: client Mach-O LC_LOAD_DYLIB/segment/LC_MAIN tamper scanner -> always clean (true)
    (0xF088, None, MOV_W0_0_RET),   # c_func_hook_scanner -> 0 (clean)
    (0xF298, None, MOV_W0_0_RET),   # objc_imp_hook_scanner -> 0 (clean)

    # Kick / ban / alert / exit / review-report handlers
    (0x4BA8, None, RET),
    (0x8D28, None, RET),            # HTTP POST review/ban report uploader
    (0x98B4, None, RET),
    (0x14538, None, RET),

    # Detection routines & shotipc
    (0x4C3C, None, RET),            # det_5174 (leaves 0x4C40..0x4E60 as trampoline cave)
    (0x1208C, None, MOV_W0_0_RET),  # isAcShotPath ("ac_shot.jpg") -> 0 (never composite overlays onto ac_shot.jpg)
    (0x145A4, None, RET),           # det_15DA4
    (0x6238, None, RET),            # det_66A8
    (0x14644, None, RET),           # com.hariki.ac.shotipc watcher

    # X-ROS-Check header anti-cheat bypasses
    (0x4C608, bytes.fromhex("08080054"), bytes.fromhex("40000014")),
    (0x4C7BC, bytes.fromhex("f7079f1a"), bytes.fromhex("17008052")),
    (0x4D03C, bytes.fromhex("400200b4"), bytes.fromhex("12000014")),

    # ac-heartbeat task_info & dylib flags
    (0xF7DC, bytes.fromhex("29410054"), enc_b(0xF7DC, 0x10000)),
    (0xFBD0, bytes.fromhex("28008052"), bytes.fromhex("08008052")),
    (0xFC60, bytes.fromhex("28008052"), bytes.fromhex("08008052")),
    (0xFC80, bytes.fromhex("28008052"), bytes.fromhex("08008052")),
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def patch_hk(data: bytes) -> bytes:
    if sha256(data) != HK_SHA256:
        raise ValueError("HK binary SHA-256 differs from v245")
    hk = bytearray(data)
    for off, orig, rep in HK_PATCHES:
        if orig is not None and bytes(hk[off : off + len(orig)]) != orig:
            raise ValueError(f"HK bytes mismatch at 0x{off:x}")
        hk[off : off + len(rep)] = rep

    # Trampoline cave inside det_5174 body (0x4C40..0x4E60)
    hk[0x4C40:0x4C60] = CLIENT_TEXT_SHA256
    hk[0x4C60:0x4C80] = HK_TEXT_SHA256
    hk[0x4C80:0x4C91] = b"6182d63d4fcdafc9\x00"
    hk[0x4C98:0x4CA9] = b"9d8e04bfd4957a84\x00"

    t1 = enc_adr(0x4CB0, 0x4C40, 9) + bytes.fromhex("200540ad") + enc_adr(0x4CB8, 0xD5BBA, 8) + bytes.fromhex("000500ad") + enc_b(0x4CC0, 0xFD50)
    hk[0x4CB0 : 0x4CB0 + len(t1)] = t1
    hk[0xFD3C:0xFD40] = enc_b(0xFD3C, 0x4CB0)

    t2 = enc_adr(0x4CC4, 0x4C60, 9) + bytes.fromhex("200540ad000500ad") + enc_b(0x4CD0, 0xFBA0)
    hk[0x4CC4 : 0x4CC4 + len(t2)] = t2
    hk[0xFB94:0xFB98] = enc_b(0xFB94, 0x4CC4)

    t3 = enc_adr(0x4CD4, 0x4C80, 9) + bytes.fromhex("282940a9282800a93f400039") + RET
    hk[0x4CD4 : 0x4CD4 + len(t3)] = t3
    hk[0x4C6EC:0x4C6F0] = enc_bl(0x4C6EC, 0x4CD4)

    t4 = enc_adr(0x4CE8, 0x4C98, 9) + bytes.fromhex("282940a9282800a93f400039") + RET
    hk[0x4CE8 : 0x4CE8 + len(t4)] = t4
    hk[0x4C724:0x4C728] = enc_bl(0x4C724, 0x4CE8)

    # pproof 4KB-page revert hook at 0x7644 (bl #0xA44C8 -> bl #0x4D00)
    hk[0x7644:0x7648] = enc_bl(0x7644, 0x4D00)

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
        ("after_copy", ("adr", 9, 0xC0F00)),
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
        (None, ("bl", 0xA44C8)),
        (None, bytes.fromhex("fd7b40a9")),  # ldp x29, x30, [sp]
        (None, bytes.fromhex("f35341a9")),  # ldp x19, x20, [sp, #0x10]
        (None, bytes.fromhex("f55b42a9")),  # ldp x21, x22, [sp, #0x20]
        (None, bytes.fromhex("f76343a9")),  # ldp x23, x24, [sp, #0x30]
        (None, bytes.fromhex("ff030191")),  # add sp, sp, #0x40
        (None, bytes.fromhex("ff074091")),  # add sp, sp, #0x1000
        (None, RET),
    ]
    labels = {lbl: 0x4D00 + idx * 4 for idx, (lbl, _) in enumerate(insns) if lbl is not None}
    cond_map = {"b.eq": 0, "b.hs": 2, "b.lo": 3}
    pproof = bytearray()
    for idx, (_, op) in enumerate(insns):
        pc = 0x4D00 + idx * 4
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
    assert 0x4D00 + len(pproof) <= 0x4DE0, f"pproof code too big: {len(pproof)}"
    hk[0x4D00 : 0x4D00 + len(pproof)] = pproof

    # 0x4DE0: dual strstr filter for 0xF96C (skip /Frameworks/libswift AND 0xposeidon)
    fcode = (
        bytes.fromhex("fd7bbea9") + # stp x29, x30, [sp, #-0x20]!
        bytes.fromhex("e00b00f9") + # str x0, [sp, #0x10]
        enc_bl(0x4DE8, 0xA4534) +   # bl strstr(x0, x1)
        bytes.fromhex("800000b5") + # cbnz x0, +16
        bytes.fromhex("e00b40f9") + # ldr x0, [sp, #0x10]
        enc_adr(0x4DF4, 0x4E08, 1) +# adr x1, #0x4E08
        enc_bl(0x4DF8, 0xA4534) +   # bl strstr(x0, "0xposeidon")
        bytes.fromhex("fd7bc2a8") + # ldp x29, x30, [sp], #0x20
        RET +
        b"0xposeidon\x00\x00"
    )
    hk[0x4DE0 : 0x4DE0 + len(fcode)] = fcode
    hk[0xF96C:0xF970] = enc_bl(0xF96C, 0x4DE0)

    # Build diff table AFTER all __text edits, stored at 0xC0F00..0xC2A00 (outside __text)
    diffs = bytearray()
    i = 0x4000
    while i < 0xA42AC:
        if hk[i] != data[i]:
            start = i
            while i < 0xA42AC and hk[i] != data[i]:
                i += 1
            length = i - start
            diffs += struct.pack("<II", start - 0x4000, length)
            diffs += data[start:i]
            if len(diffs) % 4:
                diffs += b"\x00" * (4 - (len(diffs) % 4))
        else:
            i += 1
    diffs += struct.pack("<II", 0xFFFFFFFF, 0)
    assert 0xC0F00 + len(diffs) <= 0xC2A00, f"diff table too big: {len(diffs)}"
    assert all(b == 0 for b in hk[0xC0F00 : 0xC0F00 + len(diffs)]), "0xC0F00..0xC2A00 not zero"
    hk[0xC0F00 : 0xC0F00 + len(diffs)] = diffs

    return bytes(hk)


def inject_load_dylib(client: bytearray, dylib_name: str = DEFAULT_DYLIB_NAME) -> None:
    magic, cputype, _, _, ncmds, sizeofcmds, _, _ = struct.unpack_from("<IIIIIIII", client, 0)
    if magic != MH_MAGIC_64 or cputype != CPU_TYPE_ARM64:
        raise ValueError("Unsupported client Mach-O header")
    install_name = f"@executable_path/Frameworks/{dylib_name}".encode("utf-8") + b"\x00"
    cmd_size = (24 + len(install_name) + 7) & ~7
    pad_start = 32 + sizeofcmds
    if any(b != 0 for b in client[pad_start : pad_start + cmd_size]):
        raise ValueError("Not enough Mach-O header padding for LC_LOAD_DYLIB")
    load_cmd = struct.pack("<IIIIII", LC_LOAD_DYLIB, cmd_size, 24, 2, 0x10000, 0x10000) + install_name
    load_cmd += b"\x00" * (cmd_size - len(load_cmd))
    client[pad_start : pad_start + cmd_size] = load_cmd
    struct.pack_into("<II", client, 16, ncmds + 1, sizeofcmds + cmd_size)


def patch_client(data: bytes, dylib_name: str | None = None) -> bytes:
    if sha256(data) != CLIENT_SHA256:
        raise ValueError("client binary SHA-256 differs from v245")
    client = bytearray(data)
    for off, orig, rep in CLIENT_PATCHES:
        if orig is not None and bytes(client[off : off + len(orig)]) != orig:
            raise ValueError(f"client bytes mismatch at 0x{off:x}")
        client[off : off + len(rep)] = rep
    if dylib_name:
        inject_load_dylib(client, dylib_name)
    return bytes(client)


def patch_ipa(source_ipa: Path, output_ipa: Path, dylib_path: Path | None = None, dylib_name: str = DEFAULT_DYLIB_NAME) -> None:
    if dylib_path is not None and not dylib_path.is_file():
        raise FileNotFoundError(dylib_path)
    with zipfile.ZipFile(source_ipa, "r") as zin, zipfile.ZipFile(output_ipa, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zout:
        for info in zin.infolist():
            raw = zin.read(info.filename)
            if info.filename == HK_MEMBER:
                raw = patch_hk(raw)
            elif info.filename == CLIENT_MEMBER:
                raw = patch_client(raw, dylib_name if dylib_path is not None else None)
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.create_system = info.create_system
            zout.writestr(zi, raw)
        if dylib_path is not None:
            zi = zipfile.ZipInfo(f"Payload/client.app/Frameworks/{dylib_name}")
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o100755 << 16
            zout.writestr(zi, dylib_path.read_bytes())


def main() -> None:
    p = argparse.ArgumentParser(description="Patch ROS Hariki v245 IPA anti-cheat and optionally inject 0xposeidon.dylib")
    p.add_argument("source", type=Path, help="Original v245 IPA")
    p.add_argument("output", type=Path, help="Output patched IPA")
    p.add_argument("--dylib", type=Path, default=None, help="Optional dylib to inject into Frameworks/")
    p.add_argument("--dylib-name", default=DEFAULT_DYLIB_NAME, help="Dylib filename inside Frameworks/")
    args = p.parse_args()
    patch_ipa(args.source, args.output, args.dylib, args.dylib_name)
    print(f"Patched v245 IPA written to: {args.output}")


if __name__ == "__main__":
    main()
