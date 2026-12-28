---
name: bank-mandate-matrix
description: >
  Build or audit a matrix of bank account signatories from Excel or CSV. Flags
  leavers who can still sign, sole signatories, expired mandates and missing
  limits. Use when a treasurer asks to "check my bank mandates", "audit
  signatories", "review signing rights", "build a mandate matrix", "who can
  sign on which account", "find leavers still on bank mandates" or needs a
  bank mandate clean up.
metadata:
  version: "0.2.1"
  author: "TreasuryEase"
---

# Bank mandate matrix

Build or audit a matrix of who can sign on which bank account, and flag control gaps a treasurer or auditor would care about.

## Workflow

1. **Get the data.** Ask for an Excel or CSV export of current mandates. If the user has none, offer the template in `references/matrix-template.md` and stop until they fill it. Optionally ask for a leavers list (CSV, TXT or Excel, one full name or email per row).
2. **Map columns.** The checker expects these columns (case insensitive, extra columns ignored): `Entity`, `Bank`, `Account`, `Currency`, `Signatory`, `Role`, `SigningRule`, `Limit`, `ValidFrom`, `ValidTo`, `Status`. An optional `Email` column improves leaver matching. CSV files may use commas or semicolons. If the user's headers differ, rename them in a copy of the file before running the script. Never edit the user's original.
3. **Run the checker:**
   ```bash
   python3 ${CLAUDE_PLUGIN_ROOT}/skills/bank-mandate-matrix/scripts/check_matrix.py mandates.xlsx --leavers leavers.csv --out findings.xlsx
   ```
   It writes a findings workbook with a `Findings` sheet and a `Matrix` sheet (signatories as rows, accounts as columns).
4. **Report.** Summarise findings by severity (High, Medium, Low), with counts. List High items individually. Do not invent findings the script did not produce; if something looks wrong but was not flagged, say it is an observation and why.

## Demo

If the user has no data at hand or asks for a demo, run the checker on `examples/demo_mandates.csv` with `--leavers examples/demo_leavers.csv` (both in this skill's folder). Always say that the data is invented.

## Checks performed

| Check | Severity | Why it matters |
|---|---|---|
| Signatory on leavers list | High | Ex employees keeping signing power is the classic audit finding |
| Account with a single active signatory, or a `sole` signing rule | High | No dual control |
| No valid signatory left, or only one, once leavers and expired mandates are excluded | High | Payments can be blocked, or dual control is gone, after the clean up |
| Mandate past `ValidTo` but still active | High | Stale authority |
| Name similar to a leaver, or fits a leaver email | Medium | Probably the same person, the user must confirm |
| Status not recognised (row is treated as active) | Medium | A row must never be skipped silently |
| `ValidFrom` or `ValidTo` cannot be read | Medium | An expired mandate could be hidden |
| Missing or zero `Limit` on an individual signing rule | Medium | Unlimited authority by omission |
| Exact duplicate rows | Low | Data quality |
| Same person holding signing rights on many accounts (above threshold, default 10) | Low | Concentration of authority |
| Missing mandatory fields | Low | Matrix is incomplete |

## Rules

1. Treat the output as a review aid, not a control sign off.
2. Keep personal data minimal. Suggest anonymised data for testing.
3. When the user wants to update the bank, draft the change list; never contact banks.
4. Signing rule wording varies by bank (sole, joint, A+B, any two). Ask when a rule is ambiguous instead of guessing.
5. Dates such as 03/04/2026 are read as day/month/year. If the export uses month first, convert it to YYYY-MM-DD in the copy.
