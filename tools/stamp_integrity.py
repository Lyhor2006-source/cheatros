#!/usr/bin/env python3
"""
Post-build Mach-O 64-bit integrity stamper for 0xposeidon.dylib.

Computes SHA-256 digests of:
  1. __TEXT.__text in 256 KB (0x40000) chunks + full __TEXT.__text
  2. All Mach-O load commands except LC_CODE_SIGNATURE (0x1D) and LC_SEGMENT_64(__LINKEDIT)

Writes the digests and sets enabled=1 inside the reserved __DATA_CONST,__pkit section
matching SelfIntegrity.mm (PkitTable). Must run AFTER `strip -x` and BEFORE `codesign`.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
from pathlib import Path
from typing import Optional, Tuple

MH_MAGIC_64 = 0xFEEDFACF
LC_SEGMENT_64 = 0x19
LC_CODE_SIGNATURE = 0x1D

PKIT_MAGIC = b"PKIT"
PKIT_VERSION = 1
PKIT_CHUNK_SIZE = 0x40000
PKIT_MAX_CHUNKS = 64
PKIT_HEADER_FMT = "<4sIIIII"  # magic, version, enabled, chunk_size, chunk_count, text_size (24 B)
PKIT_TOTAL_SIZE = 24 + 32 + 32 + PKIT_MAX_CHUNKS * 32  # 2136 B


def _cstr16(raw: bytes) -> str:
    return raw.split(b"\x00", 1)[0].decode("ascii", errors="replace")


def parse_macho64(data: bytes) -> Tuple[Tuple[int, int], Optional[Tuple[int, int]], bytes]:
    """
    Return ((text_off, text_size), (pkit_off, pkit_size) | None, load_cmds_sha256).
    """
    if len(data) < 32:
        raise ValueError("File too small to be a Mach-O 64-bit binary")
    magic, _cputype, _cpusub, _filetype, ncmds, sizeofcmds, _flags, _reserved = struct.unpack(
        "<IIIIIIII", data[:32]
    )
    if magic != MH_MAGIC_64:
        raise ValueError(f"Unsupported Mach-O magic {magic:#x} (expected {MH_MAGIC_64:#x})")

    text_loc: Optional[Tuple[int, int]] = None
    pkit_loc: Optional[Tuple[int, int]] = None
    lc_hasher = hashlib.sha256()

    cursor = 32
    end_cmds = 32 + sizeofcmds
    if end_cmds > len(data):
        raise ValueError("Load commands extend past EOF")

    for _ in range(ncmds):
        if cursor + 8 > end_cmds:
            raise ValueError("Truncated load command")
        cmd, cmdsize = struct.unpack("<II", data[cursor : cursor + 8])
        if cmdsize < 8 or cursor + cmdsize > end_cmds:
            raise ValueError(f"Invalid load command size {cmdsize} at {cursor:#x}")

        skip = cmd == LC_CODE_SIGNATURE
        if cmd == LC_SEGMENT_64:
            segname = _cstr16(data[cursor + 8 : cursor + 24])
            if segname == "__LINKEDIT":
                skip = True
            nsects = struct.unpack("<I", data[cursor + 64 : cursor + 68])[0]
            sect_off = cursor + 72
            for _s in range(nsects):
                sectname = _cstr16(data[sect_off : sect_off + 16])
                s_segname = _cstr16(data[sect_off + 16 : sect_off + 32])
                _addr, s_size, s_fileoff = struct.unpack("<QQI", data[sect_off + 32 : sect_off + 52])
                if s_segname == "__TEXT" and sectname == "__text":
                    text_loc = (s_fileoff, s_size)
                elif s_segname == "__DATA_CONST" and sectname == "__pkit":
                    pkit_loc = (s_fileoff, s_size)
                sect_off += 80

        if not skip:
            lc_hasher.update(data[cursor : cursor + cmdsize])
        cursor += cmdsize

    if text_loc is None:
        raise ValueError("__TEXT.__text section not found")
    return text_loc, pkit_loc, lc_hasher.digest()


def stamp_binary(path: Path, verify_only: bool = False) -> Tuple[str, str, int]:
    buf = bytearray(path.read_bytes())
    (text_off, text_size), pkit_loc, lc_sha = parse_macho64(bytes(buf))
    if pkit_loc is None:
        raise ValueError("__DATA_CONST.__pkit section not found (was SelfIntegrity.mm linked?)")

    pkit_off, pkit_size = pkit_loc
    if pkit_size < PKIT_TOTAL_SIZE:
        raise ValueError(f"__DATA_CONST.__pkit too small ({pkit_size} < {PKIT_TOTAL_SIZE})")

    magic, ver, enabled, chunk_sz, chunk_cnt, stored_text_sz = struct.unpack(
        PKIT_HEADER_FMT, buf[pkit_off : pkit_off + 24]
    )
    if magic != PKIT_MAGIC or ver != PKIT_VERSION:
        raise ValueError(f"Invalid PKIT header: magic={magic!r}, version={ver}")

    text_bytes = bytes(buf[text_off : text_off + text_size])
    full_text_sha = hashlib.sha256(text_bytes).digest()

    chunk_count = (text_size + PKIT_CHUNK_SIZE - 1) // PKIT_CHUNK_SIZE
    if chunk_count == 0 or chunk_count > PKIT_MAX_CHUNKS:
        raise ValueError(f"Chunk count {chunk_count} out of range (1..{PKIT_MAX_CHUNKS})")

    chunks = []
    for i in range(chunk_count):
        c_start = i * PKIT_CHUNK_SIZE
        c_end = min(c_start + PKIT_CHUNK_SIZE, text_size)
        chunks.append(hashlib.sha256(text_bytes[c_start:c_end]).digest())

    if verify_only:
        if enabled != 1:
            raise ValueError("PKIT table is not stamped (enabled != 1)")
        if stored_text_sz != text_size or chunk_cnt != chunk_count or chunk_sz != PKIT_CHUNK_SIZE:
            raise ValueError("PKIT header metadata mismatch")
        if bytes(buf[pkit_off + 24 : pkit_off + 56]) != lc_sha:
            raise ValueError("PKIT load_cmds_sha256 mismatch")
        if bytes(buf[pkit_off + 56 : pkit_off + 88]) != full_text_sha:
            raise ValueError("PKIT text_sha256 mismatch")
        for i, expected in enumerate(chunks):
            slot = pkit_off + 88 + i * 32
            if bytes(buf[slot : slot + 32]) != expected:
                raise ValueError(f"PKIT chunk[{i}] SHA-256 mismatch")
        return full_text_sha.hex(), lc_sha.hex(), chunk_count

    packed = bytearray()
    packed += struct.pack(
        PKIT_HEADER_FMT,
        PKIT_MAGIC,
        PKIT_VERSION,
        1,
        PKIT_CHUNK_SIZE,
        chunk_count,
        text_size,
    )
    packed += lc_sha
    packed += full_text_sha
    for digest in chunks:
        packed += digest
    packed += b"\x00" * ((PKIT_MAX_CHUNKS - chunk_count) * 32)
    assert len(packed) == PKIT_TOTAL_SIZE

    buf[pkit_off : pkit_off + PKIT_TOTAL_SIZE] = packed
    path.write_bytes(buf)
    return full_text_sha.hex(), lc_sha.hex(), chunk_count


def main() -> int:
    parser = argparse.ArgumentParser(description="Stamp or verify PKIT self-integrity in 0xposeidon.dylib")
    parser.add_argument("binary", type=Path, help="Path to 0xposeidon.dylib")
    parser.add_argument("--verify", action="store_true", help="Verify existing PKIT stamp instead of writing")
    args = parser.parse_args()

    text_hex, lc_hex, count = stamp_binary(args.binary, verify_only=args.verify)
    mode = "Verified" if args.verify else "Stamped"
    print(f"[PKIT] {mode} {args.binary} ({count} chunks)")
    print(f"[PKIT] attest_text = {text_hex}")
    print(f"[PKIT] attest_lc   = {lc_hex}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
