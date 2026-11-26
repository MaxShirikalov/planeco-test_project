#!/usr/bin/env python3
"""Verify preparation without displaying Salesforce credentials or auth payloads."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from datetime import datetime, timezone
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
HOME_DIR = Path('/Users/mshirikalovicloud.com')
SF = HOME_DIR / '.local/bin/sf'
NODE = Path('/opt/homebrew/opt/node@24/bin/node')
JAVA_HOME_DIR = Path('/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home')
ENV = dict(os.environ, SF_DISABLE_LOG_FILE='true', SF_DISABLE_TELEMETRY='true', SF_AUTOUPDATE_DISABLE='true')
ENV['PATH'] = f'{HOME_DIR}/.local/bin:{NODE.parent}:/opt/homebrew/bin:' + ENV.get('PATH', '')
ENV['JAVA_HOME'] = str(JAVA_HOME_DIR)
CHECKS = []


def record(name, passed, detail):
    CHECKS.append({'check': name, 'passed': bool(passed), 'detail': detail})
    print(f'{"PASS" if passed else "FAIL"} {name}: {detail}')


def command(args, timeout=45):
    return subprocess.run(args, cwd=ROOT, env=ENV, capture_output=True, text=True, timeout=timeout)


def sf_json(args):
    result = command([str(SF), *args, '--json'], timeout=90)
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f'Salesforce command did not return JSON (exit {result.returncode}); inspect it in your terminal') from None
    if result.returncode or data.get('status') != 0:
        # Do not propagate raw errors, command output, or auth data into evidence.
        raise RuntimeError(f'Salesforce command failed (exit {result.returncode}, type {data.get("name", "unknown")})')
    return data.get('result', {})


def read_json(path):
    return json.loads((ROOT / path).read_text())


def local_checks():
    node_version = command([str(NODE), '--version']).stdout.strip()
    record('Node', node_version.startswith('v24.'), node_version)
    sf_version = command([str(SF), '--version']).stdout.strip()
    record('Salesforce CLI', '@salesforce/cli/2.159.7' in sf_version and 'node-v24.' in sf_version, sf_version)
    java = command([str(JAVA_HOME_DIR / 'bin/java'), '-version'])
    java_version = (java.stderr or java.stdout).splitlines()[0]
    record('Java', java.returncode == 0 and '21.' in java_version, java_version)
    record('Python', sys.version_info >= (3, 11), sys.version.split()[0])
    code = HOME_DIR / '.local/bin/code'
    record('VS Code command', code.is_file(), str(code))
    settings = read_json('.vscode/settings.json')
    record('Apex Java configuration', settings.get('salesforcedx-vscode-apex.java.home') == str(JAVA_HOME_DIR), str(JAVA_HOME_DIR))
    extensions = json.loads((HOME_DIR / '.vscode/extensions/extensions.json').read_text())
    installed = {x['identifier']['id'] for x in extensions}
    required = set(read_json('.vscode/extensions.json')['recommendations'])
    missing = sorted(required - installed)
    record('VS Code extensions', not missing, 'all four recommended extensions installed' if not missing else ', '.join(missing))
    plugin_help = command([str(SF), 'code-analyzer', 'run', '--help'])
    record('Code Analyzer', plugin_help.returncode == 0 and '--severity-threshold' in plugin_help.stdout, 'run command and severity gate available')
    project = read_json('sfdx-project.json')
    environment = read_json('config/environment.json')
    manifest = ET.parse(ROOT / 'manifest/package.xml')
    version = manifest.findtext('{http://soap.sforce.com/2006/04/metadata}version')
    record('Metadata API pin', project['sourceApiVersion'] == version == environment['apiVersion'], f'API {version}')
    for item in read_json('config/source-files.json')['files']:
        path = ROOT / 'data/raw' / item['name']
        payload = path.read_bytes()
        passed = len(payload) == item['bytes'] and hashlib.sha256(payload).hexdigest() == item['sha256']
        record('Fixture ' + item['name'], passed, 'matches original SHA-256' if passed else 'original bytes changed')
    expected_counts = {'planners.csv': 12, 'projects.csv': 51, 'commissions.csv': 45, 'planner_invoices.csv': 67}
    for filename, expected in expected_counts.items():
        with (ROOT / 'data/raw' / filename).open(newline='', encoding='utf-8-sig') as handle:
            count = len(list(csv.DictReader(handle)))
        record('Rows ' + filename, count == expected, str(count))
    payload = read_json('data/raw/bulk_payload_200.json')
    invoices = payload.get('invoices', []) if isinstance(payload, dict) else []
    record('Original bulk request', payload.get('source') == 'liquidity-tool' and isinstance(invoices, list) and len(invoices) == 200, f'original source/invoices envelope with {len(invoices)} invoices')
    decisions = read_json('config/decisions.json')
    record('Required statuses', len(set(decisions['requiredStatuses'])) == 6, 'six exact values recorded')
    lock = read_json('config/skills.lock.json')
    missing_skills = [name for name in lock['skills'] if not (HOME_DIR / '.codex/skills' / name / 'SKILL.md').is_file()]
    record('Salesforce AI skills', not missing_skills, f'{len(lock["skills"])} installed' if not missing_skills else ', '.join(missing_skills))
    package = read_json('package.json')
    deps = package['devDependencies']
    installed_deps = all((ROOT / 'node_modules' / name / 'package.json').is_file() for name in deps)
    record('Locked npm dependencies', bool(deps) and installed_deps and (ROOT / 'package-lock.json').is_file() and all(not v.startswith(('^', '~')) for v in deps.values()), f'{len(deps)} exact versions with package-lock.json')


def org_checks():
    expected = read_json('config/environment.json')
    records = sf_json(['data', 'query', '--target-org', expected['alias'], '--query', 'SELECT Id, OrganizationType FROM Organization'])['records']
    org = records[0] if len(records) == 1 else {}
    record('Connected org identity', org.get('Id') == expected['orgId'] and org.get('OrganizationType') == expected['organizationType'], f'{expected["alias"]}: {org.get("OrganizationType", "unknown")} {org.get("Id", "unknown")}')
    result = sf_json(['apex', 'run', '--target-org', expected['alias'], '--file', 'scripts/apex/verify_currency.apex'])
    match = re.search(r'ASSIGNMENT_CURRENCY=([A-Z]{3})', result.get('logs', ''))
    currency = match.group(1) if match else 'unverified'
    record('Org default currency', currency == expected['requiredCurrency'], currency)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-org', action='store_true', help='also make read-only authenticated org probes')
    parser.add_argument('--report', type=Path, help='write sanitized JSON evidence')
    args = parser.parse_args()
    try:
        local_checks()
        if args.require_org:
            org_checks()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
        record('Setup probe execution', False, str(exc))
    passed = bool(CHECKS) and all(x['passed'] for x in CHECKS)
    report = {
        'checkedAt': datetime.now(timezone.utc).isoformat(),
        'scope': 'preparation_with_org' if args.require_org else 'local_preparation',
        'passed': passed,
        'checks': CHECKS,
        'applicationEvidence': 'evidence/implementation/final-readiness.json',
        'applicationScope': 'Not assessed by this environment checker; read the separate implementation evidence.',
        'pending': ['Confirm proposed business policies and source PM mappings', 'Optional clean second-org verification', 'Obtain liquidity vendor sandbox details for operational integration']
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + '\n')
    print('Preparation checks passed.' if passed else 'Preparation requires attention.')
    print('Business application implementation and Apex coverage are not measured by this check.')
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
