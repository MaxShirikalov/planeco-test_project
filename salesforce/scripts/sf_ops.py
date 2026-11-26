#!/usr/bin/env python3
"""Run an explicit-org CLI operation and retain raw output only in local evidence."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import shutil

ROOT = Path(__file__).resolve().parents[1]
LOCAL_SF = Path.home() / '.local/bin/sf'
SF = str(LOCAL_SF) if LOCAL_SF.exists() else shutil.which('sf')
if not SF:
    raise SystemExit('Install Salesforce CLI v2 and put sf on PATH.')
ENV = dict(os.environ, SF_DISABLE_LOG_FILE='true', SF_DISABLE_TELEMETRY='true', SF_AUTOUPDATE_DISABLE='true')
ENV['PATH'] = str(Path.home() / '.local/bin') + ':/opt/homebrew/opt/node@24/bin:/opt/homebrew/bin:' + ENV.get('PATH', '')
BREW_JAVA = Path('/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home')
if BREW_JAVA.exists():
    ENV['JAVA_HOME'] = str(BREW_JAVA)


def invoke(arguments):
    return subprocess.run([SF, *arguments, '--json'], cwd=ROOT, env=ENV, capture_output=True, text=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', required=True)
    parser.add_argument('--environment', default='config/environment.json')
    parser.add_argument('arguments', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.arguments[1:] if args.arguments[:1] == ['--'] else args.arguments
    if not command or command[0] in ('auth', 'login') or command[:2] in (['org', 'display'], ['org', 'open']):
        raise SystemExit('This helper does not expose or store authentication/session output.')
    environment = json.loads((ROOT / args.environment).read_text())
    if '--target-org' not in command or command[command.index('--target-org') + 1] != environment['alias']:
        raise SystemExit('An explicit matching --target-org is required.')
    guard = invoke(['data', 'query', '--target-org', environment['alias'], '--query', 'SELECT Id, OrganizationType FROM Organization'])
    data = json.loads(guard.stdout)
    records = data.get('result', {}).get('records', [])
    if guard.returncode or len(records) != 1 or records[0]['Id'] != environment['orgId'] or records[0]['OrganizationType'] != 'Developer Edition':
        raise SystemExit('Target org identity/type verification failed.')
    process = invoke(command)
    folder = ROOT / 'evidence/local'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (args.name + '.json')
    path.write_text(process.stdout)
    path.chmod(0o600)
    try:
        data = json.loads(process.stdout)
    except json.JSONDecodeError:
        print(json.dumps({'exit': process.returncode, 'error': process.stderr[:1500], 'artifact': str(path)}))
        return process.returncode or 1
    result = data.get('result', {})
    summary = {'name': args.name, 'exit': process.returncode, 'orgId': environment['orgId'], 'at': datetime.now(timezone.utc).isoformat(), 'artifact': str(path)}
    if isinstance(result, dict):
        for key in ('id', 'status', 'success', 'done', 'numberComponentErrors', 'numberComponentsDeployed', 'numberTestsCompleted', 'numberTestErrors', 'totalSize'):
            if key in result:
                summary[key] = result[key]
        failures = result.get('details', {}).get('componentFailures', [])
        if isinstance(failures, dict):
            failures = [failures]
        summary['componentFailures'] = [{k: f.get(k) for k in ('fileName', 'lineNumber', 'problem')} for f in failures[:12]]
    elif isinstance(result, str):
        summary['result'] = result[:150]
    if data.get('message'):
        summary['error'] = data['message'][:2000]
    print(json.dumps(summary, indent=2))
    return process.returncode


if __name__ == '__main__':
    sys.exit(main())
