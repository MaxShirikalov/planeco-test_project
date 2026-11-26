@IsTest
private class InvoiceFixtureTest {
  @TestSetup
  static void setupData() {
    User finance = InvoiceTestDataFactory.createUser('Finance');
    System.runAs(finance) {
      InvoiceTestDataFactory.caseMasters();
    }
  }
  private static Map<String, Integer> counts(Map<String, Object> response) {
    Map<String, Integer> result = new Map<String, Integer>();
    for (Object value : (List<Object>) response.get('results')) {
      Map<String, Object> row = (Map<String, Object>) value;
      String key = row.containsKey('error')
        ? 'ERROR'
        : (String) row.get('status');
      result.put(key, (result.containsKey(key) ? result.get(key) : 0) + 1);
    }
    return result;
  }
  @IsTest
  static void unchanged200AgainstEmptyHistory() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      Test.startTest();
      Map<String, Object> response = InvoiceTestDataFactory.post(
        InvoiceTestDataFactory.resource('CaseBulk')
      );
      Test.stopTest();
      Assert.areEqual(
        200,
        RestContext.response.statusCode,
        JSON.serialize(response)
      );
      Assert.areEqual(
        new Map<String, Integer>{
          'READY_FOR_APPROVAL' => 174,
          'NEEDS_PM_APPROVAL_OVER_BUDGET' => 11,
          'PROJECT_CANCELLED_REVIEW' => 13,
          'DUPLICATE' => 1,
          'ERROR' => 1
        },
        counts(response),
        'Original 200-item benchmark, with empty history.'
      );
      List<Object> results = (List<Object>) response.get('results');
      Assert.areEqual(200, results.size());
      Assert.areEqual(
        'REFERENCE_NOT_FOUND',
        ((Map<String, Object>) ((Map<String, Object>) results[120])
            .get('error'))
          .get('code')
      );
      Assert.areEqual(
        199,
        [SELECT COUNT() FROM Planner_Invoice__c WITH SYSTEM_MODE]
      );
      Planner_Invoice__c duplicate = [
        SELECT Reason_Codes__c, Duplicate_Of__c
        FROM Planner_Invoice__c
        WHERE Assessment_Status__c = 'DUPLICATE'
        WITH SYSTEM_MODE
      ];
      Assert.areEqual(
        'DUPLICATE;NO_COMMISSION',
        duplicate.Reason_Codes__c,
        'Item 18 is both duplicate and unmatched.'
      );
      Assert.isNotNull(duplicate.Duplicate_Of__c);
    }
  }
  @IsTest
  static void historyThen200AndReplay() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      Map<String, Object> historical = InvoiceTestDataFactory.post(
        InvoiceTestDataFactory.resource('CaseHistory')
      );
      Assert.areEqual(
        200,
        RestContext.response.statusCode,
        JSON.serialize(historical)
      );
      Assert.areEqual(
        new Map<String, Integer>{
          'READY_FOR_APPROVAL' => 48,
          'NEEDS_PM_APPROVAL_OVER_BUDGET' => 4,
          'PROJECT_CANCELLED_REVIEW' => 4,
          'CREDIT_NOTE' => 1,
          'NO_COMMISSION' => 5,
          'DUPLICATE' => 5
        },
        counts(historical)
      );
      Planner_Commission__c c38 = [
        SELECT Used_Net__c, Remaining_Net__c
        FROM Planner_Commission__c
        WHERE Commission_External_ID__c = 'C-038'
        WITH SYSTEM_MODE
      ];
      Assert.areEqual(Decimal.valueOf(850), c38.Used_Net__c);
      Assert.areEqual(Decimal.valueOf(50), c38.Remaining_Net__c);
      Test.startTest();
      Map<String, Object> response = InvoiceTestDataFactory.post(
        InvoiceTestDataFactory.resource('CaseBulk')
      );
      Assert.areEqual(
        new Map<String, Integer>{
          'READY_FOR_APPROVAL' => 26,
          'NEEDS_PM_APPROVAL_OVER_BUDGET' => 159,
          'PROJECT_CANCELLED_REVIEW' => 13,
          'DUPLICATE' => 1,
          'ERROR' => 1
        },
        counts(response)
      );
      Decimal beforeReplay = (Decimal) [
          SELECT SUM(Budget_Contribution__c) total
          FROM Planner_Invoice__c
          WITH SYSTEM_MODE
        ][0]
        .get('total');
      Map<String, Object> replay = InvoiceTestDataFactory.post(
        InvoiceTestDataFactory.resource('CaseBulk')
      );
      Test.stopTest();
      Assert.areEqual(
        new Map<String, Integer>{ 'DUPLICATE' => 199, 'ERROR' => 1 },
        counts(replay),
        'Replay retains new audit rows without reserving again.'
      );
      Assert.areEqual(
        beforeReplay,
        (Decimal) [
            SELECT SUM(Budget_Contribution__c) total
            FROM Planner_Invoice__c
            WITH SYSTEM_MODE
          ][0]
          .get('total')
      );
      Project__c held = [
        SELECT Routing_Hold__c, PM__c, PM_Source__c
        FROM Project__c
        WHERE Project_External_ID__c = 'PRJ-0412'
        WITH SYSTEM_MODE
      ];
      Assert.isTrue(held.Routing_Hold__c);
      Assert.isNull(held.PM__c);
      Assert.isTrue(
        held.PM_Source__c.contains('Tessa') &&
        held.PM_Source__c.contains('Jana'),
        'Both conflicting source owners remain visible.'
      );
    }
  }
}
