# pain.001 check rules

| # | Rule | Level |
|---|---|---|
| 1 | File parses as XML | Error |
| 2 | Root namespace is a pain.001 namespace (urn:iso:std:iso:20022:tech:xsd:pain.001.001.xx) | Error |
| 3 | GrpHdr/NbOfTxs equals the number of CdtTrfTxInf in the file | Error |
| 4 | GrpHdr/CtrlSum equals the sum of all InstdAmt (if present) | Error |
| 5 | Each PmtInf NbOfTxs and CtrlSum match its own transactions (if present) | Error |
| 6 | MsgId present, at most 35 characters | Error |
| 7 | PmtInfId unique within file | Error |
| 8 | EndToEndId present and unique within file (NOTPROVIDED excluded from uniqueness) | Warning |
| 9 | IBAN (debtor and creditor) passes mod 97 and the country length table | Error |
| 10 | BIC matches 8 or 11 character format | Error |
| 11 | Amount greater than zero, at most 2 decimals (exactly 3 for BHD, IQD, JOD, KWD, LYD, OMR, TND: Warning) | Error |
| 12 | Requested execution date not in the past | Error |
| 13 | Requested execution date on a weekend | Warning |
| 14 | SEPA service level (SvcLvl/Cd = SEPA, on payment block or transaction) used with a currency other than EUR | Error |
| 15 | Creditor name present, at most 70 characters | Error |
| 16 | Same creditor IBAN + amount + currency + remittance info appears more than once. Without an IBAN: account number, bank and creditor name | Warning |
| 17 | Remittance information longer than 140 characters | Warning |

Character set: SEPA restricts characters to a Latin subset. Characters outside `a-z A-Z 0-9 / - ? : ( ) . , ' + space` in names and remittance are flagged as Warning.

Bank specific implementation guidelines always take precedence over these generic rules.
