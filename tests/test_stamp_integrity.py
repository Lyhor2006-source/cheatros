import struct
import tempfile
import unittest
from pathlib import Path

from tools.stamp_integrity import (
    LC_CODE_SIGNATURE,
    LC_SEGMENT_64,
    MH_MAGIC_64,
    PKIT_CHUNK_SIZE,
    PKIT_HEADER_FMT,
    PKIT_MAGIC,
    PKIT_TOTAL_SIZE,
    PKIT_VERSION,
    parse_macho64,
    stamp_binary,
)


def _make_synthetic_macho(text_bytes: bytes, extra_sig_bytes: bytes = b"SIG1") -> bytes:
    """Build a minimal 64-bit Mach-O with __TEXT.__text, __DATA_CONST.__pkit, __LINKEDIT, and LC_CODE_SIGNATURE."""
    def seg_cmd(segname: str, sections: list[tuple[str, str, int, int]]) -> bytes:
        cmdsize = 72 + 80 * len(sections)
        out = bytearray()
        out += struct.pack(
            "<II16sQQQQIIII",
            LC_SEGMENT_64,
            cmdsize,
            segname.encode("ascii").ljust(16, b"\x00"),
            0,
            0,
            0,
            0,
            0,
            0,
            len(sections),
            0,
        )
        for s_name, s_seg, s_size, s_off in sections:
            out += struct.pack(
                "<16s16sQQIIIIIIII",
                s_name.encode("ascii").ljust(16, b"\x00"),
                s_seg.encode("ascii").ljust(16, b"\x00"),
                0,
                s_size,
                s_off,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
            )
        return bytes(out)

    text_off = 0x1000
    pkit_off = 0x1000 + len(text_bytes)
    pkit_off = (pkit_off + 0xF) & ~0xF

    lc_text = seg_cmd("__TEXT", [("__text", "__TEXT", len(text_bytes), text_off)])
    lc_data = seg_cmd("__DATA_CONST", [("__pkit", "__DATA_CONST", PKIT_TOTAL_SIZE, pkit_off)])
    lc_linkedit = seg_cmd("__LINKEDIT", [])
    lc_codesig = struct.pack("<IIII", LC_CODE_SIGNATURE, 16, 0x9000, len(extra_sig_bytes))

    all_lcs = lc_text + lc_data + lc_linkedit + lc_codesig
    hdr = struct.pack("<IIIIIIII", MH_MAGIC_64, 0x0100000C, 0, 6, 4, len(all_lcs), 0, 0)

    total_len = pkit_off + PKIT_TOTAL_SIZE + 64
    buf = bytearray(total_len)
    buf[0 : len(hdr)] = hdr
    buf[32 : 32 + len(all_lcs)] = all_lcs
    buf[text_off : text_off + len(text_bytes)] = text_bytes
    buf[pkit_off : pkit_off + 24] = struct.pack(
        PKIT_HEADER_FMT, PKIT_MAGIC, PKIT_VERSION, 0, PKIT_CHUNK_SIZE, 0, 0
    )
    return bytes(buf)


class TestStampIntegrity(unittest.TestCase):
    def test_stamp_verify_and_tamper_detection(self) -> None:
        raw = _make_synthetic_macho(b"\x1f\x20\x03\xd5" * 70000)  # >256 KB -> 2 chunks
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "test.dylib"
            p.write_bytes(raw)
            text_hex, lc_hex, count = stamp_binary(p, verify_only=False)
            self.assertEqual(count, 2)
            self.assertEqual(len(text_hex), 64)
            self.assertEqual(len(lc_hex), 64)

            # Verify passes on stamped binary
            v_text, v_lc, v_cnt = stamp_binary(p, verify_only=True)
            self.assertEqual((v_text, v_lc, v_cnt), (text_hex, lc_hex, count))

            # Simulating codesign (mutating LC_CODE_SIGNATURE size) must STILL verify
            resigned = bytearray(p.read_bytes())
            # Flip LC_CODE_SIGNATURE data size (last 4 bytes of load commands)
            lc_end = 32 + struct.unpack("<I", resigned[20:24])[0]
            resigned[lc_end - 4 : lc_end] = struct.pack("<I", 0x4321)
            p.write_bytes(resigned)
            stamp_binary(p, verify_only=True)

            # Patching 1 byte in __TEXT.__text must FAIL verification
            tampered = bytearray(p.read_bytes())
            tampered[0x1004] ^= 0xFF
            p.write_bytes(tampered)
            with self.assertRaises(ValueError):
                stamp_binary(p, verify_only=True)

    def test_parse_existing_build_out_dylib(self) -> None:
        dylib = Path(__file__).resolve().parents[1] / "build_out" / "0xposeidon.dylib"
        if not dylib.exists():
            self.skipTest("build_out/0xposeidon.dylib not present")
        (text_off, text_sz), _pkit, lc_sha = parse_macho64(dylib.read_bytes())
        self.assertGreater(text_off, 0)
        self.assertGreater(text_sz, 0)
        self.assertEqual(len(lc_sha), 32)


if __name__ == "__main__":
    unittest.main()
