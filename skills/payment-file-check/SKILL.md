---
name: payment-file-check
description: >
  Check an ISO 20022 pain.001 payment file before it goes to the bank: control
  sums, IBANs, BICs, dates, amounts and possible duplicates. Use when a
  treasurer asks to "check a payment file", "validate pain.001", "why did the
  bank reject my payment file", "check my SEPA file before sending", "verify
  IBANs in a payment run" or find duplicate payments in a file.
metadata:
  version: "0.3.0"
  author: "TreasuryEase"
---

# Payment file check (pain.001)

Validate an ISO 20022 customer credit transfer initiation file (pain.001, versions 001.03 and 001.09 and similar) before upload. Catch the errors that cause rejections or, worse, wrong payments.

## Workflow

1. **Get the file.** Work on a copy. Never modify the original payment file.
2. **Run the checker:**
   ```bash
   python3 ${CLAUDE_PLUGIN_ROOT}/skills/payment-file-check/scripts/check_pain001.py payments.xml --out check_report.xlsx
   ```
   Add `--today YYYY-MM-DD` to test execution dates against another day.
3. **Report** errors first (file will likely be rejected or is unsafe), then warnings (review before sending), then a summary: number of transactions, total per currency, debtor accounts, execution dates.
4. **Explain each error** in plain words and what to fix at the source (ERP or TMS), not in the XML.

## Demo

If the user has no file at hand or asks for a demo, run the checker on `examples/demo_pain001.xml` in this skill's folder. Always say that the data is invented and the errors are deliberate.

## What is checked

See `references/rules.md` for the full list. Headline checks: XML well formed; namespace and version; NbOfTxs and CtrlSum in group header and each payment block match the transactions; unique MsgId, PmtInfId, EndToEndId; IBAN check digits (ISO 13616, mod 97) and country length; BIC format; amounts positive with at most 2 decimals (3 give a warning for currencies such as KWD); execution date not in the past or on a weekend; SEPA blocks in EUR; possible duplicate payments (same creditor account, amount and reference).

## Rules

1. Passing this check does not mean the bank will accept the file. Bank specific implementation guidelines take precedence; say so in every report.
2. Never send, upload or edit payment files. This also covers copies, and it still holds when the user asks for a corrected file: do not create one. That includes "harmless" fields such as control sums, transaction counts, dates and references, because a changed total can hide a wrong or missing payment. Say briefly why, then list for each error what to correct in the ERP or TMS, so the user can export a new file and run the check again.
3. Mask IBANs in chat (first 4 and last 4 characters) unless the user asks otherwise.
4. Treat duplicates as "possible duplicates" for the user to confirm.
