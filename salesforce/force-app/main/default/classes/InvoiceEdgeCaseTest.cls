/** Regression assertions for cross-planner identity, credits and immutable agreements. */
@IsTest
private class InvoiceEdgeCaseTest {
  @TestSetup
  static void setupData() {
    User finance = InvoiceTestDataFactory.createUser('Finance');
    System.runAs(finance) {
      InvoiceTestDataFactory.basic(1000);
    }
  }
  @IsTest
  static void sameNumberAcrossPlannersAndExactAgreementDimensions() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      InvoiceTestDataFactory.Basic data = InvoiceTestDataFactory.existing();
      Account other = new Account(
        Name = 'Other planner',
        Planner_External_ID__c = 'TEST-PL2',
        Is_Planner__c = true
      );
      insert as system other;
      Project__c otherProject = new Project__c(
        Name = 'Other project',
        Project_External_ID__c = 'TEST-PRJ2',
        Status__c = 'Completed'
      );
      insert as system otherProject;
      Planner_Commission__c otherAgreement = new Planner_Commission__c(
        Planner__c = other.Id,
        Project__c = data.project.Id,
        Service_Code__c = 'Structural',
        Budget_Net__c = 1000,
        Commission_External_ID__c = 'TEST-C2',
        Commission_Match_Key__c = InvoiceRules.matchKey(
          other.Id,
          data.project.Id,
          'Structural'
        )
      );
      insert as system otherAgreement;
      List<Planner_Invoice__c> rows = new List<Planner_Invoice__c>{
        InvoiceTestDataFactory.invoice(data, 'REUSED', 100),
        InvoiceTestDataFactory.invoice(data, 'REUSED', 100),
        InvoiceTestDataFactory.invoice(data, 'WRONG-PROJECT', 100),
        InvoiceTestDataFactory.invoice(data, 'WRONG-SERVICE', 100)
      };
      rows[1].Planner__c = other.Id;
      rows[2].Project__c = otherProject.Id;
      rows[3].Service_Code__c = 'Survey';
      Test.startTest();
      insert as system rows;
      Test.stopTest();
      Map<Id, Planner_Invoice__c> saved = new Map<Id, Planner_Invoice__c>(
        [
          SELECT
            Canonical_Key__c,
            Assessment_Status__c,
            Commission__c,
            Budget_Contribution__c
          FROM Planner_Invoice__c
          WITH SYSTEM_MODE
        ]
      );
      Assert.areEqual(
        'READY_FOR_APPROVAL',
        saved.get(rows[0].Id).Assessment_Status__c,
        'First planner has an exact agreement.'
      );
      Assert.areEqual(
        'READY_FOR_APPROVAL',
        saved.get(rows[1].Id).Assessment_Status__c,
        'A different planner may reuse the same number.'
      );
      Assert.areNotEqual(
        saved.get(rows[0].Id).Canonical_Key__c,
        saved.get(rows[1].Id).Canonical_Key__c,
        'Canonical identity includes planner.'
      );
      Assert.areEqual(
        otherAgreement.Id,
        saved.get(rows[1].Id).Commission__c,
        'Never borrow the first planner agreement.'
      );
      for (Integer i = 2; i < 4; i++) {
        Assert.areEqual(
          'NO_COMMISSION',
          saved.get(rows[i].Id).Assessment_Status__c,
          'Every agreement dimension must match.'
        );
        Assert.areEqual(
          Decimal.valueOf(0),
          saved.get(rows[i].Id).Budget_Contribution__c,
          'Unmatched rows reserve zero.'
        );
      }
    }
  }
  @IsTest
  static void creditReplayDoesNotReduceNegativeExposureAgain() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      InvoiceTestDataFactory.Basic data = InvoiceTestDataFactory.existing();
      Planner_Invoice__c credit = InvoiceTestDataFactory.invoice(
        data,
        'CREDIT-ONLY',
        -200
      );
      Planner_Invoice__c replay = InvoiceTestDataFactory.invoice(
        data,
        ' credit- only ',
        -200
      );
      Test.startTest();
      insert as system credit;
      insert as system replay;
      Test.stopTest();
      Planner_Commission__c agreement = [
        SELECT Used_Net__c, Remaining_Net__c
        FROM Planner_Commission__c
        WHERE Id = :data.commission.Id
        WITH SYSTEM_MODE
      ];
      Assert.areEqual(
        Decimal.valueOf(-200),
        agreement.Used_Net__c,
        'The proposed policy permits a signed negative balance.'
      );
      Assert.areEqual(
        Decimal.valueOf(1200),
        agreement.Remaining_Net__c,
        'Credit increases remaining budget once.'
      );
      replay = [
        SELECT
          Assessment_Status__c,
          Reason_Codes__c,
          Duplicate_Of__c,
          Budget_Contribution__c
        FROM Planner_Invoice__c
        WHERE Id = :replay.Id
        WITH SYSTEM_MODE
      ];
      Assert.areEqual(
        'DUPLICATE',
        replay.Assessment_Status__c,
        'Duplicate takes precedence over credit.'
      );
      Assert.areEqual(
        'DUPLICATE;CREDIT_NOTE',
        replay.Reason_Codes__c,
        'Secondary credit evidence is retained.'
      );
      Assert.areEqual(
        credit.Id,
        replay.Duplicate_Of__c,
        'Replay links to the committed credit.'
      );
      Assert.areEqual(
        Decimal.valueOf(0),
        replay.Budget_Contribution__c,
        'Replay cannot reduce exposure again.'
      );
    }
  }
  @IsTest
  static void agreementConstraintsRejectAmendmentNegativeAndAmbiguousMatch() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      InvoiceTestDataFactory.Basic data = InvoiceTestDataFactory.existing();
      Database.SaveResult amendment = Database.update(
        new Planner_Commission__c(
          Id = data.commission.Id,
          Budget_Net__c = 2000
        ),
        false,
        AccessLevel.SYSTEM_MODE
      );
      Assert.isFalse(
        amendment.isSuccess(),
        'Existing agreements cannot be silently amended.'
      );
      Assert.isTrue(
        amendment.getErrors()[0].getMessage().contains('immutable'),
        'Clear immutable-agreement error.'
      );
      Planner_Commission__c invalid = new Planner_Commission__c(
        Planner__c = data.planner.Id,
        Project__c = data.project.Id,
        Service_Code__c = 'Survey',
        Budget_Net__c = -1,
        Commission_External_ID__c = 'NEGATIVE',
        Commission_Match_Key__c = InvoiceRules.matchKey(
          data.planner.Id,
          data.project.Id,
          'Survey'
        )
      );
      Database.SaveResult negative = Database.insert(
        invalid,
        false,
        AccessLevel.SYSTEM_MODE
      );
      Assert.isFalse(
        negative.isSuccess(),
        'Negative commission budgets are invalid.'
      );
      Assert.isTrue(
        negative.getErrors()[0].getMessage().contains('zero or positive'),
        'Budget rule is the actual failing constraint.'
      );
      invalid.Budget_Net__c = 1000;
      invalid.Service_Code__c = 'Structural';
      invalid.Commission_Match_Key__c = InvoiceRules.matchKey(
        data.planner.Id,
        data.project.Id,
        'Structural'
      );
      Database.SaveResult ambiguous = Database.insert(
        invalid,
        false,
        AccessLevel.SYSTEM_MODE
      );
      Assert.isFalse(
        ambiguous.isSuccess(),
        'A second exact agreement cannot create an ambiguous match.'
      );
      Assert.areEqual(
        StatusCode.DUPLICATE_VALUE,
        ambiguous.getErrors()[0].getStatusCode(),
        'The database unique index is the final guard.'
      );
    }
  }
}
