/** Explicit permission boundary for the narrow trusted invoice write services. */
public with sharing class InvoiceAccess {
  public class AccessDeniedException extends Exception {
  }
  /** Reject unassigned callers, including administrators without the case permission. */
  public static void requireIngest() {
    if (!FeatureManagement.checkPermission('Planner_Invoice_Ingest')) {
      throw new AccessDeniedException(
        'Planner Invoice Ingest permission is required.'
      );
    }
  }
  /** Require review or Finance permission; per-project ownership is checked separately. */
  public static void requireReview() {
    if (
      !FeatureManagement.checkPermission('Planner_Invoice_Review') &&
      !isFinance()
    ) {
      throw new AccessDeniedException(
        'Planner Invoice Review permission is required.'
      );
    }
  }
  /** Finance may resolve accounting exceptions, but never authorize real payments. */
  public static Boolean isFinance() {
    return FeatureManagement.checkPermission('Planner_Finance');
  }
  /** Check only client-supplied invoice fields; computed fields remain service-owned. */
  public static void requireCreateFields() {
    if (
      !Planner_Invoice__c.SObjectType.getDescribe(
          SObjectDescribeOptions.DEFERRED
        )
        .isCreateable()
    ) {
      throw new AccessDeniedException('Invoice create access is required.');
    }
    for (
      Schema.SObjectField f : new List<Schema.SObjectField>{
        Planner_Invoice__c.Invoice_Number__c,
        Planner_Invoice__c.Planner__c,
        Planner_Invoice__c.Project__c,
        Planner_Invoice__c.Service_Code__c,
        Planner_Invoice__c.Amount_Net__c,
        Planner_Invoice__c.Invoice_Date__c,
        Planner_Invoice__c.Source__c
      }
    ) {
      if (!f.getDescribe().isCreateable()) {
        throw new AccessDeniedException('Missing invoice input field access.');
      }
    }
    if (
      !Account.SObjectType.getDescribe(SObjectDescribeOptions.DEFERRED)
        .isAccessible() ||
      !Project__c.SObjectType.getDescribe(SObjectDescribeOptions.DEFERRED)
        .isAccessible()
    ) {
      throw new AccessDeniedException(
        'Planner and project read access is required.'
      );
    }
    for (
      Schema.SObjectField referenceField : new List<Schema.SObjectField>{
        Account.Planner_External_ID__c,
        Account.Is_Planner__c,
        Project__c.Project_External_ID__c
      }
    ) {
      if (!referenceField.getDescribe().isAccessible()) {
        throw new AccessDeniedException(
          'Planner and project reference field access is required.'
        );
      }
    }
  }
}
