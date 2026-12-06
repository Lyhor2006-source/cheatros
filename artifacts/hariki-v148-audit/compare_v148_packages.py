"""Compare supplied v148 IPAs with the previously measured v146 inventory."""
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import zipfile

ROOT = Path(r'D:\Ryomanx')
INPUT = ROOT / 'ROSHAIRIKI_ORIGINAL' / 'original_hairiki'
OUT = Path(__file__).resolve().parent
BASELINE = ROOT / 'analysis_v146/anticheat_audit/package_comparison.json'
HELPER = ROOT / 'analysis_v146/anticheat_audit/compare_packages.py'


def compare(before, after):
    left = {m['name']: m for m in before['members']}
    right = {m['name']: m for m in after['members']}
    common = left.keys() & right.keys()
    return {
        'added': [right[n] for n in sorted(right.keys() - left.keys())],
        'removed': [left[n] for n in sorted(left.keys() - right.keys())],
        'changed': [
            {'name': n, 'before': left[n], 'after': right[n]}
            for n in sorted(common) if left[n]['sha256'] != right[n]['sha256']
        ],
        'identical_member_count': sum(left[n]['sha256'] == right[n]['sha256'] for n in common),
    }


def compact_diff(diff):
    return {
        'added': [m['name'] for m in diff['added']],
        'removed': [m['name'] for m in diff['removed']],
        'changed': [m['name'] for m in diff['changed']],
        'identical_member_count': diff['identical_member_count'],
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location('prior_ipa_inventory', HELPER)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    baseline_record = json.loads(BASELINE.read_text(encoding='utf-8'))
    baseline = baseline_record['original']
    files = sorted(INPUT.glob('*.ipa'))
    if len(files) != 3:
        raise SystemExit('Expected the three user-supplied IPA files')
    packages = []
    for path in files:
        print('Hashing every ZIP member: ' + path.name, flush=True)
        package = helper.inventory(path)
        if package['duplicate_member_names']:
            raise ValueError('Ambiguous duplicate archive member names: ' + path.name)
        packages.append(package)
        (OUT / (path.stem + '.inventory.json')).write_text(
            json.dumps(package, indent=2), encoding='utf-8')
        print(json.dumps({
            'file': path.name, 'sha256': package['sha256'],
            'members': package['member_count'], 'native_members': package['native_members'],
            'baseline_diff': compact_diff(compare(baseline, package)),
        }), flush=True)
    ultra = next(p for p in packages if '-Ultra-' in p['path'])
    report = {
        'method': 'Full package and every decompressed ZIP member SHA-256; plist decoding; no target execution.',
        'baseline_inventory_path': str(BASELINE),
        'baseline_inventory_sha256': hashlib.sha256(BASELINE.read_bytes()).hexdigest(),
        'baseline_package_path': baseline['path'],
        'baseline_package_sha256': baseline['sha256'],
        'baseline_package_available': Path(baseline['path']).is_file(),
        'packages': packages,
        'v146_comparisons': {p['path']: compare(baseline, p) for p in packages},
        'variant_comparisons': {p['path']: compare(ultra, p) for p in packages if p is not ultra},
        'limitations': [
            'The v146 inventory is previously measured evidence, not a newly acquired vendor package.',
            'Package metadata and filenames do not authenticate vendor provenance.',
            'Static differences do not prove new runtime enforcement or reveal server changes.',
            'No app execution, signing validation, live anti-cheat trace, or remote resource acquisition.',
        ],
    }
    (OUT / 'package_comparison.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    for path, diff in report['variant_comparisons'].items():
        print('VARIANT ' + Path(path).name + ' ' + json.dumps(compact_diff(diff)), flush=True)
    wanted = {m['name'] for m in ultra['native_members']}
    wanted.update(m['name'] for m in ultra['members'] if m['name'].endswith('/script.npk'))
    with zipfile.ZipFile(ultra['path']) as archive:
        extract_root = (OUT / 'ultra').resolve()
        for name in sorted(wanted):
            relative = PurePosixPath(name)
            if relative.is_absolute() or '..' in relative.parts or any(':' in p for p in relative.parts):
                raise ValueError('Unsafe member path: ' + name)
            target = extract_root.joinpath(*relative.parts).resolve()
            target.relative_to(extract_root)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(name) as source, target.open('wb') as destination:
                while True:
                    chunk = source.read(1024 * 1024)
                    if not chunk:
                        break
                    destination.write(chunk)
            print('EXTRACTED ' + str(target), flush=True)
    print('REPORT ' + str(OUT / 'package_comparison.json'), flush=True)


if __name__ == '__main__':
    main()
