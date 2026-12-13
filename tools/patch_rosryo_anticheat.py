"""Patch ROS-RYO anti-cheat checks in ui_cache.dylib and rosauthhook.dylib."""

import argparse
import zipfile
from pathlib import Path

# ARM64: mov x0, #0; ret
PATCH = bytes.fromhex("000080d2c0035fd6")

TARGETS = {
    "Payload/client.app/ui_cache.dylib": (0x4000, bytes.fromhex("f44fbea9fd7b01a9")),      # _CacheStart
    "Payload/client.app/rosauthhook.dylib": (0x1C9E4, bytes.fromhex("ff0301d1f65701a9")),  # _ShieldInstall
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Path to source ROS-RYO IPA")
    parser.add_argument("output", type=Path, help="Path to destination patched IPA")
    args = parser.parse_args()

    with zipfile.ZipFile(args.source, "r") as zin, zipfile.ZipFile(args.output, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename in TARGETS:
                offset, expected_orig = TARGETS[item.filename]
                buf = bytearray(data)
                if buf[offset : offset + 8] != expected_orig:
                    raise ValueError(f"Unexpected bytes in {item.filename} at {hex(offset)}")
                buf[offset : offset + 8] = PATCH
                data = bytes(buf)
                print(f"Patched {item.filename} at {hex(offset)}")
            zout.writestr(item, data)

    print("Done:", args.output)


if __name__ == "__main__":
    main()

