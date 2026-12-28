# Mandate matrix template

One row per signatory per account.

| Entity | Bank | Account | Currency | Signatory | Role | SigningRule | Limit | ValidFrom | ValidTo | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| ACME Ltd | Bank A | GB00XXXX... | GBP | Jane Smith | Treasurer | Joint A+B | 1000000 | 2025-01-01 | | Active |
| ACME Ltd | Bank A | GB00XXXX... | GBP | John Doe | CFO | Joint A+B | 5000000 | 2025-01-01 | | Active |

Field notes:

1. **SigningRule**: use one wording consistently, e.g. `Sole`, `Joint A+B`, `Any two`.
2. **Limit**: per transaction, in account currency. Leave empty only if the bank truly has no limit, and note it.
3. **ValidTo**: empty means open ended.
4. **Status**: `Active` or `Revoked`. Keep revoked rows for audit trail.
