#!/usr/bin/env python3
"""Generate least-privilege case permission sets from actual field metadata."""
from xml.etree import ElementTree as ET
from generate_metadata import BASE, root, element, write

NS = {'m': 'http://soap.sforce.com/2006/04/metadata'}
OBJECTS = ['Account', 'Project__c', 'Planner_Commission__c', 'Planner_Invoice__c']
INPUTS = {'Invoice_Number__c', 'Planner__c', 'Project__c', 'Service_Code__c', 'Amount_Net__c', 'Invoice_Date__c', 'Source__c'}


def main():
    for role, label, customs in [
        ('Integration', 'Planner Invoice Integration', ['Planner_Invoice_Ingest']),
        ('PM', 'Planner Project Manager', ['Planner_Invoice_Review']),
        ('Finance', 'Planner Finance Administrator', ['Planner_Invoice_Ingest', 'Planner_Invoice_Review', 'Planner_Finance'])
    ]:
        node = root('PermissionSet')
        if role != 'Integration':
            visibility = ET.SubElement(node, 'applicationVisibilities')
            element(visibility, 'application', 'Planner_Finance')
            element(visibility, 'visible', True)
        for cls in ['PlannerInvoiceRest', 'PlannerInvoiceReview']:
            child = ET.SubElement(node, 'classAccesses')
            element(child, 'apexClass', cls)
            element(child, 'enabled', True)
        for permission in customs:
            child = ET.SubElement(node, 'customPermissions')
            element(child, 'enabled', True)
            element(child, 'name', permission)
        element(node, 'description', label + '. Integration sees all planner/project masters; only the internal ledger reads hidden invoices. No global data administration or payment authority.')
        for api in OBJECTS:
            if role == 'Integration' and api == 'Planner_Commission__c':
                continue
            for file in sorted((BASE / 'objects' / api / 'fields').glob('*.xml')):
                field = ET.parse(file).getroot()
                if field.findtext('m:required', namespaces=NS) == 'true':
                    continue
                name = field.findtext('m:fullName', namespaces=NS)
                editable = role == 'Finance' and api in ('Account', 'Project__c')
                if api == 'Planner_Invoice__c':
                    editable = role in ('Finance', 'Integration') and name in INPUTS
                    editable |= role == 'Finance' and name == 'Submission_Key__c'
                if field.find('m:formula', NS) is not None:
                    editable = False
                child = ET.SubElement(node, 'fieldPermissions')
                element(child, 'editable', editable)
                element(child, 'field', api + '.' + name)
                element(child, 'readable', True)
        element(node, 'hasActivationRequired', False)
        element(node, 'label', label)
        for api in OBJECTS:
            if role == 'Integration' and api == 'Planner_Commission__c':
                continue
            child = ET.SubElement(node, 'objectPermissions')
            create = role == 'Finance' or (role == 'Integration' and api == 'Planner_Invoice__c')
            edit = role == 'Finance' or (role == 'PM' and api == 'Planner_Invoice__c')
            for k, v in [('allowCreate', create), ('allowDelete', False), ('allowEdit', edit), ('allowRead', True),
                         ('modifyAllRecords', False), ('object', api),
                         ('viewAllRecords', role == 'Finance' or (role == 'Integration' and api in ('Account', 'Project__c')))]:
                element(child, k, v)
        if role != 'Integration':
            for api in OBJECTS[1:]:
                child = ET.SubElement(node, 'tabSettings')
                element(child, 'tab', api)
                element(child, 'visibility', 'Visible')
        child = ET.SubElement(node, 'userPermissions')
        element(child, 'enabled', True)
        element(child, 'name', 'ApiEnabled')
        write(BASE / 'permissionsets' / ('Planner_' + role + '.permissionset-meta.xml'), node)
    for folder, suffix, kind in [('classes', '.cls', 'ApexClass'), ('triggers', '.trigger', 'ApexTrigger')]:
        for path in (BASE / folder).glob('*' + suffix):
            node = root(kind)
            element(node, 'apiVersion', '68.0')
            element(node, 'status', 'Active')
            write(path.with_name(path.name + '-meta.xml'), node)
    print('Generated Integration, PM, Finance permissions and Apex descriptors.')


if __name__ == '__main__':
    main()
