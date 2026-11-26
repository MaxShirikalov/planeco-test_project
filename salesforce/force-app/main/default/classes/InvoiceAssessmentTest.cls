@IsTest
private class InvoiceAssessmentTest {
  @TestSetup
  static void setupData() {
    User finance = InvoiceTestDataFactory.createUser('Finance');
    System.runAs(finance) {
      InvoiceTestDataFactory.basic(1000);
    }
  }
  @IsTest
  static void sixStatusesAndSignedExposure() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      InvoiceTestDataFactory.Basic data = InvoiceTestDataFactory.existing();
      Project__c cancelled = new Project__c(
        Name = 'Cancelled',
        Project_External_ID__c = 'CANCEL',
        Status__c = 'Cancelled'
      );
      insert as system cancelled;
      Planner_Commission__c agreement = new Planner_Commission__c(
        Planner__c = data.planner.Id,
        Project__c = cancelled.Id,
        Service_Code__c = 'Structural',
        Budget_Net__c = 1000,
        Commission_External_ID__c = 'CANCEL-C',
        Commission_Match_Key__c = InvoiceRules.matchKey(
          data.planner.Id,
          cancelled.Id,
          'Structural'
        )
      );
      insert as system agreement;
      List<Planner_Invoice__c> rows = new List<Planner_Invoice__c>{
        InvoiceTestDataFactory.invoice(data, ' A-01 ', 500),
        InvoiceTestDataFactory.invoice(data, 'a- 01', 700),
        InvoiceTestDataFactory.invoice(data, 'MISSING', 10),
        InvoiceTestDataFactory.invoice(data, 'CREDIT', -100),
        InvoiceTestDataFactory.invoice(data, 'OVER', 700),
        InvoiceTestDataFactory.invoice(data, 'CANCELLED', -20)
      };
      rows[2].Service_Code__c = 'Survey';
      rows[5].Project__c = cancelled.Id;
      Test.startTest();
      insert as system rows;
      Test.stopTest();
      Map<Id, Planner_Invoice__c> saved = new Map<Id, Planner_Invoice__c>(
        [
          SELECT
            Assessment_Status__c,
            Budget_Contribution__c,
            Duplicate_Of__c,
            Canonical_Key__c,
            Reason_Codes__c,
            Approval_Status__c,
            Payment_Status__c
          FROM Planner_Invoice__c
          WITH SYSTEM_MODE
        ]
      );
      List<String> statuses = new List<String>{
        'READY_FOR_APPROVAL',
        'DUPLICATE',
        'NO_COMMISSION',
        'CREDIT_NOTE',
        'NEEDS_PM_APPROVAL_OVER_BUDGET',
        'PROJECT_CANCELLED_REVIEW'
      };
      for (Integer i = 0; i < rows.size(); i++) {
        Assert.areEqual(
          statuses[i],
          saved.get(rows[i].Id).Assessment_Status__c,
          'Exact precedence for item ' + i
        );
        Assert.areEqual(
          'Pending',
          saved.get(rows[i].Id).Approval_Status__c,
          'Assessment never auto-approves.'
        );
        Assert.areEqual(
          'Hold',
          saved.get(rows[i].Id).Payment_Status__c,
          'No payment release.'
        );
      }
      Assert.areEqual(
        rows[0].Id,
        saved.get(rows[1].Id).Duplicate_Of__c,
        'Batch duplicate links to committed canonical row.'
      );
      Assert.isNull(
        saved.get(rows[1].Id).Canonical_Key__c,
        'Only canonical rows own unique keys.'
      );
      Assert.areEqual(
        Decimal.valueOf(0),
        saved.get(rows[5].Id).Budget_Contribution__c,
        'Cancelled credit contributes zero.'
      );
      Assert.isTrue(
        saved.get(rows[5].Id).Reason_Codes__c.contains('CREDIT_NOTE'),
        'Secondary conflict is retained.'
      );
      Assert.areEqual(
        Decimal.valueOf(1100),
        [
          SELECT Used_Net__c
          FROM Planner_Commission__c
          WHERE Id = :data.commission.Id
          WITH SYSTEM_MODE
        ]
        .Used_Net__c,
        'Pending over-budget reserves and credit reduces exposure.'
      );
    }
  }
  @IsTest
  static void equalityAnd251AcrossTriggerChunks() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      InvoiceTestDataFactory.Basic data = InvoiceTestDataFactory.existing();
      List<Planner_Invoice__c> rows = new List<Planner_Invoice__c>();
      for (Integer i = 0; i < 251; i++) {
        rows.add(InvoiceTestDataFactory.invoice(data, 'CHUNK-' + i, 10));
      }
      Test.startTest();
      Integer queries = Limits.getQueries();
      insert as system rows;
      Integer usedQueries = Limits.getQueries() - queries;
      Test.stopTest();
      Assert.areEqual(
        100,
        [
          SELECT COUNT()
          FROM Planner_Invoice__c
          WHERE Assessment_Status__c = 'READY_FOR_APPROVAL'
          WITH SYSTEM_MODE
        ],
        'Equality stays within budget.'
      );
      Assert.areEqual(
        151,
        [
          SELECT COUNT()
          FROM Planner_Invoice__c
          WHERE Assessment_Status__c = 'NEEDS_PM_APPROVAL_OVER_BUDGET'
          WITH SYSTEM_MODE
        ],
        'Second chunk sees prior committed-in-transaction reservations.'
      );
      Assert.isTrue(
        usedQueries < 25,
        'Query count remains bounded across both chunks: ' + usedQueries
      );
      Assert.areEqual(
        Decimal.valueOf(2510),
        [
          SELECT Used_Net__c
          FROM Planner_Commission__c
          WHERE Id = :data.commission.Id
          WITH SYSTEM_MODE
        ]
        .Used_Net__c
      );
    }
  }
  @IsTest
  static void actualPartialSavePromotesSurvivingCanonical() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      InvoiceTestDataFactory.Basic data = InvoiceTestDataFactory.existing();
      Planner_Invoice__c seed = InvoiceTestDataFactory.invoice(
        data,
        'SEED',
        50
      );
      seed.Submission_Key__c = 'delivery-1';
      insert as system seed;
      Planner_Invoice__c failed = InvoiceTestDataFactory.invoice(
        data,
        'RETRY',
        900
      );
      failed.Submission_Key__c = 'delivery-1';
      Planner_Invoice__c survivor = InvoiceTestDataFactory.invoice(
        data,
        'retry',
        100
      );
      survivor.Submission_Key__c = 'delivery-2';
      Test.startTest();
      List<Database.SaveResult> results = Database.insert(
        new List<Planner_Invoice__c>{ failed, survivor },
        false,
        AccessLevel.SYSTEM_MODE
      );
      Test.stopTest();
      Assert.isFalse(
        results[0].isSuccess(),
        'Real unique delivery constraint fails after assessment.'
      );
      Assert.isTrue(
        results[1].isSuccess(),
        'Valid sibling survives actual platform partial-save retry.'
      );
      Id survivorId = results[1].getId();
      Planner_Invoice__c saved = [
        SELECT
          Canonical_Key__c,
          Duplicate_Of__c,
          Assessment_Status__c,
          Used_At_Assessment__c
        FROM Planner_Invoice__c
        WHERE Id = :survivorId
        WITH SYSTEM_MODE
      ];
      Assert.isNotNull(
        saved.Canonical_Key__c,
        'Survivor becomes canonical after failed first candidate is removed.'
      );
      Assert.isNull(saved.Duplicate_Of__c, 'No link to rolled-back original.');
      Assert.areEqual('READY_FOR_APPROVAL', saved.Assessment_Status__c);
      Assert.areEqual(
        Decimal.valueOf(50),
        saved.Used_At_Assessment__c,
        'Retry rebuilds persisted exposure.'
      );
      Assert.areEqual(
        Decimal.valueOf(150),
        [
          SELECT Used_Net__c
          FROM Planner_Commission__c
          WHERE Id = :data.commission.Id
          WITH SYSTEM_MODE
        ]
        .Used_Net__c
      );
    }
  }
  @IsTest
  static void invalidSiblingDoesNotReserveOrClaimIdentity() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      InvoiceTestDataFactory.Basic data = InvoiceTestDataFactory.existing();
      Planner_Invoice__c bad = InvoiceTestDataFactory.invoice(
        data,
        'NUMBER',
        0
      );
      Planner_Invoice__c good = InvoiceTestDataFactory.invoice(
        data,
        ' number ',
        10
      );
      List<Database.SaveResult> results = Database.insert(
        new List<Planner_Invoice__c>{ bad, good },
        false,
        AccessLevel.SYSTEM_MODE
      );
      Assert.isFalse(results[0].isSuccess());
      Assert.isTrue(results[1].isSuccess());
      Assert.areEqual(
        'READY_FOR_APPROVAL',
        [
          SELECT Assessment_Status__c
          FROM Planner_Invoice__c
          WHERE Id = :good.Id
          WITH SYSTEM_MODE
        ]
        .Assessment_Status__c
      );
      Assert.areNotEqual(
        InvoiceRules.identity(data.planner.Id, '001-1'),
        InvoiceRules.identity(data.planner.Id, '1-1'),
        'Leading zeroes remain significant.'
      );
      Assert.areNotEqual(
        InvoiceRules.identity(data.planner.Id, 'A-1'),
        InvoiceRules.identity(data.planner.Id, 'A1'),
        'Punctuation remains significant.'
      );
    }
  }
  @IsTest
  static void persistedDuplicateWinsOverNoCommission() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      InvoiceTestDataFactory.Basic data = InvoiceTestDataFactory.existing();
      Planner_Invoice__c original = InvoiceTestDataFactory.invoice(
        data,
        'D-1',
        100
      );
      insert as system original;
      Planner_Invoice__c repeatRow = InvoiceTestDataFactory.invoice(
        data,
        ' d- 1 ',
        900
      );
      repeatRow.Service_Code__c = 'Survey';
      insert as system repeatRow;
      repeatRow = [
        SELECT
          Assessment_Status__c,
          Reason_Codes__c,
          Duplicate_Of__c,
          Budget_Contribution__c
        FROM Planner_Invoice__c
        WHERE Id = :repeatRow.Id
        WITH SYSTEM_MODE
      ];
      Assert.areEqual('DUPLICATE', repeatRow.Assessment_Status__c);
      Assert.areEqual('DUPLICATE;NO_COMMISSION', repeatRow.Reason_Codes__c);
      Assert.areEqual(original.Id, repeatRow.Duplicate_Of__c);
      Assert.areEqual(Decimal.valueOf(0), repeatRow.Budget_Contribution__c);
    }
  }
  @IsTest
  static void unicodeWhitespacePreservesSameIdentity() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      String spaced =
        ' A' +
        String.fromCharArray(new List<Integer>{ 160, 8195, 133 }) +
        '-\t01 ';
      Assert.areEqual(
        'A-01',
        InvoiceRules.normalize(spaced),
        'Unicode separators and ASCII whitespace normalize consistently with the fixture audit.'
      );
      Assert.areEqual(
        '',
        InvoiceRules.normalize(null),
        'Null is handled before validation.'
      );
    }
  }
  @IsTest
  static void immutableFieldsAndDeleteAreRejected() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      InvoiceTestDataFactory.Basic data = InvoiceTestDataFactory.existing();
      Planner_Invoice__c row = InvoiceTestDataFactory.invoice(
        data,
        'IMMUTABLE',
        100
      );
      insert as system row;
      row.Amount_Net__c = 200;
      Assert.isFalse(
        Database.update(row, false, AccessLevel.SYSTEM_MODE).isSuccess(),
        'Cannot rewrite historical money.'
      );
      Assert.isFalse(
        Database.delete(row, false, AccessLevel.SYSTEM_MODE).isSuccess(),
        'Cannot delete audit ledger.'
      );
    }
  }
}
