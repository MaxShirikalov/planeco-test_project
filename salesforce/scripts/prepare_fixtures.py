#!/usr/bin/env python3
"""Produce audited fixture views and isolated Apex resources from immutable CSVs."""
import csv
from decimal import Decimal
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/raw'
GENERATED = ROOT / 'data/generated'


def rows(name):
    with (RAW / name).open(newline='') as source:
        return list(csv.DictReader(source))


def main():
    planners = rows('planners.csv')
    project_rows = rows('projects.csv')
    projects = {}
    for row in project_rows:
        key = row['project_id']
        if key not in projects:
            projects[key] = dict(row, pm_values=[row['pm']], routing_hold=True)
        elif row['pm'] not in projects[key]['pm_values']:
            projects[key]['pm_values'].append(row['pm'])
            projects[key]['pm'] = ' / '.join(projects[key]['pm_values'])
    commissions = rows('commissions.csv')
    assert all(Decimal(r['amount_eur_net']) == Decimal(r['amount_eur_net']).to_integral_value() for r in rows('planner_invoices.csv')), 'This source fixture uses integer euros; preserve any future fractional values explicitly.'
    history = {'source': 'csv:' + hashlib.sha256((RAW / 'planner_invoices.csv').read_bytes()).hexdigest(),
               'invoices': [{'invoiceNumber': r['invoice_number'], 'plannerId': r['planner_id'],
                             'projectId': r['project_id'], 'service': r['service'],
                             'amountNet': int(Decimal(r['amount_eur_net'])), 'invoiceDate': r['invoice_date']}
                            for r in rows('planner_invoices.csv')]}
    masters = {'planners': planners, 'projects': list(projects.values()), 'commissions': commissions}
    GENERATED.mkdir(parents=True, exist_ok=True)
    for name, data in [('masters.json', masters), ('history.json', history)]:
        (GENERATED / name).write_text(json.dumps(data, indent=2) + '\n')
    resources = ROOT / 'force-app/main/default/staticresources'
    resources.mkdir(parents=True, exist_ok=True)
    for name, content in [('CaseMasters', json.dumps(masters).encode()), ('CaseHistory', json.dumps(history).encode()),
                          ('CaseBulk', (RAW / 'bulk_payload_200.json').read_bytes())]:
        (resources / (name + '.resource')).write_bytes(content)
        (resources / (name + '.resource-meta.xml')).write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<StaticResource xmlns="http://soap.sforce.com/2006/04/metadata">\n'
            '    <cacheControl>Private</cacheControl>\n    <contentType>application/json</contentType>\n'
            '    <description>Immutable case fixture view for isolated tests.</description>\n</StaticResource>\n')
    print(json.dumps({'planners': len(planners), 'projectSourceRows': len(project_rows), 'uniqueProjects': len(projects),
                      'commissions': len(commissions), 'history': len(history['invoices']),
                      'project0412': projects['PRJ-0412']['pm_values']}))


if __name__ == '__main__':
    main()
