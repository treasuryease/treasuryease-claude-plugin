# Bank fees from MT940 and camt.053

## How a fee is recognised

| Signal | Where | Treated as |
|---|---|---|
| Type `NCHG` (charges) or `NCOM` (commission) | MT940 field 61; camt.053 proprietary code | Fee |
| GVC 801, 802, 806 to 811 | MT940 field 86, German structure; camt.053 proprietary code, issuer DK or ZKA | Fee |
| Sub family `CHRG`, `COMM`, `COME`, `COMI`, `COMT`, `FEES` | camt.053 `BkTxCd/Domn/Fmly/SubFmlyCd` | Fee |
| GVC 805 (account closing) | As above | Review: can mix interest and fees |
| Words such as fee, charge, comision, speze, Entgelt, frais | Description | Review: could be a supplier payment |
| `/CHGS/`, `/CHG2/`, or `Chrgs` | MT940 field 86; camt.053 entry or transaction | Listed separately as a charge inside a payment |

A debit is a positive fee, a credit is a refund. Many banks use the general code `NMSC` for fees. Those lines land in Review only if the text contains a known word, so if a bank's totals look too low, ask the user how that bank describes its fees and use `--confirm` or `--fee-code`.

## What statements cannot show

1. **Volume and unit price.** Usually only the amount is booked.
2. **Fees outside the account.** Fees paid by separate invoice, or charged to an account whose statement is missing.
3. **FX margin.** It is inside the exchange rate. Compare the bank's rate with a market rate from the same time; an ECB reference rate is only a rough guide.
4. **Deductions by other banks.** With SHA or BEN, a correspondent bank may shorten the payment without a fee line.
5. **Waived or free services.**

## Closing the gap without camt.086

1. Ask the bank for the monthly fee invoice or advice (PDF or Excel). Many banks can provide it on request; confirm cost and format with the bank.
2. Take volumes from the ERP, TMS or bank portal.
3. Put the agreed prices in a simple table: Bank, Service, Price, Currency, Unit (per item, per month, per mille), ValidFrom.
4. Compare: expected = price x volume; actual = fee lines from the statement; report the difference.

If the review shows large unexplained fees at one bank, that is the case for asking that bank for camt.086.
