/** Single invoice trigger coordinator. Static sets authorize only scoped internal updates. */
public with sharing class PlannerInvoiceTriggerHandler {
  private static Set<Id> linking = new Set<Id>();
  private static final Set<String> PROTECTED_FIELDS = new Set<String>{
    'Invoice_Number__c',
    'Planner__c',
    'Project__c',
    'Service_Code__c',
    'Amount_Net__c',
    'Invoice_Date__c',
    'Source__c',
    'Submission_Key__c',
    'Normalized_Number__c',
    'Canonical_Key__c',
    'Duplicate_Of__c',
    'Commission__c',
    'Assessment_Status__c',
    'Reason_Codes__c',
    'Budget_Contribution__c',
    'Budget_At_Assessment__c',
    'Used_At_Assessment__c',
    'Received_At__c',
    'Ingestion_Order__c',
    'Approval_Status__c',
    'Payment_Status__c',
    'Decision_By__c',
    'Decision_At__c',
    'Decision_Note__c'
  };
  /** Route trigger contexts without a run-once cache that breaks subset retries. */
  public static void run() {
    if (Trigger.isBefore && Trigger.isInsert) {
      InvoiceAssessmentService.assess((List<Planner_Invoice__c>) Trigger.new);
    } else if (Trigger.isBefore && Trigger.isUpdate) {
      protect(
        (List<Planner_Invoice__c>) Trigger.new,
        (Map<Id, Planner_Invoice__c>) Trigger.oldMap
      );
    } else if (Trigger.isBefore && Trigger.isDelete) {
      for (Planner_Invoice__c row : (List<Planner_Invoice__c>) Trigger.old) {
        row.addError(
          'Invoices are audit records. Use the Finance void command.'
        );
      }
    } else if (Trigger.isAfter && Trigger.isInsert) {
      finish((List<Planner_Invoice__c>) Trigger.new);
    } else if (Trigger.isAfter && Trigger.isUpdate) {
      refresh((List<Planner_Invoice__c>) Trigger.new);
    }
  }
  private static void protect(
    List<Planner_Invoice__c> rows,
    Map<Id, Planner_Invoice__c> oldMap
  ) {
    for (Planner_Invoice__c row : rows) {
      for (String field : PROTECTED_FIELDS) {
        if (
          row.get(field) != oldMap.get(row.Id).get(field) &&
          !(linking.contains(row.Id) && field == 'Duplicate_Of__c') &&
          !(PlannerInvoiceReview.isAuthorized(row.Id) &&
          new Set<String>{
              'Budget_Contribution__c',
              'Approval_Status__c',
              'Decision_By__c',
              'Decision_At__c',
              'Decision_Note__c'
            }
            .contains(field))
        ) {
          row.addError(
            'Financial inputs and assessment are immutable. Use controlled review or void.'
          );
          break;
        }
      }
    }
  }
  private static void finish(List<Planner_Invoice__c> rows) {
    Set<String> keys = new Set<String>();
    for (Planner_Invoice__c row : rows) {
      if (
        row.Assessment_Status__c == 'DUPLICATE' &&
        row.Duplicate_Of__c == null
      ) {
        keys.add(InvoiceRules.identity(row.Planner__c, row.Invoice_Number__c));
      }
    }
    if (!keys.isEmpty()) {
      Map<String, Id> originals = InvoiceLedgerSelector.canonicalIds(keys);
      List<Planner_Invoice__c> changes = new List<Planner_Invoice__c>();
      for (Planner_Invoice__c row : rows) {
        String key = InvoiceRules.identity(
          row.Planner__c,
          row.Invoice_Number__c
        );
        if (
          row.Assessment_Status__c == 'DUPLICATE' &&
          row.Duplicate_Of__c == null &&
          originals.containsKey(key)
        ) {
          changes.add(
            new Planner_Invoice__c(
              Id = row.Id,
              Duplicate_Of__c = originals.get(key)
            )
          );
          linking.add(row.Id);
        }
      }
      try {
        Database.update(changes, true, AccessLevel.SYSTEM_MODE);
      } finally {
        linking.clear();
      }
    }
    refresh(rows);
  }
  private static void refresh(List<Planner_Invoice__c> rows) {
    Set<Id> ids = new Set<Id>();
    for (Planner_Invoice__c row : rows) {
      if (row.Commission__c != null) {
        ids.add(row.Commission__c);
      }
    }
    InvoiceLedgerSelector.refresh(ids);
  }
}
