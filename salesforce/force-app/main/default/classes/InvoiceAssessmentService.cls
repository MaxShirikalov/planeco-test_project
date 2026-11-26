/** Stateless bulk assessment. Rebuilds context on every partial-save retry/chunk. */
public with sharing class InvoiceAssessmentService {
  /** Validate before reserving, lock planner parents and classify in source order. */
  public static void assess(List<Planner_Invoice__c> rows) {
    InvoiceAccess.requireIngest();
    Set<Id> planners = new Set<Id>();
    Set<Id> projects = new Set<Id>();
    Set<String> identities = new Set<String>();
    Set<String> matches = new Set<String>();
    for (Planner_Invoice__c row : rows) {
      planners.add(row.Planner__c);
      projects.add(row.Project__c);
      identities.add(
        InvoiceRules.identity(row.Planner__c, row.Invoice_Number__c)
      );
      matches.add(
        InvoiceRules.matchKey(
          row.Planner__c,
          row.Project__c,
          row.Service_Code__c
        )
      );
    }
    Map<Id, Account> accounts = InvoiceLedgerSelector.lockPlanners(planners);
    Map<Id, Project__c> projectMap = InvoiceLedgerSelector.projects(projects);
    Map<String, Planner_Commission__c> agreements = InvoiceLedgerSelector.commissions(
      matches
    );
    Map<String, Id> originals = InvoiceLedgerSelector.canonicalIds(identities);
    Set<Id> commissionIds = new Set<Id>();
    for (Planner_Commission__c agreement : agreements.values()) {
      commissionIds.add(agreement.Id);
    }
    Map<Id, Decimal> used = InvoiceLedgerSelector.usage(commissionIds);
    Set<String> seen = originals.keySet().clone();
    for (Planner_Invoice__c row : rows) {
      if (!valid(row, accounts, projectMap)) {
        continue;
      }
      classify(
        row,
        projectMap.get(row.Project__c),
        agreements,
        originals,
        seen,
        used
      );
    }
  }
  private static Boolean valid(
    Planner_Invoice__c row,
    Map<Id, Account> accounts,
    Map<Id, Project__c> projects
  ) {
    if (
      String.isBlank(InvoiceRules.normalize(row.Invoice_Number__c)) ||
      row.Amount_Net__c == null ||
      row.Amount_Net__c == 0 ||
      row.Invoice_Date__c == null ||
      !InvoiceRules.SERVICES.contains(row.Service_Code__c)
    ) {
      row.addError(
        'Invoice number, nonzero amount, date and supported service are required.'
      );
    } else if (
      !accounts.containsKey(row.Planner__c) ||
      !accounts.get(row.Planner__c).Is_Planner__c ||
      !projects.containsKey(row.Project__c)
    ) {
      row.addError('An existing planner account and project are required.');
    }
    return !row.hasErrors();
  }
  private static void classify(
    Planner_Invoice__c row,
    Project__c project,
    Map<String, Planner_Commission__c> agreements,
    Map<String, Id> originals,
    Set<String> seen,
    Map<Id, Decimal> used
  ) {
    String key = InvoiceRules.identity(row.Planner__c, row.Invoice_Number__c);
    Boolean duplicate = seen.contains(key);
    Planner_Commission__c agreement = agreements.get(
      InvoiceRules.matchKey(row.Planner__c, row.Project__c, row.Service_Code__c)
    );
    Boolean missing = agreement == null;
    Boolean cancelled = project.Status__c == 'Cancelled';
    Decimal prior = missing ? 0 : used.get(agreement.Id);
    Decimal budget = missing ? 0 : agreement.Budget_Net__c;
    List<String> flags = InvoiceRules.reasons(
      duplicate,
      missing,
      cancelled,
      row.Amount_Net__c,
      prior,
      budget
    );
    row.Normalized_Number__c = InvoiceRules.normalize(row.Invoice_Number__c);
    row.Canonical_Key__c = duplicate ? null : key;
    row.Duplicate_Of__c = duplicate ? originals.get(key) : null;
    row.Commission__c = missing ? null : agreement.Id;
    row.Assessment_Status__c = flags[0];
    row.Reason_Codes__c = String.join(flags, ';');
    row.Budget_At_Assessment__c = missing ? null : budget;
    row.Used_At_Assessment__c = missing ? null : prior;
    row.Budget_Contribution__c = duplicate ||
      missing ||
      cancelled
      ? 0
      : row.Amount_Net__c;
    row.Received_At__c = System.now();
    row.Approval_Status__c = 'Pending';
    row.Payment_Status__c = 'Hold';
    row.Decision_By__c = null;
    row.Decision_At__c = null;
    row.Decision_Note__c = null;
    seen.add(key);
    if (!missing) {
      used.put(agreement.Id, prior + row.Budget_Contribution__c);
    }
  }
}
