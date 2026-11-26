/**
 * Narrow internal finance ledger. Callers must first pass InvoiceAccess.
 * SYSTEM_MODE is deliberate: hidden invoices must still consume budget and
 * prevent duplicate originals. These methods expose no general query interface.
 */
public without sharing class InvoiceLedgerSelector {
  /** Serialize all ingestion and review for each planner before reading totals. */
  public static Map<Id, Account> lockPlanners(Set<Id> plannerIds) {
    return new Map<Id, Account>(
      [
        SELECT Id, Is_Planner__c
        FROM Account
        WHERE Id IN :plannerIds
        WITH SYSTEM_MODE
        FOR UPDATE
      ]
    );
  }
  /** Read only projects referenced by the authorized operation. */
  public static Map<Id, Project__c> projects(Set<Id> projectIds) {
    return new Map<Id, Project__c>(
      [
        SELECT Id, Status__c, PM__c, Routing_Hold__c
        FROM Project__c
        WHERE Id IN :projectIds
        WITH SYSTEM_MODE
      ]
    );
  }
  /** Exact keys are unique at the database boundary. */
  public static Map<String, Planner_Commission__c> commissions(
    Set<String> keys
  ) {
    Map<String, Planner_Commission__c> result = new Map<String, Planner_Commission__c>();
    for (Planner_Commission__c row : [
      SELECT Id, Commission_Match_Key__c, Budget_Net__c
      FROM Planner_Commission__c
      WHERE Commission_Match_Key__c IN :keys
      WITH SYSTEM_MODE
    ]) {
      result.put(row.Commission_Match_Key__c, row);
    }
    return result;
  }
  /** Resolve originals, including voided originals which retain their identity. */
  public static Map<String, Id> canonicalIds(Set<String> keys) {
    Map<String, Id> result = new Map<String, Id>();
    for (Planner_Invoice__c row : [
      SELECT Id, Canonical_Key__c
      FROM Planner_Invoice__c
      WHERE Canonical_Key__c IN :keys
      WITH SYSTEM_MODE
    ]) {
      result.put(row.Canonical_Key__c, row.Id);
    }
    return result;
  }
  /** Authoritative signed reservations, including pending over-budget invoices. */
  public static Map<Id, Decimal> usage(Set<Id> commissionIds) {
    Map<Id, Decimal> result = new Map<Id, Decimal>();
    for (Id commissionId : commissionIds) {
      result.put(commissionId, 0);
    }
    for (AggregateResult row : [
      SELECT Commission__c commissionId, SUM(Budget_Contribution__c) amount
      FROM Planner_Invoice__c
      WHERE Commission__c IN :commissionIds
      WITH SYSTEM_MODE
      GROUP BY Commission__c
    ]) {
      result.put((Id) row.get('commissionId'), (Decimal) row.get('amount'));
    }
    return result;
  }
  /** Read the budget only inside the permission-checked, locked review command. */
  public static Decimal budget(Id commissionId) {
    return [
      SELECT Budget_Net__c
      FROM Planner_Commission__c
      WHERE Id = :commissionId
      WITH SYSTEM_MODE
    ]
    .Budget_Net__c;
  }
  /** Refresh the display cache from persisted data after successful row saves. */
  public static void refresh(Set<Id> commissionIds) {
    if (commissionIds.isEmpty()) {
      return;
    }
    Map<Id, Decimal> totals = usage(commissionIds);
    List<Planner_Commission__c> changes = new List<Planner_Commission__c>();
    for (Id commissionId : commissionIds) {
      changes.add(
        new Planner_Commission__c(
          Id = commissionId,
          Used_Net__c = totals.get(commissionId)
        )
      );
    }
    Database.update(changes, true, AccessLevel.SYSTEM_MODE);
  }
}
