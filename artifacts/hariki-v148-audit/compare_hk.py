"""Read-only Mach-O section and security-string comparison for the three HK builds."""
import hashlib
import json
from pathlib import Path
import re
import struct
import zipfile

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
NAME = 'Payload/client.app/Frameworks/HK.framework/HK'
SECURITY = re.compile(r'anti.?cheat|inject|jailbreak|frida|substrate|debugger|ptrace|sysctl|dyld|unauthori[sz]ed|tamper|integrity|signature|whitelist|blacklist|auto.?ban', re.I)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def macho(data):
    if data[:4] != bytes.fromhex('cffaedfe'):
        raise ValueError('Expected little-endian 64-bit Mach-O')
    ncmds, sizeofcmds = struct.unpack_from('<II', data, 16)
    end = 32 + sizeofcmds
    if end > len(data):
        raise ValueError('Truncated Mach-O load commands')
    sections, commands, dependencies = {}, [], []
    cursor = 32
    for _ in range(ncmds):
        cmd, size = struct.unpack_from('<II', data, cursor)
        if size < 8 or cursor + size > end:
            raise ValueError('Invalid load command bounds')
        commands.append({'command': hex(cmd), 'offset': cursor, 'size': size,
                         'sha256': digest(data[cursor:cursor + size])})
        if cmd == 0x19:
            nsects = struct.unpack_from('<I', data, cursor + 64)[0]
            if 72 + nsects * 80 > size:
                raise ValueError('Invalid section count')
            for index in range(nsects):
                position = cursor + 72 + index * 80
                row = struct.unpack_from('<16s16sQQIIIIIIII', data, position)
                section, segment = (v.split(b'\0', 1)[0].decode('ascii') for v in row[:2])
                address, length, offset, flags = row[2], row[3], row[4], row[8]
                zero_fill = flags & 0xff in (1, 0xc, 0x12)
                if not zero_fill and offset + length > len(data):
                    raise ValueError('Section extends beyond file')
                sections[segment + ',' + section] = {
                    'address': address, 'size': length, 'offset': offset,
                    'flags': hex(flags), 'zero_fill': zero_fill,
                    'sha256': None if zero_fill else digest(data[offset:offset + length]),
                }
        if cmd in (0xc, 0x18, 0x80000018, 0x8000001f, 0x80000023):
            relative = struct.unpack_from('<I', data, cursor + 8)[0]
            if relative >= size:
                raise ValueError('Invalid dylib dependency string')
            dependencies.append(data[cursor + relative:cursor + size].split(b'\0', 1)[0].decode('utf-8'))
        cursor += size
    if cursor != end:
        raise ValueError('Load command length mismatch')
    return {'sections': sections, 'commands': commands, 'dependencies': dependencies}


def changed_ranges(left, right):
    ranges = []
    start = None
    for i, (a, b) in enumerate(zip(left, right)):
        if a != b and start is None:
            start = i
        elif a == b and start is not None:
            ranges.append({'offset': start, 'size': i - start,
                           'before': left[start:i].hex(), 'after': right[start:i].hex()})
            start = None
    if start is not None:
        i = min(len(left), len(right))
        ranges.append({'offset': start, 'size': i - start,
                       'before': left[start:i].hex(), 'after': right[start:i].hex()})
    return ranges


def main():
    comparison = json.loads((OUT / 'package_comparison.json').read_text(encoding='utf-8'))
    baseline_path = ROOT.parent / 'analysis_v146/native/HK'
    baseline = baseline_path.read_bytes()
    old_report = json.loads((ROOT.parent / 'analysis_v146/anticheat_audit/package_comparison.json').read_text(encoding='utf-8'))
    expected = next(m['sha256'] for m in old_report['original']['native_members'] if m['name'] == NAME)
    if digest(baseline) != expected:
        raise ValueError('Extracted baseline HK does not match the recorded original')
    old = macho(baseline)
    old_strings = {v.decode('ascii') for v in re.findall(rb'[ -~]{4,}', baseline)}
    results = []
    for package in comparison['packages']:
        with zipfile.ZipFile(package['path']) as archive:
            data = archive.read(NAME)
            config = archive.read('Payload/client.app/ros_hariki.default.json')
        parsed = macho(data)
        changes = []
        for name in sorted(old['sections'].keys() | parsed['sections'].keys()):
            a, b = old['sections'].get(name), parsed['sections'].get(name)
            if a != b:
                changes.append({'section': name, 'before': a, 'after': b})
        strings = {v.decode('ascii') for v in re.findall(rb'[ -~]{4,}', data)}
        ranges = changed_ranges(baseline, data)
        result = {
            'package': package['path'], 'sha256': digest(data), 'size': len(data),
            'section_changes': changes, 'sections': parsed['sections'],
            'load_commands': parsed['commands'], 'dependencies': parsed['dependencies'],
            'added_dependencies': sorted(set(parsed['dependencies']) - set(old['dependencies'])),
            'removed_dependencies': sorted(set(old['dependencies']) - set(parsed['dependencies'])),
            'differing_bytes': sum(r['size'] for r in ranges) + abs(len(data) - len(baseline)),
            'changed_ranges': ranges,
            'added_security_strings': sorted(s for s in strings - old_strings if SECURITY.search(s)),
            'removed_security_strings': sorted(s for s in old_strings - strings if SECURITY.search(s)),
            'added_printable_strings': sorted(strings - old_strings),
            'removed_printable_strings': sorted(old_strings - strings),
            'default_config_bytes': len(config),
            'default_config_prefix_hex': config[:24].hex(),
        }
        results.append(result)
        print(json.dumps({k: v for k, v in result.items() if k not in
                          ('sections', 'load_commands', 'changed_ranges', 'added_printable_strings', 'removed_printable_strings')}), flush=True)
    report = {'baseline_path': str(baseline_path), 'baseline_sha256': digest(baseline),
              'baseline_sections': old['sections'], 'variants': results,
              'limitations': ['Byte and string changes do not establish runtime execution or server policy.']}
    (OUT / 'hk_comparison.json').write_text(json.dumps(report, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
