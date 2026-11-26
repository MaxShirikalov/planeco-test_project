import { LightningElement, api, wire } from "lwc";
import { getRecord, getFieldValue } from "lightning/uiRecordApi";
import BUDGET from "@salesforce/schema/Planner_Commission__c.Budget_Net__c";
import USED from "@salesforce/schema/Planner_Commission__c.Used_Net__c";
import REMAINING from "@salesforce/schema/Planner_Commission__c.Remaining_Net__c";

export default class CommissionBudget extends LightningElement {
  @api recordId;
  @wire(getRecord, { recordId: "$recordId", fields: [BUDGET, USED, REMAINING] })
  record;
  get ready() {
    return !!this.record.data;
  }
  get failed() {
    return !!this.record.error;
  }
  get budget() {
    return getFieldValue(this.record.data, BUDGET);
  }
  get used() {
    return getFieldValue(this.record.data, USED);
  }
  get remaining() {
    return getFieldValue(this.record.data, REMAINING);
  }
}
