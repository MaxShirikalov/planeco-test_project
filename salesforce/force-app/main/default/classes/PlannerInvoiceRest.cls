/** Exact case endpoint. OAuth and Apex class access are enforced by Salesforce. */
@RestResource(urlMapping='/planner-invoices')
global with sharing class PlannerInvoiceRest {
  /** Bulk POST with ordered, committed per-item IDs or clear errors. */
  @HttpPost
  global static void postInvoices() {
    Savepoint checkpoint;
    try {
      InvoiceAccess.requireIngest();
      InvoiceAccess.requireCreateFields();
      Map<String, Object> envelope = envelope();
      List<Object> raw = (List<Object>) envelope.get('invoices');
      if (raw.size() > 200) {
        respond(
          413,
          new Map<String, Object>{
            'error' => 'At most 200 invoices per request.'
          }
        );
        return;
      }
      checkpoint = Database.setSavepoint();
      List<Map<String, Object>> results = process(
        raw,
        (String) envelope.get('source')
      );
      respond(
        200,
        new Map<String, Object>{
          'source' => envelope.get('source'),
          'results' => results
        }
      );
    } catch (InvoiceAccess.AccessDeniedException ex) {
      respond(403, new Map<String, Object>{ 'error' => ex.getMessage() });
    } catch (InvoiceRequestMapper.InputException ex) {
      respond(400, new Map<String, Object>{ 'error' => ex.getMessage() });
    } catch (JSONException ex) {
      respond(
        400,
        new Map<String, Object>{ 'error' => 'Malformed JSON envelope.' }
      );
    } catch (Exception ex) {
      if (checkpoint != null) {
        Database.rollback(checkpoint);
      }
      respond(
        500,
        new Map<String, Object>{
          'error' => 'Request rolled back. No invoice IDs were committed; retry or contact the administrator.'
        }
      );
    }
  }
  private static Map<String, Object> envelope() {
    if (RestContext.request.requestBody == null) {
      throw new InvoiceRequestMapper.InputException(
        'Request body is required.'
      );
    }
    Object value = JSON.deserializeUntyped(
      RestContext.request.requestBody.toString()
    );
    if (!(value instanceof Map<String, Object>)) {
      throw new InvoiceRequestMapper.InputException(
        'Expected source/invoices envelope.'
      );
    }
    Map<String, Object> result = (Map<String, Object>) value;
    for (String key : result.keySet()) {
      if (key != 'source' && key != 'invoices') {
        throw new InvoiceRequestMapper.InputException(
          'Unsupported envelope field: ' + key
        );
      }
    }
    if (
      !(result.get('source') instanceof String) ||
      String.isBlank((String) result.get('source')) ||
      ((String) result.get('source')).length() > 100 ||
      !(result.get('invoices') instanceof List<Object>)
    ) {
      throw new InvoiceRequestMapper.InputException(
        'source must be a nonblank string (max 100), and invoices an array.'
      );
    }
    return result;
  }
  private static List<Map<String, Object>> process(
    List<Object> raw,
    String source
  ) {
    List<Map<String, Object>> results = new List<Map<String, Object>>();
    List<InvoiceRequestMapper.Item> items = new List<InvoiceRequestMapper.Item>();
    Set<String> planners = new Set<String>();
    Set<String> projects = new Set<String>();
    for (Integer i = 0; i < raw.size(); i++) {
      Map<String, Object> outcome = new Map<String, Object>{ 'index' => i + 1 };
      results.add(outcome);
      try {
        InvoiceRequestMapper.Item item = InvoiceRequestMapper.parse(raw[i], i);
        outcome.put('invoiceNumber', item.numberText);
        items.add(item);
        planners.add(item.planner);
        projects.add(item.project);
      } catch (InvoiceRequestMapper.InputException ex) {
        outcome.put(
          'error',
          new Map<String, Object>{
            'code' => 'INPUT_VALIDATION',
            'message' => ex.getMessage(),
            'retryable' => false
          }
        );
      }
    }
    Map<String, Id> plannerIds = new Map<String, Id>();
    Map<String, Id> projectIds = new Map<String, Id>();
    // These are caller-visible references; hidden masters are never silently used.
    for (Account row : [
      SELECT Id, Planner_External_ID__c
      FROM Account
      WHERE Planner_External_ID__c IN :planners AND Is_Planner__c = TRUE
      WITH USER_MODE
    ]) {
      plannerIds.put(row.Planner_External_ID__c, row.Id);
    }
    for (Project__c row : [
      SELECT Id, Project_External_ID__c
      FROM Project__c
      WHERE Project_External_ID__c IN :projects
      WITH USER_MODE
    ]) {
      projectIds.put(row.Project_External_ID__c, row.Id);
    }
    List<Planner_Invoice__c> invoices = new List<Planner_Invoice__c>();
    List<Integer> indexes = new List<Integer>();
    for (InvoiceRequestMapper.Item item : items) {
      if (
        !plannerIds.containsKey(item.planner) ||
        !projectIds.containsKey(item.project)
      ) {
        results[item.index]
          .put(
            'error',
            new Map<String, Object>{
              'code' => 'REFERENCE_NOT_FOUND',
              'message' => 'Unknown or inaccessible planner/project.',
              'retryable' => false
            }
          );
        continue;
      }
      indexes.add(item.index);
      invoices.add(
        new Planner_Invoice__c(
          Invoice_Number__c = item.numberText,
          Planner__c = plannerIds.get(item.planner),
          Project__c = projectIds.get(item.project),
          Service_Code__c = item.service,
          Amount_Net__c = item.amount,
          Invoice_Date__c = item.invoiceDate,
          Source__c = source,
          Ingestion_Order__c = item.index + 1
        )
      );
    }
    if (!invoices.isEmpty()) {
      // Only validated input fields enter this trusted write. Trigger owns computed fields.
      List<Database.SaveResult> saves = Database.insert(
        invoices,
        false,
        AccessLevel.SYSTEM_MODE
      );
      Set<Id> committedIds = new Set<Id>();
      for (Database.SaveResult save : saves) {
        if (save.isSuccess()) {
          committedIds.add(save.getId());
        }
      }
      Map<Id, Planner_Invoice__c> committed = new Map<Id, Planner_Invoice__c>(
        [
          SELECT Id, Assessment_Status__c
          FROM Planner_Invoice__c
          WHERE Id IN :committedIds
          WITH SYSTEM_MODE
        ]
      );
      for (Integer i = 0; i < saves.size(); i++) {
        Map<String, Object> result = results[indexes[i]];
        if (saves[i].isSuccess()) {
          result.put('id', saves[i].getId());
          result.put(
            'status',
            committed.get(saves[i].getId()).Assessment_Status__c
          );
        } else {
          Database.Error error = saves[i].getErrors()[0];
          Boolean retryable =
            String.valueOf(error.getStatusCode()) == 'UNABLE_TO_LOCK_ROW' ||
            error.getMessage().contains('UNABLE_TO_LOCK_ROW');
          result.put(
            'error',
            new Map<String, Object>{
              'code' => String.valueOf(error.getStatusCode()),
              'message' => retryable
                ? 'Concurrent planner update. Retry with bounded backoff; no row was committed for this item.'
                : String.valueOf(error.getStatusCode()) ==
                    'CANNOT_INSERT_UPDATE_ACTIVATE_ENTITY'
                    ? 'Invoice assessment failed. This item was not committed; contact the administrator.'
                    : error.getMessage(),
              'retryable' => retryable
            }
          );
        }
      }
    }
    return results;
  }
  private static void respond(Integer status, Map<String, Object> body) {
    RestContext.response.statusCode = status;
    RestContext.response.addHeader('Content-Type', 'application/json');
    RestContext.response.responseBody = Blob.valueOf(JSON.serialize(body));
  }
}
