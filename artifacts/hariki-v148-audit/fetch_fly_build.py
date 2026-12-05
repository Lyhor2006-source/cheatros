"""Wait for the exact pushed commit, then verify and save its iOS dylib."""
import argparse
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import struct
import subprocess
import time
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sha', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r'[0-9a-f]{40}', args.sha):
        raise SystemExit('Expected an exact commit SHA')
    spec = importlib.util.spec_from_file_location('existing_build_ops', ROOT / 'artifacts/github_build_ops.py')
    ops = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ops)
    token = ops.credential()
    deadline = time.monotonic() + 1200
    previous = None
    run = None
    while time.monotonic() < deadline:
        runs = ops.request(ops.BASE + '/actions/runs?per_page=10&head_sha=' + args.sha, token)['workflow_runs']
        matches = [r for r in runs if r['head_sha'] == args.sha and r['name'] == 'Build iOS UI Dylib']
        if not matches:
            state = {'status': 'waiting-for-workflow', 'sha': args.sha}
        else:
            run = max(matches, key=lambda r: r['id'])
            state = {'run': run['id'], 'status': run['status'], 'conclusion': run['conclusion']}
            if run['status'] == 'in_progress':
                jobs = ops.request(ops.BASE + '/actions/runs/%d/jobs' % run['id'], token)['jobs']
                state['steps'] = [s['name'] for j in jobs for s in j.get('steps', []) if s['status'] == 'in_progress']
            if state != previous:
                print(json.dumps(state), flush=True)
                previous = state
            if run['status'] == 'completed':
                break
        if state != previous:
            print(json.dumps(state), flush=True)
            previous = state
        time.sleep(15)
    if run is None or run['status'] != 'completed':
        raise SystemExit('Workflow did not finish within the monitoring window; it was not canceled')
    args.output.mkdir(parents=True, exist_ok=True)
    if run['conclusion'] != 'success':
        logs = ops.request(ops.BASE + '/actions/runs/%d/logs' % run['id'], token, binary=True)
        (args.output / 'logs.zip').write_bytes(logs)
        with zipfile.ZipFile(io.BytesIO(logs)) as archive:
            for member in archive.infolist():
                lines = archive.read(member).decode('utf-8', 'replace').splitlines()
                errors = [line for line in lines if any(t in line.lower() for t in ('error:', 'traceback', 'assertionerror', 'failed'))]
                if errors:
                    print(member.filename + '\n' + '\n'.join(errors[-15:]), flush=True)
        raise SystemExit('Exact-commit iOS workflow failed: ' + str(run['conclusion']))
    artifacts = ops.request(ops.BASE + '/actions/runs/%d/artifacts' % run['id'], token)['artifacts']
    candidates = [a for a in artifacts if a['name'] in ('0xposeidon.dylib', 'RosModV2UI.dylib') and not a['expired']]
    if len(candidates) != 1:
        raise SystemExit('Expected one unexpired dylib artifact; found: ' + str([a['name'] for a in artifacts]))
    artifact = candidates[0]
    provenance = artifact.get('workflow_run', {})
    if provenance.get('head_sha', args.sha) != args.sha:
        raise SystemExit('Artifact commit provenance mismatch')
    archive_data = ops.request(artifact['archive_download_url'], token, binary=True)
    expected_digest = artifact.get('digest')
    actual_digest = 'sha256:' + sha256(archive_data)
    if expected_digest and expected_digest != actual_digest:
        raise SystemExit('GitHub artifact archive digest mismatch')
    with zipfile.ZipFile(io.BytesIO(archive_data)) as archive:
        if archive.testzip() is not None:
            raise SystemExit('Artifact archive integrity check failed')
        members = [m for m in archive.infolist() if Path(m.filename).name in ('0xposeidon.dylib', 'RosModV2UI.dylib')]
        if len(members) != 1:
            raise SystemExit('Expected exactly one dylib member')
        member = members[0]
        if member.file_size > 32 * 1024 * 1024:
            raise SystemExit('Dylib exceeds the expected artifact size bound')
        dylib = archive.read(member)
    magic, cpu, subtype, filetype = struct.unpack_from('<IiiI', dylib)
    if magic != 0xfeedfacf or cpu != 0x100000c or filetype != 6:
        raise SystemExit('Artifact is not an arm64 Mach-O dylib')
    cpp = subprocess.check_output(['git', 'show', args.sha + ':src/RosPayloadData.cpp'], cwd=ROOT).decode('utf-8')
    source = subprocess.check_output(['git', 'show', args.sha + ':payload/RosPayload.py'], cwd=ROOT).replace(b'\r\n', b'\n')
    payload_offsets = {}
    for name in ('kPayloadIv', 'kPayloadHmac', 'kPayloadCiphertext'):
        found = re.search(r'\b' + name + r'\s*\[[^\]]*\]\s*=\s*\{([^}]+)\}', cpp, re.S)
        if not found:
            raise SystemExit('Missing committed payload array: ' + name)
        expected = bytes(int(v, 16) for v in re.findall(r'0x([0-9a-fA-F]{2})', found.group(1)))
        if dylib.count(expected) != 1:
            raise SystemExit('Compiled payload array does not exactly match the commit: ' + name)
        payload_offsets[name] = dylib.index(expected)
    target = args.output / '0xposeidon.dylib'
    if target.exists() and target.read_bytes() != dylib:
        raise SystemExit('Output dylib already exists with different contents; refusing overwrite')
    target.write_bytes(dylib)
    if sha256(target.read_bytes()) != sha256(dylib):
        raise SystemExit('Saved dylib digest mismatch')
    (args.output / '0xposeidon.dylib.zip').write_bytes(archive_data)
    report = {
        'repository': ops.REPO, 'commit': args.sha, 'run': run['id'],
        'build_url': run['html_url'], 'conclusion': run['conclusion'],
        'artifact_id': artifact['id'], 'archive_sha256': sha256(archive_data),
        'github_archive_digest_verified': bool(expected_digest),
        'path': str(target.resolve()), 'bytes': len(dylib), 'sha256': sha256(dylib),
        'architecture': 'arm64', 'filetype': 'MH_DYLIB',
        'exact_committed_payload_verified': True, 'payload_sha256': sha256(source),
        'payload_array_file_offsets': payload_offsets,
        'limitations': ['No physical-device verification.', 'This Fly fix does not patch the v148 HK protection changes.'],
    }
    (args.output / 'build.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2), flush=True)


if __name__ == '__main__':
    main()
