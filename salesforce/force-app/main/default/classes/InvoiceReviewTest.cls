@IsTest
private class InvoiceReviewTest {
  @TestSetup
  static void setupData() {
    User finance = InvoiceTestDataFactory.createUser('Finance');
    System.runAs(finance) {
      InvoiceTestDataFactory.basic(1000);
    }
  }
  @IsTest
  static void approveThenVoidRetainsIdentityAndPaymentHold() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      InvoiceTestDataFactory.Basic data = InvoiceTestDataFactory.existing();
      Planner_Invoice__c row = InvoiceTestDataFactory.invoice(
        data,
        'DECISION',
        100
      );
      insert as system row;
      Test.startTest();
      PlannerInvoiceReview.decide(
        row.Id,
        'Approve',
        'PM checked service delivery.'
      );
      PlannerInvoiceReview.decide(
        row.Id,
        'Void',
        'Finance correction; replacement requires a new number.'
      );
      Test.stopTest();
      row = [
        SELECT
          Approval_Status__c,
          Payment_Status__c,
          Canonical_Key__c,
          Budget_Contribution__c,
          Decision_By__c,
          Decision_At__c
        FROM Planner_Invoice__c
        WHERE Id = :row.Id
        WITH SYSTEM_MODE
      ];
      Assert.areEqual('Void', row.Approval_Status__c);
      Assert.areEqual('Hold', row.Payment_Status__c);
      Assert.isNotNull(row.Canonical_Key__c);
      Assert.areEqual(Decimal.valueOf(0), row.Budget_Contribution__c);
      Assert.areEqual(UserInfo.getUserId(), row.Decision_By__c);
      Assert.isNotNull(row.Decision_At__c);
      Assert.areEqual(
        Decimal.valueOf(0),
        [
          SELECT Used_Net__c
          FROM Planner_Commission__c
          WHERE Id = :data.commission.Id
          WITH SYSTEM_MODE
        ]
        .Used_Net__c
      );
      Planner_Invoice__c replay = InvoiceTestDataFactory.invoice(
        data,
        'DECISION',
        100
      );
      insert as system replay;
      Assert.areEqual(
        'DUPLICATE',
        [
          SELECT Assessment_Status__c
          FROM Planner_Invoice__c
          WHERE Id = :replay.Id
          WITH SYSTEM_MODE
        ]
        .Assessment_Status__c,
        'Void does not erase duplicate prevention.'
      );
      try {
        PlannerInvoiceReview.decide(row.Id, 'Void', 'Repeat');
        Assert.fail('Void must not be applied twice.');
      } catch (PlannerInvoiceReview.ReviewException expected) {
        Assert.isTrue(expected.getMessage().contains('final'));
      }
    }
  }
  @IsTest
  static void rejectsStaleBudgetProjectAndRoutingDecisions() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      InvoiceTestDataFactory.Basic data = InvoiceTestDataFactory.existing();
      Planner_Invoice__c first = InvoiceTestDataFactory.invoice(
        data,
        'FIRST',
        800
      );
      insert as system first;
      Planner_Invoice__c later = InvoiceTestDataFactory.invoice(
        data,
        'LATER',
        300
      );
      insert as system later;
      try {
        PlannerInvoiceReview.decide(first.Id, 'Approve', 'Stale assessment');
        Assert.fail('Recheck total exposure.');
      } catch (PlannerInvoiceReview.ReviewException expected) {
        Assert.isTrue(expected.getMessage().contains('exceeds'));
      }
      PlannerInvoiceReview.decide(later.Id, 'Reject', 'Not delivered');
      update as system new Project__c(
        Id = data.project.Id,
        Routing_Hold__c = true
      );
      try {
        PlannerInvoiceReview.decide(first.Id, 'Approve', 'Unresolved routing');
        Assert.fail('Routing hold must block.');
      } catch (PlannerInvoiceReview.ReviewException expected) {
        Assert.isTrue(expected.getMessage().contains('routing'));
      }
      update as system new Project__c(
        Id = data.project.Id,
        Routing_Hold__c = false,
        Status__c = 'Cancelled'
      );
      try {
        PlannerInvoiceReview.decide(first.Id, 'Approve', 'Project changed');
        Assert.fail('Cancellation is rechecked.');
      } catch (PlannerInvoiceReview.ReviewException expected) {
        Assert.isTrue(expected.getMessage().contains('cancellation'));
      }
      Assert.areEqual(
        'Pending',
        [
          SELECT Approval_Status__c
          FROM Planner_Invoice__c
          WHERE Id = :first.Id
          WITH SYSTEM_MODE
        ]
        .Approval_Status__c
      );
      try {
        PlannerInvoiceReview.decide(first.Id, 'Approve', '');
        Assert.fail('Decision needs a reason.');
      } catch (PlannerInvoiceReview.ReviewException expected) {
        Assert.isTrue(expected.getMessage().contains('reason'));
      }
    }
  }
}
