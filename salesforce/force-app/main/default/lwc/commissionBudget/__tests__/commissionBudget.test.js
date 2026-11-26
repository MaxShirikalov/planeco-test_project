import { createElement } from "lwc";
import CommissionBudget from "c/commissionBudget";
import { getRecord } from "lightning/uiRecordApi";

const flush = () => Promise.resolve();
describe("commission budget", () => {
  afterEach(() => {
    while (document.body.firstChild) {
      document.body.removeChild(document.body.firstChild);
    }
  });
  function mount() {
    const element = createElement("c-commission-budget", {
      is: CommissionBudget
    });
    element.recordId = "a01000000000001AAA";
    document.body.appendChild(element);
    return element;
  }
  it("shows loading before data arrives", () => {
    const element = mount();
    expect(
      element.shadowRoot.querySelector("lightning-spinner")
    ).not.toBeNull();
  });
  it("shows signed credit-adjusted usage and negative remaining balance", async () => {
    const element = mount();
    getRecord.emit({
      apiName: "Planner_Commission__c",
      id: element.recordId,
      fields: {
        Budget_Net__c: { value: 1000 },
        Used_Net__c: { value: 1100 },
        Remaining_Net__c: { value: -100 }
      }
    });
    await flush();
    const values = [
      ...element.shadowRoot.querySelectorAll("lightning-formatted-number")
    ].map((x) => x.value);
    expect(values).toEqual([1000, 1100, -100]);
    expect(element.shadowRoot.querySelector("lightning-spinner")).toBeNull();
  });
  it("shows an access error without inventing a zero budget", async () => {
    const element = mount();
    getRecord.error({ message: "Access denied" });
    await flush();
    expect(
      element.shadowRoot.querySelector('[role="alert"]').textContent
    ).toContain("Budget unavailable");
    expect(
      element.shadowRoot.querySelectorAll("lightning-formatted-number")
    ).toHaveLength(0);
  });
});
