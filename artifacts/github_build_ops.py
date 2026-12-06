# Python 3, ROS Hariki v146 client, GitHub Actions macOS arm64 build artifacts.
"""Read this repository's Actions status and download a selected build artifact."""
import argparse
import hashlib
import io
import json
import os
import subprocess
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

REPO = 'Lyhor2006-source/cheatros'
BASE = 'https://api.github.com/repos/' + REPO


def credential():
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never')
    result = subprocess.run(['git', 'credential', 'fill'],
        input='protocol=https\nhost=github.com\n\n', capture_output=True,
        text=True, timeout=30, env=env)
    if result.returncode:
        raise RuntimeError('GitHub credential helper unavailable; no credentials printed')
    fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
    token = fields.get('password')
    if not token:
        raise RuntimeError('No GitHub credential returned')
    return token


def request(url, token=None, binary=False):
    headers = {'User-Agent': 'Codex-cheatros-build', 'Accept': 'application/vnd.github+json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    req = urllib.request.Request(url, headers=headers)
    # urllib removes Authorization when following the artifact's signed redirect.
    # Follow explicitly so the repository credential never reaches storage hosts.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None
    opener = urllib.request.build_opener(NoRedirect)
    try:
        response = opener.open(req, timeout=90)
    except urllib.error.HTTPError as error:
        if error.code not in (301, 302, 303, 307, 308):
            raise RuntimeError('GitHub HTTP %s for %s' % (error.code, req.selector)) from None
        location = error.headers['Location']
        if not location.startswith('https://'):
            raise RuntimeError('Non-HTTPS artifact redirect rejected')
        response = urllib.request.urlopen(urllib.request.Request(location,
            headers={'User-Agent': 'Codex-cheatros-build'}), timeout=90)
    with response:
        data = response.read()
    return data if binary else json.loads(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('status', 'download', 'logs'))
    parser.add_argument('--sha')
    parser.add_argument('--run', type=int)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--artifact-name', default='0xposeidon.dylib')
    args = parser.parse_args()
    if args.operation == 'status':
        runs = request(BASE + '/actions/runs?per_page=10')['workflow_runs']
        runs = [run for run in runs if not args.sha or run['head_sha'] == args.sha]
        print(json.dumps([dict(id=run['id'], sha=run['head_sha'], status=run['status'],
            conclusion=run['conclusion'], url=run['html_url']) for run in runs]))
        return
    if not args.run or not args.output:
        parser.error('--run and --output are required')
    token = credential()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.operation == 'logs':
        data = request(BASE + '/actions/runs/%d/logs' % args.run, token, binary=True)
        (args.output / 'logs.zip').write_bytes(data)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for name in archive.namelist():
                text = archive.read(name).decode('utf-8', 'replace')
                selected = [line for line in text.splitlines() if any(
                    term in line.lower() for term in ('error:', 'failed', 'traceback', 'assertionerror'))]
                if selected:
                    print(name, '\n'.join(selected[-30:]))
        return
    artifacts = request(BASE + '/actions/runs/%d/artifacts' % args.run, token)['artifacts']
    matches = [a for a in artifacts if a['name'] == args.artifact_name and not a['expired']]
    if len(matches) != 1:
        raise RuntimeError('Expected exactly one unexpired dylib artifact')
    artifact = matches[0]
    data = request(artifact['archive_download_url'], token, binary=True)
    expected = artifact.get('digest')
    actual = 'sha256:' + hashlib.sha256(data).hexdigest()
    if expected and expected != actual:
        raise RuntimeError('Artifact archive digest mismatch')
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if archive.testzip() is not None:
            raise RuntimeError('Artifact ZIP failed CRC validation')
        names = [name for name in archive.namelist() if Path(name).name == args.artifact_name]
        if len(names) != 1:
            raise RuntimeError('Expected exactly one dylib in artifact')
        dylib = archive.read(names[0])
    target = args.output / args.artifact_name
    if target.exists() and target.read_bytes() != dylib:
        raise RuntimeError('Existing output dylib differs; refusing overwrite')
    target.write_bytes(dylib)
    print(json.dumps(dict(run=args.run, artifact=artifact['id'], path=str(target.resolve()),
        bytes=len(dylib), sha256=hashlib.sha256(dylib).hexdigest(), archive_digest=actual)))


if __name__ == '__main__':
    main()
