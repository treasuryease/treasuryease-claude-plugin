---
name: fx-rates-ecb
description: >
  Get official ECB euro reference rates for any published currency and period,
  in Excel or CSV, with source and publication date on every row. Use when a
  treasurer asks for "ECB rates", "euro reference rates", "official FX rates
  for month end", "EUR/USD rate on a date", "FX rates for revaluation" or
  historical exchange rates from the ECB.
metadata:
  version: "0.2.1"
  author: "TreasuryEase"
---

# ECB FX reference rates

Pull official euro foreign exchange reference rates from the ECB Data Portal (dataset `EXR`, daily, `SP00`, average variant `A`).

## Workflow

1. **Confirm the request:** currency codes (ISO 4217, e.g. USD, GBP, RON, CHF), a single date or a period, and output format (Excel by default).
2. **Run the script:**
   ```bash
   python3 ${CLAUDE_PLUGIN_ROOT}/skills/fx-rates-ecb/scripts/ecb_rates.py USD,GBP,RON --start 2026-11-01 --end 2026-11-30 --out ecb_rates.xlsx
   ```
   Add `--inverse` to also show the currency per EUR inverted (EUR per 1 unit of currency). Add `--fill` to carry the last published rate forward to weekends and TARGET holidays, marked as filled. This also works when the period starts on such a day: the rate then comes from before the start date, as shown in the ECB publication date column.
3. **Report** the rates requested, the date each rate was actually published, and the source URL the script prints.

## Rules

1. ECB rates are quoted as units of currency per 1 EUR. Say so whenever rates are shown.
2. The ECB publishes on TARGET working days only, around 16:00 CET. For a non publication date, show the last available rate and say which date it is from; never present it as that day's rate.
3. ECB reference rates are for information purposes. Remind the user that the rate for accounting or contracts must follow their own policy.
4. If the network call fails, say so and stop. Never fill in rates from memory.
5. Cross rates (e.g. USD/RON) are derived. Use `--cross USD/RON`, do not calculate them by hand: USD/RON = (RON per EUR) / (USD per EUR). Label them as derived from ECB rates.
