import { createElement } from "lwc";
import InvoiceReviewAction from "c/invoiceReviewAction";
import decide from "@salesforce/apex/PlannerInvoiceReview.decide";
import { notifyRecordUpdateAvailable } from "lightning/uiRecordApi";

jest.mock(
  "@salesforce/apex/PlannerInvoiceReview.decide",
  () => ({ default: jest.fn() }),
  { virtual: true }
);
jest.mock(
  "lightning/actions",
  () => ({
    CloseActionScreenEvent: class extends CustomEvent {
      constructor() {
        super("close");
      }
    }
  }),
  { virtual: true }
);
jest.mock("lightning/uiRecordApi", () => ({
  notifyRecordUpdateAvailable: jest.fn(() => Promise.resolve())
}));
const flush = async () => {
  await Promise.resolve();
  await Promise.resolve();
  await Promise.resolve();
};
describe("invoice review action", () => {
  afterEach(() => {
    while (document.body.firstChild) {
      document.body.removeChild(document.body.firstChild);
    }
    jest.clearAllMocks();
  });
  function mount(valid = true) {
    const element = createElement("c-invoice-review-action", {
      is: InvoiceReviewAction
    });
    element.recordId = "a02000000000001AAA";
    document.body.appendChild(element);
    const input = element.shadowRoot.querySelector("lightning-textarea");
    input.reportValidity = jest.fn(() => valid);
    input.value = "Delivery verified";
    input.dispatchEvent(new CustomEvent("change"));
    return element;
  }
  it("requires a reason before contacting the server", async () => {
    const element = mount(false);
    element.shadowRoot.querySelectorAll("lightning-button")[1].click();
    await flush();
    expect(decide).not.toHaveBeenCalled();
  });
  it("sends only the decision and record ID, then refreshes", async () => {
    decide.mockResolvedValue(undefined);
    const element = mount();
    element.shadowRoot.querySelectorAll("lightning-button")[1].click();
    await flush();
    expect(decide).toHaveBeenCalledWith({
      invoiceId: element.recordId,
      action: "Approve",
      note: "Delivery verified"
    });
    expect(notifyRecordUpdateAvailable).toHaveBeenCalledWith([
      { recordId: element.recordId }
    ]);
    expect(element.shadowRoot.querySelector('[role="alert"]')).toBeNull();
  });
  it("displays a server-side hold and allows correction", async () => {
    decide.mockRejectedValue({
      body: { message: "Resolve project routing before approval." }
    });
    const element = mount();
    element.shadowRoot.querySelectorAll("lightning-button")[1].click();
    await flush();
    expect(
      element.shadowRoot.querySelector('[role="alert"]').textContent
    ).toContain("Resolve project routing");
    expect(
      element.shadowRoot.querySelectorAll("lightning-button")[1].disabled
    ).toBe(false);
  });
});
