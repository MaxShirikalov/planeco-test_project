#!/usr/bin/env python3
"""Build the final local Word deliverables using the bundled document runtime."""
import json
from pathlib import Path
import shutil
import textwrap
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image, ImageDraw, ImageFont

PROJECT=Path(__file__).resolve().parents[1]
WORKSPACE=PROJECT.parent
OUT=WORKSPACE/'output/documents'
QA=WORKSPACE/'tmp/delivery-documents'
REPORT=json.loads((PROJECT/'evidence/implementation/final-readiness.json').read_text())


def document(title, subtitle):
    d=Document(); section=d.sections[0]
    for border in list(d.styles.element.xpath('.//w:pBdr')) + list(d.element.xpath('.//w:pBdr')):
        border.getparent().remove(border)
    section.page_width=Inches(8.27); section.page_height=Inches(11.69)
    section.top_margin=section.bottom_margin=Inches(.65)
    section.left_margin=section.right_margin=Inches(.76)
    for style in ['Normal','Title','Subtitle','Heading 1','Heading 2','Heading 3','Header','Footer']:
        d.styles[style].font.name='Calibri'; d.styles[style].font.color.rgb=RGBColor(0,0,0)
    normal=d.styles['Normal']; normal.font.size=Pt(10.5)
    normal.paragraph_format.line_spacing=1.08; normal.paragraph_format.space_after=Pt(6)
    for style,size in [('Title',25),('Subtitle',13),('Heading 1',18),('Heading 2',12)]:
        d.styles[style].font.size=Pt(size)
        d.styles[style].paragraph_format.space_after=Pt(8)
        d.styles[style].paragraph_format.space_before=Pt(8 if style=='Heading 2' else 0)
    d.styles['Title'].font.bold=False
    p=section.footer.paragraphs[0]; p.alignment=WD_ALIGN_PARAGRAPH.RIGHT
    run=p.add_run('Page '); run.font.size=Pt(8)
    field=OxmlElement('w:fldSimple'); field.set(qn('w:instr'),'PAGE'); p._p.append(field)
    d.add_paragraph(title,'Title');d.add_paragraph(subtitle,'Subtitle')
    d.core_properties.title=title; d.core_properties.author='Assignment workspace'
    return d


def para(d,text,style=None):
    return d.add_paragraph(text,style)


def heading(d,text):
    d.add_heading(text,level=2)


def page(d,title):
    d.add_page_break();d.add_heading(title,level=1)


def bullets(d,items):
    for item in items: para(d,item,'List Bullet')


def code(d,text):
    for line in text.strip().splitlines():
        if len(line)>86 and line.startswith('rtk '):
            lines=textwrap.wrap(line,84,break_long_words=False,break_on_hyphens=False)
            line=' \\\n  '.join(lines)
        p=d.add_paragraph();p.paragraph_format.space_after=Pt(5)
        p.paragraph_format.line_spacing=1
        for i,part in enumerate(line.splitlines()):
            if i:p.add_run().add_break()
            run=p.add_run(part);run.font.name='Courier New';run.font.size=Pt(8.5)


def table(d,headers,rows,widths):
    t=d.add_table(rows=1,cols=len(headers));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
    properties=t._tbl.tblPr
    borders=OxmlElement('w:tblBorders')
    for edge in ['top','left','bottom','right','insideH','insideV']:
        n=OxmlElement('w:'+edge);n.set(qn('w:val'),'single');n.set(qn('w:sz'),'5');n.set(qn('w:color'),'D9D9D9');borders.append(n)
    properties.append(borders)
    for c,w in zip(t.columns,widths):c.width=Inches(w)
    for index,values in enumerate([headers]+rows):
        cells=t.rows[0].cells if index==0 else t.add_row().cells
        for j,(cell,value,w) in enumerate(zip(cells,values,widths)):
            cell.width=Inches(w);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            tcpr=cell._tc.get_or_add_tcPr();m=OxmlElement('w:tcMar')
            for edge in ['top','left','bottom','right']:
                n=OxmlElement('w:'+edge);n.set(qn('w:w'),'85');n.set(qn('w:type'),'dxa');m.append(n)
            tcpr.append(m)
            shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'303841' if index==0 else 'F3F5F6' if index%2==0 else 'FFFFFF');tcpr.append(shade)
            p=cell.paragraphs[0];p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=1.03
            run=p.add_run(str(value));run.font.size=Pt(9.5);run.bold=index==0
            if index==0:run.font.color.rgb=RGBColor(255,255,255)
        cant=OxmlElement('w:cantSplit');t.rows[index]._tr.get_or_add_trPr().append(cant)
    repeat=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(repeat)
    para(d,'').paragraph_format.space_after=Pt(1)
    return t


def model_image():
    QA.mkdir(parents=True,exist_ok=True)
    img=Image.new('RGB',(1400,600),'white');draw=ImageDraw.Draw(img)
    font_path='/System/Library/Fonts/Supplemental/Arial.ttf'
    title=ImageFont.truetype(font_path,30);body=ImageFont.truetype(font_path,23)
    def box(x,y,w,h,name,lines):
        draw.rounded_rectangle((x,y,x+w,y+h),12,fill='#F3F5F6',outline='#303841',width=3)
        draw.text((x+w/2,y+18),name,font=title,anchor='mt',fill='black')
        for i,text in enumerate(lines):draw.text((x+w/2,y+60+29*i),text,font=body,anchor='mt',fill='black')
    def arrow(points):
        draw.line(points,fill='#58636F',width=4)
        x,y=points[-1];px,py=points[-2]
        if y>py:head=[(x,y),(x-9,y-15),(x+9,y-15)]
        elif x>px:head=[(x,y),(x-15,y-9),(x-15,y+9)]
        else:head=[(x,y),(x+15,y-9),(x+15,y+9)]
        draw.polygon(head,fill='#58636F')
    arrow([(350,110),(500,240)]);arrow([(1050,110),(900,240)])
    arrow([(190,150),(190,465),(500,465)]);arrow([(1210,150),(1210,465),(900,465)])
    arrow([(700,320),(700,400)])
    box(30,30,320,120,'Planner Account',['Unique source planner ID'])
    box(1050,30,320,120,'Project',['PM User and routing hold'])
    box(500,195,400,125,'Planner Commission',['Planner + project + service','Budget minus used = remaining'])
    box(500,400,400,150,'Planner Invoice',['Canonical or duplicate submission','Assessment and decision audit','Payment remains Hold'])
    draw.text((720,345),'Optional exact match',font=body,fill='#303841')
    draw.rectangle((90,274,330,316),fill='white')
    draw.rectangle((1090,274,1330,316),fill='white')
    draw.text((95,280),'One to many',font=body,fill='#303841')
    draw.text((1100,280),'One to many',font=body,fill='#303841')
    path=QA/'model.png';img.save(path)
    return path


def insert_model(d,path,width=6.5):
    picture=d.add_picture(str(path),width=Inches(width))
    picture._inline.docPr.set('descr','Planner Accounts and Projects each have multiple commissions and invoices. An invoice optionally matches one exact commission. Duplicate submissions reference the original invoice.')


def build_guide(model):
    d=document('Salesforce implementation and AI setup guide','Delivered assignment and reproducible working steps\n26 November 2026')
    para(d,'The planner invoice application is built and deployed in your Developer Edition. This guide explains how to use the prepared VS Code and Codex workspace, deploy the source, load the supplied data, verify behavior and prepare the interview. The detailed agent task list remains in salesforce/docs/implementation-plan.md.')
    table(d,['Verified item','Result'],[
        ['Local Apex tests',str(REPORT['apex']['passed'])+' passed, zero failures'],
        ['Application coverage',f"{REPORT['apex']['coveragePercent']}% ({REPORT['apex']['coveredLines']}/{REPORT['apex']['totalLines']} executable lines)"],
        ['Lightning component tests','6 passed across 2 components'],
        ['Original HTTP request','200 outcomes, 199 committed IDs, 1 unknown project'],
        ['Replay and concurrent requests','No extra replay exposure; one canonical identity; no lost contribution'],
        ['Static analysis','0 critical, 0 high; 20 moderate and 47 low findings recorded']
    ],[3.1,3.6])
    heading(d,'What is delivered')
    para(d,'The source includes three private custom objects, Account planner fields, one invoice trigger and handler, shared rules, the exact bulk REST endpoint, controlled review, permission sets, the Lightning app, six review queues and the optional commission budget display. Original fixtures are unchanged. Git remains local.')
    heading(d,'Limits that matter')
    para(d,'Source PM names have no confirmed Salesforce User mapping, so all source projects remain on routing hold. PRJ-0412 preserves both Tessa and Jana. The review action is controlled Apex with actor, time and reason; a native ApprovalProcess has not been installed. Payment is always Hold. A second-org installation, separately authenticated restricted-persona HTTP and live vendor integration are unverified.')
    para(d,'The development log records the observed implementation session. It does not independently verify the case’s four-hour candidate development expectation or the candidate’s discussion preparation. Use the answers and demo script for your own review and rehearsal.')

    page(d,'1 Use the prepared workspace')
    para(d,'Open Planner Invoice Assignment.code-workspace from the Test Assignment folder in VS Code. The Salesforce project is salesforce/. The org alias is planner-dev; config/environment.json pins Developer Edition 00Dg700000Ry7VJEAZ and API 68.0. Its currency is EUR.')
    table(d,['Tool','Prepared version or state'],[
        ['Node and Salesforce CLI','Node 24.22.3; CLI 2.159.7 using the user-local wrapper'],
        ['Java and Python','Homebrew OpenJDK 21.0.13.1; Python 3.11.3'],
        ['VS Code','Salesforce extensions, Code Analyzer, Prettier and Codex installed'],
        ['AI access','Codex signed in using ChatGPT in the CLI and IDE'],
        ['Salesforce skills','12 official skills installed at the commit in config/skills.lock.json'],
        ['Code Analyzer','Plugin 5.16.0; PMD and ESLint ran successfully']
    ],[2.1,4.6])
    heading(d,'Check before using another terminal')
    code(d,'rtk proxy python3 scripts/check_setup.py --require-org')
    para(d,'Run commands from salesforce/. The workspace and CLI wrapper select the required Node and Java paths. On another computer, install the same tool families from their official sources, adjust the workspace Java path and authorize the org yourself. Copy source and lockfiles; do not copy CLI authentication files.')
    heading(d,'Use Codex efficiently')
    bullets(d,[
        'Keep the existing ChatGPT sign-in. This setup does not require an OpenAI API key or a Salesforce AI purchase.',
        'Start with AGENTS.md, docs/agent-handoff.md and the active item in docs/implementation-state.json. Open only the relevant task, source and failing evidence.',
        'Ask for one coherent change and meaningful assertions. Run focused tests first, then the complete affected regression after a real change.',
        'Update the checkpoint and retain sanitized results. Do not repeatedly paste the whole PDF, CSVs or 200-item payload into the chat.',
        'Preserve the user’s global model and MCP settings. The retired Salesforce DX MCP package remains excluded; use official skills and explicit CLI commands.'
    ])
    heading(d,'A useful continuation prompt')
    para(d,'Read the workspace instructions and the current handoff. Select the next authorized task. Explain the affected behavior, implement it with meaningful tests, verify the target org, and record actual results. Preserve data/raw, use explicit org aliases, keep Git local, and do not mark skipped checks passed.')

    page(d,'2 Deploy the source safely')
    para(d,'The assignment is already deployed. Redeploy only after a source change or for a deliberate reproduction. The helper first queries the org ID and type; it refuses a mismatched target. It keeps raw CLI output in ignored local evidence and prints a compact summary.')
    heading(d,'Step 1 Install the locked development dependencies')
    code(d,'rtk proxy npm ci')
    para(d,'package-lock.json pins the development tooling. Three low advisories remain in the optional stable LWC toolchain; no moderate, high or critical dependency advisories were found in the preparation audit. Do not force a prerelease upgrade just to suppress the audit.')
    heading(d,'Step 2 Validate the explicit manifest')
    code(d,'rtk proxy python3 scripts/sf_ops.py --name validate -- project deploy start --manifest manifest/package.xml --dry-run --test-level RunLocalTests --target-org planner-dev --wait 10')
    heading(d,'Step 3 Deploy and inspect the terminal result')
    code(d,'rtk proxy python3 scripts/sf_ops.py --name deploy -- project deploy start --manifest manifest/package.xml --test-level RunLocalTests --target-org planner-dev --wait 10')
    para(d,'Require Succeeded and zero component/test errors. If a job is still running, poll its existing ID with project deploy report rather than starting a second deployment. The verified manifest deployment is '+REPORT['deployment']['id']+'; the final full regression is '+REPORT['deployment']['latestRegressionId']+'.')
    heading(d,'Step 4 Assign the appropriate role')
    code(d,'rtk proxy python3 scripts/sf_ops.py --name permissions -- org assign permset --name Planner_Finance --target-org planner-dev')
    para(d,'Planner_Finance is already assigned to the assignment administrator. Planner_Integration grants ingestion and visibility to master references, not budget editing or approval. Planner_PM grants review capability and relies on record sharing plus assigned-project checks. Do not give an integration identity System Administrator. After confirming PM mappings, share the appropriate Project and Commission records for reading and Invoice records for review. A PM lookup does not inherit record access; the positive PM test uses an explicit invoice share.')
    heading(d,'Another org')
    para(d,'A second Developer Edition is optional. If you choose one, create a separate alias and environment JSON containing its actual verified ID, type and EUR configuration. Pass --environment to the guarded deploy and load helpers. Never reuse this development org’s immutable ID as the identity of another org. This clean installation check has not been performed.')

    page(d,'3 Load and reconcile the supplied data')
    para(d,'Original files are kept in data/raw/ with their original bytes. Derived masters and payloads go to ignored data/generated/. Test resources are derived copies; CaseBulk.resource is byte-identical to the supplied JSON. Never deduplicate invoice submissions before assessment.')
    heading(d,'Step 1 Prepare fixture views')
    code(d,'rtk proxy python3 scripts/prepare_fixtures.py')
    table(d,['Source','Required result'],[
        ['planners.csv','12 planner Accounts'],['projects.csv','51 source rows consolidated to 50 IDs'],
        ['commissions.csv','45 exact agreements; EUR 109,500 budget'],['planner_invoices.csv','67 retained submissions'],
        ['bulk_payload_200.json','Original source/invoices envelope and 200 items']
    ],[2.7,4.0])
    heading(d,'Step 2 Load masters and historical invoices')
    code(d,'rtk proxy python3 scripts/load_case.py --apply')
    para(d,'The loader verifies the org, upserts masters by external ID, resolves actual lookup IDs and inserts historical rows with unique source delivery keys. A source fingerprint and original row number allow a resumed load to query what already exists. Rerunning the completed load inserted zero historical rows; missing local receipts alone do not trigger resubmission.')
    heading(d,'Step 3 Reconcile the historical stage')
    para(d,'All 67 historical rows committed: 48 ready, 4 over budget, 4 cancelled review, 1 credit, 5 no commission and 5 duplicates. C-038 had EUR 850 used and EUR 50 remaining before the bulk request. After bulk, C-038 has EUR 2,850 used and -1,950 remaining. Keep these stages distinct.')
    heading(d,'Resolve ownership with evidence')
    para(d,'PRJ-0412 contains conflicting PM values at physical source lines 44 and 52. The consolidated Project preserves Tessa / Jana, leaves PM blank and holds routing. Other source PM names are also unmapped fictional names. Only map a real User and remove a hold after the business owner confirms the mapping and appropriate record sharing is granted. Separate QA-prefixed fixtures support concurrency tests and are outside the source counts above.')

    page(d,'4 Understand the model and financial rules')
    insert_model(d,model)
    para(d,'Both financial objects have required planner Account and Project lookups. An invoice may have no commission so unmatched submissions can be retained. The demo uses restricted service codes; a company deployment should reuse its existing Service object.')
    table(d,['Primary status in precedence order','Budget contribution'],[
        ['DUPLICATE','Zero; link the canonical invoice'],['NO_COMMISSION','Zero; exact agreement required'],
        ['PROJECT_CANCELLED_REVIEW','Zero; resolve cancellation liability'],['CREDIT_NOTE','Signed negative amount'],
        ['NEEDS_PM_APPROVAL_OVER_BUDGET','Reserve positive amount while held'],['READY_FOR_APPROVAL','Reserve positive amount; still requires review']
    ],[4.0,2.7])
    para(d,'Identity combines the planner with the invoice number after whitespace removal and uppercasing. Punctuation and leading zeroes remain significant. Only the original holds the unique canonical key; duplicate audit rows leave it null. Exact planner/project/service matching prevents borrowing another agreement. Equality to budget is allowed. Every applicable reason is retained even when another reason takes precedence.')
    para(d,'Planner account locks serialize identity and budget reads. The service rebuilds context for every invocation, including real partial-save retries and the second chunk of a 251-row insert. An actual failed first candidate was tested; the surviving invoice became canonical with the correct balance. There are no per-invoice queries or DML operations.')

    page(d,'5 Use the bulk API and review controls')
    heading(d,'Send the unchanged original body in one call')
    code(d,'rtk proxy python3 scripts/sf_ops.py --name bulk-call -- api request rest /services/apexrest/planner-invoices --method POST --body @data/raw/bulk_payload_200.json --header Content-Type:application/json --target-org planner-dev')
    para(d,'The endpoint accepts the original source/invoices envelope and the six item fields. It rejects protected-field injection and malformed item types independently so valid siblings survive. Every result has a 1-based index and committed ID plus status, or a clear error. A malformed envelope returns 400, an unauthorized caller 403, and a batch above 200 items 413. Future fixture dates are allowed.')
    table(d,['Historical data loaded before the call','Observed count'],[
        ['READY_FOR_APPROVAL',26],['NEEDS_PM_APPROVAL_OVER_BUDGET',159],
        ['PROJECT_CANCELLED_REVIEW',13],['DUPLICATE',1],['REFERENCE_NOT_FOUND',1]
    ],[4.8,1.9])
    para(d,'Item 18 repeats item 17’s planner/number with different content and is both duplicate and unmatched. Item 121 references PRJ-0999 and returns an error. All 199 returned IDs were checked against persisted records. The empty-history benchmark is tested separately: 174 ready, 11 over, 13 cancelled, 1 duplicate and 1 error.')
    heading(d,'Replay deliberately')
    para(d,'The original body has already been delivered and replayed. Another call correctly creates 199 new duplicate audit rows plus the reference error, while adding zero exposure. For original first-call counts, show the saved receipt. The verifier recognizes its local receipts and checks saved IDs; --concurrency creates new QA fixtures.')
    code(d,'rtk proxy python3 scripts/verify_http.py --bulk --replay')
    heading(d,'Review in Salesforce')
    para(d,'Open Planner Finance, choose the relevant invoice queue and click Review Invoice. Provide a reason. The server checks record visibility, assigned PM or Finance permission, current project routing/status and current reserved budget. Reject or Finance void releases the contribution once and preserves identity. Approval remains separate from payment, which stays Hold. The UI routing rejection and commission budget display were verified in Chrome. After a review decision, reload the commission page to refresh its budget display.')

    page(d,'6 Verify changes with measured evidence')
    para(d,'The latest regression ran every local Apex test after the manifest deployment and final edge-case test addition. Coverage is weighted covered lines divided by total executable lines for owned application classes and the trigger; test classes and the factory are excluded. It is not an average of percentages or an unrelated org-wide figure.')
    table(d,['Application component','Covered lines'],[
        [r['name'],f"{r['covered']} / {r['total']}"] for r in REPORT['apex']['components']
    ]+[['Weighted application coverage',f"{REPORT['apex']['coveragePercent']}%"]],[4.7,2.0])
    heading(d,'Run the local component assertions')
    code(d,'rtk proxy npm run test:lwc -- -- --runInBand')
    para(d,'Six Jest tests cover loading, budget values, access errors, required review reasons, the server command payload and review failures. Apex tests cover all six outcomes, exact fixtures, 251 records, actual partial-save retry, Unicode whitespace, cross-planner number reuse, replayed credits, immutable/unique agreements, void/rejection, current-state checks and real permission sets under System.runAs.')
    table(d,['Rows','SOQL','DML','Observed CPU ms','Heap delta bytes'],[
        [r['rows'],r['queries'],r['dmlStatements'],r['cpuMs'],r['heapDeltaBytes']] for r in REPORT['governorMeasurements']
    ],[.6,.7,.7,2.0,2.7])
    para(d,'These synthetic measurements were rolled back. CPU and heap vary by run; the useful invariant is query/DML growth by trigger chunk rather than invoice count. Concurrent HTTP requests with different amounts for one identity reserved only the winning canonical amount. Two different near-limit invoices retained both contributions and produced the appropriate over-budget status.')
    heading(d,'Read the analysis honestly')
    para(d,'Recommended PMD/ESLint found zero critical/high findings, 20 moderate and 47 low findings. Remaining findings concern rule-method complexity/parameter style, ApexDoc tags and Jest wire-adapter calls. No findings were hidden or auto-fixed. The dependency audit’s three low LWC tooling advisories are separate. Full reviewed summaries are in evidence/implementation/.')

    page(d,'7 Continue the plan and prepare the interview')
    para(d,'The detailed task list and verification matrix are implementation records. They distinguish passing core evidence from partially exercised controls and optional extensions. Use the current handoff to continue without reanalyzing all attachments.')
    heading(d,'Complete the business decisions')
    bullets(d,[
        'Confirm whether pending invoices reserve budget and whether excess credits may make usage negative.',
        'Confirm PM mappings, delegation, Finance authority and the self-approval policy. Resolve PRJ-0412 explicitly.',
        'Choose one approval authority. The delivered command stores actor/time/reason; native ApprovalProcess and immutable versioned decisions are future work.',
        'Design budget amendments and automatic invalidation after later project or approver changes before connecting payment. Current approval commands recheck state, and this demo never releases funds.'
    ])
    heading(d,'Prepare a live integration separately')
    para(d,'Obtain the vendor sandbox, immutable delivery IDs, authentication contract, enforceable hold capability, callbacks or polling, idempotent release semantics and settlement reconciliation. Add a versioned decision outbox and bounded worker retries. Keep network calls outside locked invoice transactions. Nothing in the current setup sends real payments.')
    heading(d,'Optional verification and tools')
    para(d,'A second org would check that deployment does not depend on hidden settings. It is optional and has not been configured. Separate restricted-role HTTP sessions are also unverified; their permission behavior is tested in Salesforce System.runAs. Screen Flow is unselected: the installed automation-flow-generate skill requires execute_metadata_action and states “Do NOT manually create flow metadata XML.” That tool is not connected; the native Lightning review action completes the current assignment without it.')
    heading(d,'Discussion and demo')
    para(d,'Use salesforce/docs/interview-answers.md and the companion discussion document for all five answers. Use docs/demo-script.md for the ten-minute sequence. Rehearse yourself, including why a ready invoice may still be held. The case asks for candidate development and preparation time; the observed agent log does not independently satisfy that time requirement.')
    heading(d,'Files and references')
    bullets(d,[
        'README.md: short deploy instructions and design decisions. docs/implementation-plan.md: detailed P/E tasks and scope decisions.',
        'docs/implementation-state.json and evidence/implementation/final-readiness.json: actual status, final deployment, tests, coverage, migration, HTTP and limitations.',
        'config/skills.lock.json, package-lock.json and the VS Code workspace: pinned development setup.',
        'Official Salesforce CLI reference: developer.salesforce.com/docs/platform/salesforce-cli-reference/guide/cli_reference.html',
        'Flow skill source: ~/.codex/skills/automation-flow-generate/SKILL.md. Git remains local; no material was published or sent.'
    ])
    return d


def build_discussion(model):
    d=document('Salesforce case discussion answers','Five answers and ten minute demo preparation\n26 November 2026')
    para(d,'I would begin by agreeing the payment authority and correcting planner/project master data. The implemented Developer Edition proves the core rules, bulk API and controlled review. The reservation and approval policies below remain proposals for business agreement. All data is fictional and every payment remains held.')
    d.add_heading('1 Discovery',level=1)
    para(d,'Start with Finance and Accounts Payable to reconstruct both duplicate payments. Then walk one invoice through the process with a PM, the commissioning owner and the liquidity tool owner.')
    for n,q in enumerate([
        'Who may authorize a planner commission or amend its budget, and what signed evidence proves that authority?',
        'What identifies the same invoice across retries, corrections and credits, and does the tool provide an immutable delivery ID?',
        'Does used budget include pending, approved or paid invoices, and how do credits, rejections and cancellation affect it?',
        'Who owns each review, who may delegate, and which exceptions require Finance rather than PM approval?',
        'Can the liquidity tool enforce a hold until the current Salesforce decision is confirmed, and how are failures and settlements reconciled?'
    ],1): para(d,f'{n}. {q}')
    para(d,'PRJ-0412 has conflicting PMs Tessa and Jana at CSV lines 44 and 52. Preserve both and hold routing; do not select an owner by last-row order.')
    d.add_heading('2 Data model',level=1)
    insert_model(d,model,6.3)
    para(d,'Account is the planner. Commission has planner, project, exact service and budget. Invoice retains every submission, optional commission, original/normalized identity, duplicate-of link, reasons and signed contribution. Assessment, human decision and payment are separate. PM and decision actor reference User. Reuse the company’s existing Service object in a live org; the standalone demo uses five service codes.')

    page(d,'3 Automatic rules and sample outcomes')
    para(d,'Validate fields and visible references, then apply duplicate, missing commission, cancellation, credit and cumulative-budget checks in that precedence. Store all reasons. Pending canonical positives reserve budget; credits reduce it once. Duplicates, unmatched invoices and cancelled-project rows contribute zero. Equality to budget is allowed.')
    table(d,['Sample','Result and action'],[
        ['First N-2291, Nordlicht, EUR 2,400','READY_FOR_APPROVAL. Reserve once at budget equality; PRJ-0412 routing still blocks approval.'],
        ['Second N-2291, same planner','DUPLICATE. Keep audit row and canonical link; reserve zero.'],
        ['W-118, Weber, Fire safety, EUR 1,100','READY_FOR_APPROVAL. Exact agreement within EUR 1,650; PM verifies delivery.'],
        ['W-121, Weber, PRJ-0390, EUR 900','NO_COMMISSION. The agreement belongs to Kaya; do not borrow it.'],
        ['L-07, Lopes, EUR 3,900','NEEDS_PM_APPROVAL_OVER_BUDGET. EUR 3,200 budget; reserve, hold and resolve the commercial exception.'],
        ['K-455, Kaya, cancelled PRJ-0377','PROJECT_CANCELLED_REVIEW. Reserve zero; Finance resolves cancellation liability.']
    ],[2.65,4.05])
    para(d,'All six outcomes are confirmed in persisted historical rows. A ready assessment remains a snapshot; a later approval rechecks current exposure and ownership. Credit L-701 reduces budget usage. No assessment or approval status automatically releases payment.')
    d.add_heading('4 Build approach',level=1)
    para(d,'Use field types, restricted picklists and validation rules for local invariants. Use Flow for guided intake, reminders and administrative routing when a supported generator is available. Give each automation one owner.')
    para(d,'Use Apex for bulk classification, exact matching, identity, signed cumulative exposure, locks and subset retries. One trigger and handler serve direct DML and CSV intake; REST uses the same service. Lightning Data Service powers the commission display. The delivered review action calls a permission-checked command with current-state checks and actor/time/reason.')
    para(d,'Use the liquidity tool API or an orchestrator such as Make for secure ingestion, immutable delivery IDs, vendor holds, acknowledgements, retries and reconciliation. Keep calls outside the locked transaction. Native ApprovalProcess, Screen Flow and versioned decision history remain extensions; the current UI uses controlled Apex review. No vendor credentials or payment API were supplied.')

    page(d,'5 Six week rollout and success measures')
    table(d,['Week','MVP and acceptance'],[
        [1,'Confirm policies, owner mappings and payment authority. Reconcile master data and duplicate payments; obtain vendor sandbox and hold contract.'],
        [2,'Deploy model, permissions and controlled migration. Reconcile 12 planners, 50 projects, 45 commissions and EUR 109,500 budget.'],
        [3,'Prove shared bulk rules and original 200-item API, including credits, equality, partial failures, retries and concurrency.'],
        [4,'Pilot review queues and the chosen approval authority with Finance and a small PM group; keep vendor payment held.'],
        [5,'Shadow the manual checks, investigate every disagreement and rehearse failures with acknowledged reconciliation.'],
        [6,'Finance approves staged release for agreed services/projects with monitoring, rollback and named incident ownership.']
    ],[.65,6.05])
    para(d,'Defer OCR and AI approval decisions, multi-currency, a replacement procurement system, advanced amendments and automatic live payments. AI supports building and explanation; it does not decide whether a supplier is paid.')
    para(d,'Measure zero duplicate releases, full delivery reconciliation, no unauthorized amendments and no unreviewed exceptions reaching payment. Compare Salesforce to vendor settlements. Track review time and exception age against a measured manual baseline. Proposed pilot targets are at least 90% automatic classification and 50% less checking time; those are targets, not achieved business results.')
    heading(d,'Evidence available for the discussion')
    para(d,f"The final deployment passed {REPORT['apex']['passed']} local Apex tests with {REPORT['apex']['coveragePercent']}% weighted application coverage. Six Jest tests passed. Actual HTTP after history produced 26 ready, 159 over budget, 13 cancelled, 1 duplicate and 1 error. All 199 returned IDs were verified. Replay added zero exposure and concurrent requests preserved identity and balances.")
    para(d,'A second-org installation, separate restricted-role HTTP sessions and candidate preparation time remain unverified. Source PMs remain held until mapped. Static analysis has zero critical/high findings and documented lower findings. Git stays local by request.')
    heading(d,'Ten minute demo sequence')
    para(d,'Spend 90 seconds on the model, 90 seconds on the six outcomes, one minute on budget/credits, 90 seconds on the original API receipt, one minute on replay/concurrency, 90 seconds on the guarded review hold, one minute on tests, then one minute on open decisions. Do not resend the request and expect first-call counts: it has already been delivered and replayed.')
    return d


def main():
    OUT.mkdir(parents=True,exist_ok=True);QA.mkdir(parents=True,exist_ok=True)
    target=OUT/'salesforce_implementation_and_ai_setup_guide.docx'
    archive=OUT/'archive/salesforce_preparation_guide_before_implementation.docx'
    if target.exists() and not archive.exists():
        archive.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(target,archive)
    model=model_image()
    guide=build_guide(model);guide.save(target)
    discussion=OUT/'salesforce_interview_answers_and_demo.docx'
    build_discussion(model).save(discussion)
    print(json.dumps({'guide':str(target),'discussion':str(discussion),'coverage':REPORT['apex']['coveragePercent']},indent=2))


if __name__=='__main__':main()
