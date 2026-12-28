![TreasuryEase: practical treasury checks in Claude](./assets/banner.png)

# TreasuryEase for Claude

Practical treasury checks for corporate treasury teams. Find the bank fees hidden in your statements, spot leavers who can still sign, catch payment file errors before the bank does, pull official ECB rates and prepare a KYC pack.

Each check returns something you can verify: a list of findings, a calculation or an Excel report. The plugin does not move money, sign anything or connect to your bank.

**Status: beta.** The checks are tested on demo and public sample files. Bank formats vary, so review the results before you rely on them.

## Install

In Claude Code:

```
/plugin install treasuryease --marketplace treasuryease/treasuryease-claude-plugin
```

In the Claude app: [download the plugin file](https://github.com/treasuryease/treasuryease-claude-plugin/releases/latest/download/treasuryease.plugin) and add it under Plugins.

More about the plugin: [treasuryease.com/tools/claude-treasury-plugin](https://treasuryease.com/tools/claude-treasury-plugin/)

## What you can do

| Skill | What you get | What you provide |
|---|---|---|
| **Bank fee review** | Fees per account and month, changes, possible duplicates and draft questions for the bank | MT940 or camt.053 statements. camt.086, CSV or Excel also work |
| **Bank mandate matrix** | A signatory matrix plus control gaps: leavers, sole signatories, expired mandates, missing limits | Excel or CSV list of mandates, optional leavers list |
| **Payment file check** | Errors and warnings before upload: control sums, IBAN and BIC checks, dates, possible duplicates | ISO 20022 pain.001 file |
| **ECB FX rates** | Official euro reference rates in Excel or CSV, with publication date and source | Currencies and a date or period |
| **KYC pack builder** | Document checklist, tracker and cover note for a bank request | Entity, country, bank and request type |

## Try it

Start with the included demo files. All demo data is invented.

- "Show me the bank fee review with the demo statement"
- "Audit the demo bank mandates and find leavers who can still sign"
- "Check the demo payment file and explain each error"

Then use your own data:

- "Find the bank fees in these three MT940 statements"
- "Get the ECB rates for USD, GBP and RON for last month, in Excel"
- "Prepare a KYC checklist for opening an account with a new bank"

![Example result of the bank fee review on the demo statement](./assets/bank-fee-review-example.png)

*Illustration of the result for the included demo statement, after confirming the SWIFT fee and excluding the consulting invoice.*

## Your data

- **No tracking.** The plugin has no account, no telemetry and no TreasuryEase server. TreasuryEase does not receive your files.
- **One outside connection.** The ECB FX rates skill requests rates from `data-api.ecb.europa.eu`. The request contains only currency codes and dates.
- **Claude processes what you share.** Files and results that Claude reads are handled under the terms of your Claude plan. Check your company policy first, and use anonymised files for testing.
- **Your originals stay unchanged.** The skills write separate report files and never prepare or correct a payment file.

## Requirements

- Python 3.9 or later.
- The Python package `openpyxl` for Excel files. Without it, reports are written as CSV.
- Internet access to the ECB Data Portal, only for FX rates.

## Good to know

These checks support your controls. They do not replace them. Your bank's specifications and your company policy always come first.

- Statements rarely show volumes or unit prices, so a fee can be shown as changed, not as wrong, until you compare it with your agreed price list.
- A payment file that passes the check can still be rejected by the bank.
- KYC requirements differ by bank and country. Confirm the final list with your bank.

## Support

Questions, corrections and ideas: [treasuryease.com/contact](https://treasuryease.com/contact/) or contact@treasuryease.com. Please describe the problem without sending real bank files.

Made by [TreasuryEase](https://treasuryease.com), founded by Alina Turungiu, The Hybrid Treasurer. Released under the [MIT License](./LICENSE). See the [changelog](./CHANGELOG.md) for what is new.
