@IsTest
private class InvoiceSecurityTest {
  @TestSetup
  static void setupData() {
    User finance = InvoiceTestDataFactory.createUser('Finance');
    InvoiceTestDataFactory.createUser('Integration');
    InvoiceTestDataFactory.createUser('PM');
    System.runAs(finance) {
      InvoiceTestDataFactory.Basic data = InvoiceTestDataFactory.basic(1000);
      insert as system InvoiceTestDataFactory.invoice(data, 'HIDDEN', 950);
    }
  }
  @IsTest
  static void hiddenInvoicesStillReserveAndPreventDuplicates() {
    System.runAs(InvoiceTestDataFactory.user('Integration')) {
      Assert.areEqual(
        0,
        [SELECT COUNT() FROM Planner_Invoice__c WITH USER_MODE],
        'Integration cannot see Finance-owned original.'
      );
      Map<String, Object> body = new Map<String, Object>{
        'source' => 'restricted-test',
        'invoices' => new List<Object>{
          new Map<String, Object>{
            'invoiceNumber' => 'NEW',
            'plannerId' => 'TEST-PL',
            'projectId' => 'TEST-PRJ',
            'service' => 'Structural',
            'amountNet' => 100,
            'invoiceDate' => '2026-12-01'
          },
          new Map<String, Object>{
            'invoiceNumber' => ' hidden ',
            'plannerId' => 'TEST-PL',
            'projectId' => 'TEST-PRJ',
            'service' => 'Structural',
            'amountNet' => 950,
            'invoiceDate' => '2026-12-01'
          }
        }
      };
      Test.startTest();
      Map<String, Object> response = InvoiceTestDataFactory.post(
        JSON.serialize(body)
      );
      Test.stopTest();
      Assert.areEqual(
        200,
        RestContext.response.statusCode,
        JSON.serialize(response)
      );
      List<Object> results = (List<Object>) response.get('results');
      Assert.areEqual(
        'NEEDS_PM_APPROVAL_OVER_BUDGET',
        ((Map<String, Object>) results[0]).get('status'),
        'Hidden exposure must count.'
      );
      Assert.areEqual(
        'DUPLICATE',
        ((Map<String, Object>) results[1]).get('status'),
        'Hidden original must retain identity.'
      );
      Assert.isFalse(
        Planner_Invoice__c.Budget_Contribution__c.getDescribe().isUpdateable(),
        'No computed-field editing granted.'
      );
      Assert.isFalse(
        Planner_Commission__c.SObjectType.getDescribe(
            SObjectDescribeOptions.DEFERRED
          )
          .isUpdateable(),
        'Integration cannot change agreements.'
      );
    }
  }
  @IsTest
  static void pmCannotReviewAnotherOwnersInvoiceOrVoid() {
    InvoiceTestDataFactory.Basic data = InvoiceTestDataFactory.existing();
    User pm = InvoiceTestDataFactory.user('PM');
    Id invoiceId = [
      SELECT Id
      FROM Planner_Invoice__c
      WHERE Invoice_Number__c = 'HIDDEN'
      WITH SYSTEM_MODE
    ]
    .Id;
    // Sharing enables visibility; it does not make this person the assigned PM.
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      insert as system new Planner_Invoice__Share(
        ParentId = invoiceId,
        UserOrGroupId = pm.Id,
        AccessLevel = 'Edit',
        RowCause = Schema.Planner_Invoice__Share.RowCause.Manual
      );
    }
    System.runAs(pm) {
      for (String action : new List<String>{ 'Approve', 'Void' }) {
        try {
          PlannerInvoiceReview.decide(
            invoiceId,
            action,
            'Unassigned reviewer attempt'
          );
          Assert.fail(
            'Project ownership and Finance checks must deny ' + action
          );
        } catch (InvoiceAccess.AccessDeniedException expected) {
          Assert.isTrue(
            expected.getMessage().contains('assigned PM'),
            'Clear authorization failure.'
          );
        }
      }
    }
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      update as system new Project__c(Id = data.project.Id, PM__c = pm.Id);
    }
    System.runAs(pm) {
      PlannerInvoiceReview.decide(
        invoiceId,
        'Approve',
        'Assigned PM confirmed delivery.'
      );
      Assert.areEqual(
        'Approved',
        [
          SELECT Approval_Status__c
          FROM Planner_Invoice__c
          WHERE Id = :invoiceId
          WITH USER_MODE
        ]
        .Approval_Status__c,
        'Assigned PM may approve in-budget record.'
      );
    }
  }
}
