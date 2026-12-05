"""Build separate v148 copies with the two confirmed HK failure paths disabled."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import zipfile

MEMBER = 'Payload/client.app/Frameworks/HK.framework/HK'
SUPPORTED = {
    'dc5c13c8477e10b8efb7f94443db7caeaa875d00a1fa4eb054a0c92e7bcfc08a',
    '47683d9fd6f08387af877a065ca3afbbec0e70e4a00b6811d6e55bcfff5caa67',
    'b58553fdc40f5dad1ac822dba1b1fb6e1eb18f534a2783e657c435167370730b',
}
SITES = [(0x4574, bytes.fromhex('fc6fbaa9'), 'modification_alert_and_followup'),
         (0xc988, bytes.fromhex('fd7bbfa9'), 'delayed_crash_and_exit')]
RET = bytes.fromhex('c0035fd6')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def mapped_offset(data, address):
    if data[:4] != bytes.fromhex('cffaedfe'):
        raise ValueError('Expected a thin little-endian Mach-O64')
    if struct.unpack_from('<I', data, 4)[0] != 0x100000c:
        raise ValueError('Expected ARM64')
    cursor = 32
    for _ in range(struct.unpack_from('<I', data, 16)[0]):
        command, size = struct.unpack_from('<II', data, cursor)
        if size < 8 or cursor + size > len(data):
            raise ValueError('Invalid Mach-O load command')
        if command == 0x19:
            vm, _, offset, length = struct.unpack_from('<QQQQ', data, cursor + 24)
            if vm <= address and address + 4 <= vm + length:
                return offset + address - vm
        cursor += size
    raise ValueError(f'Address {address:#x} has no file mapping')


def verify_return(code, address):
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
    from unicorn.arm64_const import UC_ARM64_REG_SP, UC_ARM64_REG_X30, UC_ARM64_REG_PC
    cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    page = address & ~4095
    sentinel = 0x200000
    stack = 0x300800
    cpu.mem_map(page, 4096)
    cpu.mem_map(sentinel, 4096)
    cpu.mem_map(0x300000, 4096)
    cpu.mem_write(address, code)
    cpu.reg_write(UC_ARM64_REG_X30, sentinel)
    cpu.reg_write(UC_ARM64_REG_SP, stack)
    cpu.emu_start(address, sentinel, count=2)
    if cpu.reg_read(UC_ARM64_REG_PC) != sentinel or cpu.reg_read(UC_ARM64_REG_SP) != stack:
        raise ValueError('Patched entry did not return with its stack intact')


def build(source, output_dir):
    destination = output_dir / (source.stem + '-patched.ipa')
    temporary = destination.with_suffix('.ipa.partial')
    if destination.exists() or temporary.exists():
        raise FileExistsError(f'Refusing to overwrite {destination}')
    source_digest = file_sha(source)
    with zipfile.ZipFile(source) as original:
        entries = original.infolist()
        if len({i.filename for i in entries}) != len(entries):
            raise ValueError('Duplicate ZIP members')
        data = original.read(MEMBER)
        before = sha(data)
        if before not in SUPPORTED:
            raise ValueError(f'Unknown HK build: {before}')
        modified = bytearray(data)
        patches = []
        for address, expected, meaning in SITES:
            offset = mapped_offset(data, address)
            if data[offset:offset + 4] != expected:
                raise ValueError(f'Unexpected instruction at {address:#x}')
            modified[offset:offset + 4] = RET
            verify_return(RET, address)
            patches.append(dict(address=hex(address), offset=offset, purpose=meaning,
                                original=expected.hex(), replacement=RET.hex()))
        expected_changes = {mapped_offset(data, a) + i for a, _, _ in SITES for i in range(4)}
        actual_changes = {i for i, (a, b) in enumerate(zip(data, modified)) if a != b}
        if not actual_changes or not actual_changes <= expected_changes or len(data) != len(modified):
            raise ValueError('Unexpected binary differences')
        expected_hashes = {}
        try:
            with zipfile.ZipFile(temporary, 'x', allowZip64=True) as target:
                target.comment = original.comment
                for info in entries:
                    if info.filename == MEMBER:
                        target.writestr(info, modified)
                        expected_hashes[info.filename] = sha(modified)
                    elif info.is_dir():
                        target.writestr(info, b'')
                        expected_hashes[info.filename] = sha(b'')
                    else:
                        digest = hashlib.sha256()
                        with original.open(info) as reader, target.open(info, 'w', force_zip64=True) as writer:
                            while block := reader.read(1024 * 1024):
                                digest.update(block)
                                writer.write(block)
                        expected_hashes[info.filename] = digest.hexdigest()
            with zipfile.ZipFile(temporary) as check:
                if check.namelist() != [i.filename for i in entries]:
                    raise ValueError('Archive member order changed')
                for name, expected in expected_hashes.items():
                    with check.open(name) as reader:
                        actual = hashlib.file_digest(reader, 'sha256').hexdigest()
                    if actual != expected:
                        raise ValueError(f'Archive verification failed: {name}')
            if file_sha(source) != source_digest:
                raise ValueError('Source IPA changed during build')
            temporary.rename(destination)
        finally:
            if temporary.exists():
                temporary.unlink()
    result = dict(source=str(source.resolve()), output=str(destination.resolve()),
                  source_sha256=source_digest, output_sha256=file_sha(destination),
                  hk_original_sha256=before, hk_patched_sha256=sha(modified), patches=patches,
                  member_count=len(entries), changed_members=[MEMBER],
                  verification='All member SHA256 values and two emulated ARM64 returns passed',
                  signing='Unsigned; requires signing before installation',
                  limitations='No iOS device execution or server enforcement verification')
    destination.with_suffix('.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    inputs = sorted(args.folder.glob('ROS-Hariki-iOS-v148-*-unsigned.ipa'))
    if len(inputs) != 3:
        raise ValueError(f'Expected exactly three source IPAs, found {len(inputs)}')
    output_dir = args.folder / 'patched_v148'
    output_dir.mkdir(exist_ok=True)
    if shutil.disk_usage(output_dir).free < sum(p.stat().st_size for p in inputs) * 2:
        raise OSError('Insufficient free disk space')
    for source in inputs:
        result = build(source, output_dir)
        print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
