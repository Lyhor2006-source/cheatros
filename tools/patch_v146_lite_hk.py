"""Patch v146 Lite HK.framework to disable unauthorized modification detection."""
import argparse
import hashlib
import zipfile
from pathlib import Path

# v146 Lite specific
LITE_HK_SHA256 = "6fe52872c85db389b6a80ba6542790b309c47508e6376989e1fae02cddcc5151"
HK_MEMBER = "Payload/client.app/Frameworks/HK.framework/HK"

# Patch opcodes
NOP = bytes.fromhex("1f2003d5")  # nop
RET = bytes.fromhex("c0035fd6")  # ret

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def find_pattern(data: bytes, pattern: bytes) -> list:
    """Find all occurrences of pattern in data."""
    matches = []
    start = 0
    while True:
        pos = data.find(pattern, start)
        if pos == -1:
            break
        matches.append(pos)
        start = pos + 1
    return matches

def patch_hk_lite(data: bytes) -> tuple[bytes, list]:
    """Patch HK.framework to disable detection."""
    current_hash = sha256(data)
    print(f"Current HK SHA256: {current_hash}")
    
    out = bytearray(data)
    patches_applied = []
    
    # Pattern 1: Look for dyld_register_func_for_add_image call pattern
    # This is typically: BL (branch with link) followed by image callback setup
    # We'll search for common ARM64 patterns that register image callbacks
    
    # Pattern 2: Look for the "unauthorized" string and trace back to the check
    unauthorized_patterns = [
        b"unauthorized",
        b"Unauthorized",
        b"modification",
        b"detected"
    ]
    
    # Find detection routine by looking for suspicious branch patterns near "unauthorized"
    for pattern in unauthorized_patterns:
        matches = find_pattern(data, pattern)
        if matches:
            print(f"Found '{pattern.decode()}' at offsets: {[hex(m) for m in matches]}")
    
    # Common anti-tamper patterns in ARM64:
    # 1. dyld image callbacks - typically at initialization
    # 2. Code signature checks
    # 3. Loaded dylib enumeration
    
    # For v146 Lite, we'll apply similar patches to Ultra but at different offsets
    # Let's search for the report sender pattern (STP with specific registers)
    
    # Pattern: STP x29, x30, [sp, #-XX]! (function prologue of report sender)
    # This is typically: fd 7b XX a9 or fc 6f XX a9
    report_patterns = [
        bytes.fromhex("fc6fbba9"),  # stp x28, x27, [sp, #-0x50]!
        bytes.fromhex("fc6fbaa9"),  # stp x28, x27, [sp, #-0x60]!
        bytes.fromhex("fd7bbfa9"),  # stp x29, x30, [sp, #-0x10]!
        bytes.fromhex("fd7bbea9"),  # stp x29, x30, [sp, #-0x20]!
    ]
    
    for pattern in report_patterns:
        matches = find_pattern(out, pattern)
        for offset in matches:
            # Verify this looks like a function entry
            if offset % 4 == 0 and offset < len(out) - 100:
                print(f"Found potential report sender at 0x{offset:x}: {pattern.hex()}")
                # Patch with RET to make function return immediately
                out[offset:offset+4] = RET
                patches_applied.append((offset, pattern, RET))
    
    # Pattern: BL instruction to dyld_register_func_for_add_image
    # Format: 94XXXXXX (BL with 26-bit signed offset)
    # We'll look for suspicious BL calls in the initialization section
    for i in range(0, min(0x10000, len(out) - 4), 4):
        opcode = int.from_bytes(out[i:i+4], 'little')
        # Check if this is a BL instruction (bits 31-26 = 0b100101)
        if (opcode & 0xFC000000) == 0x94000000:
            # This is a BL, check if it's in suspicious init code
            if i < 0x5000:  # Early initialization
                # NOP it out to prevent callback registration
                print(f"NOPing BL at 0x{i:x}")
                out[i:i+4] = NOP
                patches_applied.append((i, out[i:i+4], NOP))
    
    if not patches_applied:
        print("WARNING: No patches applied - detection may still trigger")
    
    return bytes(out), patches_applied

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Source IPA")
    parser.add_argument("output", type=Path, help="Output patched IPA")
    args = parser.parse_args()
    
    if args.source.resolve() == args.output.resolve():
        parser.error("output must differ from source")
    
    if args.output.exists():
        parser.error(f"output already exists: {args.output}")
    
    print(f"Patching {args.source}...")
    
    with zipfile.ZipFile(args.source, "r") as src:
        if HK_MEMBER not in src.namelist():
            raise ValueError(f"missing {HK_MEMBER}")
        
        with zipfile.ZipFile(args.output, "w", compression=zipfile.ZIP_DEFLATED) as dst:
            dst.comment = src.comment
            for info in src.infolist():
                data = src.read(info)
                if info.filename == HK_MEMBER:
                    print(f"\nPatching {HK_MEMBER}...")
                    print(f"Original SHA256: {sha256(data)}")
                    data, patches = patch_hk_lite(data)
                    print(f"Patched SHA256: {sha256(data)}")
                    print(f"Applied {len(patches)} patches")
                dst.writestr(info, data)
    
    print(f"\n✅ Patched IPA created: {args.output}")
    print("⚠️  This IPA is UNSIGNED - sign before installing")

if __name__ == "__main__":
    main()
