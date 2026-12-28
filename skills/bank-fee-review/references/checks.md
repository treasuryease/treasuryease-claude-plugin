# Bank fee checks

Which checks are possible depends on the source. Statements (MT940, camt.053) show what was charged, but rarely volume or unit price. The script `parse_statement_fees.py` already runs checks 3 (on the fee amount), 6, 7 and 11 on statement data.

| # | Check | Needs |
|---|---|---|
| 1 | Unit price differs from agreed fee schedule | Fee schedule |
| 2 | Same service, same bank, different unit price across accounts or entities | Fee data only |
| 3 | Unit price changed versus previous period | Two or more periods |
| 4 | Amount does not equal Volume x UnitPrice (tolerance 0.01) | Volume and price present |
| 5 | Service billed with zero volume but a charge | Fee data only |
| 6 | New service code not seen in previous periods | Two or more periods |
| 7 | Month on month total change above 20% per bank or entity | Two or more periods |
| 8 | Fees on accounts the user flags as dormant or to be closed | Account list |
| 9 | Top 10 services by cost (Pareto) | Fee data only |
| 10 | Services with high volume where a cheaper channel may exist (e.g. paper statements, manual payments) | Fee data only, phrase as a question |
| 11 | Same fee, same amount, same account, more than once on one day | Fee data only, phrase as a question |
| 12 | Fees booked on the statement differ from the bank's fee invoice or advice | Statement and invoice |
| 13 | Expected fee = agreed price x volume from the ERP, TMS or bank portal | Fee schedule and volumes |

Output each finding as: Check, Bank, Account or entity, Service, Period, Expected, Actual, Difference, Question for the bank.

Context: AFP's Service Codes are a common standard for classifying bank services in billing statements; banks may use their own codes. Do not assume a code's meaning; use the description in the file.
