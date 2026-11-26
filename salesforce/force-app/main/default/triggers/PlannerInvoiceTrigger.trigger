trigger PlannerInvoiceTrigger on Planner_Invoice__c(
  before insert,
  before update,
  before delete,
  after insert,
  after update
) {
  PlannerInvoiceTriggerHandler.run();
}
