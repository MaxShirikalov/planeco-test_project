#!/usr/bin/env python3
"""Real authenticated HTTP checks; tokens stay inside the Salesforce CLI."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import threading
import time
import uuid
from load_case import call, query, request, upsert
from sf_ops import ROOT

ENDPOINT='/services/apexrest/planner-invoices'


def guard():
    expected=json.loads((ROOT/'config/environment.json').read_text())
    rows=query('SELECT Id,OrganizationType FROM Organization','http-org-guard')
    assert rows[0]['Id']==expected['orgId'] and rows[0]['OrganizationType']=='Developer Edition', 'Wrong org.'
    return expected


def source_total():
    rows=query('SELECT SUM(Budget_Contribution__c) amount FROM Planner_Invoice__c','http-exposure')
    return Decimal(str(rows[0]['amount'] or 0))


def reconcile(response, name):
    results=response['results']
    ids=[r['id'] for r in results if 'id' in r]
    assert len(ids)==len(set(ids)), 'Repeated returned ID.'
    if ids:
        saved=query('SELECT Id,Assessment_Status__c FROM Planner_Invoice__c WHERE Id IN ('+
                    ','.join("'"+i+"'" for i in ids)+')',name+'-saved')
        actual={r['Id']:r['Assessment_Status__c'] for r in saved}
        assert len(actual)==len(ids), 'Some returned IDs did not commit.'
        assert all(actual[r['id']]==r['status'] for r in results if 'id' in r), 'Response status differs from persisted row.'
    assert [r['index'] for r in results]==list(range(1,len(results)+1)), 'Input order changed.'
    return dict(Counter(r.get('status','ERROR') for r in results))


def original(replay=False):
    payload=ROOT/'data/raw/bulk_payload_200.json'
    receipt='http-bulk-replay' if replay else 'http-bulk-original'
    path=ROOT/'evidence/local'/(receipt+'.json')
    if path.exists():
        raw=json.loads(path.read_text())
        response=raw.get('result',{}).get('body')
        if not isinstance(response,dict) or 'results' not in response:
            raise RuntimeError('Existing receipt is incomplete; inspect it before another delivery.')
        measured=False
        before=None
    else:
        existing=query("SELECT COUNT(Id) rowCount FROM Planner_Invoice__c WHERE Source__c='liquidity-tool'",receipt+'-existing')[0]['rowCount']
        assert existing==(199 if replay else 0), 'Unexpected prior deliveries; inspect receipts rather than blindly resending.'
        before=source_total()
        response=call(['api','request','rest',ENDPOINT,'--target-org','planner-dev','--method','POST',
                       '--body','@'+str(payload),'--header','Content-Type:application/json'],receipt)
        measured=True
    counts=reconcile(response,receipt)
    expected={'DUPLICATE':199,'ERROR':1} if replay else {'READY_FOR_APPROVAL':26,'NEEDS_PM_APPROVAL_OVER_BUDGET':159,
              'PROJECT_CANCELLED_REVIEW':13,'DUPLICATE':1,'ERROR':1}
    assert counts==expected,(counts,expected)
    assert len(response['results'])==200 and response['results'][120]['error']['code']=='REFERENCE_NOT_FOUND'
    after=source_total()
    if replay and measured: assert before==after, 'Replay changed exposure.'
    return {'kind':'replay' if replay else 'original200','httpStatus':200,'inputCount':200,'committedIds':199,
            'counts':counts,'allReturnedIdsVerified':True,'rawSha256':hashlib.sha256(payload.read_bytes()).hexdigest(),
            'exposureBefore':str(before) if before is not None else None,'exposureAfter':str(after),'usedExistingReceipt':not measured}


def fixture(label):
    planner='QA-PL-'+label; project='QA-PRJ-'+label; commission='QA-C-'+label
    upsert('Account','Planner_External_ID__c',[{'Planner_External_ID__c':planner,'Name':'HTTP QA '+label,'Is_Planner__c':True}],'http-'+label+'-planner')
    upsert('Project__c','Project_External_ID__c',[{'Project_External_ID__c':project,'Name':'HTTP QA '+label,'Status__c':'Active','Routing_Hold__c':True}],'http-'+label+'-project')
    pid=query("SELECT Id FROM Account WHERE Planner_External_ID__c='"+planner+"'",'http-'+label+'-pid')[0]['Id']
    qid=query("SELECT Id FROM Project__c WHERE Project_External_ID__c='"+project+"'",'http-'+label+'-qid')[0]['Id']
    upsert('Planner_Commission__c','Commission_External_ID__c',[{'Commission_External_ID__c':commission,
        'Planner__c':pid,'Project__c':qid,'Service_Code__c':'Structural','Budget_Net__c':1000,
        'Commission_Match_Key__c':pid+'|'+qid+'|Structural'}],'http-'+label+'-commission')
    return planner,project,commission


def concurrency(same_identity):
    label=('DUP-' if same_identity else 'BUD-')+uuid.uuid4().hex[:8]
    planner,project,commission=fixture(label)
    def item(number,amount):
        return {'invoiceNumber':number,'plannerId':planner,'projectId':project,'service':'Structural','amountNet':amount,'invoiceDate':'2026-12-01'}
    if not same_identity:
        base=request('POST',ENDPOINT,{'source':label,'invoices':[item('BASE',600)]},'http-'+label+'-base')
        assert base['results'][0]['status']=='READY_FOR_APPROVAL'
    barrier=threading.Barrier(2)
    def send(index):
        body={'source':label,'invoices':[item('SAME' if same_identity else 'NEXT-'+str(index),(100+50*index) if same_identity else 300)]}
        barrier.wait(timeout=10)
        start=time.monotonic()
        response=request('POST',ENDPOINT,body,'http-'+label+'-'+str(index))
        end=time.monotonic()
        return {'start':start,'end':end,'response':response}
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(send,i) for i in range(2)]
        responses=[f.result() for f in futures]
    overlap=min(r['end'] for r in responses)-max(r['start'] for r in responses)
    assert overlap>0, 'Client requests did not overlap.'
    statuses=[r['response']['results'][0].get('status') for r in responses]
    assert sorted(statuses)==sorted(['READY_FOR_APPROVAL','DUPLICATE'] if same_identity else ['READY_FOR_APPROVAL','NEEDS_PM_APPROVAL_OVER_BUDGET']),responses
    saved=query("SELECT Canonical_Key__c,Amount_Net__c,Budget_Contribution__c,Duplicate_Of__c FROM Planner_Invoice__c WHERE Source__c='"+label+"'",'http-'+label+'-ledger')
    used=sum(Decimal(str(r['Budget_Contribution__c'])) for r in saved)
    expected=sum(Decimal(str(r['Amount_Net__c'])) for r in saved if r['Canonical_Key__c'] is not None) if same_identity else Decimal(1200)
    assert used==expected, 'Lost or duplicated contribution.'
    if same_identity:
        assert sum(r['Canonical_Key__c'] is not None for r in saved)==1
        assert sum(r['Duplicate_Of__c'] is not None for r in saved)==1
    cache=query("SELECT Used_Net__c FROM Planner_Commission__c WHERE Commission_External_ID__c='"+commission+"'",'http-'+label+'-cache')[0]['Used_Net__c']
    assert Decimal(str(cache))==used
    return {'kind':'concurrentSameIdentity' if same_identity else 'concurrentBudget','fixture':label,
            'overlapSeconds':round(overlap,3),'statuses':statuses,'ledgerExposure':str(used),'cacheMatchesLedger':True}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bulk',action='store_true'); parser.add_argument('--replay',action='store_true'); parser.add_argument('--concurrency',action='store_true')
    args=parser.parse_args(); config=guard()
    results=[]
    if args.bulk: results.append(original())
    if args.replay: results.append(original(True))
    if args.concurrency: results.extend([concurrency(True),concurrency(False)])
    report={'orgId':config['orgId'],'at':datetime.now(timezone.utc).isoformat(),'checks':results}
    path=ROOT/'evidence/implementation'/('P10-http-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')+'.json')
    path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
