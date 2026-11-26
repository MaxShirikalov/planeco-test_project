/** Controlled review; no direct field edit or stale native approval can release money. */
public with sharing class PlannerInvoiceReview {
  public class ReviewException extends Exception {
  }
  private static Set<Id> authorized = new Set<Id>();
  /** Read-only authorization probe for the invoice trigger. */
  public static Boolean isAuthorized(Id invoiceId) {
    return authorized.contains(invoiceId);
  }
  /** Approve, reject or Finance-void an invoice after fresh locks and state checks. */
  @AuraEnabled
  public static void decide(Id invoiceId, String action, String note) {
    InvoiceAccess.requireReview();
    if (
      !new Set<String>{ 'Approve', 'Reject', 'Void' }.contains(action) ||
      String.isBlank(note) ||
      note.length() > 255
    ) {
      throw new ReviewException(
        'Choose Approve, Reject or Void and provide a reason (max 255 characters).'
      );
    }
    Planner_Invoice__c initial = [
      SELECT Id, Planner__c
      FROM Planner_Invoice__c
      WHERE Id = :invoiceId
      WITH USER_MODE
    ];
    InvoiceLedgerSelector.lockPlanners(new Set<Id>{ initial.Planner__c });
    Planner_Invoice__c row = [
      SELECT
        Id,
        Planner__c,
        Project__c,
        Commission__c,
        Amount_Net__c,
        Budget_Contribution__c,
        Approval_Status__c,
        Assessment_Status__c
      FROM Planner_Invoice__c
      WHERE Id = :invoiceId
      WITH USER_MODE
      FOR UPDATE
    ];
    if (
      row.Approval_Status__c != 'Pending' &&
      !(action == 'Void' &&
      row.Approval_Status__c == 'Approved')
    ) {
      throw new ReviewException('This invoice already has a final decision.');
    }
    Project__c project = InvoiceLedgerSelector.projects(
        new Set<Id>{ row.Project__c }
      )
      .get(row.Project__c);
    Boolean finance = InvoiceAccess.isFinance();
    if (
      (action == 'Void' && !finance) ||
      (!finance && project.PM__c != UserInfo.getUserId())
    ) {
      throw new InvoiceAccess.AccessDeniedException(
        'Only the assigned PM or Finance may review; void requires Finance.'
      );
    }
    if (action == 'Approve') {
      validateApproval(row, project, finance);
    }
    row.Approval_Status__c = action == 'Approve'
      ? 'Approved'
      : action == 'Reject' ? 'Rejected' : 'Void';
    if (action != 'Approve') {
      row.Budget_Contribution__c = 0;
    }
    row.Decision_By__c = UserInfo.getUserId();
    row.Decision_At__c = System.now();
    row.Decision_Note__c = note;
    authorized.add(row.Id);
    try {
      Database.update(row, true, AccessLevel.SYSTEM_MODE);
    } finally {
      authorized.remove(row.Id);
    }
  }
  private static void validateApproval(
    Planner_Invoice__c row,
    Project__c project,
    Boolean finance
  ) {
    if (
      project.Status__c == 'Cancelled' ||
      project.Routing_Hold__c ||
      project.PM__c == null ||
      row.Commission__c == null ||
      new Set<String>{
          'DUPLICATE',
          'NO_COMMISSION',
          'PROJECT_CANCELLED_REVIEW'
        }
        .contains(row.Assessment_Status__c)
    ) {
      throw new ReviewException(
        'Resolve project routing, cancellation or invoice exceptions before approval.'
      );
    }
    if (row.Amount_Net__c < 0 && !finance) {
      throw new ReviewException('Finance must reconcile credit notes.');
    }
    Decimal budget = InvoiceLedgerSelector.budget(row.Commission__c);
    Decimal exposure = InvoiceLedgerSelector.usage(
        new Set<Id>{ row.Commission__c }
      )
      .get(row.Commission__c);
    if (row.Amount_Net__c > 0 && exposure > budget) {
      throw new ReviewException(
        'Current reserved exposure exceeds the agreement. Finance must resolve it before approval.'
      );
    }
  }
}
