import { LightningElement, api } from "lwc";
import decide from "@salesforce/apex/PlannerInvoiceReview.decide";
import { CloseActionScreenEvent } from "lightning/actions";
import { ShowToastEvent } from "lightning/platformShowToastEvent";
import { notifyRecordUpdateAvailable } from "lightning/uiRecordApi";

export default class InvoiceReviewAction extends LightningElement {
  @api recordId;
  action = "Approve";
  note = "";
  busy = false;
  error;
  options = [
    { label: "Approve", value: "Approve" },
    { label: "Reject and release reservation", value: "Reject" },
    { label: "Void (Finance only)", value: "Void" }
  ];
  handleAction(event) {
    this.action = event.detail.value;
  }
  handleNote(event) {
    this.note = event.target.value;
  }
  cancel() {
    this.dispatchEvent(new CloseActionScreenEvent());
  }
  async save() {
    const input = this.template.querySelector("lightning-textarea");
    if (this.busy || !input.reportValidity()) {
      return;
    }
    this.busy = true;
    this.error = undefined;
    try {
      await decide({
        invoiceId: this.recordId,
        action: this.action,
        note: this.note
      });
      await notifyRecordUpdateAvailable([{ recordId: this.recordId }]);
      this.dispatchEvent(
        new ShowToastEvent({
          title: "Decision recorded",
          message: "Payment remains on hold.",
          variant: "success"
        })
      );
      this.cancel();
    } catch (error) {
      this.error =
        error.body?.message ||
        error.message ||
        "Unable to record the decision.";
    } finally {
      this.busy = false;
    }
  }
}
