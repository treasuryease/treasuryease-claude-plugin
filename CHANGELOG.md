# Changelog

## 0.3.0

- New: `tools/anonymise_statement.py`, a script you run on your own computer to anonymise MT940 and camt.053 statements before you share them with Claude.
- The bank fee review recognises anonymised statements and does not present their balances as real.

## 0.2.3

- Icon and banner files adjusted for the Claude directory. No changes to the checks.

## 0.2.2

- Product page and download link added. No changes to the checks.

## 0.2.1

- Payment files: Claude no longer prepares a corrected copy, even when asked. Errors are fixed in the ERP or TMS.
- Mandates: accounts left with one or no valid signatory are flagged, not counting leavers and expired mandates.
- ECB rates: derived cross rates with `--cross`, and a retry when the ECB service times out.
- Without `openpyxl`, reports are written as CSV instead of failing.

## 0.2.0

- New look: plugin icon, product page details and branded Excel reports.
- Fictitious demo files for bank fees, mandates and payment files.
- Clearer skill descriptions, privacy section, license file and changelog.

## 0.1.3

- A refunded bank fee is no longer listed as a new fee.

## 0.1.2

- The MT940 reader handles more bank dialects: blank entry dates, amounts without decimals, 30 February and field `:NS:`.
- Fictitious demo statement for the bank fee review.

## 0.1.1

- Bank fees are read from MT940 and camt.053 statements. camt.086 is optional.
- Mandates: leavers are matched without diacritics, in any word order, or by email. Unknown statuses and unreadable dates are flagged. Semicolon CSV files and European number formats work.
- Payment files: SEPA is also checked on transaction level, three decimal currencies give a warning, and payments without an IBAN are no longer mixed up as duplicates.
- ECB rates: `--fill` covers periods that start on a weekend or holiday.
- camt.086: credits keep their minus sign and the payment method is shown.

## 0.1.0

- First version with five skills.
