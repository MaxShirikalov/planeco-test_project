#!/usr/bin/env python3
"""Publish a compact reviewable summary from real, locally retained run evidence."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
LOCAL=ROOT/'evidence/local'
OUT=ROOT/'evidence/implementation'


def read(path):
    return json.loads(path.read_text())


def main():
    deployment=read(LOCAL/'P11-final-deployment.json')['result']
    assert deployment['success'] and deployment['status']=='Succeeded'
    regression=read(LOCAL/'P11-source-synchronized-regression.json')['result']
    assert regression['success'] and regression['status']=='Succeeded'
    tests=regression['details']['runTestResult']
    assert tests['numFailures']==0 and tests['numTestsRun']>=17
    components=[]
    for row in tests['codeCoverage']:
        if row['name'].endswith('Test') or row['name']=='InvoiceTestDataFactory': continue
        components.append({'name':row['name'],'covered':row['numLocations']-row['numLocationsNotCovered'],'total':row['numLocations']})
    covered=sum(r['covered'] for r in components); total=sum(r['total'] for r in components)
    coverage=round(100*covered/total,2)
    assert coverage>=85
    lwc=read(LOCAL/'lwc-final.json')
    assert lwc['success'] and lwc['numPassedTests']==6 and lwc['numFailedTests']==0
    bench=read(LOCAL/'P11-final-governor-measurements.json')['result']
    assert bench['success']
    match=re.search(r'USER_DEBUG\|\[\d+\]\|INFO\|ASSIGNMENT_LIMITS (\[[^\n]+\])',bench['logs'])
    assert match,'No completed benchmark measurements.'
    measurements=json.loads(match.group(1))
    assert [r['rows'] for r in measurements]==[1,200,251]
    assert all(r['queries']<25 and r['dmlStatements']<10 for r in measurements)
    schema=read(LOCAL/'P11-invoice-describe.json')['result']
    fields={r['name']:r for r in schema['fields']}
    assert fields['Canonical_Key__c']['unique'] and fields['Canonical_Key__c']['nillable']
    assert fields['Planner__c']['referenceTo']==['Account'] and not fields['Planner__c']['nillable']
    assert fields['Project__c']['referenceTo']==['Project__c'] and not fields['Project__c']['nillable']
    assert fields['Commission__c']['nillable']
    assert fields['Amount_Net__c']['type']=='currency' and fields['Amount_Net__c']['scale']==2
    decisions=read(ROOT/'config/decisions.json')
    assert set(r['value'] for r in fields['Assessment_Status__c']['picklistValues'] if r['active'])==set(decisions['requiredStatuses'])
    hashes={}
    for path in sorted((ROOT/'data/raw').iterdir()):
        if path.is_file():
            original=Path.home()/'Downloads'/path.name
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            assert original.exists() and digest==hashlib.sha256(original.read_bytes()).hexdigest(),path.name
            hashes[path.name]=digest
    assert (ROOT/'force-app/main/default/staticresources/CaseBulk.resource').read_bytes()==(ROOT/'data/raw/bulk_payload_200.json').read_bytes()
    http=[]
    for path in sorted(OUT.glob('P10-http-*.json')):
        http.extend(read(path)['checks'])
    assert any(r['kind']=='original200' and r['committedIds']==199 for r in http)
    assert any(r['kind']=='replay' and r['exposureBefore']==r['exposureAfter'] for r in http)
    assert any(r['kind']=='concurrentSameIdentity' and r['overlapSeconds']>0 for r in http)
    assert any(r['kind']=='concurrentBudget' and r['ledgerExposure']=='1200' for r in http)
    # Analyzer summary is produced by the installed skill's parse-results.js, not an ad-hoc scan parser.
    analysis=read(OUT/'P11-analyzer-summary.json')
    assert analysis['sev1']==0 and analysis['sev2']==0
    migration=read(OUT/'P07-migration.json')
    assert migration['historyInserted']==67 and migration['historyReconciled']
    resumes=[read(p) for p in OUT.glob('P07-resume-*.json')]
    assert any(r['historyInserted']==0 and r['totalBudgetEur']==109500 for r in resumes)
    report={
        'status':'verified_assignment_with_explicit_limits','at':datetime.now(timezone.utc).isoformat(),
        'org':read(ROOT/'config/environment.json'),
        'deployment':{'id':deployment['id'],'status':deployment['status'],'testLevel':'RunLocalTests','components':deployment['numberComponentsDeployed'],'latestRegressionId':regression['id'],'incrementalTestClassDeployed':True},
        'apex':{'passed':tests['numTestsRun'],'failed':tests['numFailures'],'coveredLines':covered,'totalLines':total,'coveragePercent':coverage,'components':components},
        'lwc':{'passed':lwc['numPassedTests'],'failed':lwc['numFailedTests'],'suites':lwc['numPassedTestSuites']},
        'governorMeasurements':measurements,
        'schema':{'requiredPlannerAccountLookup':True,'requiredProjectLookup':True,'optionalCommission':True,'canonicalOnlyUniqueKey':True,'sixStatuses':decisions['requiredStatuses'],'currencyPrecision':18,'currencyScale':2},
        'migration':migration,'resumeVerified':True,'httpChecks':http,
        'staticAnalysis':{'engines':['pmd','eslint'],'selector':'Recommended','critical':analysis['sev1'],'high':analysis['sev2'],'moderate':analysis['sev3'],'low':analysis['sev4'],'note':'Remaining complexity/parameter-style, ApexDoc and Jest adapter findings are recorded; this is not a claim of zero findings.'},
        'fixtureSha256':hashes,'uiEvidence':'P09-ui.json',
        'unverified':['Clean second-org installation (optional)','Separately authenticated restricted-persona HTTP sessions','Synthetic unexpected-failure injection after an HTTP write','Four hours of candidate development and one hour of discussion preparation'],
        'futureWork':['Confirmed source PM mappings and policy sign-off','Versioned budget amendments and immutable decision history','Automatic invalidation after project/approver changes','Native ApprovalProcess and optional Screen Flow','Vendor-enforced holds, idempotent payment outbox and settlement reconciliation'],
        'scope':{'nativeApprovalProcess':False,'controlledReviewCommand':True,'realPayments':False,'gitRemote':False,'restrictedPersonas':'Salesforce System.runAs tests with real permission sets; not separate HTTP sessions'}
    }
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'final-readiness.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'deployment':deployment['id'],'apexPassed':tests['numTestsRun'],'covered':covered,'total':total,'coveragePercent':coverage,'jestPassed':lwc['numPassedTests'],'governor':measurements,'critical':analysis['sev1'],'high':analysis['sev2']},indent=2))


if __name__=='__main__': main()
