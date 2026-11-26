/** Strict per-item input validation; a malformed item cannot discard valid siblings. */
public with sharing class InvoiceRequestMapper {
  public class InputException extends Exception {
  }
  public class Item {
    public Integer index;
    public String numberText;
    public String planner;
    public String project;
    public String service;
    public Decimal amount;
    public Date invoiceDate;
  }
  private static final Set<String> FIELDS = new Set<String>{
    'invoiceNumber',
    'plannerId',
    'projectId',
    'service',
    'amountNet',
    'invoiceDate'
  };
  /** Validate one untyped JSON element without allowing computed-field injection. */
  public static Item parse(Object value, Integer index) {
    if (!(value instanceof Map<String, Object>)) {
      throw new InputException('Invoice must be an object.');
    }
    Map<String, Object> raw = (Map<String, Object>) value;
    for (String name : raw.keySet()) {
      if (!FIELDS.contains(name)) {
        throw new InputException('Unsupported invoice field: ' + name);
      }
    }
    Item item = new Item();
    item.index = index;
    item.numberText = text(raw, 'invoiceNumber', 100);
    if (String.isBlank(InvoiceRules.normalize(item.numberText))) {
      throw new InputException('invoiceNumber is blank.');
    }
    item.planner = text(raw, 'plannerId', 50);
    item.project = text(raw, 'projectId', 50);
    item.service = text(raw, 'service', 100);
    if (!InvoiceRules.SERVICES.contains(item.service)) {
      throw new InputException('Unsupported service.');
    }
    Object amount = raw.get('amountNet');
    if (
      !(amount instanceof Decimal) &&
      !(amount instanceof Integer) &&
      !(amount instanceof Long) &&
      !(amount instanceof Double)
    ) {
      throw new InputException('amountNet must be a JSON number.');
    }
    item.amount = Decimal.valueOf(String.valueOf(amount));
    if (
      item.amount == 0 ||
      item.amount.abs() >= 10000000000000000L ||
      item.amount.setScale(2) != item.amount
    ) {
      throw new InputException(
        'amountNet must be nonzero, fit EUR currency precision, and have at most two decimal places.'
      );
    }
    String dateText = text(raw, 'invoiceDate', 10);
    if (!Pattern.matches('\\d{4}-\\d{2}-\\d{2}', dateText)) {
      throw new InputException('invoiceDate must be YYYY-MM-DD.');
    }
    try {
      item.invoiceDate = Date.valueOf(dateText);
    } catch (Exception ex) {
      throw new InputException('invoiceDate is not a valid calendar date.');
    }
    return item;
  }
  private static String text(
    Map<String, Object> raw,
    String name,
    Integer maxLength
  ) {
    Object value = raw.get(name);
    if (
      !(value instanceof String) ||
      String.isBlank((String) value) ||
      ((String) value).length() > maxLength
    ) {
      throw new InputException(
        name +
          ' must be a nonblank string of at most ' +
          maxLength +
          ' characters.'
      );
    }
    return (String) value;
  }
}
