#!/usr/bin/env python3
"""Generate the assignment's new metadata; never edits source fixtures."""
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, indent, tostring

BASE = Path(__file__).resolve().parents[1] / 'force-app/main/default'
NS = 'http://soap.sforce.com/2006/04/metadata'
SERVICES = ['Structural', 'Fire safety', 'Permit drawings', 'Survey', 'Thermal insulation']
STATUSES = ['DUPLICATE', 'NO_COMMISSION', 'PROJECT_CANCELLED_REVIEW', 'CREDIT_NOTE',
            'NEEDS_PM_APPROVAL_OVER_BUDGET', 'READY_FOR_APPROVAL']


def element(parent, key, value):
    child = SubElement(parent, key)
    child.text = str(value).lower() if isinstance(value, bool) else str(value)
    return child


def write(path, root):
    path.parent.mkdir(parents=True, exist_ok=True)
    indent(root, space='    ')
    path.write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + tostring(root, encoding='unicode') + '\n')


def root(kind):
    return Element(kind, {'xmlns': NS})


def obj(api, label, plural, description, number=None):
    assert len(description.split()) <= 50
    node = root('CustomObject')
    for key, val in [('deploymentStatus', 'Deployed'), ('description', description),
                     ('enableActivities', True), ('enableHistory', True), ('enableReports', True),
                     ('enableSearch', True), ('label', label)]:
        element(node, key, val)
    name = SubElement(node, 'nameField')
    if number:
        element(name, 'displayFormat', number)
    element(name, 'label', label + ' Name' if not number else label + ' Reference')
    if number:
        element(name, 'startingNumber', 1)
    element(name, 'type', 'AutoNumber' if number else 'Text')
    for key, val in [('pluralLabel', plural), ('sharingModel', 'Private'), ('visibility', 'Public')]:
        element(node, key, val)
    write(BASE / 'objects' / api / (api + '.object-meta.xml'), node)


def field(api, name, label, kind='Text', required=False, length=100, unique=False,
          external=False, default=None, values=None, reference=None, help=None, formula=None, history=False):
    node = root('CustomField')
    element(node, 'fullName', name)
    if default is not None:
        element(node, 'defaultValue', default)
    if reference:
        element(node, 'deleteConstraint', 'SetNull' if reference[0] in ('User', api) else 'Restrict')
    element(node, 'description', help or label + ' supports assignment reconciliation and controlled invoice assessment.')
    if external:
        element(node, 'externalId', True)
    if formula:
        element(node, 'formula', formula)
        element(node, 'formulaTreatBlanksAs', 'BlankAsZero')
    element(node, 'inlineHelpText', help or 'Maintained by the assignment service; consult the implementation guide before changing it.')
    element(node, 'label', label)
    if kind == 'Text':
        element(node, 'length', length)
    if kind in ('Currency', 'Number'):
        element(node, 'precision', 18)
    if reference:
        element(node, 'referenceTo', reference[0])
        element(node, 'relationshipLabel', reference[1].replace('_', ' '))
        element(node, 'relationshipName', reference[1])
    if not formula and kind not in ('Checkbox',):
        element(node, 'required', required)
    if kind in ('Currency', 'Number'):
        element(node, 'scale', 2 if kind == 'Currency' else 0)
    if history:
        element(node, 'trackHistory', True)
    element(node, 'type', kind)
    if unique:
        element(node, 'unique', True)
    if values:
        vs = SubElement(node, 'valueSet')
        element(vs, 'restricted', True)
        definition = SubElement(vs, 'valueSetDefinition')
        element(definition, 'sorted', False)
        for value in values:
            v = SubElement(definition, 'value')
            element(v, 'fullName', value)
            element(v, 'default', value == default)
            element(v, 'label', value)
        if default is not None:
            node.remove(node.find('defaultValue'))
    write(BASE / 'objects' / api / 'fields' / (name + '.field-meta.xml'), node)


def rule(api, name, expression, message):
    node = root('ValidationRule')
    element(node, 'fullName', name)
    for key, value in [('active', True), ('description', message), ('errorConditionFormula', expression), ('errorMessage', message)]:
        element(node, key, value)
    write(BASE / 'objects' / api / 'validationRules' / (name + '.validationRule-meta.xml'), node)


def main():
    obj('Project__c', 'Project', 'Projects', 'The Project object links planner work to customers and accountable project managers. Project External ID is unique. Status and Routing Hold prevent unsafe approval on cancelled or unresolved projects. Conflicting source owners remain visible for resolution. Commonly used for invoice review and project reconciliation.')
    obj('Planner_Commission__c', 'Planner Commission', 'Planner Commissions', 'The Planner Commission object records a required planner, project, service and net budget. Commission External ID and Commission Match Key are unique. Used Net reflects reserved signed invoice contributions; Remaining Net subtracts usage from budget. Agreements are immutable after creation. Commonly used for budget review.', 'PC-{0000}')
    obj('Planner_Invoice__c', 'Planner Invoice', 'Planner Invoices', 'The Planner Invoice object retains every submission against its planner and project. Canonical Key uniquely identifies original invoices; duplicates link to them without consuming budget. Assessment, approval and payment remain separate. Financial inputs are immutable; controlled void preserves audit history. Commonly used for exception review.', 'PI-{000000}')
    field('Account', 'Planner_External_ID__c', 'Planner External ID', external=True, unique=True, length=50,
          help='Use the immutable planner ID supplied by the source, for example PL-01.')
    field('Account', 'Billing_Email__c', 'Billing Email', 'Email', help='Email supplied by the planner source. No automatic messages are sent.')
    field('Account', 'Is_Planner__c', 'Is Planner', 'Checkbox', default=False, help='Identifies a planner account eligible for invoice ingestion.')
    p = 'Project__c'
    field(p, 'Project_External_ID__c', 'Project External ID', required=True, external=True, unique=True, length=50)
    field(p, 'Customer_Name__c', 'Customer Name', length=255)
    field(p, 'PM_Source__c', 'PM Source', length=255, help='Preserves source PM names, including unresolved conflicts; not an authorization identity.')
    field(p, 'PM__c', 'Project Manager', 'Lookup', reference=('User', 'Managed_Projects'), help='Assign an actual Salesforce user only after confirming source ownership.')
    field(p, 'Status__c', 'Status', 'Picklist', required=True, values=['Active', 'Completed', 'Cancelled'], history=True)
    field(p, 'Routing_Hold__c', 'Routing Hold', 'Checkbox', default=True, history=True, help='Keep enabled while the approver is unresolved. Approval is blocked while held.')
    c = 'Planner_Commission__c'
    field(c, 'Commission_External_ID__c', 'Commission External ID', required=True, unique=True, external=True, length=50)
    for api, rel in [(c, 'Planner_Commissions'), ('Planner_Invoice__c', 'Planner_Invoices')]:
        field(api, 'Planner__c', 'Planner', 'Lookup', required=True, reference=('Account', rel))
        field(api, 'Project__c', 'Project', 'Lookup', required=True, reference=('Project__c', rel))
        field(api, 'Service_Code__c', 'Service Code', 'Picklist', required=True, values=SERVICES)
    field(c, 'Commission_Match_Key__c', 'Commission Match Key', required=True, unique=True, length=150,
          help='Exact 18-character planner ID | 18-character project ID | service code. Prevents ambiguous agreements.')
    field(c, 'Budget_Net__c', 'Budget Net', 'Currency', required=True, history=True, help='EUR net budget. This MVP keeps the agreement immutable after creation.')
    field(c, 'Used_Net__c', 'Used Net', 'Currency', default=0, help='Cache of persisted signed invoice contributions, refreshed under the planner lock.')
    field(c, 'Remaining_Net__c', 'Remaining Net', 'Currency', formula='Budget_Net__c - Used_Net__c', help='EUR net budget less reserved signed invoice contributions. Negative means over budget.')
    rule(c, 'Nonnegative_Budget', 'Budget_Net__c < 0', 'Commission budget must be zero or positive.')
    rule(c, 'Exact_Match_Key', 'Commission_Match_Key__c <> CASESAFEID(Planner__c) & "|" & CASESAFEID(Project__c) & "|" & TEXT(Service_Code__c)', 'Commission Match Key must contain the exact planner, project and service.')
    rule(c, 'Immutable_Agreement', 'AND(NOT(ISNEW()), OR(ISCHANGED(Planner__c), ISCHANGED(Project__c), ISCHANGED(Service_Code__c), ISCHANGED(Budget_Net__c), ISCHANGED(Commission_Match_Key__c), ISCHANGED(Commission_External_ID__c)))', 'Existing agreements are immutable in this MVP. Discuss a versioned budget amendment before changing them.')
    i = 'Planner_Invoice__c'
    field(i, 'Invoice_Number__c', 'Invoice Number', required=True, help='Preserve the original invoice number. Identity ignores whitespace and letter case only.')
    field(i, 'Amount_Net__c', 'Amount Net', 'Currency', required=True, help='Signed EUR net amount. Credits are negative; zero is invalid.')
    field(i, 'Invoice_Date__c', 'Invoice Date', 'Date', required=True, help='Source invoice date, including future dates supplied by the case.')
    field(i, 'Commission__c', 'Commission', 'Lookup', reference=(c, 'Assessed_Invoices'))
    field(i, 'Duplicate_Of__c', 'Duplicate Of', 'Lookup', reference=(i, 'Duplicate_Submissions'))
    field(i, 'Source__c', 'Source', help='Source system or CSV fingerprint used to reconcile submissions.')
    field(i, 'Submission_Key__c', 'Submission Key', length=150, unique=True, external=True, help='Optional source delivery key for safe migration resumes; separate from invoice identity.')
    field(i, 'Normalized_Number__c', 'Normalized Number', help='Invoice number with all whitespace removed, then uppercased.')
    field(i, 'Canonical_Key__c', 'Canonical Key', length=64, unique=True, help='SHA-256 of planner and normalized number. Populated on canonical rows only.')
    field(i, 'Assessment_Status__c', 'Assessment Status', 'Picklist', values=STATUSES, history=True)
    field(i, 'Reason_Codes__c', 'Reason Codes', 'TextArea', help='All applicable rule flags in precedence order; assessment status is the first flag.')
    for name, label in [('Budget_Contribution__c', 'Budget Contribution'), ('Budget_At_Assessment__c', 'Budget At Assessment'), ('Used_At_Assessment__c', 'Used At Assessment')]:
        field(i, name, label, 'Currency', help='Service-generated EUR net audit snapshot; do not edit manually.')
    field(i, 'Received_At__c', 'Received At', 'DateTime')
    field(i, 'Ingestion_Order__c', 'Ingestion Order', 'Number')
    field(i, 'Approval_Status__c', 'Approval Status', 'Picklist', values=['Pending', 'Approved', 'Rejected', 'Void'], history=True)
    field(i, 'Payment_Status__c', 'Payment Status', 'Picklist', values=['Hold'], help='This assignment never authorizes or sends real payments.')
    field(i, 'Decision_By__c', 'Decision By', 'Lookup', reference=('User', 'Invoice_Decisions'))
    field(i, 'Decision_At__c', 'Decision At', 'DateTime')
    field(i, 'Decision_Note__c', 'Decision Note', 'TextArea', help='Required reason for an authorized review or void.')
    for name, label in [('Planner_Invoice_Ingest', 'Planner Invoice Ingest'), ('Planner_Invoice_Review', 'Planner Invoice Review'), ('Planner_Finance', 'Planner Finance')]:
        node = root('CustomPermission')
        element(node, 'description', label + ' authorizes only the assignment service boundary.')
        element(node, 'label', label)
        write(BASE / 'customPermissions' / (name + '.customPermission-meta.xml'), node)
    for api, motif in [('Project__c', 'Custom19: Wrench'), (c, 'Custom41: Stack of Cash'), (i, 'Custom63: Chip')]:
        tab = root('CustomTab')
        element(tab, 'customObject', True)
        element(tab, 'motif', motif)
        write(BASE / 'tabs' / (api + '.tab-meta.xml'), tab)
    app = root('CustomApplication')
    for k, v in [('description', 'Planner commission and invoice assessment case. All payments remain held.'), ('formFactors', 'Large'), ('label', 'Planner Finance'), ('navType', 'Standard')]:
        element(app, k, v)
    for tab in ['standard-Account', 'Project__c', c, i]:
        element(app, 'tabs', tab)
    element(app, 'uiType', 'Lightning')
    write(BASE / 'applications/Planner_Finance.app-meta.xml', app)
    print('Generated three private objects, Account extensions, service permissions and Lightning app.')


if __name__ == '__main__':
    main()
