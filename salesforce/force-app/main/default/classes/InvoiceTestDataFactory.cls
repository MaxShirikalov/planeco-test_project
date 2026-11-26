/** Isolated test fixtures. No tests depend on already-loaded org records. */
@IsTest
public with sharing class InvoiceTestDataFactory {
  public class Basic {
    public Account planner;
    public Project__c project;
    public Planner_Commission__c commission;
  }
  /** Minimal profile plus a case role, so tests exercise actual permissions. */
  public static User createUser(String role) {
    Profile profile = [
      SELECT Id
      FROM Profile
      WHERE Name = 'Minimum Access - Salesforce'
      WITH SYSTEM_MODE
      LIMIT 1
    ];
    User person = new User(
      Username = role.toLowerCase() +
        '.' +
        UserInfo.getOrganizationId() +
        '.' +
        EncodingUtil.convertToHex(Crypto.generateAesKey(128)) +
        '@example.test',
      Email = 'case@example.test',
      LastName = 'Case' + role,
      Alias = role.left(8).toLowerCase(),
      ProfileId = profile.Id,
      TimeZoneSidKey = 'Europe/Lisbon',
      LocaleSidKey = 'en_US',
      EmailEncodingKey = 'UTF-8',
      LanguageLocaleKey = 'en_US'
    );
    insert as system person;
    if (role != 'Denied') {
      PermissionSet permission = [
        SELECT Id
        FROM PermissionSet
        WHERE Name = :('Planner_' + role)
        WITH SYSTEM_MODE
        LIMIT 1
      ];
      insert as system new PermissionSetAssignment(
        AssigneeId = person.Id,
        PermissionSetId = permission.Id
      );
    }
    return person;
  }
  /** Re-enter the assigned user's context to refresh permission evaluation. */
  public static User user(String role) {
    return [
      SELECT Id
      FROM User
      WHERE LastName = :('Case' + role)
      WITH SYSTEM_MODE
      LIMIT 1
    ];
  }
  /** Assign a deployed case permission set to the current test user. */
  public static void grant(String name) {
    PermissionSet permission = [
      SELECT Id
      FROM PermissionSet
      WHERE Name = :name
      WITH SYSTEM_MODE
      LIMIT 1
    ];
    Database.insert(
      new PermissionSetAssignment(
        AssigneeId = UserInfo.getUserId(),
        PermissionSetId = permission.Id
      ),
      true,
      AccessLevel.SYSTEM_MODE
    );
  }
  /** A fresh planner/project/agreement with a known approver for focused rule tests. */
  public static Basic basic(Decimal budget) {
    Basic data = new Basic();
    data.planner = new Account(
      Name = 'Test Planner',
      Is_Planner__c = true,
      Planner_External_ID__c = 'TEST-PL'
    );
    insert as system data.planner;
    data.project = new Project__c(
      Name = 'Test Project',
      Project_External_ID__c = 'TEST-PRJ',
      Status__c = 'Active',
      Routing_Hold__c = false,
      PM__c = UserInfo.getUserId()
    );
    insert as system data.project;
    data.commission = new Planner_Commission__c(
      Commission_External_ID__c = 'TEST-C',
      Planner__c = data.planner.Id,
      Project__c = data.project.Id,
      Service_Code__c = 'Structural',
      Budget_Net__c = budget,
      Commission_Match_Key__c = InvoiceRules.matchKey(
        data.planner.Id,
        data.project.Id,
        'Structural'
      )
    );
    insert as system data.commission;
    return data;
  }
  /** Requery setup data; static state is not shared across test methods. */
  public static Basic existing() {
    Basic data = new Basic();
    data.planner = [
      SELECT Id
      FROM Account
      WHERE Planner_External_ID__c = 'TEST-PL'
      WITH SYSTEM_MODE
    ];
    data.project = [
      SELECT Id, PM__c
      FROM Project__c
      WHERE Project_External_ID__c = 'TEST-PRJ'
      WITH SYSTEM_MODE
    ];
    data.commission = [
      SELECT Id, Budget_Net__c, Used_Net__c
      FROM Planner_Commission__c
      WHERE Commission_External_ID__c = 'TEST-C'
      WITH SYSTEM_MODE
    ];
    return data;
  }
  /** Unsaved invoice for direct DML tests. */
  public static Planner_Invoice__c invoice(
    Basic data,
    String numberText,
    Decimal amount
  ) {
    return new Planner_Invoice__c(
      Invoice_Number__c = numberText,
      Planner__c = data.planner.Id,
      Project__c = data.project.Id,
      Service_Code__c = 'Structural',
      Amount_Net__c = amount,
      Invoice_Date__c = Date.newInstance(2026, 12, 1),
      Source__c = 'test'
    );
  }
  /** Original fixture content from private resources. */
  public static String resource(String name) {
    return [
        SELECT Body
        FROM StaticResource
        WHERE Name = :name
        WITH SYSTEM_MODE
        LIMIT 1
      ]
      .Body.toString();
  }
  /** Build all source masters without inventing a Salesforce PM mapping. */
  public static void caseMasters() {
    Map<String, Object> source = (Map<String, Object>) JSON.deserializeUntyped(
      resource('CaseMasters')
    );
    List<Account> accounts = new List<Account>();
    for (Object value : (List<Object>) source.get('planners')) {
      Map<String, Object> r = (Map<String, Object>) value;
      accounts.add(
        new Account(
          Name = (String) r.get('name'),
          Planner_External_ID__c = (String) r.get('planner_id'),
          Billing_Email__c = (String) r.get('billing_email'),
          Is_Planner__c = true
        )
      );
    }
    insert as system accounts;
    Map<String, Id> planners = new Map<String, Id>();
    for (Account row : accounts) {
      planners.put(row.Planner_External_ID__c, row.Id);
    }
    List<Project__c> projects = new List<Project__c>();
    for (Object value : (List<Object>) source.get('projects')) {
      Map<String, Object> r = (Map<String, Object>) value;
      projects.add(
        new Project__c(
          Name = (String) r.get('project_id'),
          Project_External_ID__c = (String) r.get('project_id'),
          Customer_Name__c = (String) r.get('customer'),
          PM_Source__c = (String) r.get('pm'),
          Status__c = (String) r.get('status'),
          Routing_Hold__c = true
        )
      );
    }
    insert as system projects;
    Map<String, Id> projectIds = new Map<String, Id>();
    for (Project__c row : projects) {
      projectIds.put(row.Project_External_ID__c, row.Id);
    }
    List<Planner_Commission__c> agreements = new List<Planner_Commission__c>();
    for (Object value : (List<Object>) source.get('commissions')) {
      Map<String, Object> r = (Map<String, Object>) value;
      Id plannerId = planners.get((String) r.get('planner_id'));
      Id projectId = projectIds.get((String) r.get('project_id'));
      agreements.add(
        new Planner_Commission__c(
          Commission_External_ID__c = (String) r.get('commission_id'),
          Planner__c = plannerId,
          Project__c = projectId,
          Service_Code__c = (String) r.get('service'),
          Budget_Net__c = Decimal.valueOf((String) r.get('budget_eur_net')),
          Commission_Match_Key__c = InvoiceRules.matchKey(
            plannerId,
            projectId,
            (String) r.get('service')
          )
        )
      );
    }
    insert as system agreements;
  }
  /** Exercise the actual REST method using the same serialized body as HTTP. */
  public static Map<String, Object> post(String body) {
    RestContext.request = new RestRequest();
    RestContext.request.httpMethod = 'POST';
    RestContext.request.requestURI = '/services/apexrest/planner-invoices';
    RestContext.request.requestBody = Blob.valueOf(body);
    RestContext.response = new RestResponse();
    PlannerInvoiceRest.postInvoices();
    return (Map<String, Object>) JSON.deserializeUntyped(
      RestContext.response.responseBody.toString()
    );
  }
}
