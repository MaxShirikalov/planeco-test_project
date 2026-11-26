// Synthetic benchmark only. Everything created here is rolled back.
Savepoint checkpoint = Database.setSavepoint();
Account planner = new Account(
  Name = 'Rolled back benchmark',
  Is_Planner__c = true
);
insert as user planner;
Project__c project = new Project__c(
  Name = 'Rolled back benchmark',
  Project_External_ID__c = 'BENCH-' + System.now().getTime(),
  Status__c = 'Active'
);
insert as user project;
Planner_Commission__c agreement = new Planner_Commission__c(
  Planner__c = planner.Id,
  Project__c = project.Id,
  Commission_External_ID__c = 'BENCH-' + System.now().getTime(),
  Service_Code__c = 'Structural',
  Budget_Net__c = 10000,
  Commission_Match_Key__c = InvoiceRules.matchKey(
    planner.Id,
    project.Id,
    'Structural'
  )
);
insert as user agreement;
List<Object> measurements = new List<Object>();
for (Integer size : new List<Integer>{ 1, 200, 251 }) {
  List<Planner_Invoice__c> invoices = new List<Planner_Invoice__c>();
  for (Integer i = 0; i < size; i++) {
    invoices.add(
      new Planner_Invoice__c(
        Planner__c = planner.Id,
        Project__c = project.Id,
        Invoice_Number__c = 'BENCH-' + size + '-' + i,
        Service_Code__c = 'Structural',
        Amount_Net__c = 1,
        Invoice_Date__c = Date.newInstance(2026, 12, 1),
        Source__c = 'rolled-back-benchmark'
      )
    );
  }
  Integer queryStart = Limits.getQueries(),
    dmlStart = Limits.getDmlStatements(),
    cpuStart = Limits.getCpuTime(),
    heapStart = Limits.getHeapSize();
  insert as user invoices;
  measurements.add(
    new Map<String, Object>{
      'rows' => size,
      'queries' => Limits.getQueries() - queryStart,
      'dmlStatements' => Limits.getDmlStatements() - dmlStart,
      'cpuMs' => Limits.getCpuTime() - cpuStart,
      'heapDeltaBytes' => Limits.getHeapSize() - heapStart
    }
  );
}
Database.rollback(checkpoint);
System.debug(
  LoggingLevel.INFO,
  'ASSIGNMENT_LIMITS ' + JSON.serialize(measurements)
);
