#!/usr/bin/env python3
"""
Inject 0xposeidon.dylib into any ROS Hariki IPA (flexible version).
Works with v146, v148, and future versions without hardcoded hashes.
"""

import argparse
import hashlib
import struct
import zipfile
from pathlib import Path


def digest(data: bytes) -> str:
    """Calculate SHA256 of data."""
    return hashlib.sha256(data).hexdigest()


def load_names(data: bytes) -> list[str]:
    """Extract load command dylib names from Mach-O binary."""
    magic = struct.unpack_from("<I", data, 0)[0]
    if magic != 0xFEEDFACF:  # MH_MAGIC_64
        raise ValueError("Not an arm64 Mach-O binary")
    
    ncmds, sizeofcmds = struct.unpack_from("<II", data, 16)
    end = 32 + sizeofcmds
    offset = 32
    names = []
    
    for _ in range(ncmds):
        if offset + 8 > len(data):
            break
        cmd, size = struct.unpack_from("<II", data, offset)
        if size < 8 or offset + size > end:
            break
        # LC_LOAD_DYLIB variants: 0xC, 0xD, 0x18, 0x1F, 0x80000018
        if cmd in (0xC, 0xD, 0x18, 0x1F, 0x80000018):
            name_offset = struct.unpack_from("<I", data, offset + 8)[0]
            name_end = data[offset + name_offset : offset + size].find(b"\0")
            if name_end >= 0:
                name = data[offset + name_offset : offset + name_offset + name_end]
                names.append(name.decode("utf-8", "replace"))
        offset += size
    
    return names


def patch_client(client: bytes, dylib_name: str) -> bytes:
    """
    Add LC_LOAD_DYLIB command to client binary.
    Finds first available zero padding after load commands.
    """
    magic = struct.unpack_from("<I", client, 0)[0]
    if magic != 0xFEEDFACF:
        raise ValueError("Not arm64 Mach-O")
    
    # Check if already loaded
    existing = load_names(client)
    if dylib_name in existing:
        print(f"  ℹ️  Dylib already present: {dylib_name}")
        return client
    
    ncmds, sizeofcmds = struct.unpack_from("<II", client, 16)
    insert_at = 32 + sizeofcmds
    
    # Create load command
    load_name = (dylib_name + "\0").encode("utf-8")
    size = (24 + len(load_name) + 7) & ~7  # 8-byte aligned
    
    # Check for zero padding
    max_search = min(insert_at + size + 0x1000, len(client))
    if insert_at + size > max_search:
        raise ValueError("No space for load command")
    
    # Find zero padding
    if not all(client[insert_at : insert_at + size] == b"\0" * size):
        # Try to find space
        for offset in range(insert_at, max_search - size, 8):
            if all(client[offset : offset + size] == b"\0" * size):
                insert_at = offset
                break
        else:
            raise ValueError("No zero padding found for load command")
    
    # Build command: LC_LOAD_DYLIB
    command = struct.pack("<IIIIII", 0xC, size, 24, 0, 0, 0) + load_name
    command += b"\0" * (size - len(command))
    
    # Patch binary
    out = bytearray(client)
    out[insert_at : insert_at + size] = command
    struct.pack_into("<II", out, 16, ncmds + 1, sizeofcmds + size)
    
    # Verify
    result = bytes(out)
    if dylib_name not in load_names(result):
        raise RuntimeError("Load command verification failed")
    
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipa", type=Path, help="Source IPA file")
    parser.add_argument("dylib", type=Path, help="0xposeidon.dylib file")
    parser.add_argument("output", type=Path, help="Output IPA file")
    parser.add_argument("--dylib-name", default="0xposeidon.dylib", 
                       help="Dylib filename in IPA (default: 0xposeidon.dylib)")
    parser.add_argument("--force", action="store_true", 
                       help="Overwrite output if exists")
    
    args = parser.parse_args()
    
    # Validate inputs
    if not args.ipa.exists():
        parser.error(f"Source IPA not found: {args.ipa}")
    if not args.dylib.exists():
        parser.error(f"Dylib not found: {args.dylib}")
    if args.output.exists() and not args.force:
        parser.error(f"Output already exists: {args.output} (use --force to overwrite)")
    
    # Resolve paths
    ipa = args.ipa.resolve()
    dylib_path = args.dylib.resolve()
    output = args.output.resolve()
    
    if len({ipa, dylib_path, output}) != 3:
        parser.error("IPA, dylib, and output must be different files")
    
    print(f"[*] Source IPA: {ipa.name}")
    print(f"[*] Dylib: {dylib_path.name} ({dylib_path.stat().st_size:,} bytes)")
    print(f"[*] Output: {output.name}")
    print()
    
    # Read dylib
    dylib_data = dylib_path.read_bytes()
    dylib_sha = digest(dylib_data)
    print(f"[+] Dylib SHA256: {dylib_sha[:16]}...")
    
    # Process IPA
    client_member = "Payload/client.app/client"
    dylib_member = f"Payload/client.app/Frameworks/{args.dylib_name}"
    load_path = f"@executable_path/Frameworks/{args.dylib_name}"
    
    with zipfile.ZipFile(ipa, "r") as src:
        members = src.namelist()
        
        # Find client
        if client_member not in members:
            raise ValueError(f"Client not found: {client_member}")
        
        # Check if dylib already exists
        if dylib_member in members:
            print(f"[!] Dylib already in IPA, will replace: {dylib_member}")
        
        # Create output IPA
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as dst:
            dst.comment = src.comment
            
            for info in src.infolist():
                data = src.read(info)
                
                # Patch client binary
                if info.filename == client_member:
                    print(f"[*] Patching {client_member}...")
                    original_sha = digest(data)
                    print(f"    Original SHA256: {original_sha[:16]}...")
                    
                    try:
                        data = patch_client(data, load_path)
                        patched_sha = digest(data)
                        print(f"    Patched SHA256: {patched_sha[:16]}...")
                        print(f"    [+] Added load command: {load_path}")
                    except Exception as e:
                        print(f"    [!] Patch failed: {e}")
                        print(f"    Keeping original binary")
                
                # Skip existing dylib (will add new one)
                if info.filename == dylib_member:
                    print(f"[-] Removing old dylib: {dylib_member}")
                    continue
                
                dst.writestr(info, data)
            
            # Add new dylib
            print(f"[+] Injecting {dylib_member}...")
            info = zipfile.ZipInfo(dylib_member)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100755 << 16  # executable
            dst.writestr(info, dylib_data)
    
    # Verify output
    print()
    print("[*] Verifying output...")
    with zipfile.ZipFile(output, "r") as result:
        # Test ZIP integrity
        if result.testzip() is not None:
            raise RuntimeError("[X] Output ZIP integrity check failed!")
        print("    [+] ZIP integrity OK")
        
        # Verify dylib
        if dylib_member not in result.namelist():
            raise RuntimeError(f"[X] Dylib not found in output: {dylib_member}")
        
        result_dylib = result.read(dylib_member)
        if digest(result_dylib) != dylib_sha:
            raise RuntimeError("[X] Dylib SHA256 mismatch in output!")
        print(f"    [+] Dylib verified: {len(result_dylib):,} bytes")
        
        # Verify client
        client_data = result.read(client_member)
        load_names_result = load_names(client_data)
        if load_path in load_names_result:
            print(f"    [+] Load command verified: {load_path}")
        else:
            print(f"    [!] Load command not found (may already exist)")
        
        member_count = len(result.namelist())
        print(f"    [+] Total members: {member_count}")
    
    output_size = output.stat().st_size
    print()
    print(f"[SUCCESS] Output IPA: {output.name} ({output_size:,} bytes)")
    print()
    print("Next steps:")
    print(f"1. Sign the IPA with your certificate")
    print(f"2. Install on iOS device")
    print(f"3. Launch and check Settings → Device ID Spoofer")


if __name__ == "__main__":
    main()
