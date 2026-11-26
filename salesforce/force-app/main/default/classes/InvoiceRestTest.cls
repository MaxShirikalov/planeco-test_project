@IsTest
private class InvoiceRestTest {
  @TestSetup
  static void setupData() {
    User finance = InvoiceTestDataFactory.createUser('Finance');
    InvoiceTestDataFactory.createUser('Denied');
    System.runAs(finance) {
      InvoiceTestDataFactory.basic(1000);
    }
  }
  private static Map<String, Object> item() {
    return new Map<String, Object>{
      'invoiceNumber' => 'API-01',
      'plannerId' => 'TEST-PL',
      'projectId' => 'TEST-PRJ',
      'service' => 'Structural',
      'amountNet' => 100,
      'invoiceDate' => '2026-12-01'
    };
  }
  @IsTest
  static void malformedAndEmptyEnvelopes() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      for (
        String body : new List<String>{
          '{',
          '[]',
          '{}',
          '{"source":"x","invoices":null}',
          '{"source":"x","invoices":[],"admin":true}'
        }
      ) {
        InvoiceTestDataFactory.post(body);
        Assert.areEqual(
          400,
          RestContext.response.statusCode,
          'Malformed envelope ' + body
        );
      }
      Map<String, Object> empty = InvoiceTestDataFactory.post(
        '{"source":"test","invoices":[]}'
      );
      Assert.areEqual(200, RestContext.response.statusCode);
      Assert.areEqual(0, ((List<Object>) empty.get('results')).size());
      RestContext.request.requestBody = null;
      PlannerInvoiceRest.postInvoices();
      Assert.areEqual(
        400,
        RestContext.response.statusCode,
        'Missing body is clear.'
      );
      Assert.areEqual(
        0,
        [SELECT COUNT() FROM Planner_Invoice__c WITH SYSTEM_MODE]
      );
    }
  }
  @IsTest
  static void invalidItemsDoNotDiscardValidSibling() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      List<Object> items = new List<Object>{ item() };
      for (
        String field : new List<String>{
          'invoiceNumber',
          'plannerId',
          'projectId',
          'service',
          'amountNet',
          'invoiceDate'
        }
      ) {
        Map<String, Object> bad = item();
        bad.remove(field);
        items.add(bad);
      }
      for (
        Object amount : new List<Object>{
          0,
          1.001,
          '100',
          true,
          10000000000000000L
        }
      ) {
        Map<String, Object> bad = item();
        bad.put('amountNet', amount);
        items.add(bad);
      }
      for (String dateText : new List<String>{ '2026-02-30', '01/12/2026' }) {
        Map<String, Object> bad = item();
        bad.put('invoiceDate', dateText);
        items.add(bad);
      }
      Map<String, Object> injection = item();
      injection.put('Assessment_Status__c', 'READY_FOR_APPROVAL');
      items.add(injection);
      Map<String, Object> unknown = item();
      unknown.put('projectId', 'UNKNOWN');
      items.add(unknown);
      Map<String, Object> blank = item();
      blank.put('invoiceNumber', ' \t ');
      items.add(blank);
      Map<String, Object> unsupported = item();
      unsupported.put('service', 'Unknown');
      items.add(unsupported);
      items.add(null);
      items.add('wrong');
      Test.startTest();
      Map<String, Object> response = InvoiceTestDataFactory.post(
        JSON.serialize(
          new Map<String, Object>{ 'source' => 'test', 'invoices' => items }
        )
      );
      Test.stopTest();
      Assert.areEqual(
        200,
        RestContext.response.statusCode,
        JSON.serialize(response)
      );
      List<Object> results = (List<Object>) response.get('results');
      Assert.areEqual(
        items.size(),
        results.size(),
        'One result for each input.'
      );
      for (Integer i = 0; i < results.size(); i++) {
        Map<String, Object> outcome = (Map<String, Object>) results[i];
        Assert.areEqual(
          i + 1,
          ((Decimal) outcome.get('index')).intValue(),
          'Original input order preserved.'
        );
        Assert.areEqual(
          i == 0,
          outcome.containsKey('id'),
          'Only valid sibling commits.'
        );
      }
      Assert.areEqual(
        1,
        [SELECT COUNT() FROM Planner_Invoice__c WITH SYSTEM_MODE]
      );
    }
  }
  @IsTest
  static void tooLargeBatchRejectedBeforeWrites() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      List<Object> items = new List<Object>();
      for (Integer i = 0; i < 201; i++) {
        items.add(item());
      }
      InvoiceTestDataFactory.post(
        JSON.serialize(
          new Map<String, Object>{ 'source' => 'test', 'invoices' => items }
        )
      );
      Assert.areEqual(413, RestContext.response.statusCode);
      Assert.areEqual(
        0,
        [SELECT COUNT() FROM Planner_Invoice__c WITH SYSTEM_MODE]
      );
    }
  }
  @IsTest
  static void deniedUserCannotIngestOrReview() {
    System.runAs(InvoiceTestDataFactory.user('Finance')) {
      System.runAs(InvoiceTestDataFactory.user('Denied')) {
        InvoiceTestDataFactory.post('{"source":"test","invoices":[]}');
        Assert.areEqual(
          403,
          RestContext.response.statusCode,
          'Explicit custom permission denies even empty request.'
        );
        try {
          InvoiceAccess.requireReview();
          Assert.fail('Review permission is required.');
        } catch (InvoiceAccess.AccessDeniedException expected) {
          Assert.isTrue(expected.getMessage().contains('Review'));
        }
        try {
          InvoiceAccess.requireCreateFields();
          Assert.fail('Invoice create CRUD is required.');
        } catch (InvoiceAccess.AccessDeniedException expected) {
          Assert.isTrue(expected.getMessage().contains('create'));
        }
      }
    }
  }
}
