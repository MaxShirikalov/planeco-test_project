#!/usr/bin/env python3
"""Generate record layouts, review queues and the commission record page."""
from xml.etree import ElementTree as ET
from generate_metadata import BASE, root, element, write, STATUSES

NS={'m':'http://soap.sforce.com/2006/04/metadata'}


def main():
    for api,label in [('Project__c','Project'),('Planner_Commission__c','Planner Commission'),('Planner_Invoice__c','Planner Invoice')]:
        layout=root('Layout')
        for button in (['Delete','Edit','Clone','Submit'] if api=='Planner_Invoice__c' else ['Delete']):
            element(layout,'excludeButtons',button)
        fields=['Name']+[p.stem.replace('.field-meta','') for p in sorted((BASE/'objects'/api/'fields').glob('*.xml'))]
        section=ET.SubElement(layout,'layoutSections')
        element(section,'customLabel',True); element(section,'detailHeading',True); element(section,'editHeading',True)
        element(section,'label',label+' details')
        columns=[ET.SubElement(section,'layoutColumns'),ET.SubElement(section,'layoutColumns')]
        for index,name in enumerate(fields):
            item=ET.SubElement(columns[index%2],'layoutItems')
            path=BASE/'objects'/api/'fields'/(name+'.field-meta.xml')
            metadata=ET.parse(path).getroot() if path.exists() else None
            required=metadata is not None and metadata.findtext('m:required',namespaces=NS)=='true'
            protected=api=='Planner_Invoice__c' and not required and name not in ('Source__c',)
            formula=metadata is not None and metadata.find('m:formula',NS) is not None
            behavior='Readonly' if protected or formula or name=='Used_Net__c' or (name=='Name' and api!='Project__c') else 'Required' if required or name=='Name' else 'Edit'
            element(item,'behavior',behavior); element(item,'field',name)
        element(section,'style','TwoColumnsTopToBottom')
        if api=='Planner_Invoice__c':
            actions=ET.SubElement(layout,'platformActionList'); element(actions,'actionListContext','Record')
            item=ET.SubElement(actions,'platformActionListItems')
            element(item,'actionName','Planner_Invoice__c.Review_Invoice'); element(item,'actionType','QuickAction'); element(item,'sortOrder',0)
        element(layout,'showEmailCheckbox',False); element(layout,'showHighlightsPanel',True)
        element(layout,'showInteractionLogPanel',False); element(layout,'showRunAssignmentRulesCheckbox',False)
        element(layout,'showSubmitAndAttachButton',False)
        write(BASE/'layouts'/(api+'-'+label+' Layout.layout-meta.xml'),layout)
    for status in STATUSES:
        node=root('ListView'); element(node,'fullName',status)
        for col in ['NAME','Invoice_Number__c','Planner__c','Project__c','Service_Code__c','Amount_Net__c','Approval_Status__c']:
            element(node,'columns',col)
        element(node,'filterScope','Everything')
        filt=ET.SubElement(node,'filters'); element(filt,'field','Assessment_Status__c'); element(filt,'operation','equals'); element(filt,'value',status)
        element(node,'label',status.replace('_',' ').title())
        write(BASE/'objects/Planner_Invoice__c/listViews'/(status+'.listView-meta.xml'),node)
    page=root('FlexiPage')
    for region, components in [('header',['force:highlightsPanel']),('main',['c:commissionBudget'])]:
        r=ET.SubElement(page,'flexiPageRegions')
        for index,component in enumerate(components):
            item=ET.SubElement(r,'itemInstances'); instance=ET.SubElement(item,'componentInstance')
            element(instance,'componentName',component); element(instance,'identifier',region+'Component'+str(index))
        element(r,'name',region); element(r,'type','Region')
    element(page,'masterLabel','Commission Budget Record Page'); element(page,'sobjectType','Planner_Commission__c')
    template=ET.SubElement(page,'template'); element(template,'name','flexipage:recordHomeSingleColTemplateDesktop')
    element(page,'type','RecordPage')
    write(BASE/'flexipages/Commission_Record_Page.flexipage-meta.xml',page)
    path=BASE/'objects/Planner_Commission__c/Planner_Commission__c.object-meta.xml'
    tree=ET.parse(path); node=tree.getroot()
    ET.register_namespace('',NS['m'])
    for child in list(node):
        if child.tag.endswith('actionOverrides'): node.remove(child)
    action=ET.Element('{'+NS['m']+'}actionOverrides')
    for key,val in [('actionName','View'),('content','Commission_Record_Page'),('formFactor','Large'),('skipRecordTypeSelect',False),('type','Flexipage')]:
        element(action,'{'+NS['m']+'}'+key,val)
    node.insert(0,action); write(path,node)
    print('Generated record layouts, six review queues and commission budget page.')


if __name__=='__main__': main()
