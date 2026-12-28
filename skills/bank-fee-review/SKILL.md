---
name: bank-fee-review
description: >
  Find and review bank fees in MT940 or camt.053 account statements, camt.086
  billing files or fee exports. Totals fees per account and month, flags
  changes and possible duplicates, and drafts questions for the bank. Use when
  a treasurer asks to "review bank fees", "analyse bank charges", "find bank
  fees in my statements", "how much do we pay the bank", "compare bank fees
  month on month", "are we overcharged by the bank" or needs a bank fee
  analysis for a tender.
metadata:
  version: "0.3.0"
  author: "TreasuryEase"
---

# Bank fee review

Find what the bank charged, using the statements the treasurer already has, and list what deserves a question to the bank.

## Choose the source

| The user has | Use | What it can show |
|---|---|---|
| MT940 or camt.053 (default, most companies) | `parse_statement_fees.py` | Fees booked per account, month and type, changes, repeats |
| The same plus the bank's fee schedule or fee invoice | The same script, then compare | Also differences from the agreed price |
| camt.086 (often a paid service) | `parse_camt086.py` | Also volume and unit price per service |
| CSV or Excel fee export | pandas | Depends on the columns |

Start with statements. Do not ask for camt.086 unless the user mentions it.

## Workflow for MT940 and camt.053

1. **Get the files.** Ask for full months, ideally three or more, for all accounts. If the same account comes in both formats, use only one, or fees count twice. camt.053 usually carries more detail.
2. **Run the script:**
   ```bash
   python3 ${CLAUDE_PLUGIN_ROOT}/skills/bank-fee-review/scripts/parse_statement_fees.py jan.sta feb.sta mar.xml --out statement_fees.xlsx
   ```
3. **Check the Coverage sheet.** Every statement should reconcile (opening balance + entries = closing balance). If not, say so before giving totals.
4. **Go through the Review sheet with the user.** These lines look like fees by their text only, or are mixed account closing entries, and are not in the totals. Show the distinct texts and ask which are bank fees. Then run again with the answers, using text specific enough not to catch supplier payments:
   ```bash
   --confirm "COMISION ADMINISTRARE CONT" --fee-code NMSC1 --exclude "SUPPLIER NAME"
   ```
   Never confirm a line without the user.
5. **Add the price, if available.** With a fee schedule, compare booked amounts with agreed prices. With volumes (ERP, TMS, bank portal), compute expected fee = price x volume. See `references/statement-fees.md`.
6. **Report** in this order: net fees by account and currency per month; largest fee types; findings with amounts; what is still in Review; draft questions for the bank.

## Anonymised statements

The user may have run `tools/anonymise_statement.py` first. Accounts then look like `ACCOUNT01`, and texts like `OTHER TRANSACTION` or `HIDDENAA`.

- Fees, dates and transaction amounts are real. Balances start at zero, so never present them as real balances.
- Lines shown as `OTHER TRANSACTION` may include a bank fee with an unusual name. Say so, and tell the user to look up the code (for example `S001T0004`) in their own private key and to run the script again with `--keep`.
- Never ask for, search for or open a file that starts with `PRIVATE_key`.
- If a user wants to anonymise a statement, tell them to run the script themselves in their own terminal, before sharing the file. Do not read the original.

## No statements at hand

Offer the fictitious file `${CLAUDE_PLUGIN_ROOT}/skills/bank-fee-review/examples/demo_mt940.sta` (three months, one account) to show how the review works. Always say that it is invented data.

## Workflow for camt.086

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/bank-fee-review/scripts/parse_camt086.py statement.xml --out fees.csv
```
Layouts differ between banks, so check the column mapping it prints. Negative amounts are credits. Lines with PaymentMethod PVCH, INVS, WVED or FREE are not due on this statement. Then run the checks in `references/checks.md` with pandas. Compute, do not estimate.

## Rules

1. Every finding cites the line(s) and the numbers behind it.
2. Without an agreed fee schedule, say "amount changed" or "differs across accounts", never "overcharged".
3. Statements do not show everything. Always name the limits that apply, from `references/statement-fees.md`.
4. "Net fees per debit item" is an indicator, not a price. One item can be a batch of many payments.
5. "Charges inside payments" are listed separately. Never add them to the total without checking that the bank did not also book them as fee lines.
6. Never contact the bank. Draft questions for the user to send.
7. Keep currencies separate; convert only if the user asks, and then state the rate and source (the fx-rates-ecb skill can supply ECB rates).
8. Mask account numbers in chat (first 4 and last 4 characters). Statements contain personal data, so suggest anonymised files for testing.
