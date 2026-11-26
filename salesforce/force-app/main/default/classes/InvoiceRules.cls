/** Pure identity and classification rules shared by every invoice entry path. */
public with sharing class InvoiceRules {
  public static final Set<String> SERVICES = new Set<String>{
    'Structural',
    'Fire safety',
    'Permit drawings',
    'Survey',
    'Thermal insulation'
  };
  /** Normalize whitespace and case without changing punctuation or leading zeroes. */
  public static String normalize(String numberText) {
    return numberText == null
      ? ''
      : numberText.replaceAll('[\\s\\p{Z}\\u0085]', '').toUpperCase();
  }
  /** Stable canonical-only unique key. A duplicate submission must leave it null. */
  public static String identity(Id plannerId, String numberText) {
    return EncodingUtil.convertToHex(
      Crypto.generateDigest(
        'SHA-256',
        Blob.valueOf(String.valueOf(plannerId) + '|' + normalize(numberText))
      )
    );
  }
  /** Exact agreement identity; no cross-project or cross-service fallback. */
  public static String matchKey(Id plannerId, Id projectId, String service) {
    return String.valueOf(plannerId) +
      '|' +
      String.valueOf(projectId) +
      '|' +
      service;
  }
  /** All applicable reasons, in the agreed proposed precedence. */
  public static List<String> reasons(
    Boolean duplicate,
    Boolean missing,
    Boolean cancelled,
    Decimal amount,
    Decimal used,
    Decimal budget
  ) {
    List<String> flags = new List<String>();
    if (duplicate) {
      flags.add('DUPLICATE');
    }
    if (missing) {
      flags.add('NO_COMMISSION');
    }
    if (cancelled) {
      flags.add('PROJECT_CANCELLED_REVIEW');
    }
    if (amount < 0) {
      flags.add('CREDIT_NOTE');
    }
    if (!missing && amount >= 0 && used + amount > budget) {
      flags.add('NEEDS_PM_APPROVAL_OVER_BUDGET');
    }
    if (flags.isEmpty()) {
      flags.add('READY_FOR_APPROVAL');
    }
    return flags;
  }
}
