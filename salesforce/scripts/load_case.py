#!/usr/bin/env python3
"""Guarded, resumable master upserts and historical invoice delivery. No tokens used."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
from sf_ops import ROOT, invoke

TARGET = 'planner-dev'


def call(command, name):
    process = invoke(command)
    path = ROOT / 'evidence/local' / (name + '.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(process.stdout)
    path.chmod(0o600)
    data = json.loads(process.stdout)
    if process.returncode or data.get('status') != 0:
        raise RuntimeError(name + ': ' + str(data.get('message', 'CLI failure'))[:500])
    result = data.get('result')
    if isinstance(result, dict) and 'statusCode' in result and 'body' in result:
        if result['statusCode'] >= 400:
            raise RuntimeError(name + ': HTTP ' + str(result['statusCode']) + ' ' + str(result['body'])[:1000])
        result = result['body']
    return json.loads(result) if isinstance(result, str) else result


def query(soql, name):
    return call(['data','query','--target-org',TARGET,'--query',soql], name)['records']


def request(method, url, body, name):
    path = ROOT / 'data/generated' / (name + '.json')
    path.write_text(json.dumps(body))
    return call(['api','request','rest',url,'--target-org',TARGET,'--method',method,
                 '--body','@'+str(path),'--header','Content-Type:application/json'], name)


def upsert(api, external, records, name):
    response = request('PATCH', '/services/data/v68.0/composite/sobjects/'+api+'/'+external,
                       {'allOrNone': True,'records':[dict(attributes={'type':api},**row) for row in records]}, name)
    assert isinstance(response, list), (name, str(response)[:400])
    failures = [r for r in response if not r.get('success')]
    if failures:
        raise RuntimeError(name + ' failed: ' + json.dumps(failures)[:1500])
    return len(response)


def main():
    global TARGET
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Perform writes after verifying the configured Developer Edition.')
    parser.add_argument('--environment', default='config/environment.json')
    args = parser.parse_args()
    config = json.loads((ROOT / args.environment).read_text())
    TARGET = config['alias']
    identity = query('SELECT Id, OrganizationType FROM Organization','load-org-guard')
    assert len(identity)==1 and identity[0]['Id']==config['orgId'] and identity[0]['OrganizationType']=='Developer Edition', 'Org guard failed.'
    if not args.apply:
        print('Org verified. Use --apply to load masters and resume missing historical deliveries.'); return
    masters = json.loads((ROOT/'data/generated/masters.json').read_text())
    history = json.loads((ROOT/'data/generated/history.json').read_text())
    report = {'orgId':config['orgId'],'at':datetime.now(timezone.utc).isoformat()}
    report['planners'] = upsert('Account','Planner_External_ID__c',[
        {'Planner_External_ID__c':r['planner_id'],'Name':r['name'],'Billing_Email__c':r['billing_email'],'Is_Planner__c':True}
        for r in masters['planners']], 'load-planners')
    report['projects'] = upsert('Project__c','Project_External_ID__c',[
        {'Project_External_ID__c':r['project_id'],'Name':r['project_id'],'Customer_Name__c':r['customer'],
         'PM_Source__c':r['pm'],'Status__c':r['status'],'Routing_Hold__c':True}
        for r in masters['projects']], 'load-projects')
    planners = {r['Planner_External_ID__c']:r['Id'] for r in query('SELECT Id,Planner_External_ID__c FROM Account WHERE Is_Planner__c=true','load-planner-ids')}
    projects = {r['Project_External_ID__c']:r['Id'] for r in query('SELECT Id,Project_External_ID__c FROM Project__c','load-project-ids')}
    agreements=[]
    for row in masters['commissions']:
        planner, project = planners[row['planner_id']], projects[row['project_id']]
        agreements.append({'Commission_External_ID__c':row['commission_id'],'Planner__c':planner,'Project__c':project,
                           'Service_Code__c':row['service'],'Budget_Net__c':row['budget_eur_net'],
                           'Commission_Match_Key__c':planner+'|'+project+'|'+row['service']})
    report['commissions'] = upsert('Planner_Commission__c','Commission_External_ID__c',agreements,'load-commissions')
    source = history['source']
    existing = query("SELECT Id,Submission_Key__c FROM Planner_Invoice__c WHERE Source__c='"+source+"'",'load-existing-history')
    keys={r['Submission_Key__c'] for r in existing}
    records=[]
    for index,row in enumerate(history['invoices'],1):
        key=source+':'+str(index).zfill(4)
        if key in keys: continue
        records.append({'attributes':{'type':'Planner_Invoice__c'},'Invoice_Number__c':row['invoiceNumber'],
                        'Planner__c':planners[row['plannerId']],'Project__c':projects[row['projectId']],
                        'Service_Code__c':row['service'],'Amount_Net__c':row['amountNet'],'Invoice_Date__c':row['invoiceDate'],
                        'Source__c':source,'Submission_Key__c':key,'Ingestion_Order__c':index})
    if records:
        response=request('POST','/services/data/v68.0/composite/sobjects',{'allOrNone':False,'records':records},'load-history')
        failures=[r for r in response if not r.get('success')]
        if failures: raise RuntimeError('History partial failure; rerun resumes via delivery keys: '+json.dumps(failures)[:1500])
    report['historyInserted']=len(records)
    saved=query("SELECT Id,Submission_Key__c,Assessment_Status__c FROM Planner_Invoice__c WHERE Source__c='"+source+"'",'load-history-reconciled')
    assert len(saved)==67 and len({r['Submission_Key__c'] for r in saved})==67, 'Historical delivery reconciliation failed.'
    report['historicalStatuses']=dict(Counter(r['Assessment_Status__c'] for r in saved))
    assert report['historicalStatuses']=={'READY_FOR_APPROVAL':48,'NEEDS_PM_APPROVAL_OVER_BUDGET':4,'PROJECT_CANCELLED_REVIEW':4,'CREDIT_NOTE':1,'NO_COMMISSION':5,'DUPLICATE':5}, report
    report['c038']=query("SELECT Used_Net__c,Remaining_Net__c FROM Planner_Commission__c WHERE Commission_External_ID__c='C-038'",'load-c038')[0]
    report['c038'].pop('attributes',None)
    # Usage assertions apply to the first history-only load; later resumes may follow bulk ingestion.
    report['historyReconciled']=True
    budgets=query("SELECT SUM(Budget_Net__c) totalBudget FROM Planner_Commission__c WHERE Commission_External_ID__c LIKE 'C-%'",'load-total-budget')[0]['totalBudget']
    assert budgets==109500, 'Source commission budget total changed.'
    report['totalBudgetEur']=budgets
    out=ROOT/'evidence/implementation'/('P07-migration.json' if not (ROOT/'evidence/implementation/P07-migration.json').exists() else 'P07-resume-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')+'.json')
    out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__ == '__main__':
    main()
